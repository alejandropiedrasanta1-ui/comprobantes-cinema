"""La página de un día abierto: el color del evento de lado a lado, la frase, el comprobante y los botones.
La usan «Nuevo comprobante» (ui_nuevo) y el día de un cliente (ui_cliente)."""
import math
import re
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QImage, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QWidget

import enviar
import estilo
import globos
from dibujos import cae, dibujar, frena, marca, mini, salta
from frase import Frase, HuecoFecha
from piezas import Boton, Fiesta, entre, fundir
from ui_agenda import escala
from ui_comun import aviso, en_otro_hilo, q
from vista import MARGEN_LIENZO, PROPORCION, Vista
from vida import Vida
from vuelo import Foto, entre_rect

SUAVES = {estilo.BODA: "#A6DDCF", estilo.XV: "#FFC4DA", estilo.OTRO: "#C7D1F7"}   # el texto fijo de la frase
ANGOSTA = 940        # por debajo se ve la frase o el comprobante, no los dos


class _Listo(QWidget):
    """«Listo.» en grande; debajo, el comprobante se posa junto al globo de WhatsApp y, si falta, cuánto deben. Al tocar
    «Enviar» (mandar) la hoja entra al globo. Sin teléfono entra de una vez: queda copiado."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.k, self.t, self._bota = 1.0, 1.0, 1.0
        self.falta, self.parte, self.hoja = 0, 1.0, None
        self.espera, self.m = False, 0.0         # espera: la hoja aguarda a que se toque «Enviar»; m: 0 a 1, al mandarla
        self.como, self._sello, self._fase = "puesto", 1.0, 0.0      # el sello: «abriendo» el chat, «puesto» o «falta» la imagen
        self._reloj = QTimer(self)
        self._reloj.setInterval(33)
        self._reloj.timeout.connect(self._latir)

    def poner(self, falta=0, parte=1.0, hoja=None, espera=False):
        """falta: lo que queda debiendo; parte: cuánto se ha pagado (0 a 1); hoja: el comprobante, en chiquito."""
        self.falta, self.parte, self.hoja = falta, parte, hoja
        self.espera, self.m = espera, 0.0
        self.quedo("puesto")
        globos.ayuda(self, "" if espera else "Ya está copiado")
        self.update()

    def quedo(self, como):
        """El sello del globo: tres puntos mientras se abre el chat; una palomita si la imagen quedó puesta, o un aviso."""
        if como == self.como:
            return
        self.como = como
        self._reloj.start() if como == "abriendo" and estilo.ANIMAR and self.isVisible() else self._reloj.stop()
        globos.ayuda(self, "Falta pegar la imagen en el chat" if como == "falta" else "")

        def paso(v):
            self._sello = v
            self.update()
        estilo.animar(self, "_ani_sello", 0.0, 1.0, 420, paso, QEasingCurve.Linear)

    def _latir(self):
        self._fase += 0.033
        self.update()

    def hideEvent(self, e):
        self._reloj.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if self.como == "abriendo" and estilo.ANIMAR:
            self._reloj.start()

    def mandar(self, al_terminar=None):
        """La hoja entra al globo, que da un brinco y se sella."""
        def paso(v):
            self.m = v
            self.update()
        estilo.animar(self, "_ani_manda", 0.0, 1.0, 640, paso, QEasingCurve.Linear, al_terminar)

    def entrar(self):
        def paso(v):
            self.t = v
            self.update()
        estilo.animar(self, "_ani", 0.03, 1.0, 1650, paso, QEasingCurve.Linear)      # (la «L» ya viene subiendo)

    def gesto(self):
        """El punto da un bote (y la hoja que espera se mece)."""
        def paso(v):
            self._bota = v
            self.update()
        estilo.animar(self, "_ani_bota", 0.0, 1.0, 900, paso, QEasingCurve.Linear)

    def _palabra(self, p, x, base, px):
        """«Listo» letra por letra, y su punto (mango) que cae y rebota."""
        m = QFontMetricsF(p.font())
        for i, letra in enumerate("Listo"):
            t = entre((self.t - 0.028 * i) / 0.2, 0.0, 1.0)
            if t <= 0:
                continue
            p.save()
            if t < 1:
                p.setClipRect(QRectF(-px, base - px * 1.12, self.width() + 2 * px, px * 1.3))
            p.drawText(QPointF(x + m.horizontalAdvance("Listo"[:i]), base + (1 - salta(t)) * px * 1.25), letra)
            p.restore()
        t = entre((self.t - 0.13) / 0.34, 0.0, 1.0)
        if t <= 0:
            return
        r = px * 0.083
        alto = cae(t) * px * 0.95 if t < 1 else cae(entre(self._bota * 1.2 - 0.1, 0.0, 1.0) * 1.46 - 0.46) * px * 0.5 \
            if self._bota < 1 else 0.0
        achata = max(0.0, 1 - alto / (px * 0.05)) * 0.22 * (1 if 0 < t < 1 or self._bota < 1 else 0)
        c = QPointF(x + m.horizontalAdvance("Listo") + r * 1.25, base - r * (1 - achata) - alto)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(estilo.MANGO))
        p.drawEllipse(c, r * (1 + achata), r * (1 - achata))
        p.restore()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        grande = min(230 * self.k, self.width() / 2.9, self.height() * 0.42)
        lado = grande * 0.62
        y = max(0.0, (self.height() - grande * 1.12 - lado * 1.2) * 0.42)
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(grande, 600, -0.035))
        self._palabra(p, -grande * 0.03, y + grande * 0.86, grande)
        y += grande * 1.3
        # la hoja vuela y cae dentro del globo de WhatsApp
        globo = QRectF(0, y, lado, lado)
        aparece = frena(entre((self.t - 0.14) / 0.22, 0.0, 1.0))
        llega = entre((self.t - 0.3) / 0.3, 0.0, 1.0)
        vuelo = entre(self.m / 0.62, 0.0, 1.0) if self.espera else llega
        golpe = entre((self.m - 0.56) / 0.44, 0.0, 1.0) if self.espera else entre((self.t - 0.58) / 0.16, 0.0, 1.0)
        p.setOpacity(aparece)
        crece = 1 + 0.12 * math.sin(math.pi * golpe)
        g = QRectF(globo.center().x() - lado * crece / 2, globo.center().y() - lado * crece / 2, lado * crece, lado * crece)
        dibujar(p, "whatsapp", g, "white", 1.0, math.sin(math.pi * golpe))
        if self.hoja is not None and self.espera and llega > 0 and vuelo < 1:      # se posa en su orilla, y de ahí entra
            a, u = frena(llega), vuelo * vuelo
            de = QPointF(self.width() * 0.92, y - grande * 0.5)
            posada = QPointF(globo.right() + lado * 0.04, globo.top() + lado * 0.2)
            c = de + (posada - de) * a - QPointF(0, math.sin(math.pi * a) * grande * 0.4)
            c = c + (globo.center() - c) * u - QPointF(0, math.sin(math.pi * vuelo) * lado * 0.62)
            h = lado * (1.5 - 0.66 * a) * (1 - 0.6 * u)
            w = h * self.hoja.width() / max(1, self.hoja.height())
            p.save()
            p.setOpacity(min(1.0, llega * 6) * (1 - max(0.0, u - 0.8) / 0.2))
            p.translate(c)
            p.rotate(12 - 3 * a - 24 * u + (7 * math.sin(4 * math.pi * self._bota) * (1 - self._bota) if vuelo <= 0 else 0))
            p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), self.hoja, QRectF(self.hoja.rect()))
            p.restore()
        elif self.hoja is not None and not self.espera and 0 < vuelo < 1:
            u = vuelo * vuelo * (3 - 2 * vuelo)
            x0, y0 = self.width() * 0.92, y - grande * 0.5
            cx = x0 + (globo.center().x() - x0) * u
            cy = y0 + (globo.center().y() - y0) * u - math.sin(math.pi * u) * grande * 0.55
            h = lado * (1.5 - 1.1 * u)
            w = h * self.hoja.width() / max(1, self.hoja.height())
            p.save()
            p.setOpacity(min(1.0, vuelo * 6) * (1 - max(0.0, u - 0.86) / 0.14))
            p.translate(cx, cy)
            p.rotate(-26 * u + 8)
            p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), self.hoja, QRectF(self.hoja.rect()))
            p.restore()
        if golpe > 0:                        # el sello de que ya está
            s = lado * 0.44 * (1 + 0.35 * math.sin(math.pi * golpe) + 0.25 * math.sin(math.pi * self._sello)) * min(1.0, golpe * 3)
            c = QPointF(globo.right() - lado * 0.06, globo.bottom() - lado * 0.1)
            p.setOpacity(1.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.MANGO))
            p.drawEllipse(c, s / 2, s / 2)
            if self.como == "abriendo":
                p.setBrush(QColor(estilo.TINTA))
                for i in range(3):
                    sube = max(0.0, math.sin(self._fase * 6.5 - i * 0.8)) * s * 0.14
                    p.drawEllipse(QPointF(c.x() + (i - 1) * s * 0.23, c.y() + s * 0.04 - sube), s * 0.075, s * 0.075)
            else:
                t = golpe if self.espera else entre((self.t - 0.62) / 0.22, 0.0, 1.0)
                dibujar(p, "aviso" if self.como == "falta" else "hecho", QRectF(c.x() - s * 0.29, c.y() - s * 0.29, s * 0.58, s * 0.58),
                        estilo.TINTA, min(t, self._sello))
        # cuánto falta: el anillo y la cantidad
        a = entre((self.t - 0.62) / 0.3, 0.0, 1.0)
        if self.falta > 0 and a > 0:
            x = globo.right() + lado * 0.62
            p.setOpacity(min(1.0, a * 2))
            dibujar(p, "pago", QRectF(x, y, lado, lado), "white", a, f=self.parte)
            px = lado * 0.66
            texto = q(self.falta)
            while px > 14 and x + lado * 1.24 + QFontMetricsF(estilo.letra(px, 600)).horizontalAdvance(texto) > self.width():
                px -= 1
            p.setFont(estilo.letra(px, 600))
            p.setPen(QColor("white"))
            p.drawText(QPointF(x + lado * 1.24, y + lado / 2 + px * 0.35), texto)
        p.end()


class _Visor(QWidget):
    """Mientras se arrastra una captura por encima, la página es un visor: cuatro esquinas mango que respiran. Al soltarla se
    cierran sobre el mouse."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.t, self.fase, self.k, self.cierra = 0.0, 0.0, 1.0, None
        self._reloj = QTimer(self)
        self._reloj.setInterval(24)
        self._reloj.timeout.connect(self._respirar)
        self.hide()

    def mostrar(self, si):
        def paso(v):
            antes = self._zona()
            self.t = v
            self.update(antes.united(self._zona()))

        def fin():
            if not si:
                self._reloj.stop()
                self.hide()
        if si:
            self.k = self.parentWidget().k
            self.setGeometry(self.parentWidget().rect())
            self.cierra = None
            self.show()
            self.raise_()
            if estilo.ANIMAR:
                self._reloj.start()
        elif self.isVisible():
            self.cierra = QPointF(self.mapFromGlobal(QCursor.pos()))
        estilo.animar(self, "_ani", self.t, float(si), 380 if si else 240, paso, QEasingCurve.OutBack if si else QEasingCurve.InCubic, fin)

    def _respirar(self):
        antes = self._zona()
        self.fase = (self.fase + 0.024 / 1.1) % 1.0
        self.update(antes.united(self._zona()))

    def _esquinas(self):
        """[(punto, hacia dónde en x, hacia dónde en y)], el largo y el grueso de los trazos."""
        k, t = self.k, self.t
        d = (30 + 7 * math.sin(2 * math.pi * self.fase)) * k + 70 * k * (1 - t) * (self.cierra is None)
        r = QRectF(self.rect()).adjusted(d, 48 + d * 0.6, -d, -d)
        if self.cierra is not None:                        # se cierra sobre donde se soltó
            c = QRectF(self.cierra.x() - 80 * k, self.cierra.y() - 80 * k, 160 * k, 160 * k)
            r = entre_rect(c, r, t)
        return [(QPointF(x, y), sx, sy) for x, y, sx, sy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                                                             (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1))], 96 * k, 9 * k

    def _zona(self):
        zona, (puntos, largo, g) = QRegion(), self._esquinas()
        for c, sx, sy in puntos:
            zona += QRectF(min(c.x(), c.x() + sx * largo) - g, min(c.y(), c.y() + sy * largo) - g, largo + 2 * g, largo + 2 * g).toAlignedRect()
        return zona

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        puntos, largo, g = self._esquinas()
        p.setPen(QPen(estilo.alfa(estilo.MANGO, round(255 * entre(self.t, 0.0, 1.0))), g, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for c, sx, sy in puntos:
            p.drawPolyline([QPointF(c.x() + sx * largo, c.y()), c, QPointF(c.x(), c.y() + sy * largo)])
        p.end()


class _Pista(QWidget):
    """Una pista corta junto a los botones: lo que va entre corchetes se dibuja como una tecla («[Ctrl] [V]»). Es una pieza y no
    algo pintado en la página para que viaje con los botones (pintada, al moverse ellos quedaba partida)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.texto, self.px, self._piezas, self._a = "", 12.0, [], 1.0
        self.hide()

    def poner(self, texto, px):
        if (texto, px) == (self.texto, self.px):
            return
        if texto and texto != self.texto:
            def paso(v):
                self._a = v
                self.update()
            estilo.animar(self, "_ani", 0.0, 1.0, 220 if self.parentWidget().isVisible() else 0, paso)
        self.texto, self.px, self._piezas = texto, px, []
        m, x = QFontMetricsF(estilo.chica(px, 500)), 1.0
        for t in re.findall(r"\[[^\]]+\]|[^\[\]]+", texto):
            tecla = t.startswith("[")
            t = t[1:-1] if tecla else t.strip()
            if t:
                w = max(m.horizontalAdvance(t) + px * 0.9, px * 1.75) if tecla else m.horizontalAdvance(t)
                self._piezas.append((tecla, t, x, w))
                x += w + px * 0.38
        self.resize(math.ceil(x + 1), math.ceil(px * 1.76) + 2)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self._a)
        p.setFont(estilo.chica(self.px, 500))
        for tecla, t, x, w in self._piezas:
            c = QRectF(x, 1, w, self.height() - 2)
            if tecla:
                p.setPen(QPen(QColor(255, 255, 255, 120), 1.5))
                p.setBrush(QColor(255, 255, 255, 26))
                p.drawRoundedRect(c, self.px * 0.42, self.px * 0.42)
            p.setPen(QColor(255, 255, 255, 215))
            p.drawText(c, Qt.AlignCenter if tecla else Qt.AlignLeft | Qt.AlignVCenter, t)
        p.end()


class PaginaFrase(QWidget):
    volver = Signal()
    titulo_cambiado = Signal()

    def __init__(self, cfg, datos_vista, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)       # (pinta todo su fondo)
        self.cfg = cfg
        self.color = estilo.BODA
        self.estado = "frase"            # «frase» o «listo» (y «paquetes» en Nuevo)
        self.viendo = False              # ventana angosta: se ve el comprobante
        self.angosta = False
        self.k = 1.0
        self.x0, self.ancho_texto, self.y_botones, self.r_texto = 0.0, 600.0, 500.0, QRectF(0, 0, 600, 400)
        self.frase = Frase(self)
        self.vista = Vista(cfg, datos_vista, self)
        self.listo = _Listo(self)
        self.listo.hide()
        self.fiesta = Fiesta(self)
        self.foto, self.visor = Foto(self), _Visor(self)
        self.boton = Boton("", parent=self)
        self.boton.medido.connect(self._alinear)
        self._subido = 1.0               # los botones al entrar: 0 abajo, 1 en su sitio
        self.b_ver = Boton("Ver comprobante", "suave", parent=self, dibujo="ojo")      # solo en ventanas angostas
        self.b_ver.clicked.connect(lambda: self.ver_comprobante(not self.viendo))
        self.b_ver.hide()
        self.b_cal = Boton("Calendario", "suave", parent=self, dibujo="dia")       # mientras se escribe una fecha
        self.b_cal.setFocusPolicy(Qt.NoFocus)
        self.b_cal.clicked.connect(self._calendario)
        self.b_cal.hide()
        self.b_agenda = Boton("Agenda", "suave", parent=self, dibujo="agenda")
        self.b_agenda.clicked.connect(self.volver)
        self.b_agenda.hide()
        self.enviado, self._mandando = False, False      # el comprobante de «Listo.» / recién se tocó «Enviar»
        self._aguarda = None             # el botón que espera a que se abra el chat
        self.generando = False           # desde que se toca el botón hasta que quedó guardado (o falló)
        self._fecha_activa = None
        self._marca_t, self.sin_marca = 1.0, False      # el dibujo enorme del fondo: 0 abajo, 1 en su sitio
        self.vida = Vida(self, self._quienes)
        self.secundarios = []            # los botones suaves que se ven ahora
        self._corre, self._corrido, self._quieta = {}, 0.0, False      # los botones que van deslizándose a su nuevo lugar
        self.ayuda, self.pista = "", _Pista(self)
        self.pista.lower()
        QApplication.instance().focusChanged.connect(self._foco)

    # ---------- color ----------
    def poner_color(self, color):
        self.color = color
        self.frase.poner_color(color, SUAVES[color])
        self.update()

    def _pintar_fondo(self, p, zona):
        """El color y el dibujo enorme. Quieto se dibuja una vez y se copia: todo lo que se mueve en la página lo tiene detrás, y
        en cada cuadro se volvía a dibujar."""
        dpr, (donde, tenue) = self.devicePixelRatioF(), self.marca_fondo()
        if self.sin_marca or self._marca_t < 1:
            estilo.llenar(p, zona, QColor(self.color))
            if not self.sin_marca and self._marca_t > 0:
                p.setRenderHint(QPainter.Antialiasing)
                marca(p, self.que_celebra(), donde.translated(0, 120 * self.k * (1 - self._marca_t)), tenue * self._marca_t)
            return
        clave = (self.color, self.que_celebra(), self.width(), self.height(), dpr)
        if self._fondo_clave != clave:
            pm = QPixmap(math.ceil(self.width() * dpr), math.ceil(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(QColor(self.color))
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            marca(q, self.que_celebra(), donde, tenue)
            q.end()
            self._fondo, self._fondo_clave = pm, clave
        estilo.calcar_trozo(p, QRectF(zona).adjusted(-1, -1, 1, 1), self._fondo)

    _fondo = _fondo_clave = None

    def hideEvent(self, e):
        super().hideEvent(e)
        self._fondo = self._fondo_clave = None        # (son varios megas: mientras no se ve, no se guarda)

    def paintEvent(self, e):
        p = QPainter(self)
        self._pintar_fondo(p, e.rect())
        p.end()

    def que_celebra(self):
        """El dibujo de su evento."""
        return "boda"

    def marca_fondo(self):
        """(rectángulo, opacidad) del dibujo enorme del fondo: asoma abajo, entre la frase y el comprobante."""
        lado = min(self.height() * 0.98, self.width() * (0.8 if self.angosta else 0.5))
        x = self.x0 + self.ancho_texto * (0.92 if self.angosta else 0.8)
        return QRectF(x - lado / 2, self.height() * 0.73 - lado / 2, lado, lado), 0.055

    def _quienes(self):
        """A quién le toca hacer su gesto ahora: los dibujos de la frase, los renglones que faltan y el botón."""
        if self.generando or self.angosta and self.viendo:
            return []
        boton = [self.boton.brillar] if self.boton.isVisible() and self.boton.listo else []
        if self.estado == "listo":
            return [self.listo.gesto, *boton]
        if self.estado != "frase":
            return []
        filas = [x.gesto for i, linea in enumerate(self.frase.lineas) if self.frase.se_ve(i)
                 for x in linea if hasattr(x, "gesto")]
        return filas + ([self.frase.gesto] if self.frase._barras else []) + boton

    def _poner_pista(self):
        """Después del último botón, a su altura. Si no cabe, no se pone."""
        s, b = self.pista, self.boton
        s.poner(self.ayuda, max(12, 21 * self.k))
        izq = max([x.geometry().right() for x in [b, self.b_ver, self.b_cal, *self.secundarios]
                   if x.isVisibleTo(self)] or [0]) + 26 * self.k      # (también cuando se le toma foto ya escondida, al volver a la agenda)
        s.move(round(izq), round(b.y() + (b.height() - s.height()) / 2))
        s.setVisible(bool(self.ayuda) and self.estado == "frase" and not (self.angosta and self.viendo) and izq + s.width() <= self._fin_texto() + 4)

    def poner_ayuda(self, texto):
        if texto != self.ayuda:
            self.ayuda = texto
            self._poner_pista()

    # ---------- medidas ----------
    def _fin_texto(self):
        return self.x0 + self.ancho_texto

    def acomodar(self):
        k = self.k = escala(self)
        W, H = self.width(), self.height()
        antes, self.angosta = self.angosta, W < ANGOSTA
        if antes and not self.angosta and self.viendo:       # se agrandó viendo el comprobante: vuelve lo de la izquierda
            self.viendo = False
            self.frase.setVisible(self.estado == "frase")
            self.listo.setVisible(self.estado == "listo")
        margen = max(26, round(100 * W / 1920 * min(1.0, 1920 / W * 1.0 + 0.3)))
        sep = round(64 * k)
        px = 74 * k
        # el comprobante, a la derecha y centrado
        alto_c = min(H * 0.765, H - 48 - 70 * k)
        ancho_c = alto_c / PROPORCION
        if not self.angosta and ancho_c > W * 0.36:
            ancho_c = W * 0.36
            alto_c = ancho_c * PROPORCION
        if self.angosta:
            self.x0, self.ancho_texto = margen, W - 2 * margen
            px = max(px, min(self.ancho_texto / 17, H / 13))
        else:
            libre = W - 2 * margen - sep - ancho_c
            self.ancho_texto = min(libre, px * 16.4)
            px = min(px * 1.12, self.ancho_texto / 14.2)
            self.x0 = margen + (libre - self.ancho_texto) * 0.5      # pantallas muy anchas: todo junto, al centro
        self.boton.escalar(max(17, round(37 * k)))
        for b in (self.b_ver, self.b_cal, self.b_agenda, *self._todos_secundarios()):
            b.escalar(max(15, round(28 * k)))
        abajo = H - max(22, round(76 * k))
        self.y_botones = abajo - self.boton.height()
        arriba = 48 + round(76 * k)
        self.r_texto = QRectF(self.x0, arriba, self.ancho_texto, self.y_botones - arriba - 26 * k)
        self._poner_frase(px)
        self.listo.k = k
        self.listo.setGeometry(self.r_texto.toRect())
        m = MARGEN_LIENZO
        if self.angosta:
            alto_c = min(self.y_botones - 48 - 24 * k, (W - 60) * PROPORCION)
            ancho_c = alto_c / PROPORCION
            x, y = (W - ancho_c) / 2, 52
        else:
            x = self.x0 + self.ancho_texto + sep + (W - margen - self.x0 - self.ancho_texto - sep - ancho_c) * 0.5 \
                if self.x0 > margen else W - margen * 0.9 - ancho_c
            y = (H - alto_c) / 2 + 8
        self.vista.setGeometry(round(x) - m, round(y) - m, round(ancho_c) + 2 * m, round(alto_c) + 2 * m)
        self._quieta = True              # (al cambiar de tamaño, todo a su lugar sin deslizarse)
        self._visibles()
        self._quieta = False

    def _poner_frase(self, px):
        self.frase.px_max = px
        self.frase.setGeometry(self.r_texto.toRect())
        self.frase.acomodar()

    def _todos_secundarios(self):
        return []

    def _visibles(self):
        """Qué se ve según el estado y el ancho, y los botones en fila."""
        antes = {b: b.x() for b in self._fila() if b.isVisible()}
        solo_vista = self.angosta and self.viendo
        self.vista.setVisible(not self.angosta or self.viendo)
        if self.angosta:
            self.frase.setVisible(self.estado == "frase" and not solo_vista)
            self.listo.setVisible(self.estado == "listo" and not solo_vista)
        self.b_ver.setVisible(self.angosta and self.estado != "paquetes")
        self.b_ver.poner("Volver" if self.viendo else "Ver comprobante", dibujo="lapiz" if self.viendo else "ojo")
        if hasattr(self, "b_abrir"):     # (en la ventana angosta el ojo ya es «Ver comprobante»)
            self.b_abrir.poner(dibujo="carpeta" if self.angosta else "ojo")
        self.boton.setVisible(self.estado != "paquetes")
        self.b_cal.setVisible(self.estado == "frase" and self._fecha_activa is not None and not solo_vista)
        self.secundarios = self._secundarios()
        for b in self._todos_secundarios():
            b.setVisible(b in self.secundarios)
        self._alinear()
        self._deslizar(antes)
        self.update()

    def _fila(self):
        solo_vista = self.angosta and self.viendo
        return [self.boton] + ([self.b_ver] if self.angosta and self.estado != "paquetes" else []) + \
            ([self.b_cal] if self._fecha_activa is not None and self.estado == "frase" and not solo_vista else []) + self.secundarios

    def zona_botones(self):
        """Dónde están los botones: ahí no se pone ningún aviso."""
        z = QRect()
        for b in self._fila():
            if b.isVisible():
                z = z.united(b.geometry())
        return z.translated(0, -round((1 - self._subido) * 90 * self.k))      # (donde van a quedar, si vienen subiendo)

    def _alinear(self):
        """Los botones, uno junto al otro."""
        if not hasattr(self, "secundarios"):
            return
        x, baja = self.x0, (1 - self._subido) * 90 * self.k
        for b in self._fila():
            b.move(round(x + self._corre.get(b, 0) * self._corrido),
                   round(self.y_botones + (self.boton.height() - b.height()) / 2 + baja))
            x += b.width() + 14 * self.k
        self._poner_pista()

    def _deslizar(self, antes):
        """Los que ya estaban se corren a su nuevo lugar y los nuevos se asoman uno tras otro. antes: {botón: su x}."""
        fila = self._fila()
        if self._quieta or not self.isVisible() or self._subido < 1:
            self._corre = {}
            return self._alinear()
        corre = {b: antes[b] - b.x() for b in fila if b in antes and b is not self.boton}
        nuevos = [b for b in fila if b not in antes and b.isVisible()]
        espera = 70 if any(abs(d) > 1 for d in corre.values()) else 0      # (primero se corren los demás: que no se encimen)
        for i, b in enumerate(nuevos):
            de = self._sale_de(b)
            if de in antes:
                corre[b] = antes[de] - b.x()
            b.asomar(35 * i + (0 if de in antes else espera))
        corre = {b: d for b, d in corre.items() if abs(d) > 1}
        if not corre:
            return
        # (lo que ya venía deslizándose sigue desde donde va)
        self._corre = {b: d + self._corre.get(b, 0) * self._corrido if b in antes else d for b, d in corre.items()}

        def paso(v):
            self._corrido = v
            self._alinear()
        estilo.animar(self, "_ani_fila", 1.0, 0.0, 280, paso, QEasingCurve.OutQuart, lambda: self._corre.clear())

    def _sale_de(self, b):
        """El botón de donde nace ese (o None: aparece en su sitio)."""
        return None

    def entrar(self, desde=0, volo=None):
        """Al abrirse la página: los renglones (desde ese), sus dibujos y los botones van llegando uno tras otro. volo: el dibujo
        que ya llegó volando."""
        self.frase.entrar(desde, volo=volo)
        if not desde:                    # (si no, el dibujo del fondo ya llegó volando desde su día)
            def sube(v):
                self._marca_t = v
                self.update(self.marca_fondo()[0].adjusted(0, 0, 0, 130 * self.k).toAlignedRect())
            estilo.animar(self, "_ani_marca", 0.0, 1.0, 900, sube, QEasingCurve.OutQuart)

        def paso(v):
            self._subido = v
            self._alinear()
        self._subido = 0.0
        self._alinear()
        estilo.animar(self, "_ani_botones", -0.3, 1.0, 620, lambda v: paso(1 - (1 - max(0.0, v)) ** 4), QEasingCurve.Linear)

    def _secundarios(self):
        return []

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.acomodar()

    # ---------- estados ----------
    def ver_comprobante(self, si):
        cambia, self.viendo = si != self.viendo, si
        self._visibles()
        if cambia and si:
            self.vista.entrar()
        elif cambia and self.estado == "frase":
            self.frase.entrar(cada=0.05)

    def poner_estado(self, estado, animar=True):
        """Pasa de la frase a «Listo.» (o al revés): lo que estaba se va rápido y lo nuevo llega por partes."""
        if estado == self.estado:
            return self._visibles()
        self.estado = estado
        entra, sale = (self.listo, self.frase) if estado == "listo" else (self.frase, self.listo)
        ms = 90 if animar and self.isVisible() else 0

        def llega():
            if self.estado == estado and not (self.angosta and self.viendo):
                fundir(entra, True, ms)
                if ms and estado == "listo":
                    self.listo.entrar()
                elif ms:
                    self.frase.entrar(cada=0.06)     # (se vuelve a corregir algo: todo a la vista enseguida)
        fundir(sale, False, ms, llega)
        self._visibles()
        if estado == "listo" and ms:
            self.vista.disparar()
            m = MARGEN_LIENZO
            r = QRectF(self.vista.geometry()).adjusted(m, m, -m, -m) if self.vista.isVisible() else None
            self.fiesta.lanzar((r or self.r_texto).center(), max(0.55, self.k), ["white", estilo.MANGO, SUAVES[self.color], estilo.TINTA], r)

    # ---------- foco y ayuda ----------
    def _foco(self, antes, ahora):
        if ahora is None or not self.isVisible():
            return
        propio = ahora in self.frase.huecos()
        fecha = ahora if propio and isinstance(ahora, HuecoFecha) else None
        if fecha is not self._fecha_activa:
            self._fecha_activa = fecha
            self._visibles()
        self.poner_ayuda(self.ayuda_de(ahora) if propio else self.ayuda_de(None))

    def ayuda_de(self, hueco):
        return ""

    def _calendario(self):
        if self._fecha_activa is not None:
            self._fecha_activa.calendario()

    def abrir_renglon(self, i):
        self.frase.mostrar(self.frase.hasta or 0, {*self.frase.sueltos, i})

    def siguiente(self, hueco):
        """Enter: al próximo espacio de la frase; en el último, al botón."""
        huecos = [h for h in self.frase.huecos() if h.focusPolicy() != Qt.NoFocus and h.isEnabled()]
        i = huecos.index(hueco) if hueco in huecos else -1
        if i + 1 < len(huecos):
            fila = self.frase.renglon_de(huecos[i + 1])
            if not self.frase.se_ve(fila):
                self.abrir_renglon(fila)
            huecos[i + 1].setFocus(Qt.TabFocusReason)
        else:
            self.boton.setFocus(Qt.TabFocusReason)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.volver.emit()
        else:
            super().keyPressEvent(e)

    def trabajando(self, si):
        """Generando: el botón salta y el comprobante se «imprime». Mientras tanto la página no se deja (ver app.volver)."""
        self.generando = si
        if si:
            self.setFocus()      # (al apagarse el botón, Qt pasaría el cursor al primer dato)
        self.boton.esperar(si)
        self.vista.imprimir(si)
        self.vida.callar(3.5)

    def traen_captura(self, si):
        """La traen arrastrando por encima: la página es un visor y el teléfono de su renglón la llama."""
        self.vida.callar()
        self.visor.mostrar(si)
        if si:
            self._llamar()

    def _llamar(self):
        if self.zona.activo and self.isVisible() and estilo.ANIMAR:
            self.d_captura.gesto()
            QTimer.singleShot(950, self, self._llamar)

    def recibir_foto(self, dibujo, ruta):
        """La captura vuela desde donde se soltó (o desde el centro, si se pegó) hasta su renglón, y ahí se queda."""
        self.foto.quitar()
        if ruta:
            self.vista.barrer()
        self._foto_pedida = ruta
        if not ruta:
            return dibujo.poner(img=None)
        # (una captura de teléfono tarda en abrirse: se lee en otro hilo)
        en_otro_hilo(lambda: mini(QImage(ruta), 520),
                     lambda img: self._foto_pedida == ruta and self._volar_foto(dibujo, QPixmap.fromImage(img) if img is not None else QPixmap()))

    def _volar_foto(self, dibujo, pm):
        if pm.isNull():
            return dibujo.poner(img=None)
        if not self.isVisible() or not dibujo.isVisible() or not estilo.ANIMAR:
            return dibujo.poner(img=pm)
        lado = min(dibujo.width(), dibujo.height() * 0.92)
        a = QPointF(dibujo.mapTo(self, QPoint(0, 0)))
        a = QRectF(a.x(), a.y() + (dibujo.height() - lado) / 2, lado, lado * 0.92)
        raton = QPointF(self.mapFromGlobal(QCursor.pos()))
        alto = max(150.0, self.height() * 0.34)
        c = raton if QRectF(self.rect()).contains(raton) else QPointF(self.width() * 0.5, self.height() * 0.5)
        self.foto.lanzar(pm, QRectF(c.x() - alto / 2, c.y() - alto / 2, alto, alto), a, lambda: dibujo.poner(img=pm))

    def terminar(self):
        """Al cerrar la ventana a medio generar: espera a que quede guardado."""
        if self.generando and self.trabajo is not None:
            self.trabajo.wait()
            QCoreApplication.sendPostedEvents(self)           # (el aviso de que terminó: guarda el pago)

    def no_se_guardo(self, ruta, error):
        """La base estaba ocupada o el disco falló: el JPG recién hecho se quita, para que al repetir no quede doble."""
        traceback.print_exception(error)
        try:
            Path(ruta).unlink(missing_ok=True)
        except OSError:
            pass
        self._poner_boton()
        aviso(self, "error", "No se guardó: toca otra vez", str(error), 9000)

    # ---------- enviar ----------
    def _enviar(self, telefono, texto, ruta=None, mitad=None, al_salir=None):
        """El chat de ese teléfono en WhatsApp Web, con el mensaje escrito y el comprobante puesto (ver enviar.py). Mandarlo es
        cosa de la persona. En «Listo.» la hoja entra primero al globo."""
        num = enviar.numero(telefono)
        if self._mandando:
            return
        if not num:
            return aviso(self, "warning", "Ese teléfono no sirve")
        self._mandando = True
        self.vida.callar(3.0)

        def salir():
            self._ya_no_aguarda()
            enviar.mandar(num, texto, ruta, mitad, self._como_quedo)
            if al_salir:
                al_salir()
            b = self.b_wa if self.b_wa.isVisible() else self.boton
            if ruta and sys.platform == "win32":
                self._aguarda = b
                b.aguardar(True)
            else:
                b.palomear()
            QTimer.singleShot(450, self, self._ya_salio)       # (un doble clic no toca también lo que aparece ahí)
        antes = salir
        if ruta and sys.platform != "win32":                   # aquí no se puede pegar solo: se dice antes de irse
            aviso(self, "info", "Pégalo en el chat con ⌘V", "", 12000)
            antes = lambda: QTimer.singleShot(1300, self, salir)
        if self.estado == "listo" and self.isVisible():
            if ruta and sys.platform == "win32":
                self.listo.quedo("abriendo")
            self.listo.mandar(antes)
        else:
            antes()

    def _ya_salio(self):
        self._mandando = False

    def _ya_no_aguarda(self):
        """(al terminar, al mandar otra vez o al pasar a otro cliente)"""
        b, self._aguarda = self._aguarda, None
        if b is not None:
            b.aguardar(False)
        return b

    def _como_quedo(self, como, copiada):
        b = self._ya_no_aguarda()
        if b is not None:                # (si no, ya se está en otro cliente)
            self.listo.quedo("puesto" if como == "puesto" else "falta")
            if como == "puesto":
                b.palomear()
        if como == "puesto":
            return
        aviso(self, "warning", "¿Se fue sin la imagen?",
              "Ya está copiada: pégala en el chat con Ctrl+V" if copiada else "Toca «Enviar» otra vez", 15000)
        QApplication.alert(self.window())

    def hoja(self, pantalla=None):
        """El comprobante que se ve, en chiquito (para que vuele a WhatsApp). pantalla: ya reducido, si se tiene."""
        img = pantalla if pantalla is not None else self.vista.pix
        return None if img is None or img.isNull() else QPixmap.fromImage(
            img.scaled(420, 420, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def despues(self, ms, hacer):
        QTimer.singleShot(ms, lambda: self.isVisible() and hacer())
