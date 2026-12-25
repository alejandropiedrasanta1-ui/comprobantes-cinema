"""Historial de clientes y pagos (base de datos SQLite local).

historial.db también la lee y escribe Cinema Reservas cada pocos segundos (nota los cambios por la fecha del
archivo). Por eso: sin modo WAL; cada escritura va en su propia conexión, que se confirma y se cierra en seguida;
y las lecturas de la ventana usan una conexión que se reutiliza (el esquema se revisa una sola vez por sesión),
que espera poco si Reservas está escribiendo y que se suelta al salir de las pantallas que leen."""
import json
import os
import sqlite3
import threading
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime

import rutas

# s que espera una lectura de la ventana si Reservas está escribiendo. SQLite espera en pasos cortos y, en Windows,
# cada paso dura más de lo pedido y una consulta puede esperar varias veces: 0,1 s son ≈0,45 s reales como mucho
# (medido); las escrituras de Reservas duran milisegundos y pasan en el primer reintento
ESPERA_LECTURA = 0.1

ESQUEMA = """
CREATE TABLE IF NOT EXISTS clientes(
    id INTEGER PRIMARY KEY,
    festejado TEXT NOT NULL,
    telefono TEXT,
    evento TEXT,
    paquete TEXT,
    lugar TEXT,
    fecha_evento TEXT,
    total REAL NOT NULL,
    creado TEXT,
    servicios TEXT
);
CREATE TABLE IF NOT EXISTS pagos(
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    monto REAL NOT NULL,
    concepto TEXT,
    comprobante TEXT
);
"""


@dataclass
class Cliente:
    id: int
    festejado: str
    telefono: str
    evento: str
    paquete: str
    lugar: str
    fecha_evento: date
    total: float
    pagado: float
    num_pagos: int
    servicios: list = None   # lo que dice su comprobante (paquete con cambios y extras); None: los del paquete

    @property
    def saldo(self):
        return max(self.total - self.pagado, 0)

    @property
    def estado(self):
        if self.saldo <= 0:
            return "Pagado"
        return "Abonado" if self.num_pagos > 1 else "Reservado"


_esquema_listo = set()      # archivos (ruta, disco, inodo) con el esquema ya revisado en esta sesión
_local = threading.local()  # la conexión de lectura de cada hilo (en la práctica, el de la ventana)


def _identidad(ruta):
    try:
        st = os.stat(ruta)
    except OSError:
        return None
    return str(ruta), st.st_dev, st.st_ino


def _conexion():
    """Conexión nueva (quien la pide la cierra): para escribir y para reservas.py. El esquema y la migración se
    revisan la primera vez en la sesión (antes: en cada llamada), y otra vez si el archivo es otro."""
    rutas.BASE_DATOS.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(rutas.BASE_DATOS)
    con.execute("PRAGMA foreign_keys = ON")
    ident = _identidad(rutas.BASE_DATOS)
    if ident is None or ident not in _esquema_listo:
        con.executescript(ESQUEMA)
        if "servicios" not in {f[1] for f in con.execute("PRAGMA table_info(clientes)")}:   # historial anterior
            con.execute("ALTER TABLE clientes ADD COLUMN servicios TEXT")
        ident = _identidad(rutas.BASE_DATOS)
        if ident is not None:
            _esquema_listo.add(ident)
    return con


def _lector():
    """La conexión de lectura de este hilo: se abre una vez y se reutiliza. Solo lectura, sin transacciones
    abiertas entre consultas (cada consulta se lee completa) y, si Reservas está escribiendo, espera como mucho
    ESPERA_LECTURA y lanza sqlite3.OperationalError («database is locked»): quien lee lo intenta después."""
    ident = _identidad(rutas.BASE_DATOS)
    con = getattr(_local, "con", None)
    if con is not None and (ident is None or ident != _local.ident):   # otro archivo (o lo reemplazaron)
        soltar()
        con = None
    if con is None:
        with closing(_conexion()):        # crea la base si no existe y revisa el esquema (una vez)
            pass
        con = sqlite3.connect(rutas.BASE_DATOS, timeout=ESPERA_LECTURA)
        con.execute("PRAGMA query_only = ON")
        _local.con, _local.ident = con, _identidad(rutas.BASE_DATOS)
    return con


