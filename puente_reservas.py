"""Puente con Cinema Reservas: lo que hace ESTE programa para que los dos trabajen juntos.

  · publicar_paquetes(cfg): deja los paquetes (nombre, precio y lo que incluyen) y los eventos en
    historial.db (tabla `sincronizacion`, clave "paquetes"). Cinema Reservas los lee y los ofrece al
    crear una reserva: los mismos paquetes y precios en los dos programas.
  · generar_pendientes(cfg): cuando una reserva hecha en Cinema Reservas trae la foto del pago,
    Reservas la deja en «fotos_de_reservas» junto a historial.db y la pone en el pago. Aquí se arma
    con ella el comprobante con el diseño de siempre (JPG en la carpeta de salida) y el pago pasa a
    apuntar a ese JPG; Reservas lo recoge y lo pone en la reserva en lugar de la foto sola.
"""
import json
import threading
from contextlib import closing
from datetime import date
from pathlib import Path

import motor
import registro
import reservas

CARPETA_FOTOS = "fotos_de_reservas"
CONCEPTOS = {"reserva": "RESERVA CON", "abono": "ABONO", "pago final": "PAGO FINAL"}
_candado = threading.Lock()


def _poner(con, clave, valor):
    con.execute(reservas.TABLA)
    con.execute("INSERT INTO sincronizacion(clave, valor) VALUES (?, ?)"
                " ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (clave, valor))


def publicar_paquetes(cfg):
    """Paquetes y eventos para Cinema Reservas (solo escribe si cambiaron)."""
    datos = {
        "paquetes": [{"nombre": k, "precio": float(v.get("precio") or 0),
                      "incluye": [list(i) for i in v.get("incluye", [])]}
                     for k, v in (cfg.get("paquetes") or {}).items()],
        "eventos": list((cfg.get("eventos") or {}).keys()),
    }
    texto = json.dumps(datos, ensure_ascii=False, sort_keys=True)
    try:
        with closing(registro._conexion()) as con, con:
            con.execute(reservas.TABLA)
            f = con.execute("SELECT valor FROM sincronizacion WHERE clave='paquetes'").fetchone()
            if f and f[0] == texto:
                return False
            _poner(con, "paquetes", texto)
    except Exception:
        return False
    reservas.avisar()
    return True


# ---------- comprobantes de las reservas hechas en Cinema Reservas ----------
def _evento(cfg, evento):
    e = (evento or "").strip()
    bajo = e.lower()
    if "xv" in bajo or "quince" in bajo:
        for k, v in (cfg.get("eventos") or {}).items():
            if str(v).upper() == "XV":
                return k
    return e or "Evento"


def _paquete(cfg, paquete):
    """(clave del paquete en Comprobantes o None, texto para el comprobante)."""
    p = (paquete or "").strip()
    for k in (cfg.get("paquetes") or {}):
        if k.lower() == p.lower():
            return k, k
    return None, (p.upper() or "PERSONALIZADO")


def para_comprobante(cfg, evento, paquete, servicios=None):
    """Evento, paquete y servicios como los pide el comprobante. Un cliente que vino de Cinema Reservas puede traer
    un tipo de evento o un paquete que aquí no existe (o ninguno): igual sale su comprobante."""
    clave, texto = _paquete(cfg, paquete)
    d = {"evento": _evento(cfg, evento), "paquete": clave or texto}
    if not servicios and clave is None:
        servicios = [["Cobertura del evento", f"({(paquete or 'Paquete personalizado').strip()})", "cobertura"]]
    if servicios:
        d["servicios"] = [list(s) for s in servicios]
    return d


def _fecha(txt):
    try:
        return date.fromisoformat(str(txt)[:10])
    except (TypeError, ValueError):
        return None


def _es_foto_de_reservas(ruta):
    if not ruta:
        return False
    p = Path(ruta)
    return p.parent.name == CARPETA_FOTOS and p.is_file()


def _datos(cfg, c, pago, pagado_hasta):
    fe, fc = _fecha(c["fecha_evento"]), _fecha(pago["fecha"]) or date.today()
    if fe is None:
        return None
    servicios = None
    if c["servicios"]:
        try:
            servicios = json.loads(c["servicios"])
        except ValueError:
            servicios = None
    total = float(c["total"] or 0)
    d = {
        **para_comprobante(cfg, c["evento"], c["paquete"], servicios),
        "festejado": c["festejado"] or "Cliente",
        "lugar": c["lugar"] or "",
        "fecha_evento": fe,
        "fecha_comprobante": fc,
        "contacto": c["telefono"] or "",
        "total": total,
        "monto": float(pago["monto"]),
        "concepto": CONCEPTOS.get((pago["concepto"] or "").strip().lower(), "ABONO"),
        "saldo": max(total - pagado_hasta, 0),
        "captura": pago["comprobante"],
    }
    return d


def pendientes():
    """Pagos con la foto del pago puesta por Cinema Reservas que aún no tienen su comprobante."""
    with closing(registro._conexion()) as con:
        con.row_factory = __import__("sqlite3").Row
        cols = {f[1] for f in con.execute("PRAGMA table_info(clientes)")}
        if "reserva_id" not in cols:
            return []
        filas = con.execute(
            "SELECT p.id, p.cliente_id, p.fecha, p.monto, p.concepto, p.comprobante FROM pagos p"
            " JOIN clientes c ON c.id = p.cliente_id"
            " WHERE p.monto > 0 AND p.comprobante LIKE ? AND c.reserva_id IS NOT NULL"
            " AND c.reserva_id NOT IN ('', 'desligado') ORDER BY p.id",
            (f"%{CARPETA_FOTOS}%",)).fetchall()
        return [dict(f) for f in filas if _es_foto_de_reservas(f["comprobante"])]


def generar_pendientes(cfg=None):
    """Arma los comprobantes que falten. Devuelve cuántos hizo (0 si no está conectado)."""
    if not _candado.acquire(blocking=False):
        return 0
    try:
        if not reservas.conectado_rapido():
            return 0
        cfg = cfg or motor.cargar_config()
        hechos = 0
        for pago in pendientes():
            try:
                with closing(registro._conexion()) as con:
                    con.row_factory = __import__("sqlite3").Row
                    c = con.execute("SELECT * FROM clientes WHERE id=?", (pago["cliente_id"],)).fetchone()
                    pagado = con.execute("SELECT COALESCE(SUM(monto), 0) FROM pagos WHERE cliente_id=? AND id<=?",
                                         (pago["cliente_id"], pago["id"])).fetchone()[0]
                if c is None:
                    continue
                datos = _datos(cfg, c, pago, float(pagado))
                if datos is None:
                    continue
                ruta = motor.generar(datos, cfg)
                with closing(registro._conexion()) as con, con:
                    con.execute("UPDATE pagos SET comprobante=? WHERE id=? AND comprobante=?",
                                (str(ruta), pago["id"], pago["comprobante"]))
                hechos += 1
            except Exception as e:      # un pago con datos raros no frena a los demás
                print(f"[puente_reservas] pago {pago.get('id')}: {e}")
        if hechos:
            reservas.avisar()
        return hechos
    finally:
        _candado.release()


class Vigilante:
    """Revisa historial.db cada pocos segundos (sin abrirla si no cambió) y, si hay fotos nuevas de
    Cinema Reservas, arma sus comprobantes en segundo plano. al_terminar(n) se llama en ese hilo."""

    def __init__(self, cfg, al_terminar=None):
        self.cfg, self.al_terminar = cfg, al_terminar
        self._firma = object()
        self._hilo = None

    def revisar(self):
        if self._hilo is not None and self._hilo.is_alive():
            return
        f = registro.firma_archivo()
        if f == self._firma:
            return
        self._firma = f

        def _ir():
            n = generar_pendientes(self.cfg)
            if n:
                self._firma = registro.firma_archivo()     # lo que acabamos de escribir no cuenta como nuevo
                if self.al_terminar:
                    self.al_terminar(n)
        self._hilo = threading.Thread(target=_ir, daemon=True)
        self._hilo.start()
