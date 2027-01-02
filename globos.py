"""Los globos de ayuda: lo que se lee al dejar el mouse quieto sobre algo. Los pinta el programa (los de Windows salían en una cajita
amarilla con la letra apretada). ayuda(pieza, texto) en vez de pieza.setToolTip(texto)."""
import math

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget
from qfluentwidgets import isDarkTheme

import estilo

ANCHO, AIRE, SOMBRA = 360, 14, 12        # lo más ancho del texto · del texto a la orilla · lo que ocupa la sombra
_SE_VA = (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress, QEvent.Hide, QEvent.FocusOut)


def _renglones(texto):
    """[(texto, fuente, tono, alto)]: lo primero, más fuerte si hay más debajo; un renglón vacío es solo un respiro."""
    partes, salida = texto.split("\n"), []
    for i, parrafo in enumerate(partes):
        f = estilo.chica(14, 600 if i == 0 and len(partes) > 1 else 500)
        m, actual, tono = QFontMetricsF(f), "", 255 if i == 0 else 205
        if not parrafo.strip():
            salida.append(("", f, tono, 8.0))
            continue
        for palabra in parrafo.split(" "):
            junto = f"{actual} {palabra}" if actual else palabra
            if actual and m.horizontalAdvance(junto) > ANCHO:
                salida.append((actual, f, tono, 21.0))
                actual = palabra
            else:
                actual = junto
        salida.append((m.elidedText(actual, Qt.ElideMiddle, ANCHO), f, tono, 21.0))      # (una carpeta larga, sin espacios)
    return salida


class Globo(QWidget):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.de, self._lineas, self._t = None, [], 0.0
        self.hide()

    def decir(self, de, texto, donde):
        """de: de quién es · donde: el mouse, en la ventana."""
        ventana = self.parentWidget()
        self.de, self._lineas = de, _renglones(texto)
        w = math.ceil(max(QFontMetricsF(f).horizontalAdvance(t) for t, f, *_ in self._lineas) + 2 * AIRE + 2 * SOMBRA)
        h = math.ceil(sum(a for *_, a in self._lineas) + 16 + 2 * SOMBRA)
        x = max(0, min(ventana.width() - w, round(donde.x() - w / 2)))
        y = donde.y() + 20 - SOMBRA
        if y + h > ventana.height():                       # no cabe abajo: encima del mouse
            y = donde.y() - h + SOMBRA - 10
        self.setGeometry(x, max(0, round(y)), w, h)
        self.show()
        self.raise_()

        def paso(v):
            self._t = v
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 150, paso)

    def callar(self, ya=False):
        if self.de is None:
            return
        self.de = None

        def paso(v):
            self._t = v
            self.update()
        estilo.animar(self, "_ani", self._t, 0.0, 0 if ya else 110, paso, al_terminar=self.hide)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self._t)
        p.translate(0, 5 * (1 - self._t))
        r = QRectF(self.rect()).adjusted(SOMBRA, SOMBRA, -SOMBRA, -SOMBRA)
        estilo.sombra(p, r, 12, SOMBRA - 3, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.c("sup3") if isDarkTheme() else QColor(estilo.TINTA))
        p.drawRoundedRect(r, 12, 12)
        y = r.top() + 8
        for texto, f, tono, alto in self._lineas:
            m = QFontMetricsF(f)
            p.setFont(f)
            p.setPen(QPen(QColor(255, 255, 255, tono)))
            p.drawText(QPointF(r.left() + AIRE, y + (alto - m.height()) / 2 + m.ascent()), texto)
            y += alto
        p.end()


def _el_de(ventana):
    return ventana.findChild(Globo, options=Qt.FindDirectChildrenOnly) or Globo(ventana)


class _Oido(QObject):
    """Se entera de cuándo toca enseñarlo y de cuándo se va el mouse."""

    def eventFilter(self, w, e):
        t = e.type()
        if t == QEvent.ToolTip and w.toolTip():
            mostrar(w, w.toolTip(), e.globalPos())
            return True
        if t in _SE_VA:
            callar(w, ya=t != QEvent.Leave)
        return False


_oido = None


def mostrar(w, texto, punto):
    """punto: en la pantalla."""
    _el_de(w.window()).decir(w, texto, w.window().mapFromGlobal(punto))


def callar(w, ya=True):
    """Si el que se ve es el de esa pieza, se quita."""
    g = w.window().findChild(Globo, options=Qt.FindDirectChildrenOnly)
    if g is not None and g.de is w:
        g.callar(ya)


def ayuda(w, texto):
    """Lo que dice esa pieza al dejar el mouse encima."""
    global _oido
    if w.toolTip() == texto:
        return
    if _oido is None:
        _oido = _Oido()
    if not getattr(w, "_con_ayuda", False):
        w._con_ayuda = True
        w.installEventFilter(_oido)
    w.setToolTip(texto)
    callar(w, ya=False)                      # (ya dice otra cosa)
