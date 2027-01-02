"""El día de un cliente: cuánto debe, el pago de hoy en una frase y los comprobantes que ya tiene.

«Valeria López debe Q800 de sus XV años. Hoy paga Q800 y ya mandó la captura.»"""
import math
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImageReader, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

import enviar
import estilo
import globos
import motor
import puente_reservas
import registro
from dibujos import Dibujo, Medidor, del_evento, salta
from frase import HuecoCaptura, HuecoFecha, HuecoMonto, cuando, dia_corto
from pagina import PaginaFrase
from piezas import Boton
from ui_comun import (CTRL, MESES, Trabajo, abrir, abrir_carpeta_si_toca, aviso, copiar_imagen, en_otro_hilo, q, respaldar)


class _Pagos(QWidget):
    """Los comprobantes del cliente en pastillas: el que se está haciendo y los que ya tiene."""
    elegido = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.textos, self._actual, self.px, self._zonas, self._encima = [], 0, 20, [], -1
        self._marca = QRectF()                   # la pastilla blanca: se estira hasta la que se elige
        self._llegan = 9.0                       # al abrir la página van saltando una tras otra (0 → …)
        self.setMouseTracking(True)

    @property
    def actual(self):
        return self._actual

    @actual.setter
    def actual(self, i):
        if i == self._actual:
            return
        self._actual = i
        if not 0 <= i < len(self._zonas):
            return
        a, b = QRectF(self._marca), self._zonas[i]
        if not self.isVisible() or a.isEmpty() or a.top() != b.top():      # (de un renglón a otro no se estira: cambia)
            self._marca = QRectF(b)
            return self.update()
        derecha = b.center().x() > a.center().x()

        def paso(v):                             # la orilla de adelante llega antes que la de atrás
            pronto, tarde = 1 - (1 - v) ** 4, 1 - (1 - max(0.0, v - 0.18) / 0.82) ** 3
            izq, der = (tarde, pronto) if derecha else (pronto, tarde)
            x0, x1 = a.left() + (b.left() - a.left()) * izq, a.right() + (b.right() - a.right()) * der
            self._marca = QRectF(x0, b.top(), x1 - x0, b.height())
            self.update()
        estilo.animar(self, "_ani_marca", 0.0, 1.0, 340, paso, QEasingCurve.Linear)

    def entrar(self):
        def paso(v):
            self._llegan = v
            self.update()
        largo = 1.0 + 0.16 * min(6, max(0, len(self.textos) - 1))
        estilo.animar(self, "_ani_llegan", -0.5, largo, round(360 * (largo + 0.5)), paso, QEasingCurve.Linear)

    def _sitio(self, i):
        """(cuánto se ve la pastilla i, cuánto le falta para subir a su lugar)."""
        t = max(0.0, min(1.0, self._llegan - 0.16 * min(i, 6)))
        return min(1.0, t * 2), self.px * 1.1 * (1 - salta(t))

    def poner(self, textos, actual):
        self.textos, self._actual = textos, actual
        self.medir(self.px, self.width())

    def medir(self, px, ancho):
        """Acomoda las pastillas en ese ancho y devuelve el alto."""
        self.px, self._zonas = px, []
        m, x, y, alto = QFontMetricsF(estilo.chica(px, 500)), 0.0, 0.0, px * 2.1
        for t in self.textos:
            w = m.horizontalAdvance(t) + px * 1.7
            if x and x + w > ancho:
                x, y = 0.0, y + alto + px * 0.5
            self._zonas.append(QRectF(x, y, min(w, ancho), alto))
            x += w + px * 0.5
        if getattr(self, "_ani_marca", None) is not None:
            self._ani_marca.stop()
        self._marca = QRectF(self._zonas[self._actual]) if 0 <= self._actual < len(self._zonas) else QRectF()
        self.update()
        return y + alto if self.textos else 0.0

    def _en(self, pos):
        return next((i for i, r in enumerate(self._zonas) if r.contains(pos)), -1)

    def mouseMoveEvent(self, e):
        self._encima = self._en(e.position())
        self.setCursor(Qt.PointingHandCursor if self._encima >= 0 else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, e):
        self._encima = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._en(e.position())
        if i >= 0 and i != self.actual:
            self.elegido.emit(i)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(estilo.chica(self.px, 500))
        m = QFontMetricsF(p.font())
        def textos(color):
            p.setPen(QColor(color))
            for i, (t, r) in enumerate(zip(self.textos, self._zonas)):
                visto, baja = self._sitio(i)
                p.setOpacity(visto)
                p.drawText(r.translated(0, baja), Qt.AlignCenter, m.elidedText(t, Qt.ElideRight, r.width() - self.px))
        p.setPen(Qt.NoPen)
        for i, r in enumerate(self._zonas):
            visto, baja = self._sitio(i)
            p.setOpacity(visto)
            p.setBrush(QColor(255, 255, 255, 62 if i == self._encima else 36))
            p.drawRoundedRect(r.translated(0, baja), r.height() / 2, r.height() / 2)
        textos("white")
        if not self._marca.isEmpty():            # y lo que la blanca va tapando, del color de la página
            visto, baja = self._sitio(self._actual)
            p.setOpacity(visto)
            r = self._marca.translated(0, baja)
            camino = QPainterPath()
            camino.addRoundedRect(r, r.height() / 2, r.height() / 2)
            p.fillPath(camino, QColor("white"))
            p.setClipPath(camino)
            textos(self.parent().color)
        p.end()


