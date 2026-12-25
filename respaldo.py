"""Respaldo automático: cada comprobante generado y el historial de clientes se copian solos a la carpeta
elegida en Ajustes (otro disco, una memoria USB o una carpeta de Google Drive/OneDrive/iCloud). Así, si se
formatea la computadora, no se pierde nada.

Misma forma que la carpeta RESPALDO del proyecto (y su «RESTAURAR (despues de formatear).bat»):
  <carpeta>/COMPROBANTES/  los JPG
  <carpeta>/DATOS/historial.db
Nunca borra nada del respaldo y nunca detiene el programa: si falla, solo lo avisa."""
import os
import shutil
import sqlite3
import threading
import traceback
from contextlib import closing
from pathlib import Path

import rutas

_candado = threading.Lock()     # el respaldo al abrir va en su hilo: que no se cruce con el de un comprobante


def carpeta(cfg):
    c = (cfg or {}).get("carpeta_respaldo")
    return Path(c) if c else None


def copiar_base(destino):
    """Copia consistente de historial.db aunque este programa o Cinema Reservas la estén escribiendo (API de
    respaldo de SQLite). Se arma aparte y se cambia de una vez: nunca queda una copia a medias."""
    if not rutas.BASE_DATOS.exists():      # (sin esto SQLite crearía un historial vacío)
        raise FileNotFoundError("Todavía no hay historial de clientes que copiar.")
    destino = Path(destino)
    temporal = destino.with_name(destino.name + ".tmp")
    temporal.unlink(missing_ok=True)       # (una copia anterior que se cortó)
    with closing(sqlite3.connect(rutas.BASE_DATOS)) as origen, closing(sqlite3.connect(temporal)) as copia:
        origen.backup(copia)
    os.replace(temporal, destino)


def _copiar_historial(destino):
    if not rutas.BASE_DATOS.exists():
        return
    datos = destino / "DATOS"
    datos.mkdir(parents=True, exist_ok=True)
    copiar_base(datos / "historial.db")


def _copiar_jpg(ruta, destino):
    ruta = Path(ruta)
    if not ruta.is_file():
        return
    carpeta_jpg = destino / "COMPROBANTES"
    carpeta_jpg.mkdir(parents=True, exist_ok=True)
    final = carpeta_jpg / ruta.name
    if final.exists() and final.stat().st_size == ruta.stat().st_size:
        return
    if final.exists():                     # mismo nombre, otro archivo: no se pisa
        n = 2
        while (final := carpeta_jpg / f"{ruta.stem} ({n}){ruta.suffix}").exists():
            if final.stat().st_size == ruta.stat().st_size:      # ya se había copiado con ese número
                return
            n += 1
    shutil.copy2(ruta, final)


def guardar(cfg, ruta_jpg=None):
    """Copia el comprobante (si se da) y el historial. Devuelve None si salió bien o no hay respaldo
    elegido; si no, el error en palabras."""
    destino = carpeta(cfg)
    if not destino:
        return None
    try:
        with _candado:
            destino.mkdir(parents=True, exist_ok=True)
            if ruta_jpg:
                _copiar_jpg(ruta_jpg, destino)
            _copiar_historial(destino)
        return None
    except Exception as e:
        traceback.print_exc()
        return f"No se pudo copiar al respaldo ({destino}): {e}"


def todo(cfg, carpeta_salida):
    """Primera vez (al elegir la carpeta): copia todos los comprobantes que ya existen y el historial.
    Devuelve (cuántos comprobantes, error o None)."""
    destino = carpeta(cfg)
    if not destino:
        return 0, None
    try:
        n = 0
        salida = Path(carpeta_salida)
        if salida.is_dir():
            for jpg in sorted(salida.glob("*.jpg")):
                _copiar_jpg(jpg, destino)
                n += 1
        err = guardar(cfg)
        return n, err
    except Exception as e:
        traceback.print_exc()
        return 0, f"No se pudo copiar al respaldo ({destino}): {e}"