def soltar():
    """Cierra la conexión de lectura de este hilo (al salir de Clientes o Ajustes: el archivo no queda abierto)."""
    con, _local.con = getattr(_local, "con", None), None
    if con is not None:
        try:
            con.close()
        except sqlite3.Error:
            pass


def firma_archivo():
    """Fecha, tamaño e identidad de historial.db (os.stat: sin abrir la base ni esperar a nadie). Si no cambió,
    nadie escribió (ni este programa ni Cinema Reservas) y no hace falta consultar la base."""
    try:
        st = os.stat(rutas.BASE_DATOS)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def _avisar_reservas():
    """Cinema Reservas copia en seguida el cambio (si está conectado y abierto)."""
    try:
        import reservas
        reservas.avisar()
    except Exception:
        pass


def firma():
    """Cambia cuando cambia cualquier cliente o pago (también si lo cambió Cinema Reservas)."""
    con = _lector()
    return (con.execute("SELECT COUNT(*), COALESCE(MAX(id),0), TOTAL(total), GROUP_CONCAT(festejado || '|' ||"
                        " COALESCE(telefono,'') || '|' || COALESCE(lugar,'') || '|' || fecha_evento || '|' ||"
                        " COALESCE(paquete,'') || '|' || COALESCE(evento,''), ';') FROM clientes").fetchall()[0],
            con.execute("SELECT COUNT(*), COALESCE(MAX(id),0), TOTAL(monto) FROM pagos").fetchall()[0])


def _json(servicios):
    return json.dumps(servicios, ensure_ascii=False) if servicios else None


def nuevo_cliente(festejado, telefono, evento, paquete, lugar, fecha_evento: date, total, servicios=None):
    with closing(_conexion()) as con, con:
        cur = con.execute(
            "INSERT INTO clientes(festejado, telefono, evento, paquete, lugar, fecha_evento, total, creado,"
            " servicios) VALUES (?,?,?,?,?,?,?,?,?)",
            (festejado.strip(), telefono.strip(), evento, paquete, lugar.strip(),
             fecha_evento.isoformat(), float(total), datetime.now().isoformat(timespec="seconds"),
             _json(servicios)))
    _avisar_reservas()
    return cur.lastrowid


def agregar_pago(cliente_id, fecha: date, monto, concepto, comprobante):
    with closing(_conexion()) as con, con:
        con.execute("INSERT INTO pagos(cliente_id, fecha, monto, concepto, comprobante) VALUES (?,?,?,?,?)",
                    (cliente_id, fecha.isoformat(), float(monto), concepto, str(comprobante)))
    _avisar_reservas()


def corregir_reserva(cliente_id, festejado, telefono, evento, paquete, lugar, fecha_evento: date, total,
                     fecha_pago: date, monto, concepto, comprobante, servicios=None):
    """Si se vuelve a generar el comprobante recién hecho, actualiza ese cliente y su primer pago
    en vez de crear un cliente duplicado."""
    with closing(_conexion()) as con, con:
        con.execute("UPDATE clientes SET festejado=?, telefono=?, evento=?, paquete=?, lugar=?, fecha_evento=?,"
                    " total=?, servicios=? WHERE id=?",
                    (festejado.strip(), telefono.strip(), evento, paquete, lugar.strip(),
                     fecha_evento.isoformat(), float(total), _json(servicios), cliente_id))
        primero = con.execute("SELECT id FROM pagos WHERE cliente_id=? ORDER BY id LIMIT 1",
                              (cliente_id,)).fetchone()
        if primero:
            con.execute("UPDATE pagos SET fecha=?, monto=?, concepto=?, comprobante=? WHERE id=?",
                        (fecha_pago.isoformat(), float(monto), concepto, str(comprobante), primero[0]))
        else:
            con.execute("INSERT INTO pagos(cliente_id, fecha, monto, concepto, comprobante) VALUES (?,?,?,?,?)",
                        (cliente_id, fecha_pago.isoformat(), float(monto), concepto, str(comprobante)))
    _avisar_reservas()


