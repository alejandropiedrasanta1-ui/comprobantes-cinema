"""Los controles de Ajustes, pintados: el interruptor, la barra que se arrastra y las opciones con su pastilla que se
desliza. Van sobre un color (blanco y mango)."""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

import estilo
import globos
from vida import gesto


def _foco(p, r, w):
    """El contorno de lo que está elegido con el teclado."""
    if w.hasFocus():
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


class Interruptor(QAbstractButton):
    """Encendido (mango) o apagado. La bolita se estira al pasar de un lado al otro."""

    def __init__(self, nombre, si=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(si)
        self.setAccessibleName(nombre)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.t, self.k = float(si), 1.0
        self.toggled.connect(self._cambio)

    def _cambio(self, si):
        def paso(v):
            self.t = v
            self.update()
        if self.isVisible():
            estilo.animar(self, "_ani", self.t, float(si), 280, paso, estilo.SUAVE)
        else:
            paso(float(si))

    def poner(self, si):
        """Lo deja así sin avisar (para mostrar cómo está)."""
        if si != self.isChecked():
            self.blockSignals(True)
            self.setChecked(si)
            self.blockSignals(False)
            self._cambio(si)

    def escalar(self, k):
        self.k = k
        self.resize(self.sizeHint())
        self.update()

    def sizeHint(self):
        return QSize(math.ceil(88 * self.k), math.ceil(50 * self.k))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        t, h = self.t, r.height()
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(QColor(255, 255, 255, 62), estilo.MANGO, t))
        p.drawRoundedRect(r, h / 2, h / 2)
        aire, lado = h * 0.14, h * 0.72
        estira = lado * 0.5 * math.sin(math.pi * t) + (lado * 0.14 if self.isDown() else 0)
        x = r.left() + aire + (r.width() - 2 * aire - lado) * t - estira * t
        p.setBrush(estilo.mezclar("white", estilo.TINTA, t))
        p.drawRoundedRect(QRectF(x, r.top() + aire, lado + estira, lado), lado / 2, lado / 2)
        _foco(p, r, self)
        p.end()


class Deslizador(QWidget):
    """Una barra que se llena arrastrando (o con las flechas)."""
    cambia = Signal(int)            # mientras se mueve
    soltado = Signal()              # al terminar

    def __init__(self, nombre, minimo, maximo, valor, parent=None):
        super().__init__(parent)
        self.minimo, self.maximo, self._valor = minimo, maximo, max(minimo, min(maximo, valor))
        self._visto, self._abajo, self._grande = float(self._valor), False, 0.0
        self.setAccessibleName(nombre)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def value(self):
        return self._valor

    def poner(self, v, animar=False):
        v = max(self.minimo, min(self.maximo, round(v)))
        if v == self._valor:
            return
        self._valor = v

        def paso(x):
            self._visto = x
            self.update()
        estilo.animar(self, "_ani", self._visto, float(v), 220 if animar else 0, paso)
        self.cambia.emit(v)

    def _en(self, x):
        h = self.height()
        return self.minimo + (self.maximo - self.minimo) * (x - h / 2) / max(1, self.width() - h)

    def _agrandar(self, si):
        def paso(x):
            self._grande = x
            self.update()
        estilo.animar(self, "_ani_g", self._grande, float(si), 160, paso)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._abajo = True
            self._agrandar(True)
            self.poner(self._en(e.position().x()), animar=True)

    def mouseMoveEvent(self, e):
        if self._abajo:
            self.poner(self._en(e.position().x()))

    def mouseReleaseEvent(self, e):
        if self._abajo:
            self._abajo = False
            self._agrandar(False)
            self.soltado.emit()

    def keyPressEvent(self, e):
        d = {Qt.Key_Right: 1, Qt.Key_Up: 1, Qt.Key_Left: -1, Qt.Key_Down: -1}.get(e.key())
        if d is None:
            return super().keyPressEvent(e)
        self.poner(self._valor + d, animar=True)
        self.soltado.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        g = h * (0.46 + 0.1 * self._grande)
        r = QRectF(1, (h - g) / 2, w - 2, g)
        t = (self._visto - self.minimo) / max(1, self.maximo - self.minimo)
        x = h / 2 + (w - h) * t
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 62))
        p.drawRoundedRect(r, g / 2, g / 2)
        p.setBrush(QColor(estilo.MANGO))
        p.drawRoundedRect(QRectF(r.left(), r.top(), x + g / 2, g), g / 2, g / 2)
        radio = h * (0.38 + 0.1 * self._grande)
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(x, h / 2), radio, radio)
        if self.hasFocus():
            p.setPen(QPen(QColor(estilo.MANGO), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x, h / 2), radio - 1, radio - 1)
        p.end()