class ClienteInterface(PaginaFrase):
    registrado = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(cfg, self._datos_vista, parent)
        self.setObjectName("cliente")
        self._borrando, self.borrado = False, None
        self.d_evento, self.d_dia, self.d_lugar = Dibujo("boda"), Dibujo("dia"), Dibujo("lugar")
        self.d_pago, self.d_captura, self.medidor = Dibujo("pago"), Dibujo("captura"), Medidor()
        self.cliente = None
        self.lista_pagos = []       # filas de registro.pagos()
        self._leidos, self._espera_jpg = {}, None      # los últimos JPG ya leídos, y el que viene en camino (ver _mostrar)
        self.elegido = None         # el pago que se ve (índice de lista_pagos) o None: el que se está haciendo
        self.ultimo = None
        self.trabajo = None
        self._mitad = None

        self.fecha = HuecoFecha(pago=True, mayuscula=True)
        self.monto = HuecoMonto("Monto")
        self.zona = HuecoCaptura()
        self.pagos = _Pagos(self)
        self.pagos.elegido.connect(self._ver_pago)
        self.b_copiar = Boton("Copiar", "suave", parent=self, dibujo="copiar")
        self.b_copiar.clicked.connect(self._copiar)
        self.b_wa = Boton("Enviar", "suave", parent=self, dibujo="whatsapp", palabra=True)
        self.b_wa.clicked.connect(self._whatsapp)
        self.b_wa.medido.connect(self._alinear)
        self.b_abrir = Boton("Abrir", "suave", parent=self, dibujo="ojo")
        self.b_abrir.clicked.connect(self._abrir)
        self.b_borrar = Boton("Borrar", "suave", parent=self, dibujo="basura")
        self.b_borrar.clicked.connect(self.eliminar)
        # borrar se confirma ahí mismo: el bote se vuelve un botón rojo y una × (si no se toca, se arrepiente solo)
        self.b_si = Boton("¿Borrar?", "peligro", parent=self, dibujo="basura")
        globos.ayuda(self.b_si, "Borra al cliente y sus pagos. Los comprobantes (JPG) se quedan")
        self.b_si.clicked.connect(self._borrar)
        self.b_no = Boton("No", "suave", parent=self, dibujo="x")
        self.b_no.clicked.connect(lambda: self._confirmar(False))
        self._t_borrar = QTimer(self)
        self._t_borrar.setSingleShot(True)
        self._t_borrar.setInterval(6000)
        self._t_borrar.timeout.connect(lambda: self._confirmar(False))
        for b in self._todos_secundarios():
            b.hide()
        self.boton.clicked.connect(self._tocar_boton)
        for h in (self.fecha, self.monto):
            h.avanzar.connect(lambda h=h: self.siguiente(h))
        for s in (self.fecha.dateChanged, self.monto.valueChanged, self.zona.cambiada):
            s.connect(self._cambio)
        self.zona.cambiada.connect(lambda _: self.estado == "frase" and self.boton.setFocus())
        self.zona.cambiada.connect(self._poner_foto)
        self.zona.arrastrada.connect(self.traen_captura)

    # ================= Abrir un cliente =================
    def poner(self, c):
        """El día de ese cliente, listo para cobrar (si debe) o con su último comprobante (si ya pagó)."""
        self.cliente = c
        self.ultimo = self._mitad = None
        self._ya_no_aguarda()
        self.viendo = False
        self._borrando = False
        self._t_borrar.stop()
        self.poner_color(estilo.color_evento(c.evento))
        for h in (self.fecha, self.monto, self.zona):
            h.blockSignals(True)
        self.fecha.vaciar()
        self.monto.setValue(math.ceil(c.saldo))
        self.zona.limpiar()
        self._poner_foto()
        for h in (self.fecha, self.monto, self.zona):
            h.blockSignals(False)
        self._leer_pagos()
        self.elegido = None if c.saldo > 0 else (len(self.lista_pagos) - 1 if self.lista_pagos else None)
        self.estado = "frase"
        self.listo.hide()
        if self.frase.graphicsEffect():
            self.frase.graphicsEffect().setEnabled(False)
        self.frase.show()
        self._armar()
        self._mostrar()
        self.titulo_cambiado.emit()

    def _leer_pagos(self):
        try:
            self.lista_pagos = registro.pagos(self.cliente.id)
        except Exception:       # base ocupada un instante (Cinema Reservas guardando): se vuelve a intentar
            self.lista_pagos = []
            c = self.cliente
            QTimer.singleShot(500, lambda: self.cliente is c and (self._leer_pagos(), self._armar(), self._mostrar()))

    def cliente_puesto(self):
        return getattr(self, "cliente", None) is not None

    def que_celebra(self):
        return del_evento(self.cliente.evento) if self.cliente_puesto() else "boda"

    def titulo(self):
        c = self.cliente
        return f"{dia_corto(c.fecha_evento)}, {cuando(c.fecha_evento)}" if c else ""

    def _armar(self):
        c = self.cliente
        quien = [self.d_evento, " ", ("dato", c.festejado)]
        self.d_evento.poner(del_evento(c.evento), saltar=False)
        self.d_dia.poner(saltar=False, n=c.fecha_evento.day)
        self._medir_pago(animar=False)
        if c.saldo > 0:
            self.frase.poner([quien, [self.medidor], [self.d_pago, " ", self.monto, " ", self.fecha],
                              [self.d_captura, " ", self.zona]])
        else:
            self.frase.poner([quien, [self.medidor], [self.d_dia, " ", ("dato", cuando(c.fecha_evento))],
                              *([[self.d_lugar, " ", ("dato", c.lugar)]] if c.lugar else [])])
        # las pastillas: el pago de ahora y los que ya tiene
        dias = [date.fromisoformat(f[1][:10]) for f in self.lista_pagos]
        textos = [f"{q(f[2])}, {d.day} {MESES[d.month - 1][:3]}" for f, d in zip(self.lista_pagos, dias)]
        self._con_nuevo = c.saldo > 0
        self.pagos.poner((["Hoy"] if self._con_nuevo else []) + textos,
                         0 if self.elegido is None else self.elegido + self._con_nuevo)
        self.acomodar()
        self._poner_boton()

    def _pago(self):
        """Lo que se está cobrando. Solo hay quetzales enteros: el tope (redondeado hacia arriba) liquida también los centavos."""
        c, v = self.cliente, self.monto.value()
        return c.saldo if v == math.ceil(c.saldo) else v

    def partes(self):
        """Dónde están el nombre, la barra, lo que debe y el dibujo, para que vuelen desde su día (o de regreso)."""
        c, m = self.cliente, self.medidor
        o = QPointF(self.frase.pos()) + QPointF(m.pos())
        falta = math.ceil(max(c.total - c.pagado, 0) - 0.001)
        barra, punto, hecho = m.plano(falta)
        lado = min(self.d_evento.width(), self.d_evento.height() * 0.92)
        d = QPointF(self.frase.pos()) + QPointF(self.d_evento.pos())
        px = self.frase.px
        return SimpleNamespace(
            dia=False, marca=self.marca_fondo(), palabras=[(t, p, px, 500) for t, p in self.frase.palabras(0)],
            cantidad=(f"Q{falta:,}", punto + o, px, 600) if falta > 0 else None, hecho=hecho.translated(o),
            barra=(barra.translated(o), min(1.0, c.pagado / c.total) if c.total else 1.0),
            dibujo=QRectF(d.x(), d.y() + (self.d_evento.height() - lado) / 2, lado, lado))

    def _medir_pago(self, animar=True):
        c = self.cliente
        ahora = min(self._pago(), c.saldo) if c.saldo > 0 else 0
        self.medidor.poner(c.total, c.pagado, ahora, animar)
        self.d_pago.poner(saltar=False, f=min(1.0, (c.pagado + ahora) / c.total) if c.total else 1.0)

    def _poner_foto(self, ruta=""):
        self.recibir_foto(self.d_captura, ruta)

    def acomodar(self):
        super().acomodar()
        px = max(13, round(24 * self.k))
        ancho = self.r_texto.width()
        alto = self.pagos.medir(px, ancho)
        y = self.y_botones - alto - 40 * self.k
        self.pagos.setGeometry(round(self.x0) + 2, round(y), round(ancho), round(alto) + 1)
        # la frase es corta: con la letra un poco más grande, y las pastillas debajo
        r = self.r_texto
        self.r_texto = QRectF(r.x(), r.y() + 20 * self.k, r.width(), y - r.y() - 46 * self.k)
        self._poner_frase(self.frase.px_max * 1.16)

    def _todos_secundarios(self):
        return [self.b_agenda, self.b_copiar, self.b_wa, self.b_abrir, self.b_borrar, self.b_no, self.b_si] if hasattr(self, "b_si") else []

    def _imagen(self):
        """El JPG que se ve ahora, si existe."""
        if self.estado == "listo":
            return self.ultimo
        if self.elegido is None or self.elegido >= len(self.lista_pagos):
            return None
        ruta = self.lista_pagos[self.elegido][4]
        if not ruta or Path(ruta).is_file():
            return ruta or None
        aqui = Path(self.cfg["carpeta_salida"]) / Path(ruta).name      # (se cambió de carpeta a mano)
        return str(aqui) if aqui.is_file() else None

    def _secundarios(self):
        if self.cliente is None:
            return []
        puede = bool(enviar.numero(self.cliente.telefono))
        if self.estado == "listo":
            self.b_wa.poner("Enviar")
            return ([self.b_wa if self.enviado else self.b_agenda] if puede else []) + [self.b_abrir]
        if self._borrando:
            return [self.b_no, self.b_si]
        con_imagen = self._imagen() is not None
        debe = self.cliente.saldo > 0          # (si no debe, el botón grande ya es «Enviar»; o «Copiar», si no hay teléfono)
        self.b_wa.poner("Enviar" if con_imagen else "Recordar")
        return ([self.b_wa] if puede and debe else []) + ([self.b_copiar] if con_imagen and (debe or puede) else []) + \
            ([self.b_abrir] if con_imagen else []) + [self.b_borrar]

    def _sale_de(self, b):
        return {self.b_si: self.b_borrar, self.b_borrar: self.b_si}.get(b)      # el bote se vuelve «¿Borrar?», y al revés

    def zona_botones(self):
        z = super().zona_botones()
        return z.united(self.pagos.geometry()) if self.pagos.isVisible() else z

    def _visibles(self):
        super()._visibles()
        if hasattr(self, "pagos"):
            self.pagos.setVisible(self.estado == "frase" and not (self.angosta and self.viendo)
                                  and len(self.pagos.textos) > (1 if self._con_nuevo else 0))

    _con_nuevo = False

    def ayuda_de(self, h):
        if h is None or not hasattr(self, "zona"):
            return self._nota() if self.cliente_puesto() else ""
        return {self.monto: "[↑] [↓]", self.zona: f"[{CTRL.rstrip('+')}] [V]"}.get(h, "")

    # ================= Qué comprobante se ve =================
    def _ver_pago(self, i):
        self.vista.pasar(1 if i > self.pagos.actual else -1)      # (la hoja entra por el lado de su pastilla)
        i -= self._con_nuevo
        self.elegido = None if i < 0 else i
        self.pagos.actual = i + self._con_nuevo
        self.pagos.update()
        self._poner_boton()
        self._mostrar()

    def _nota(self):
        """De dónde salió un pago que no tiene su JPG."""
        if self.elegido is None or self._imagen() or self.elegido >= len(self.lista_pagos):
            return ""
        return "Sin JPG" if self.lista_pagos[self.elegido][4] else "De Cinema Reservas"

    def _mostrar(self):
        self.poner_ayuda(self._nota())
        clave = self._espera_jpg = self._clave_jpg(self._imagen())
        if clave is None:
            self._en_vivo()
        elif clave in self._leidos:
            self.vista.mostrar(self._leidos[clave])
        else:                            # (leerlo toma ≈0,1 s: en otro hilo; mientras, se queda la hoja que haya)
            self.vista.quieta_mientras()
            self._leer_jpg(clave)
        self._visibles()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._leidos.clear()

    def _en_vivo(self):
        self.vista.fija = False
        self.vista.cambio()

    def _clave_jpg(self, ruta):
        """(ruta, fecha, tamaño en pantalla) de ese JPG, o None si no se puede leer."""
        try:
            return (str(ruta), Path(ruta).stat().st_mtime_ns, *self.vista.tam_pantalla()) if ruta else None
        except OSError:
            return None

    def _leer_jpg(self, clave):
        def leer():
            ruta, _, w, h = clave
            lector = QImageReader(ruta)
            tam = lector.size()
            if tam.isValid() and h > 100 and tam.height() > h * 1.5:   # se decodifica ya reducido (rápido)
                lector.setScaledSize(QSize(w * 2, h * 2) if tam.height() > h * 2 else tam)
            return lector.read()

        def listo(imagen):
            while len(self._leidos) >= 4:                              # (cada uno son varios megas)
                del self._leidos[next(iter(self._leidos))]
            self._leidos[clave] = imagen
            self._llego_jpg(clave)
        en_otro_hilo(leer, listo)

    def _llego_jpg(self, clave):
        if clave != self._espera_jpg or self.cliente is None or self.estado != "frase":      # ya se está viendo otra cosa
            return
        if estilo.falta_turno():         # la página viene creciendo desde su día: al llegar
            QTimer.singleShot(estilo.falta_turno() + 10, self, lambda: self._llego_jpg(clave))
        elif clave not in self._leidos or not self.vista.mostrar(self._leidos[clave]):
            self._en_vivo()              # el archivo no sirve: se dibuja con sus datos

    def _base(self):
        c = self.cliente
        return dict(puente_reservas.para_comprobante(self.cfg, c.evento, c.paquete, c.servicios), festejado=c.festejado,
                    lugar=c.lugar, fecha_evento=c.fecha_evento, contacto=c.telefono, total=c.total)

    def _datos_vista(self):
        if self.cliente is None:
            return None
        if self.elegido is not None and self.elegido < len(self.lista_pagos):
            # un pago sin imagen (se registró en Cinema Reservas): así se vería su comprobante
            _, fecha, monto, concepto, _ = self.lista_pagos[self.elegido]
            pagado = sum(p[2] for p in self.lista_pagos[:self.elegido + 1])
            return dict(self._base(), fecha_comprobante=date.fromisoformat(fecha[:10]), monto=monto,
                        saldo=max(self.cliente.total - pagado, 0), captura="",
                        concepto=puente_reservas.CONCEPTOS.get((concepto or "").strip().lower(), "ABONO"))
        if self.cliente.saldo <= 0:
            return dict(self._base(), fecha_comprobante=date.today(), monto=self.cliente.pagado, saldo=0, captura="",
                        concepto="PAGO FINAL")
        return self._datos()

    def _datos(self):
        c, monto = self.cliente, self._pago()
        saldo = max(c.saldo - monto, 0)
        return dict(self._base(), fecha_comprobante=self.fecha.dia(), monto=monto, saldo=saldo, captura=self.zona.ruta,
                    concepto="PAGO FINAL" if saldo <= 0 else "ABONO" if c.num_pagos else "RESERVA CON")

    # ================= Cobrar =================
    def _faltantes(self):
        return [h for h, ok in ((self.monto, self.monto.value() > 0), (self.zona, self.zona.ruta)) if not ok]

    def _poner_boton(self):
        c = self.cliente
        if self.estado == "listo" or c is None:
            return
        if c.saldo <= 0:
            self.boton.poner(*(("Agenda", True, None, "agenda") if not self._imagen() else ("Enviar", True, None, "whatsapp")
                               if enviar.numero(c.telefono) else ("Copiar", True, None, "copiar")))
        else:
            n = len(self._faltantes())
            if self._pago() > c.saldo:
                self.boton.poner("Es de más", listo=False, dibujo="aviso")
            elif n:
                self.boton.poner(f"Faltan {n} datos" if n > 1 else "Falta la captura" if not self.zona.ruta
                                 else "Falta el monto", listo=False, pasos=(2 - n, 2))
            else:
                self.boton.poner("Cobrar", listo=True, dibujo="destello")

    def _cambio(self, *_):
        self.vida.callar()
        if self.cliente is None or self.cliente.saldo <= 0 or self.estado == "listo":
            return
        if self.elegido is not None:            # escribió algo del pago nuevo: se vuelve a ver ese
            self.elegido = None
            self.vista.pasar(-1)
            self.pagos.actual = 0
            self.pagos.update()
        self._poner_boton()
        self._medir_pago()
        self._visibles()
        self.vista.cambio()

    def al_abrir(self, volando=False):
        """volando: el nombre, la barra y su dibujo ya llegaron desde su día."""
        self.entrar(2 if volando else 0)
        self.medidor.sumar() if volando else self.medidor.entrar()
        self.pagos.entrar()
        if self.cliente and self.cliente.saldo > 0:
            self.monto.setFocus()

    def preparar_soltar(self):
        if self.angosta and self.viendo:
            self.ver_comprobante(False)

    def pegar(self):
        if self.cliente and self.cliente.saldo > 0 and self.estado == "frase":
            self.preparar_soltar()
            self.zona.pegar()

    def quieto(self, segundos):
        return self.vista.quieta(segundos) and not self.generando

    def _tocar_boton(self):
        if self._mandando:
            return
        puede = bool(enviar.numero(self.cliente.telefono))
        if self.estado == "listo":
            self._whatsapp() if puede and not self.enviado else self.volver.emit()
        elif self.cliente.saldo > 0:
            self.generar()
        elif self._imagen():
            self._whatsapp() if puede else self._copiar()
        else:
            self.volver.emit()

    def generar(self):
        c = self.cliente
        if c is None or c.saldo <= 0 or self.estado == "listo" or self.generando:
            return
        if self.elegido is not None:
            self._ver_pago(0)
        faltan = self._faltantes()
        if self._pago() > c.saldo:
            faltan = [self.monto]
            aviso(self, "warning", f"Solo faltan {q(c.saldo)}")
        if faltan:
            for h in faltan:
                h.marcar_error(True)
                QTimer.singleShot(1100, lambda o=h: o.marcar_error(False))
            if faltan[0] is self.monto:
                self.monto.setFocus()
            else:
                self.poner_ayuda(f"[{CTRL.rstrip('+')}] [V]")
            return
        self.datos, self._cobrado = self._datos(), c      # (el pago es de este cliente, pase lo que pase mientras se genera)
        self.trabajando(True)
        self.trabajo = Trabajo(self.datos, self.cfg, tam_pantalla=self.vista.tam_pantalla())
        self.trabajo.listo.connect(self._listo)
        self.trabajo.fallo.connect(self._fallo)
        self.trabajo.start()

    def _listo(self, ruta):
        self.trabajando(False)
        d, c = self.datos, self._cobrado
        try:
            registro.agregar_pago(c.id, d["fecha_comprobante"], d["monto"], motor.CONCEPTOS[d["concepto"]].title(), ruta)
        except Exception as e:
            return self.no_se_guardo(ruta, e)
        self.registrado.emit()
        respaldar(self, self.cfg, ruta)
        hilo = self.trabajo
        imagen, self._mitad, pantalla = hilo.imagen, hilo.mitad, hilo.pantalla
        hilo.imagen = hilo.mitad = hilo.pantalla = None
        self.ultimo = ruta
        self.vista.mostrar(imagen if imagen is not None else ruta, pantalla, hilo.tam_pantalla)
        copiar_imagen(ruta, self._mitad)
        puede = bool(enviar.numero(c.telefono))
        self.listo.poner(d["saldo"], 1 - d["saldo"] / max(1, c.total), self.hoja(pantalla), espera=puede)
        self.enviado = False
        self.boton.poner(*(("Enviar", True, None, "whatsapp") if puede else ("Agenda", True, None, "agenda")))
        self.poner_estado("listo")
        self.boton.setFocus()
        abrir_carpeta_si_toca(self.cfg, ruta)

    def _fallo(self, msg):
        self.trabajando(False)
        self._poner_boton()
        aviso(self, "error", "No se pudo generar", msg, 10000)

    # ================= Con el comprobante que se ve =================
    def _copiar(self):
        ruta = self._imagen()
        if ruta:
            copiar_imagen(ruta)
            if self.b_copiar.isVisible():
                self.b_copiar.palomear()
            else:                            # el botón grande es el de copiar
                self.boton.poner("Copiado", dibujo="hecho")
                QTimer.singleShot(1500, self, self._poner_boton)

    def _abrir(self):
        abrir(self._imagen())

    def _whatsapp(self):
        """El comprobante que se ve, o un recordatorio de lo que falta si no se ve ninguno."""
        c, ruta, listo = self.cliente, self._imagen(), self.estado == "listo"
        concepto, monto, saldo = "", 0, c.saldo
        if listo:
            concepto, monto, saldo = motor.CONCEPTOS[self.datos["concepto"]], self.datos["monto"], self.datos["saldo"]
        elif ruta:
            concepto, monto = self.lista_pagos[self.elegido][3] or "Abono", self.lista_pagos[self.elegido][2]
        texto = enviar.mensaje(c.evento, c.festejado, c.fecha_evento, c.lugar, concepto, monto, saldo)
        self._enviar(c.telefono, texto, ruta, self._mitad if listo else None, self._salio)

    def _salio(self):
        if self.estado == "listo":
            self.enviado = True
            self.boton.poner("Agenda", dibujo="agenda")
            self._visibles()

    def eliminar(self):
        self._confirmar(True)

    def _confirmar(self, si):
        if self.generando:
            return
        self._borrando, self._desde = si, time.monotonic()
        self._t_borrar.stop()
        if si:
            self._t_borrar.start()
        self._visibles()
        (self.b_no if si else self.b_borrar).setFocus()

    def _borrar(self):
        c = self.cliente
        # «¿Borrar?» aparece donde estaba el bote: el segundo clic de un doble clic no cuenta
        if c is None or not self._borrando or time.monotonic() - self._desde < 0.7:
            return
        self._borrando = False
        self._t_borrar.stop()
        registro.eliminar_cliente(c.id)
        respaldar(self, self.cfg)
        self.registrado.emit()
        self.cliente, self.borrado = None, c         # (la ventana lo lleva a su día, que ahí se encoge: ver app.volver)
        self.volver.emit()
        self.borrado = None
