"""Piezas de «Cita»: el botón redondeado, la cortina que abre y cierra un día, el menú de arriba, el fundido y la fiesta
de piezas al terminar un comprobante."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QWidget

import estilo
from dibujos import dibujar


def entre(v, minimo, maximo):
    return max(minimo, min(maximo, v))


def fundir(w, mostrar, ms=200, al_terminar=None):
    """Muestra u oculta un widget con un fundido corto (sin efecto mientras está quieto: no gasta)."""
    efecto = w.graphicsEffect()
    if efecto is None:
        efecto = QGraphicsOpacityEffect(w)
        efecto.setOpacity(1.0 if w.isVisible() else 0.0)
        w.setGraphicsEffect(efecto)
    inicio = efecto.opacity() if w.isVisible() else 0.0
    if mostrar:
        efecto.setOpacity(inicio)
        w.show()
    efecto.setEnabled(True)

    def fin():
        efecto.setEnabled(False)
        if not mostrar:
            w.hide()
        if al_terminar:
            al_terminar()
    estilo.animar(w, "_ani_fundir", inicio, 1.0 if mostrar else 0.0, ms, efecto.setOpacity, QEasingCurve.OutCubic, fin)


class Boton(QAbstractButton):
    """Botón redondeado. tipo «mango»: la acción principal; «suave»: las demás; «peligro»: borrar.
    Con un dibujo, los suaves son redondos y su nombre sale al señalarlos; en los otros, el dibujo va junto a la palabra.
    palomear(): se vuelve una palomita un momento (copiado, abierto…). esperar(): puntos que saltan mientras trabaja.
    Si no está listo (poner(listo=False)) se ve apagado pero se puede tocar: así lleva a lo que falta."""

    def __init__(self, texto, tipo="mango", px=26, sobre_color=True, parent=None, dibujo=None):
        super().__init__(parent)
        self.tipo, self.px, self.sobre_color, self.listo = tipo, px, sobre_color, True
        self.dibujo, self._palomita, self._fase = dibujo, None, 0.0
        self._t_espera = None
        self._encima = 0.0
        self._pasos, self._lleno = None, 0.0      # (hechos, cuántos): en vez del texto se ven puntos que se llenan
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.poner(texto)
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def poner(self, texto=None, listo=None, pasos=None, dibujo=None):
        if dibujo is not None and dibujo != self.dibujo:
            self.dibujo = dibujo
            self.resize(self.sizeHint())
            self.update()
        if pasos != self._pasos:
            self._pasos = pasos
            self.setToolTip(texto or "" if pasos else "")
            if pasos:
                estilo.animar(self, "_ani_pasos", self._lleno, pasos[0], 260, self._llenar)
            self.updateGeometry()
            self.resize(self.sizeHint())
        if listo is not None and listo != self.listo:
            self.listo = listo
            self.update()
        if texto is not None and texto != self.text():
            self.setText(texto)
            self.setAccessibleName(texto)
            if self._redondo():
                self.setToolTip(texto)
            self.updateGeometry()
            self.resize(self.sizeHint())

    def _redondo(self):
        return bool(self.dibujo) and self.tipo == "suave"

    def palomear(self):
        """Ya quedó: el dibujo se vuelve una palomita y al rato regresa."""
        def paso(v):
            self._palomita = v
            self.update()

        def volver():
            self._palomita = None
            self.update()
        estilo.animar(self, "_ani_ok", 0.0, 1.0, 420, paso, QEasingCurve.Linear,
                      lambda: QTimer.singleShot(1300, self, volver))

    def esperar(self, si):
        """Tres puntos que saltan mientras se trabaja."""
        if si and self._t_espera is None:
            self._t_espera = QTimer(self)
            self._t_espera.timeout.connect(self._saltar)
            self._t_espera.start(16)
        elif not si and self._t_espera is not None:
            self._t_espera.stop()
            self._t_espera.deleteLater()
            self._t_espera, self._fase = None, 0.0
        self.setEnabled(not si)
        self.update()

    def _saltar(self):
        self._fase += 0.016
        self.update()

    def _llenar(self, v):
        self._lleno = v
        self.update()

    def escalar(self, px):
        if px != self.px:
            self.px = px
            self.updateGeometry()
            self.resize(self.sizeHint())

    def _letra(self):
        return estilo.letra(self.px, 600, 0) if self.tipo != "suave" else estilo.chica(self.px * 0.86, 500)

    def sizeHint(self):
        if self._redondo():
            lado = math.ceil(self.px * 2.3)
            return QSize(lado, lado)
        ancho = QFontMetricsF(self._letra()).horizontalAdvance(self.text()) if not self._pasos else \
            self._pasos[1] * self.px * 0.86 - self.px * 0.4
        if self.dibujo and not self._pasos:
            ancho += self.px * 1.35
        lado = self.px * (1.3 if self.tipo != "suave" else 0.85)
        return QSize(math.ceil(ancho + 2 * lado), math.ceil(self.px * (2.65 if self.tipo != "suave" else 2.2)))

    def minimumSizeHint(self):
        return self.sizeHint()

    def _paso(self, v):
        self._encima = v
        self.update()

    def enterEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 1.0, 240 if self.dibujo else 120, self._paso)

    def leaveEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 0.0, 240 if self.dibujo else 180, self._paso)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.isDown():
            d = r.height() * 0.02
            r.adjust(d * 2, d, -d * 2, -d)
        blanco = QColor("white")
        if self._palomita is not None and self._redondo():
            fondo, tinta = QColor(estilo.MANGO), QColor(estilo.TINTA)
        elif self.tipo == "peligro":
            fondo, tinta = estilo.mezclar(estilo.ROJO, "white", 0.1 * self._encima), blanco
        elif self.tipo == "mango" and self.listo and self.isEnabled():
            fondo, tinta = estilo.mezclar(estilo.MANGO, "#FFD768", self._encima), QColor(estilo.TINTA)
        elif self.sobre_color:
            base = 52 if self.tipo == "mango" else 30
            fondo, tinta = estilo.alfa(blanco, int(base + 26 * self._encima)), blanco
        else:
            fondo, tinta = estilo.mezclar(estilo.c("sup2"), estilo.c("sup3"), self._encima), estilo.c("texto")
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.hasFocus():
            p.setPen(QPen(blanco if self.sobre_color else estilo.c("texto"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self._t_espera is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(blanco)
            for i in range(3):
                sube = max(0.0, math.sin(self._fase * 7.5 - i * 0.75)) * self.px * 0.42
                p.drawEllipse(QPointF(r.center().x() + (i - 1) * self.px * 0.8, r.center().y() + self.px * 0.12 - sube),
                              self.px * 0.22, self.px * 0.22)
            p.end()
            return
        if self._redondo():
            lado = r.height() * 0.5
            c = QRectF(r.center().x() - lado / 2, r.center().y() - lado / 2, lado, lado)
            dibujar(p, "hecho" if self._palomita is not None else self.dibujo, c, tinta,
                    self._palomita if self._palomita is not None else 1.0, self._encima)
            p.end()
            return
        if self._pasos:
            p.setPen(Qt.NoPen)
            for i in range(self._pasos[1]):          # un punto por dato: los que ya están, en mango
                v = entre(self._lleno - i, 0.0, 1.0)
                radio = self.px * (0.19 + 0.05 * v + 0.1 * math.sin(math.pi * v))
                c = QPointF(r.center().x() + (i - (self._pasos[1] - 1) / 2) * self.px * 0.86, r.center().y())
                p.setBrush(estilo.mezclar(estilo.alfa(blanco, 120), estilo.MANGO, v) if v else estilo.alfa(blanco, 120))
                p.drawEllipse(c, radio, radio)
            p.end()
            return
        p.setFont(self._letra())
        p.setPen(tinta)
        if self.dibujo:
            lado = self.px * 1.05
            ancho = QFontMetricsF(p.font()).horizontalAdvance(self.text()) + self.px * 1.35
            x = r.center().x() - ancho / 2
            dibujar(p, self.dibujo, QRectF(x, r.center().y() - lado / 2, lado, lado), tinta, 1.0, self._encima)
            r.setLeft(x + self.px * 1.35)
            p.setPen(tinta)
            p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, self.text())
        else:
            p.drawText(r, Qt.AlignCenter, self.text())
        p.end()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)


class Fiesta(QWidget):
    """Al terminar un comprobante, saltan piezas de colores de detrás y caen (menos de dos segundos)."""
    DURA = 1700

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.s, self.centro, self.k, self.colores = 0.0, QPointF(), 1.0, []
        self.hide()

    def lanzar(self, centro, k, colores):
        if not estilo.ANIMAR:
            return
        self.centro, self.k, self.colores = centro, k, [QColor(c) for c in colores]
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

        def paso(v):
            self.s = v
            self.update()
        estilo.animar(self, "_ani", 0.0, self.DURA / 1000, self.DURA, paso, QEasingCurve.Linear, self.hide)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        s, k = self.s, self.k
        for i in range(30):
            v, a = (430 + (i * i * 61 + i * 173) % 980) * k, math.radians(-90 + (i * i * 29 + i * 71) % 150 - 75)
            x = self.centro.x() + math.cos(a) * v * s
            y = self.centro.y() + math.sin(a) * v * s + 1050 * k * s * s
            lado = (24 + (i % 3) * 7) * k * entre(s * 9, 0.0, 1.0)
            if y > self.height() + lado * 2:
                continue
            p.save()
            p.translate(x, y)
            p.rotate((i * 31 + (1 if i % 2 else -1) * 260 * s) % 360)
            p.setBrush(self.colores[i % len(self.colores)])
            if i % 4 == 0:
                p.drawEllipse(QPointF(0, 0), lado * 0.5, lado * 0.5)
            elif i % 4 == 1:
                p.drawRoundedRect(QRectF(-lado * 0.5, -lado * 0.5, lado, lado), lado * 0.27, lado * 0.27)
            elif i % 4 == 2:
                p.drawRoundedRect(QRectF(-lado * 0.65, -lado * 0.27, lado * 1.3, lado * 0.54), lado * 0.27, lado * 0.27)
            else:
                p.drawPolygon([QPointF(lado * 0.6, 0), QPointF(-lado * 0.45, -lado * 0.55), QPointF(-lado * 0.45, lado * 0.55)])
            p.restore()
        p.end()


class Telon(QWidget):
    """Una cortina del color del evento sobre toda la ventana: el día tocado crece hasta llenarla (abrir), la
    página cerrada se encoge hasta ser su día (cerrar) y «Nuevo comprobante» se abre en círculo (circulo)."""
    ABRE, CIERRA, FUNDE = 380, 400, 190

    def __init__(self, ventana):
        super().__init__(ventana)
        self.color = QColor(estilo.BODA)
        self.caja, self.radio, self.alfa, self.circ = QRectF(), 0.0, 1.0, None
        self.hide()

    def ocupado(self):
        return self.isVisible()

    def _todo(self):
        return QRectF(self.rect())

    def _empezar(self, color):
        self.color, self.alfa, self.circ = QColor(color), 1.0, None
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.parentWidget().titleBar.raise_()
        self.show()

    def _hacia(self, a, b, ra, rb, ms, fin):
        def paso(t):
            self.caja = QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t,
                               a.width() + (b.width() - a.width()) * t, a.height() + (b.height() - a.height()) * t)
            self.radio = ra + (rb - ra) * t
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, ms, paso, QEasingCurve.InOutCubic, fin)

    def _fundido(self, de, a, ms, fin):
        def paso(v):
            self.alfa = v
            self.update()
        estilo.animar(self, "_ani", de, a, ms, paso, QEasingCurve.Linear, fin)

    def abrir(self, color, desde, radio, al_llenar):
        if not estilo.ANIMAR:
            return al_llenar()
        self._empezar(color)
        self._hacia(QRectF(desde), self._todo(), radio, 0, self.ABRE, lambda: self._descubrir(al_llenar))

    def circulo(self, color, centro, al_llenar):
        if not estilo.ANIMAR:
            return al_llenar()
        self._empezar(color)
        w, h = self.width(), self.height()
        lejos = max(math.hypot(centro.x() - x, centro.y() - y) for x in (0, w) for y in (0, h))

        def paso(t):
            self.circ = (QPointF(centro), lejos * t)
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, self.ABRE + 40, paso, QEasingCurve.InOutCubic,
                      lambda: self._descubrir(al_llenar))

    def _descubrir(self, al_llenar):
        """La página ya está debajo: la cortina se desvanece y se ve su contenido."""
        self.circ, self.caja, self.radio = None, self._todo(), 0
        al_llenar()
        self._fundido(1.0, 0.0, self.FUNDE, self.hide)

    def cerrar(self, color, al_cubrir, destino, radio, al_llegar):
        """al_cubrir(): cambia a la agenda (tapada). destino(): el lugar del día en la ventana, o None.
        al_llegar(): el día ya está en su lugar y se va a ver."""
        if not estilo.ANIMAR:
            al_cubrir()
            destino()
            return al_llegar()
        self._empezar(color)
        self.caja, self.radio, self.alfa = self._todo(), 0, 0.0

        def encoger():
            al_cubrir()
            r = destino()

            def llegar():
                al_llegar()
                self._fundido(1.0, 0.0, self.FUNDE, self.hide)
            if r is None:
                llegar()
            else:
                self._hacia(self._todo(), QRectF(r), 0, radio, self.CIERRA, llegar)
        self._fundido(0.0, 1.0, 130, encoger)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.alfa(self.color, round(255 * self.alfa)))
        if self.circ:
            p.drawEllipse(self.circ[0], self.circ[1], self.circ[1])
        else:
            p.drawRoundedRect(self.caja, self.radio, self.radio)
        p.end()


class Menu(QWidget):
    """El menú de arriba, dentro de la barra de título: Agenda, Paquetes y Ajustes como dibujos (el de ahora se abre y dice
    su nombre); con un día abierto, la flecha para volver y qué día es."""
    elegido = Signal(str)
    volver = Signal()
    OPCIONES = (("agenda", "Agenda"), ("paquetes", "Paquetes"), ("ajustes", "Ajustes"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.actual, self.titulo, self.blanco = "agenda", None, False
        self._abre = {k: float(k == self.actual) for k, _ in self.OPCIONES}      # cuánto está abierto cada uno
        self._senal = {}                                                            # cuánto se está señalando
        self._encima = None
        self._zonas = {}
        self.setMouseTracking(True)
        self.setFixedHeight(48)
        self._medir()

    def poner(self, actual=None, titulo=None, blanco=False):
        """titulo: None con las pantallas principales; el texto del día abierto si hay uno."""
        cambia = actual is not None and actual != self.actual
        self.actual, self.titulo, self.blanco = actual or self.actual, titulo, blanco
        if cambia:
            de = dict(self._abre)

            def paso(t):
                self._abre = {k: v + (float(k == self.actual) - v) * t for k, v in de.items()}
                self._medir()
                self.update()
            estilo.animar(self, "_ani", 0.0, 1.0, 260, paso)
        self._medir()
        self.update()

    def _medir(self):
        self._zonas, x = {}, 0.0
        if self.titulo is None:
            m = QFontMetricsF(estilo.chica(15, 600))
            for clave, texto in self.OPCIONES:
                w = 40 + (m.horizontalAdvance(texto) + 14) * self._abre[clave]
                self._zonas[clave] = QRectF(x, 6, w, 36)
                x += w + 4
        else:
            self._zonas["volver"] = QRectF(0, 6, 40, 36)
            x = 52 + QFontMetricsF(estilo.chica(15, 500)).horizontalAdvance(self.titulo) + 8
        self.setFixedWidth(math.ceil(x) + 2)

    def _en(self, pos):
        return next((k for k, r in self._zonas.items() if r.contains(pos)), None)

    def _senalar(self, k):
        if k == self._encima:
            return
        self._encima = k
        self.setCursor(Qt.PointingHandCursor if k else Qt.ArrowCursor)
        self.setToolTip({**dict(self.OPCIONES), "volver": "Agenda"}.get(k, "") if k != self.actual or self.titulo is not None else "")
        de = dict(self._senal)

        def paso(t):
            self._senal = {c: de.get(c, 0.0) + (float(c == self._encima) - de.get(c, 0.0)) * t
                           for c in {*de, *self._zonas}}
            self.update()
        estilo.animar(self, "_ani_s", 0.0, 1.0, 220, paso)

    def mouseMoveEvent(self, e):
        self._senalar(self._en(e.position()))

    def leaveEvent(self, e):
        self._senalar(None)

    def mousePressEvent(self, e):
        k = self._en(e.position()) if e.button() == Qt.LeftButton else None
        if k == "volver":
            self.volver.emit()
        elif k:
            self.elegido.emit(k)
        else:
            e.ignore()          # fuera de los dibujos se mueve la ventana, como en el resto de la barra

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        base = QColor("white") if self.blanco else estilo.c("texto")
        opciones = self.OPCIONES if self.titulo is None else (("volver", ""),)
        for clave, texto in opciones:
            r, a, s = self._zonas[clave], self._abre.get(clave, 0.0), self._senal.get(clave, 0.0)
            fondo = 34 if clave == "volver" else 26 * a
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(base, round(fondo + 22 * s)))
            p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 17, 17)
            dibujar(p, clave, QRectF(r.left() + 11, r.center().y() - 9, 18, 18),
                    estilo.alfa(base, 255 if clave == "volver" else round(150 + 105 * max(a, s))), 1.0, s)
            if a > 0.02:
                p.save()
                p.setClipRect(r.adjusted(0, 0, -8, 0))
                p.setFont(estilo.chica(15, 600))
                p.setPen(estilo.alfa(base, round(255 * a)))
                p.drawText(r.adjusted(38, 0, 60, 0), Qt.AlignLeft | Qt.AlignVCenter, texto)
                p.restore()
        if self.titulo:
            p.setFont(estilo.chica(15, 500))
            p.setPen(estilo.alfa(base, 225))
            p.drawText(QRectF(52, 6, self.width(), 36), Qt.AlignLeft | Qt.AlignVCenter, self.titulo)
        p.end()


class Aviso(QWidget):
    """Un aviso corto que sube desde abajo, con su dibujo. Hay uno a la vez; se toca para quitarlo."""
    TIPOS = {"success": ("hecho", estilo.MANGO, estilo.TINTA), "info": ("destello", "#FFFFFF", estilo.TINTA),
             "warning": ("aviso", estilo.MANGO, estilo.TINTA), "error": ("x", estilo.ROJO, "#FFFFFF")}
    ANCHO = 470

    def __init__(self, ventana, tipo, titulo, texto=""):
        super().__init__(ventana)
        for otro in ventana.findChildren(Aviso):
            if otro is not self:
                otro.hide()
                otro.deleteLater()
        self.tipo, self.titulo, self.texto, self.t, self.d = tipo, titulo, texto, 0.0, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{titulo}. {texto}")
        a = QFontMetricsF(estilo.chica(16, 600)).horizontalAdvance(titulo)
        m = QFontMetricsF(estilo.chica(14, 500))
        self._renglones = []
        for parrafo in texto.split("\n") if texto else ():
            actual = ""
            for palabra in parrafo.split():
                junto = f"{actual} {palabra}".strip()
                if actual and m.horizontalAdvance(junto) > self.ANCHO - 100:
                    self._renglones.append(actual)
                    actual = palabra
                else:
                    actual = junto
            self._renglones.append(actual)
        self._renglones = [m.elidedText(r, Qt.ElideMiddle, self.ANCHO - 90) for r in self._renglones[:4]]
        ancho = max([a, *(m.horizontalAdvance(r) for r in self._renglones)])
        self.resize(math.ceil(min(ancho, self.ANCHO) + 100), 60 + 20 * len(self._renglones))
        self._sitio()

    def _sitio(self):
        v = self.parentWidget()
        y = v.height() - self.height() - 26
        self.move((v.width() - self.width()) // 2, round(y + (1 - self.t) * (self.height() + 40)))

    def mostrar(self, ms):
        def paso(v):
            t = v - 1
            self.t = 1 + 2.2 * t ** 3 + 1.2 * t * t
            self._sitio()

        def dibujo(v):
            self.d = v
            self.update()
        self.show()
        self.raise_()
        estilo.animar(self, "_ani", 0.0, 1.0, 360, paso, QEasingCurve.Linear)
        estilo.animar(self, "_ani_d", 0.0, 1.0, 620, dibujo, QEasingCurve.Linear)
        QTimer.singleShot(ms, self, self.quitar)

    def quitar(self):
        def paso(v):
            self.t = v
            self._sitio()
        estilo.animar(self, "_ani", self.t, 0.0, 220, paso, QEasingCurve.InCubic, lambda: (self.hide(), self.deleteLater()))

    def mousePressEvent(self, e):
        self.quitar()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(3, 2, -3, -4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 26))
        p.drawRoundedRect(r.translated(0, 2.5), 27, 27)
        p.setBrush(QColor(estilo.TINTA))
        p.drawRoundedRect(r, 27, 27)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 27, 27)
        nombre, fondo, tinta = self.TIPOS.get(self.tipo, self.TIPOS["info"])
        c = QRectF(r.left() + 10, r.top() + 9, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawEllipse(c)
        dibujar(p, nombre, c.adjusted(9, 9, -9, -9), tinta, self.d)
        p.setPen(QColor("white"))
        p.setFont(estilo.chica(16, 600))
        p.drawText(QRectF(r.left() + 60, r.top(), r.width() - 76, 54), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.titulo, Qt.ElideRight, r.width() - 80))
        p.setFont(estilo.chica(14, 500))
        p.setPen(QColor(255, 255, 255, 190))
        for i, t in enumerate(self._renglones):
            p.drawText(QPointF(r.left() + 60, r.top() + 52 + i * 20), t)
        p.end()
