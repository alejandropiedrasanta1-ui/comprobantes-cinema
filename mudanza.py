"""Mudanza: junta en la carpeta elegida al instalar todo lo que el programa ya tenía en otra parte.

La usa el instalador de Windows cuando el programa ya está copiado en su carpeta nueva:
    "Comprobantes Cinema.exe" --mudar INFORME [CARPETA DE LA INSTALACIÓN ANTERIOR]

De dónde vienen los datos:
  · de la instalación anterior, si ya guardaba todo junto (se está cambiando de carpeta o de disco), o
  · de AppData y de la carpeta de comprobantes que se había elegido (versiones 2.x).

Si hay dos historiales, se usa el que tiene clientes (y si los dos tienen, el más nuevo); el otro nunca se borra ni se pisa.
Primero se copia y se compara cada archivo (SHA-256) y se revisa la base; solo si todo quedó igual se quita lo que
el programa había puesto en sus propias carpetas. Lo que estaba en una carpeta elegida por el usuario se copia y el
original se queda donde está. Si algo falla, todo sigue como antes. El informe dice qué pasó (lo lee el instalador)."""
import hashlib
import json
import os
import shutil
import sqlite3
import time
import traceback
from contextlib import closing
from datetime import datetime
from pathlib import Path

import rutas

IMAGENES = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
PARADA = ".mudando"           # historial.db mientras se muda: con otro nombre nadie más puede escribir en él


def _huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while trozo := f.read(1 << 20):
            h.update(trozo)
    return h.hexdigest()


def _dentro(ruta, carpeta):
    """La ruta relativa de «ruta» dentro de «carpeta», o None (en Windows no importan las mayúsculas)."""
    r, c = os.path.normpath(str(ruta)), os.path.normpath(str(carpeta)).rstrip(os.sep) + os.sep
    return Path(r[len(c):]) if os.path.normcase(r).startswith(os.path.normcase(c)) else None


def _insistir(accion, segundos=6):
    """Cinema Reservas abre la base un instante cada pocos segundos: si está ocupada, se intenta otra vez."""
    fin = time.monotonic() + segundos
    while True:
        try:
            return accion()
        except (PermissionError, sqlite3.OperationalError):
            if time.monotonic() > fin:
                raise
            time.sleep(0.15)


def _clientes(ruta):
    """Cuántos clientes tiene ese historial: 0 si no existe o está vacío, -1 si está dañado."""
    ruta = Path(ruta)
    try:
        if not ruta.is_file() or ruta.stat().st_size == 0:
            return 0
        with closing(sqlite3.connect(ruta, timeout=5)) as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='clientes'").fetchone():
                return 0
            return con.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
    except sqlite3.OperationalError:          # ocupada: tiene algo
        return 1
    except (sqlite3.DatabaseError, OSError):
        return -1


def _ahora():
    return f"{datetime.now():%Y-%m-%d %H%M%S}"


