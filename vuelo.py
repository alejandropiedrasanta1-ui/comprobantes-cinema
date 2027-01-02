"""Lo que vuela de una pantalla a otra: al abrir un día, su nombre, su barra, lo que debe y su dibujo no desaparecen y vuelven
a aparecer, sino que viajan hasta su lugar en la página (y regresan al cerrarla).

Cada actor se crea con dónde está al principio y al final, y se pinta con pintar(p, u), u de 0 a 1."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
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
            t.setFillRule(Qt.WindingFill)                 # (los trazos de una letra variable se enciman: sin esto quedan rayitas)
            self.trazos.append(t)
        t0, t1 = self.trazos
        n = t0.elementCount()
        self.puntos, self._hechos = None, {}
        if de[2] != a[2] and n == t1.elementCount():      # (letra variable: los dos grosores tienen los mismos puntos)
            self.puntos = [(i, t0.elementAt(i).x, t0.elementAt(i).y, t1.elementAt(i).x, t1.elementAt(i).y) for i in range(n)]

    def pintar(self, p, u):
        trazo = self.trazos[0 if u < 0.5 else 1]
        if self.puntos and 0 < u < 1:        # (el grosor, en 12 pasos: no se nota y son cientos de puntos)
            g = round(u * 12)
            trazo = self._hechos.get(g)
            if trazo is None:
                trazo, v = QPainterPath(self.trazos[0]), g / 12
                for i, x0, y0, x1, y1 in self.puntos:
                    trazo.setElementPositionAt(i, x0 + (x1 - x0) * v, y0 + (y1 - y0) * v)
                self._hechos[g] = trazo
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
    """Un dibujo: de y a son (rectángulo, color). arco: cuánto se levanta a medio camino (para no cruzarse con el nombre)."""

    def __init__(self, nombre, de, a, arco=0.0):
        self.nombre, self.de, self.a, self.arco = nombre, de, a, arco

    def sitio(self, u):
        return entre_rect(self.de[0], self.a[0], u).topLeft()

    def pintar(self, p, u):
        r = entre_rect(self.de[0], self.a[0], u)
        dibujar(p, self.nombre, r.translated(0, -self.arco * r.height() * math.sin(math.pi * u)), estilo.mezclar(self.de[1], self.a[1], u))


class Marca:
    """El dibujo enorme del fondo: del día a su página. de y a son (rectángulo, opacidad)."""

    def __init__(self, nombre, de, a):
        self.nombre, self.de, self.a = nombre, de, a

    def pintar(self, p, u):
        marca(p, self.nombre, entre_rect(self.de[0], self.a[0], u), entre(self.de[1], self.a[1], u))


class Renglones:
    """Los renglones que faltan (su dibujo apagado y su barra) llegan uno tras otro mientras la página se abre, para que nunca
    se vea vacía. filas: [(barra, fuerza, [(su dibujo, dónde)])], como van a quedar (frase.Frase.faltan)."""
    con_tiempo = True

    def __init__(self, filas):
        self.filas = filas

    def pintar(self, p, u, tiempo):
        p.save()
        p.setPen(Qt.NoPen)
        for n, (barra, fuerza, dibujos) in enumerate(self.filas):
            t = (tiempo - 0.4 - 0.045 * n) / 0.36
            if t <= 0:
                break
            t = 1 - (1 - min(1.0, t)) ** 4
            p.setOpacity(t)
            p.setBrush(QColor(255, 255, 255, fuerza))
            r = barra.translated(-46 * (1 - t), 0)
            r.setWidth(max(r.height(), r.width() * t))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            for pm, donde in dibujos:
                estilo.calcar(p, donde.x() - 46 * (1 - t), donde.y(), pm)
        p.restore()


class Hoja:
    """El comprobante. Al abrir una página llega de abajo, un poco girado, y se endereza al caer en su lugar; al cerrarla recién
    hecho (guardar: el sitio de su día donde se mete), se encoge hasta él."""

    def __init__(self, pm, lugar, guardar=None, desde=0.12):
        """desde: cuándo empieza a verse (si algo más vuela, después de que pase)."""
        self.con_tiempo = True
        self.pm, self.lugar, self.guardar, self.desde = pm, QRectF(lugar), guardar, desde

    def pintar(self, p, u, tiempo):
        r = self.lugar
        if self.guardar is None:
            t = (tiempo - self.desde) / (1 - self.desde)
            if t <= 0:
                return
            t = 1 - (1 - t) ** 2.4
            c, giro, k, visto = r.center() + QPointF(r.width() * 0.26 * (1 - t), r.height() * 0.66 * (1 - t)), 9 * (1 - t), 0.86 + 0.14 * t, 1.0
        else:
            t = min(1.0, tiempo / 0.86)
            if t >= 1:
                return
            hasta = self.guardar.center()
            c = QPointF(entre(r.center().x(), hasta.x(), t), entre(r.center().y(), hasta.y(), t) - r.height() * 0.2 * math.sin(math.pi * t))
            k = entre(1.0, max(0.04, self.guardar.width() * 0.5 / r.width()), t ** 0.55)
            giro, visto = -14 * math.sin(math.pi * min(1.0, t * 1.1)), min(1.0, (1 - t) / 0.16)
        p.save()
        p.setOpacity(p.opacity() * visto)
        p.translate(c)
        if giro or k != 1:
            p.rotate(giro)
            p.scale(k, k)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height()), self.pm, QRectF(self.pm.rect()))
        p.restore()


class Mas:
    """El «+» de la columna mango viaja girando hasta el primer renglón y se vuelve el dibujo del evento: sus dos rayas se abren
    en los dos anillos. (Con otro evento, o si la página no empieza en la frase, se hace chiquito.)"""
    con_tiempo = True
    LLEGA = 0.4                  # por dónde va el dibujo cuando la página lo recibe: los anillos puestos, falta la piedra

    def __init__(self, centro, lado, hasta, anillos=None):
        """anillos: el lado del dibujo de boda en la página."""
        self.centro, self.lado, self.hasta, self.anillos = QPointF(centro), lado, QPointF(hasta), anillos

    def _abrirse(self, p, u, tiempo):
        k, m = self.anillos / 100, max(0.0, min(1.0, (tiempo - 0.3) / 0.62))
        m = m * m * (3 - 2 * m)
        g, largo = entre(self.lado * 14 / 96, 9 * k, m), (self.lado - self.lado * 14 / 96) / 2
        p.save()
        p.translate(entre(self.centro.x(), self.hasta.x(), u), entre(self.centro.y(), self.hasta.y(), u) - self.lado * 0.5 * math.sin(math.pi * u))
        p.rotate(360 * (1 - (1 - tiempo) ** 2.2))
        p.setPen(QPen(estilo.mezclar(estilo.TINTA, "white", min(1.0, tiempo * 3)), g, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for lado, rx, ry in ((-16, largo, 0.01), (16, 0.01, largo)):
            p.drawEllipse(QPointF(lado * k * m, 10 * k * m), entre(rx, 23 * k, m), entre(ry, 23 * k, m))
        p.restore()

    def pintar(self, p, u, tiempo):
        if self.anillos:
            return self._abrirse(p, u, tiempo)
        lado = self.lado * (1 - tiempo) ** 1.25
        g = max(2.0, lado * 14 / 96)
        p.save()
        p.translate(entre(self.centro.x(), self.hasta.x(), u), entre(self.centro.y(), self.hasta.y(), u))
        p.rotate(360 * (1 - (1 - tiempo) ** 2))
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(estilo.TINTA, "white", min(1.0, tiempo * 3)))
        p.drawRoundedRect(QRectF(-lado / 2, -g / 2, lado, g), g / 2, g / 2)
        p.drawRoundedRect(QRectF(-g / 2, -lado / 2, g, lado), g / 2, g / 2)
        p.restore()


def pintar_agua(p, r, radio, color, lleno):
    """El color que sube dentro de un bloque: con una ola, hasta que llega a las esquinas de arriba. Devuelve hasta dónde va."""
    y = r.bottom() - r.height() * min(1.0, lleno)
    p.setBrush(QColor(color))
    if y - r.top() > radio + 10:
        ola, w3, lados = min(14.0, r.height() * 0.05), r.width() / 3, min(y, r.bottom() - radio)
        agua = QPainterPath(QPointF(r.left(), lados))
        agua.cubicTo(r.left() + w3, y - 2 * ola, r.left() + 2 * w3, y + 2 * ola, r.right(), lados)
        agua.lineTo(r.right(), r.bottom() - radio)
        agua.quadTo(r.bottomRight(), QPointF(r.right() - radio, r.bottom()))
        agua.lineTo(r.left() + radio, r.bottom())
        agua.quadTo(r.bottomLeft(), QPointF(r.left(), r.bottom() - radio))
        agua.closeSubpath()
        p.drawPath(agua)
    else:
        p.save()
        p.setClipRect(QRectF(r.left() - 1, y, r.width() + 2, r.bottom() - y + 1), Qt.IntersectClip)
        p.drawRoundedRect(r, radio, radio)
        p.restore()
    return y


class Bloque:
    """Un bloque de color de una pantalla principal (un día, un paquete, un ajuste): su lugar, su color y su esquina."""
    __slots__ = ("r", "color", "radio", "chico")

    def __init__(self, r, color, radio, chico=False):
        """chico: nace de debajo de los grandes (los extras de Paquetes)."""
        self.r, self.color, self.radio, self.chico = QRectF(r), QColor(color), radio, chico


def emparejar(antes, despues):
    """Quién se vuelve quién al pasar de una pantalla a otra: [(de, a, bloque de antes, bloque de después, si lleva lo escrito
    antes, si lleva lo escrito después)]. Los grandes van de izquierda a derecha: si llegan más, uno se parte (salen todos de su
    lugar, uno encima del otro); si llegan menos, varios se juntan. Los chicos salen de debajo de los grandes (o se guardan ahí)."""
    def en_orden(bloques):
        return sorted((b for b in bloques if not b.chico), key=lambda b: (round(b.r.center().x() / 40), b.r.y()))
    a, b = en_orden(antes), en_orden(despues)
    pares = []
    if a and b:
        muchos, pocos = (b, a) if len(b) >= len(a) else (a, b)
        grupos = {}
        for j in range(len(muchos)):
            grupos.setdefault(j * len(pocos) // len(muchos), []).append(muchos[j])
        for i, grupo in grupos.items():
            for uno in grupo:                  # (el último queda encima: ese lleva lo escrito del que se parte o en el que se juntan)
                ultimo, x = uno is grupo[-1], pocos[i]
                pares.append((x.r, uno.r, x, uno, ultimo, True) if muchos is b else (uno.r, x.r, uno, x, True, ultimo))

    def debajo(x, grandes):
        piso = max(g.r.bottom() for g in grandes) - 60
        g = min((g for g in grandes if g.r.bottom() >= piso), key=lambda g: abs(g.r.center().x() - x.r.center().x()))
        w = min(x.r.width(), g.r.width() * 0.8)
        izq = min(max(x.r.center().x() - w / 2, g.r.left() + g.radio), max(g.r.left(), g.r.right() - g.radio - w))
        return QRectF(izq, g.r.bottom() - x.r.height() - 4, w, x.r.height())
    # (los chicos primero: se pintan debajo de los grandes, de donde salen)
    return [(x.r, debajo(x, b), x, x, True, False) for x in antes if x.chico and b] + \
        [(debajo(x, a), x.r, x, x, False, True) for x in despues if x.chico and a] + pares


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