def eliminar_cliente(cliente_id):
    with closing(_conexion()) as con, con:
        con.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
    _avisar_reservas()


def _dia_del_evento(fecha, creado):
    """La fecha del evento; si Cinema Reservas la dejó vacía o rara, el día en que se creó (un solo cliente así no debe
    dejar la agenda sin nadie)."""
    for texto in (fecha, creado):
        try:
            return date.fromisoformat(str(texto)[:10])
        except ValueError:
            pass
    return date.today()


def _lista(texto):
    try:
        return json.loads(texto) if texto else None
    except ValueError:
        return None


def _fila_a_cliente(f):
    return Cliente(f[0], f[1] or "", f[2] or "", f[3] or "", f[4] or "", f[5] or "",
                   _dia_del_evento(f[6], f[11]), f[7] or 0, f[8] or 0, f[9] or 0, _lista(f[10]))


_CONSULTA = """
SELECT c.id, c.festejado, c.telefono, c.evento, c.paquete, c.lugar, c.fecha_evento, c.total,
       COALESCE(SUM(p.monto), 0), COUNT(p.id), c.servicios, c.creado
FROM clientes c LEFT JOIN pagos p ON p.cliente_id = c.id
"""


def buscar(lista, busqueda):
    """Los clientes de la lista que coinciden con la búsqueda (nombre, teléfono, paquete, lugar o evento)."""
    b = busqueda.strip().lower()
    if not b:
        return list(lista)
    return [c for c in lista if b in f"{c.festejado} {c.telefono} {c.paquete} {c.lugar} {c.evento}".lower()]


def _ordenar(lista):
    hoy = date.today()
    # Primero los eventos que vienen (el más cercano arriba); después los pasados (el más reciente arriba)
    return sorted(lista, key=lambda c: (c.fecha_evento < hoy, abs((c.fecha_evento - hoy).days)))


def clientes(busqueda=""):
    """Clientes ordenados por fecha del evento (los próximos primero)."""
    filas = _lector().execute(_CONSULTA + " GROUP BY c.id ORDER BY c.fecha_evento").fetchall()
    return _ordenar(buscar([_fila_a_cliente(f) for f in filas], busqueda))


def tablero():
    """Lo que muestra la pantalla Clientes en una sola vuelta: todos los clientes (como clientes()), cuántos
    pagos hay y los pagos por mes ({"AAAA-MM": n}, solo de clientes que existen) para su mini gráfico."""
    con = _lector()
    filas = con.execute(_CONSULTA + " GROUP BY c.id ORDER BY c.fecha_evento").fetchall()
    n_pagos = con.execute("SELECT COUNT(*) FROM pagos").fetchall()[0][0]
    por_mes = dict(con.execute("SELECT substr(p.fecha, 1, 7), COUNT(*) FROM pagos p JOIN clientes c"
                               " ON c.id = p.cliente_id GROUP BY 1").fetchall())
    return _ordenar([_fila_a_cliente(f) for f in filas]), n_pagos, por_mes


def cliente(cliente_id):
    f = _lector().execute(_CONSULTA + " WHERE c.id = ? GROUP BY c.id", (cliente_id,)).fetchall()
    return _fila_a_cliente(f[0]) if f else None


def pagos(cliente_id):
    return _lector().execute("SELECT id, fecha, monto, concepto, comprobante FROM pagos WHERE cliente_id = ?"
                             " ORDER BY fecha, id", (cliente_id,)).fetchall()


def resumen():
    lista = clientes()
    hoy = date.today()
    n_pagos = _lector().execute("SELECT COUNT(*) FROM pagos").fetchall()[0][0]
    return {
        "por_cobrar": sum(c.saldo for c in lista),
        "eventos_mes": sum(1 for c in lista if (c.fecha_evento.year, c.fecha_evento.month) == (hoy.year, hoy.month)),
        "comprobantes": n_pagos,
    }
