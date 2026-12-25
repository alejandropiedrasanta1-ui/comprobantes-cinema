"""Lo que vuela de una pantalla a otra: al abrir un día, su nombre, su barra, lo que debe y su dibujo no desaparecen y vuelven
a aparecer, sino que viajan hasta su lugar en la página (y regresan al cerrarla).

Cada actor se crea con dónde está al principio y al final, y se pinta con pintar(p, u), u de 0 a 1."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

import estilo
from dibujos import dibujar, marca

REF = 100          # las letras se guardan como trazo de este tamaño y se agrandan o achican al pintarlas


def entre(a, b, u):
    return a + (b - a) * u


def entre_rect(a, b, u):
    return QRectF(entre(a.x(), b.x(), u), entre(a.y(), b.y(), u), entre(a.width(), b.width(), u), entre(a.height(), b.height(), u))


class Palabra:
    """Una palabra que viaja y cambia de tamaño y de grosor a la vez: de los puntos de una letra a los de la otra."""

    def __init__(self, texto, de, a):
        """de y a: (punto de la base, px, grosor)."""
        self.de, self.a = de, a
        self.trazos = []
        for _, _, peso in (de, a):
            t = QPainterPath()
            t.addText(0, 0, estilo.letra(REF, peso), texto)
            self.trazos.append(t)
        t0, t1 = self.trazos
        n = t0.elementCount()
        self.puntos = None
        if de[2] != a[2] and n == t1.elementCount():      # (letra variable: los dos grosores tienen los mismos puntos)
            self.puntos = [(i, t0.elementAt(i).x, t0.elementAt(i).y, t1.elementAt(i).x, t1.elementAt(i).y) for i in range(n)]

    def pintar(self, p, u):
        trazo = QPainterPath(self.trazos[0 if u < 0.5 else 1])
        if self.puntos and 0 < u < 1:
            for i, x0, y0, x1, y1 in self.puntos:
                trazo.setElementPositionAt(i, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
        k = entre(self.de[1], self.a[1], u) / REF
        p.save()
        p.translate(self.sitio(u))
        p.scale(k, k)
        p.fillPath(trazo, QColor("white"))
        p.restore()

    def sitio(self, u):
        return QPointF(entre(self.de[0].x(), self.a[0].x(), u), entre(self.de[0].y(), self.a[0].y(), u))


class Suelta:
    """Una palabra que cambia de renglón, o que en el día no cupo: se va de un lado y aparece en el otro, pegada a la que
    vuela (guia), para que no se encimen en el camino."""

    def __init__(self, texto, sitio, en_dia, abre, guia=None):
        self.palabra, self.en_dia, self.abre, self.guia = Palabra(texto, sitio, sitio), en_dia, abre, guia

    def pintar(self, p, u):
        t = u if self.abre else 1 - u                  # 0: es el día · 1: es la página
        visto = 1 - t / 0.16 if self.en_dia else (t - 0.45) / 0.4
        if visto <= 0:
            return
        visto = min(1.0, visto)
        p.save()
        p.setOpacity(visto)
        if self.guia is not None:
            p.translate(self.guia.sitio(u) - self.guia.sitio(0 if self.en_dia == self.abre else 1))
        self.palabra.pintar(p, u)
        p.restore()


class Junto:
    """Lo que acompaña a la barra (lo que debe, o la palomita). En su día va encima y en la página, a su derecha: para no
    cruzarla, se va de un lado y aparece en el otro, siempre pegado a ella."""

    def __init__(self, actor, barra, abre):
        self.actor, self.barra, self.abre = actor, barra, abre            # abre: del día a la página
        (rd, rp), (dia, pagina) = (barra.de[0], barra.a[0]), (actor.sitio(0), actor.sitio(1))
        if not abre:
            rd, rp, dia, pagina = rp, rd, pagina, dia
        self.en_dia, self.en_pagina = dia - rd.topLeft(), pagina - rp.topRight()

    def pintar(self, p, u):
        t = u if self.abre else 1 - u
        visto = max(1 - t / 0.14, (t - 0.45) / 0.35)
        if visto <= 0:
            return
        r = entre_rect(self.barra.de[0], self.barra.a[0], u)
        p.save()
        p.setOpacity(min(1.0, visto))
        p.translate((r.topLeft() + self.en_dia if t < 0.3 else r.topRight() + self.en_pagina) - self.actor.sitio(u))
        self.actor.pintar(p, u)
        p.restore()


class Barra:
    """La barra de lo pagado: de y a son (rectángulo, proporción pagada)."""

    def __init__(self, de, a):
        self.de, self.a = de, a

    def pintar(self, p, u):
        pintar_barra(p, entre_rect(self.de[0], self.a[0], u), entre(self.de[1], self.a[1], u))


class Figura:
    """Un dibujo: de y a son (rectángulo, color)."""

    def __init__(self, nombre, de, a):
        self.nombre, self.de, self.a = nombre, de, a

    def sitio(self, u):
        return entre_rect(self.de[0], self.a[0], u).topLeft()

    def pintar(self, p, u):
        dibujar(p, self.nombre, entre_rect(self.de[0], self.a[0], u), estilo.mezclar(self.de[1], self.a[1], u))


class Marca:
    """El dibujo enorme del fondo: del día a su página. de y a son (rectángulo, opacidad)."""

    def __init__(self, nombre, de, a, dpr):
        self.de, self.a = de, a
        self.pm = marca(nombre, round(max(de[0].width(), a[0].width())), dpr)

    def pintar(self, p, u):
        p.save()
        p.setOpacity(entre(self.de[1], self.a[1], u))
        p.drawPixmap(entre_rect(self.de[0], self.a[0], u), self.pm, QRectF(self.pm.rect()))
        p.restore()


def pintar_barra(p, r, lleno, fondo=66):
    """La barra: blanca suave y, encima, lo pagado en mango."""
    h = r.height() / 2
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, fondo))
    p.drawRoundedRect(r, h, h)
    if lleno > 0:
        p.setBrush(QColor(estilo.MANGO))
        p.drawRoundedRect(QRectF(r.left(), r.top(), max(r.width() * min(1.0, lleno), r.height()), r.height()), h, h)


class Foto(QWidget):
    """Una imagen que vuela de un lugar a otro por encima de todo (la captura que se suelta, hasta su renglón)."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.pm, self.de, self.a, self.u = None, QRectF(), QRectF(), 0.0
        self.hide()

    def lanzar(self, pm, de, a, al_llegar, ms=520):
        """de y a: rectángulos en la página. Sin animaciones, llega de una vez."""
        if not estilo.ANIMAR or pm.isNull() or not self.parentWidget().isVisible():
            return al_llegar()
        self.pm, self.de, self.a = pm, QRectF(de), QRectF(a)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

        def paso(v):
            antes = self._caja()
            self.u = v
            self.update(antes.united(self._caja()))

        def fin():
            self.hide()
            al_llegar()
        self.u = 0.0
        estilo.animar(self, "_ani", 0.0, 1.0, ms, paso, estilo.SUAVE, fin)

    def quitar(self):
        """Ya no va a llegar (se cambió de cliente o se quitó la captura)."""
        ani = getattr(self, "_ani", None)
        if ani is not None:
            ani.stop()
        self.hide()

    def _sitio(self):
        r = entre_rect(self.de, self.a, self.u)
        r.translate(0, -90 * self.u * (1 - self.u) * 4 * 0.5)          # un arco, no una línea recta
        return r

    def _caja(self):
        r = self._sitio()
        m = max(r.width(), r.height()) * 0.3 + 6
        return r.adjusted(-m, -m, m, m).toAlignedRect()

    def paintEvent(self, e):
        if self.pm is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = self._sitio()
        w = r.height() * self.pm.width() / max(1, self.pm.height())
        p.translate(r.center())
        p.rotate(-10 * self.u + 5 * (1 - self.u))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        g = r.height() * 0.035
        p.drawRoundedRect(QRectF(-w / 2 - g, -r.height() / 2 - g, w + 2 * g, r.height() + 2 * g), g * 2.4, g * 2.4)
        p.drawPixmap(QRectF(-w / 2, -r.height() / 2, w, r.height()), self.pm, QRectF(self.pm.rect()))
        p.end()
