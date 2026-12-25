"""Ubicaciones del programa: recursos incluidos (solo lectura), datos del usuario y salida.

Instalado en Windows: TODO queda en la carpeta que se eligió al instalar, en el disco que sea:
  <carpeta>/Comprobantes Cinema.exe, _internal/   el programa (lo único que cambia al actualizar)
  <carpeta>/DATOS/                                historial, ajustes y archivos temporales
  <carpeta>/COMPROBANTES/                         los JPG
  <carpeta>/COPIAS/                               el respaldo automático
Fuera de ella solo están el acceso directo y la entrada de «Aplicaciones instaladas».

Modo portable (un solo .exe): los ajustes y los comprobantes se guardan junto al .exe,
sin escribir nada en la carpeta del usuario."""
import os
import sys
import tempfile
from pathlib import Path

APP = "Comprobantes Cinema Productions"
VERSION = "3.11.0"
ES_WINDOWS = sys.platform.startswith("win")
ES_MAC = sys.platform == "darwin"
CONGELADO = getattr(sys, "frozen", False)

# Recursos incluidos: junto al código o, en el programa compilado, dentro del paquete.
RECURSOS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
CARPETA_APP = Path(sys.executable).resolve().parent if CONGELADO else Path(__file__).resolve().parent
_simulada = "" if CONGELADO else os.environ.get("COMPROBANTES_CARPETA", "")      # (desarrollo: como si estuviera instalado ahí)
if _simulada:
    CARPETA_APP = Path(_simulada).resolve()


def _escribible(carpeta: Path):
    try:
        prueba = carpeta / ".prueba_escritura"
        prueba.write_text("ok")
        prueba.unlink()
        return True
    except OSError:
        return False


PORTABLE = CONGELADO and (RECURSOS / "portable.flag").exists() and _escribible(CARPETA_APP)

JUNTO = not PORTABLE and (bool(_simulada) or (CONGELADO and ES_WINDOWS))    # todo en la carpeta de la instalación
SIN_PERMISO = JUNTO and not _escribible(CARPETA_APP)

# Dónde guardaban las versiones 2.x (y todavía Mac y el código sin compilar)
if ES_WINDOWS:
    DATOS_DE_ANTES = Path(os.environ.get("APPDATA", Path.home())) / APP
elif ES_MAC:
    DATOS_DE_ANTES = Path.home() / "Library" / "Application Support" / APP
else:
    DATOS_DE_ANTES = Path.home() / ".config" / APP
SALIDA_DE_ANTES = Path.home() / "Documents" / APP
COPIAS = None                       # carpeta del respaldo automático si no se ha elegido otra

if PORTABLE:
    DATOS = CARPETA_APP
    CONFIG_USUARIO = CARPETA_APP / "Comprobantes Cinema - ajustes.json"
    BASE_DATOS = CARPETA_APP / "Comprobantes Cinema - historial.db"
    SALIDA_POR_DEFECTO = CARPETA_APP / "COMPROBANTES GENERADOS"
else:
    DATOS = CARPETA_APP / "DATOS" if JUNTO else DATOS_DE_ANTES
    CONFIG_USUARIO = DATOS / "config.json"
    BASE_DATOS = DATOS / "historial.db"
    SALIDA_POR_DEFECTO = CARPETA_APP / "COMPROBANTES" if JUNTO else SALIDA_DE_ANTES
    if JUNTO:
        COPIAS = CARPETA_APP / "COPIAS"
        if not SIN_PERMISO:         # las capturas pegadas y lo demás temporal, también ahí
            (DATOS / "temporal").mkdir(parents=True, exist_ok=True)
            tempfile.tempdir = str(DATOS / "temporal")


def recurso(relativa):
    """Resuelve una ruta de config: relativa -> dentro de los recursos; absoluta -> tal cual."""
    p = Path(relativa)
    return p if p.is_absolute() else RECURSOS / p