class Opciones(QWidget):
    """Unas pocas palabras; la elegida, sobre una pastilla blanca que se desliza de una a otra."""
    elegida = Signal(str)

    def __init__(self, nombre, opciones, actual, color, parent=None):
        """opciones: [(clave, palabra, ayuda)]"""
        super().__init__(parent)
        self.opciones, self.color, self.px = opciones, QColor(color), 20
        self.actual = actual if any(c == actual for c, _, _ in opciones) else opciones[0][0]
        self._x = float(self._i())
        self.setAccessibleName(nombre)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)

    def _i(self):
        return next(i for i, (c, _, _) in enumerate(self.opciones) if c == self.actual)

    def escalar(self, px):
        self.px = px
        self.resize(self.sizeHint())
        self.update()

    def _parte(self):
        m = QFontMetricsF(estilo.chica(self.px, 600))
        return max(m.horizontalAdvance(t) for _, t, _ in self.opciones) + self.px * 1.7

    def sizeHint(self):
        return QSize(math.ceil(self._parte() * len(self.opciones) + 8), math.ceil(self.px * 2.2))

    def elegir(self, clave):
        if clave == self.actual:
            return
        self.actual = clave

        def paso(v):
            self._x = v
            self.update()
        estilo.animar(self, "_ani", self._x, float(self._i()), 300, paso, estilo.SUAVE)
        self.elegida.emit(clave)

    def _cual(self, x):
        return max(0, min(len(self.opciones) - 1, int((x - 4) / max(1, (self.width() - 8) / len(self.opciones)))))

    def mouseMoveEvent(self, e):
        globos.ayuda(self, self.opciones[self._cual(e.position().x())][2])

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.elegir(self.opciones[self._cual(e.position().x())][0])

    def keyPressEvent(self, e):
        d = {Qt.Key_Right: 1, Qt.Key_Left: -1}.get(e.key())
        if d is None:
            return super().keyPressEvent(e)
        self.elegir(self.opciones[max(0, min(len(self.opciones) - 1, self._i() + d))][0])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        parte, h = (r.width() - 6) / len(self.opciones), r.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(r.left() + 3 + parte * self._x, r.top() + 3, parte, h - 6), h / 2 - 3, h / 2 - 3)
        p.setFont(estilo.chica(self.px, 600))
        for i, (_, texto, _) in enumerate(self.opciones):
            cerca = max(0.0, 1 - abs(self._x - i))
            p.setPen(estilo.mezclar("white", self.color, cerca))
            p.drawText(QRectF(r.left() + 3 + parte * i, r.top(), parte, h), Qt.AlignCenter, texto)
        _foco(p, r, self)
        p.end()


class Trio(QWidget):
    """Tres dibujos redondos para elegir uno (el tema). El anillo mango salta al elegido."""
    elegido = Signal(str)

    def __init__(self, nombre, opciones, actual, dibujar, parent=None):
        """opciones: [(clave, dibujo, ayuda)]; dibujar(p, nombre, r, color, t, v)."""
        super().__init__(parent)
        self.opciones, self.dibujar, self.actual = opciones, dibujar, None
        self._x, self._v, self._encima = 0.0, [0.0] * len(opciones), -1
        self.setAccessibleName(nombre)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self.poner(actual, animar=False)

    def poner(self, clave, animar=True):
        i = next((i for i, o in enumerate(self.opciones) if o[0] == clave), 0)
        if clave == self.actual:
            return
        self.actual = clave

        def paso(v):
            self._x = v
            self.update()
        estilo.animar(self, "_ani", self._x, float(i), 380 if animar and self.isVisible() else 0, paso, estilo.SUAVE)

    def _paso_total(self):
        lado = min(self.height(), self.width() / (len(self.opciones) + 0.3 * (len(self.opciones) - 1)))
        return lado, lado * 1.3

    def _cual(self, x):
        lado, paso = self._paso_total()
        i = int(x // paso)
        return i if 0 <= i < len(self.opciones) and x - i * paso <= lado else -1

    def mouseMoveEvent(self, e):
        self._senalar(self._cual(e.position().x()))

    def leaveEvent(self, e):
        self._senalar(-1)

    def _senalar(self, i):
        if i == self._encima:
            return
        self._encima = i
        globos.ayuda(self, self.opciones[i][2] if i >= 0 else "")
        de = list(self._v)

        def paso(t):
            self._v = [a + (float(j == i) - a) * t for j, a in enumerate(de)]
            self.update()
        estilo.animar(self, "_ani_v", 0.0, 1.0, 300, paso)

    def gesto(self):
        """El elegido hace lo suyo: el sol gira, la luna se mece."""
        i = next((i for i, o in enumerate(self.opciones) if o[0] == self.actual), 0)

        def paso(v):
            self._v = [v if j == i else 0.0 for j in range(len(self.opciones))]
            self.update()
        if self._encima < 0:
            gesto(self, "_ani_v", paso, 1100)

    def mouseReleaseEvent(self, e):
        i = self._cual(e.position().x())
        if e.button() == Qt.LeftButton and i >= 0:
            self.elegido.emit(self.opciones[i][0])

    def keyPressEvent(self, e):
        d = {Qt.Key_Right: 1, Qt.Key_Left: -1}.get(e.key())
        if d is None:
            return super().keyPressEvent(e)
        i = next(i for i, o in enumerate(self.opciones) if o[0] == self.actual)
        self.elegido.emit(self.opciones[max(0, min(len(self.opciones) - 1, i + d))][0])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lado, paso = self._paso_total()
        y = (self.height() - lado) / 2
        for i, (_, dibujo, _) in enumerate(self.opciones):
            r = QRectF(i * paso, y, lado, lado)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, int(30 + 22 * self._v[i])))
            p.drawEllipse(r.adjusted(2, 2, -2, -2))
            aire = lado * 0.22
            self.dibujar(p, dibujo, r.adjusted(aire, aire, -aire, -aire), "white", 1.0, self._v[i])
        g = max(2.5, lado * 0.055)
        salto = 1 - 0.12 * math.sin(math.pi * (self._x % 1.0))
        c = QPointF(self._x * paso + lado / 2, y + lado / 2)
        p.setPen(QPen(QColor("white" if self.hasFocus() else estilo.MANGO), g))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, (lado / 2 - g / 2) * salto, (lado / 2 - g / 2) * salto)
        p.end()
