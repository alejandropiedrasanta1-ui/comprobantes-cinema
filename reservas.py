"""Conexión con Cinema Reservas (el programa de reservas del estudio).

Quien copia los datos es Cinema Reservas: revisa historial.db cada pocos segundos y pasa
clientes, pagos e imágenes de comprobante en los dos sentidos. Aquí solo está:
  · el interruptor «Conectar con Cinema Reservas» (tabla `sincronizacion` de historial.db,
    el mismo que ve Reservas en Base de Datos),
  · el aviso para que Reservas sincronice en seguida al guardar un comprobante,
  · «Resincronizar todo» y el estado (si Reservas está abierto y cuándo revisó por última vez).
"""
import json
import os
import subprocess
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

import registro
import rutas

API = "https://127.0.0.1:8001/api/comprobantes"
TABLA = "CREATE TABLE IF NOT EXISTS sincronizacion(clave TEXT PRIMARY KEY, valor TEXT)"
VIVO_SEG = 150        # Reservas revisa al menos cada minuto: si el latido es más viejo, está cerrado


def _ajuste(clave, defecto=None):
    with closing(registro._conexion()) as con:
        con.execute(TABLA)
        f = con.execute("SELECT valor FROM sincronizacion WHERE clave=?", (clave,)).fetchone()
    return f[0] if f else defecto


def conectado():
    return _ajuste("conectado", "1") == "1"


def poner_conectado(si):
    with closing(registro._conexion()) as con, con:
        con.execute(TABLA)
        con.execute("INSERT INTO sincronizacion(clave, valor) VALUES ('conectado', ?)"
                    " ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", ("1" if si else "0",))
    avisar()


def ultimo_visto():
    """Cuándo revisó Reservas historial.db por última vez (None: nunca)."""
    v = _ajuste("reservas_visto")
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def reservas_abierto():
    v = ultimo_visto()
    return v is not None and (datetime.now() - v).total_seconds() < VIVO_SEG


def enlazados():
    with closing(registro._conexion()) as con:
        cols = {f[1] for f in con.execute("PRAGMA table_info(clientes)")}
        total = con.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
        if "reserva_id" not in cols:
            return 0, total
        n = con.execute("SELECT COUNT(*) FROM clientes WHERE reserva_id IS NOT NULL"
                        " AND reserva_id NOT IN ('', 'desligado')").fetchone()[0]
    return n, total


# ---------- hablar con Reservas (solo en este equipo: 127.0.0.1) ----------
def _contexto():
    import ssl   # (aquí y no arriba: importarlo al abrir el programa costaba ≈50 ms)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE      # certificado local de Reservas (autofirmado)
    return ctx


def _post(ruta, espera=3, datos=None):
    import urllib.request
    req = urllib.request.Request(API + ruta, data=json.dumps(datos or {}).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=espera, context=_contexto()) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def avisar():
    """Pide a Reservas que sincronice ya (en segundo plano; si está cerrado no pasa nada:
    al abrirlo recoge todo lo pendiente)."""
    if not conectado_rapido():
        return

    def _ir():
        try:
            _post("/ahora", espera=2)
        except Exception:
            pass
    threading.Thread(target=_ir, daemon=True).start()


def _instalado_aqui():
    """¿Esta copia es la que está instalada? (una de prueba no debe cambiarle nada a Reservas)"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
                                                      r"\ComprobantesCinemaProductions") as k:
            donde = winreg.QueryValueEx(k, "InstallLocation")[0]
        return os.path.normcase(os.path.realpath(donde)) == os.path.normcase(os.path.realpath(rutas.CARPETA_APP))
    except (ImportError, OSError):
        return False


def decir_ubicacion():
    """Cinema Reservas busca historial.db en AppData. Instalado, está en la carpeta que se eligió: se le dice cuál
    (la misma opción que tiene en Base de Datos › Comprobantes). Si está cerrado, se le deja apuntado."""
    programa = ruta_programa() if rutas.JUNTO and rutas.ES_WINDOWS else None
    if programa is None or not _instalado_aqui() or not rutas.BASE_DATOS.is_file():
        return False
    datos = programa.parent / "app"
    try:
        elegida = Path(json.loads((datos / "ubicacion_datos.json").read_text(encoding="utf-8")).get("dir") or "")
        if elegida.is_absolute() and elegida.is_dir():
            datos = elegida
    except (OSError, ValueError, AttributeError):
        pass
    apunte = datos / "comprobantes_sync.json"
    try:
        ahora = json.loads(apunte.read_text(encoding="utf-8")).get("ruta")
    except (OSError, ValueError, AttributeError):
        ahora = None
    if ahora and Path(ahora).is_file():       # ya la sabe (o se eligió otra a propósito en Reservas)
        return False
    try:
        _post("/ubicacion", espera=20, datos={"ruta": str(rutas.BASE_DATOS)})
    except Exception:                         # cerrado: lo lee al abrirse
        if not datos.is_dir():
            return False
        try:
            apunte.write_text(json.dumps({"ruta": str(rutas.BASE_DATOS)}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            return False
    return True


def conectado_rapido():
    try:
        return conectado()
    except Exception:
        return False


def resincronizar():
    """Resincroniza todo desde Reservas. Lanza OSError si Reservas no está abierto."""
    poner_conectado(True)
    return _post("/resincronizar", espera=120)


# ---------- abrir Cinema Reservas ----------
def ruta_programa():
    if rutas.ES_WINDOWS:
        p = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CinemaProductions" / "CinemaProductions.exe"
        return p if p.is_file() else None
    if rutas.ES_MAC:
        for p in (Path("/Applications/Cinema Reservas.app"), Path.home() / "Applications" / "Cinema Reservas.app"):
            if p.exists():
                return p
    return None


def abrir_programa():
    p = ruta_programa()
    if p is None:
        return False
    if rutas.ES_WINDOWS:
        subprocess.Popen([str(p)], cwd=str(p.parent), creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    else:
        subprocess.Popen(["open", str(p)])
    return True
