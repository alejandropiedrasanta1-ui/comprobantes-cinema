"""Hace el instalador de Windows de principio a fin y responde en pocas líneas (≈3 minutos).

    python herramientas/compilar.py 3.13.0      cambia la versión, compila, prueba lo compilado, crea el instalador y lo ensaya
    python herramientas/compilar.py             lo mismo, sin cambiar la versión
    python herramientas/compilar.py --ensayo    solo comprueba que todo compila: no deja nada en INSTALADOR

No instala nada: eso va desde la terminal de la persona (ver CLAUDE.md). Si algo falla, se detiene y dice dónde está el detalle."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
EMPAQUETAR, INSTALADOR = RAIZ / "empaquetar", RAIZ.parent / "INSTALADOR"
DETALLE = Path(tempfile.gettempdir()) / "comprobantes_pruebas" / "compilar.txt"
NOMBRE = "Comprobantes Cinema.exe"


def correr(que, orden, segundos=240, **mas):
    t = time.time()
    r = subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=segundos, **mas)
    with open(DETALLE, "a", encoding="utf-8") as f:
        f.write(f"\n===== {que}: {orden}\n{r.stdout}\n{r.stderr}")
    print(f"{'bien ' if r.returncode == 0 else 'FALLÓ'} {que} ({time.time() - t:.0f} s)", flush=True)
    if r.returncode:
        sys.exit(f"{(r.stdout + r.stderr).strip()[-500:]}\ndetalle: {DETALLE}")
    return r


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    DETALLE.parent.mkdir(exist_ok=True)
    DETALLE.write_text("", encoding="utf-8")
    rutas = RAIZ / "rutas.py"
    fuente = rutas.read_bytes().decode("utf-8")
    ensayo = "--ensayo" in sys.argv
    if len(sys.argv) > 1 and not ensayo:
        if not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
            return print(__doc__)
        fuente = re.sub(r'(?m)^VERSION = "[^"]+"', f'VERSION = "{sys.argv[1]}"', fuente)
        rutas.write_bytes(fuente.encode("utf-8"))          # (en bytes: conserva sus finales de línea)
    version = re.search(r'(?m)^VERSION = "([^"]+)"', fuente)[1]
    dist, aparte = EMPAQUETAR / "dist", Path(tempfile.mkdtemp(prefix="comprobantes_"))
    salida = aparte / "INSTALADOR" if ensayo else INSTALADOR
    try:
        correr(f"compilar {version}", [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", "dist", "--workpath", "build",
                                       "comprobantes.spec"], cwd=EMPAQUETAR)
        # se prueba una copia: el programa escribe junto a sí mismo, y dist va tal cual al instalador
        programa = dist / "Comprobantes Cinema"
        shutil.copytree(programa, aparte / "copia")
        entorno = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1.5")
        entorno.pop("COMPROBANTES_CARPETA", None)
        exe = str(aparte / "copia" / NOMBRE)
        correr("abre", [exe, "--verificar"], env=entorno)
        correr("un comprobante de cada paquete", [exe, "--autoprueba", str(aparte / "informe.txt")], env=entorno)
        correr("vista en vivo", [exe, "--prueba-vivo", str(aparte / "vivo")], env=entorno)
        correr("instalador", ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "windows/construir_instalador.ps1",
                              "-Dist", str(programa), "-Salida", str(salida)], cwd=EMPAQUETAR)
        instalador = salida / f"Instalar Comprobantes Cinema (Windows) {version}.exe"
        # ensayo: accesos y registro de mentira, encima de una instalación que ya tiene datos
        datos = aparte / "ensayo" / "DATOS"
        datos.mkdir(parents=True)
        (datos / "historial.db").write_bytes(b"no se toca")
        correr("ensayo del instalador", [str(instalador), "/silencioso", f"/prueba={aparte / 'mentira'}", f"/carpeta={datos.parent}"])
        if (datos / "historial.db").read_bytes() != b"no se toca" or not (datos.parent / NOMBRE).is_file():
            sys.exit("FALLÓ el ensayo: cambió los datos o no copió el programa")
        print(f"listo: {instalador} ({instalador.stat().st_size / 1e6:.0f} MB)")
    finally:
        for carpeta in (EMPAQUETAR / "build", dist, aparte):
            shutil.rmtree(carpeta, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