class _Mudanza:
    def __init__(self, datos, propias, salida, copias, fijar_salida=None, fijar_copias=False):
        self.datos, self.propias, self.salida, self.copias = datos, propias, salida, copias
        self.fijar_salida = fijar_salida       # carpetas elegidas en Ajustes fuera de la instalación: se respetan
        self.fijar_copias = fijar_copias
        self.copiados = []                     # (original, copia) ya comparados
        self.usados = set()
        self.clientes = self.comprobantes = self.recuperados = 0

    def copiar(self, origen, destino):
        """Copia comparada. Si ya hay otro archivo distinto con ese nombre, no lo pisa."""
        origen, destino = Path(origen), Path(destino)
        huella = _huella(origen)
        n, final = 2, destino
        while final.exists():
            if _huella(final) == huella:
                self.copiados.append((origen, final))
                return final
            final = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
            n += 1
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origen, final)
        if _huella(final) != huella:
            raise OSError(f"La copia de «{origen.name}» no quedó igual al original")
        self.copiados.append((origen, final))
        return final

    # ---- historial
    def parar_base(self):
        base, parada = self.datos / "historial.db", self.datos / ("historial.db" + PARADA)
        if parada.exists():                    # una mudanza que se cortó (se fue la luz)
            if not base.exists():
                return parada                  # se sigue desde ahí
            # y después se abrió el programa, que hizo otro historial: manda el que tiene más; el otro se guarda aparte
            aparte = self.datos / f"historial apartado {_ahora()}.db"
            if _clientes(parada) >= _clientes(base):
                _insistir(lambda: os.replace(base, aparte))
                return parada
            os.replace(parada, aparte)
        if not base.exists() or base.stat().st_size == 0:
            return None

        def asentar():
            with closing(sqlite3.connect(base, timeout=5)) as con:
                con.execute("BEGIN EXCLUSIVE")
                con.commit()
        _insistir(asentar)
        _insistir(lambda: os.replace(base, parada))
        return parada

    def soltar_base(self):
        parada, base = self.datos / ("historial.db" + PARADA), self.datos / "historial.db"
        if parada.exists() and not base.exists():
            os.replace(parada, base)

    def base(self, parada, nueva):
        shutil.copy2(parada, nueva)
        if _huella(parada) != _huella(nueva):
            raise OSError("La copia del historial no quedó igual al original")
        with closing(sqlite3.connect(nueva)) as con:
            try:
                bien = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            except sqlite3.DatabaseError:
                bien = False
            if not bien:
                raise OSError("El historial anterior está dañado: no se movió nada")
            tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"clientes", "pagos"} <= tablas:
                return                         # recién creado, sin nada adentro
            self.clientes = con.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
            cambios = []
            for (vieja,) in con.execute("SELECT DISTINCT comprobante FROM pagos WHERE COALESCE(comprobante, '') <> ''"):
                nueva_ruta = self.imagen(vieja)
                if nueva_ruta:
                    cambios.append((str(nueva_ruta), vieja))
            con.executemany("UPDATE pagos SET comprobante=? WHERE comprobante=?", cambios)
            con.commit()

    def imagen(self, vieja):
        """Lleva la imagen de un pago a su sitio nuevo y devuelve su ruta (None: ya no existe en ninguna parte)."""
        p = Path(vieja)
        if p.is_file():
            rel = _dentro(p, self.datos)
            if rel is not None:
                return self.copiar(p, rutas.DATOS / rel)
            if self.fijar_salida and _dentro(p, self.fijar_salida) is not None:
                return p
            rel = _dentro(p, self.salida)
            return self.copiar(p, rutas.SALIDA_POR_DEFECTO / (rel if rel is not None else p.name))
        for lugar in (self.salida, self.copias and self.copias / "COMPROBANTES"):     # la borraron: ¿está en las copias?
            if lugar and lugar.is_dir():
                igual = next((f for f in lugar.rglob("*") if f.name.lower() == p.name.lower() and f.is_file()), None)
                if igual:
                    self.recuperados += 1
                    return self.copiar(igual, rutas.SALIDA_POR_DEFECTO / p.name)
        return None

    # ---- lo demás
    def resto(self):
        for f in sorted(self.datos.rglob("*")):
            rel = f.relative_to(self.datos)
            if f.is_file() and not f.name.startswith("historial.db") and rel.parts[0].lower() != "temporal" \
                    and str(rel).lower() != "config.json":
                self.copiar(f, rutas.DATOS / rel)
        if self.salida and self.salida.is_dir() and not self.fijar_salida:
            propia = self.salida in self.propias
            for f in sorted(self.salida.rglob("*") if propia else self.salida.glob("COMPROBANTE*")):
                if f.is_file() and (propia or f.suffix.lower() in IMAGENES):
                    self.copiar(f, rutas.SALIDA_POR_DEFECTO / f.relative_to(self.salida))
        if self.copias and self.copias.is_dir():
            jpgs = self.copias / "COMPROBANTES"
            for f in sorted(jpgs.rglob("*")) if jpgs.is_dir() else ():
                if f.is_file() and (self.copias in self.propias or f.suffix.lower() in IMAGENES):
                    self.copiar(f, rutas.COPIAS / "COMPROBANTES" / f.relative_to(jpgs))
            for f in sorted((self.copias / "DATOS").glob("historial*.db")) if (self.copias / "DATOS").is_dir() else ():
                dia = datetime.fromtimestamp(f.stat().st_mtime)
                nombre = f"historial {dia:%Y-%m-%d}.db" if f.name == "historial.db" else f.name
                self.copiar(f, rutas.COPIAS / "DATOS" / nombre)

    def ajustes(self, viejos):
        """Los mismos ajustes; las carpetas pasan a ser las de aquí (sin escribirlas: así valen aunque se mude otra vez)."""
        nuevos = dict(viejos)
        if not self.fijar_salida:
            nuevos.pop("carpeta_salida", None)
        if nuevos.get("carpeta_respaldo") and not self.fijar_copias:      # ("" = respaldo desactivado: se respeta)
            nuevos.pop("carpeta_respaldo")
        temporal = rutas.CONFIG_USUARIO.with_name("config.json.tmp")
        temporal.write_text(json.dumps(nuevos, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, rutas.CONFIG_USUARIO)

    def quitar_lo_viejo(self, parada):
        """Ya está todo comparado en la carpeta nueva: se vacían las carpetas que eran del programa."""
        for origen, _ in self.copiados:
            if any(_dentro(origen, c) is not None for c in [self.datos, *self.propias]):
                _insistir(lambda o=origen: o.unlink(missing_ok=True))
        for f in (parada, self.datos / "config.json"):
            if f:
                _insistir(lambda f=f: f.unlink(missing_ok=True))
        shutil.rmtree(self.datos / "temporal", ignore_errors=True)
        for c in [self.datos, *self.propias]:
            for d in sorted((x for x in c.rglob("*") if x.is_dir()), reverse=True) if c.is_dir() else ():
                try:
                    d.rmdir()                  # solo si quedó vacía
                except OSError:
                    pass
            try:
                c.rmdir()
            except OSError:
                pass

    @property
    def quedan(self):
        """Carpetas elegidas por el usuario donde sigue el original de algo que se copió."""
        salen = []
        for origen, _ in self.copiados:
            if all(_dentro(origen, c) is None for c in [self.datos, *self.propias]):
                c = next((c for c in (self.salida, self.copias) if c and _dentro(origen, c) is not None), origen.parent)
                if str(c) not in salen:
                    salen.append(str(c))
        return salen


def _leer(ruta):
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _con_datos(carpeta):
    return any((carpeta / n).is_file() for n in ("historial.db", "historial.db" + PARADA, "config.json"))


def _historial(carpeta):
    """(clientes, fecha) del mejor historial de esa carpeta: el que tiene más clientes. (0, 0) si no hay."""
    return max(((_clientes(f), f.stat().st_mtime) for f in (carpeta / "historial.db", carpeta / ("historial.db" + PARADA))
                if f.is_file()), default=(0, 0))


def _se_quedan_los_de_aqui(aqui, alla):
    """¿Se usan los datos que ya hay en la carpeta elegida en vez de los que se iban a traer? Solo si tienen clientes, y
    los otros no tienen (o están dañados) o son más viejos."""
    return aqui[0] > 0 and (alla[0] <= 0 or aqui[1] > alla[1])


def preparar(anterior=None):
    """La mudanza que toca, o None si no hay nada que mover (instalación nueva o actualización en la misma carpeta)."""
    aqui = os.path.normcase(os.path.realpath(rutas.CARPETA_APP))
    if anterior and os.path.normcase(os.path.realpath(anterior)) != aqui and _con_datos(Path(anterior) / "DATOS"):
        casa = Path(anterior)
        datos, salida, copias = casa / "DATOS", casa / "COMPROBANTES", casa / "COPIAS"
        cfg = _leer(datos / "config.json")
        elegida = cfg.get("carpeta_salida")
        fijar = Path(elegida) if elegida not in (None, "", "auto") and _dentro(elegida, casa) is None else None
        otras = bool(cfg.get("carpeta_respaldo")) and _dentro(cfg["carpeta_respaldo"], casa) is None
        return _Mudanza(datos, [salida, copias], fijar or salida, copias, fijar, otras), cfg
    if _con_datos(rutas.DATOS_DE_ANTES):
        cfg = _leer(rutas.DATOS_DE_ANTES / "config.json")
        elegida, copias = cfg.get("carpeta_salida"), cfg.get("carpeta_respaldo")
        salida = Path(elegida) if elegida not in (None, "", "auto") else rutas.SALIDA_DE_ANTES
        return _Mudanza(rutas.DATOS_DE_ANTES, [], salida, Path(copias) if copias else None), cfg
    return None


def mudar(anterior=None):
    """Hace la mudanza. Devuelve los renglones del informe; lanza una excepción si no se pudo (y nada cambió)."""
    tarea = preparar(anterior)
    if tarea is None:
        return ["NADA"]
    m, cfg = tarea
    aqui, alla = _historial(rutas.DATOS), _historial(m.datos)
    if _se_quedan_los_de_aqui(aqui, alla):
        # por ejemplo: se formateó y se restauró una copia vieja, o el disco del programa estuvo desconectado un tiempo
        return ["NADA"] + ([f"AVISO\tAquí ya había datos más nuevos y son los que se usan. Los otros siguen en {m.datos}"]
                           if alla[0] else [])
    aparte = None
    if any((rutas.DATOS / n).is_file() for n in ("historial.db", "historial.db" + PARADA, "config.json")):
        # en la carpeta nueva ya había datos de otra instalación: se guardan aparte, nunca se pisan
        aparte = rutas.CARPETA_APP / f"DATOS anteriores {_ahora()}"
        os.replace(rutas.DATOS, aparte)
    rutas.DATOS.mkdir(parents=True, exist_ok=True)
    nueva = rutas.DATOS / "historial.db.nuevo"
    nueva.unlink(missing_ok=True)
    try:
        parada = m.parar_base()
        if parada:
            m.base(parada, nueva)
        m.resto()
        m.ajustes(cfg)
        if parada:
            os.replace(nueva, rutas.BASE_DATOS)
    except BaseException:
        nueva.unlink(missing_ok=True)
        m.soltar_base()
        if aparte is not None:                 # lo que había aquí vuelve a su sitio (esta DATOS es de este intento)
            shutil.rmtree(rutas.DATOS, ignore_errors=True)
            if not rutas.DATOS.exists():
                os.replace(aparte, rutas.DATOS)
        raise
    m.comprobantes = len({c for _, c in m.copiados if _dentro(c, rutas.SALIDA_POR_DEFECTO) is not None})
    aviso = []
    try:
        m.quitar_lo_viejo(parada)
    except OSError as e:                       # ya está todo en la carpeta nueva: solo quedó algo sin quitar
        aviso = [f"AVISO\tQuedó algo sin quitar en {m.datos}: {e}"]
    return [f"OK\t{m.clientes}\t{m.comprobantes}\t{m.recuperados}", *(f"QUEDA\t{c}" for c in m.quedan), *aviso]


def principal(informe, anterior=None):
    try:
        renglones, codigo = mudar(anterior), 0
    except Exception as e:
        traceback.print_exc()
        renglones, codigo = [f"ERROR\t{e}"], 1
    Path(informe).write_text("\n".join(renglones) + "\n", encoding="utf-8")
    return codigo
