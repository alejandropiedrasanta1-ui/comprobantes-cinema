"""Los dibujos de la interfaz: van en vez de palabras y se mueven.

  dibujar(p, nombre, r, color, t, v, **datos)   pinta uno dentro del rectángulo r
      t: entrada, de 0 a 1 (aparecer, saltar o llenarse)        v: de 0 a 1 mientras se señala
  Dibujo      un dibujo como widget (también dentro de la frase); con «clicked» si se toca
  Medidor     lo pagado, lo que se paga ahora y lo que falta, en una barra

Muchos dicen el dato: el calendario trae el día, las barras el paquete elegido, el anillo cuánto se ha pagado y
la captura es la foto misma. Todos se dibujan en un cuadro de 100 × 100."""
import math
from functools import lru_cache

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

import estilo
from vida import gesto


def _lim(x):
    return max(0.0, min(1.0, x))


def salta(t):
    """De 0 a 1 pasándose un poquito, como algo que cae en su lugar."""
    t = _lim(t) - 1
    return 1 + 2.7 * t ** 3 + 1.7 * t * t


def cae(t):
    """Alto (0: en el suelo) de algo que cae desde 1 y rebota dos veces."""
    for desde, hasta, alto in ((-0.46, 0.46, 1.0), (0.46, 0.8, 0.24), (0.8, 1.0, 0.06)):
        if t < hasta:
            u = (t - (desde + hasta) / 2) / ((hasta - desde) / 2)
            return alto * (1 - u * u)
    return 0.0


def frena(t):
    return 1 - (1 - _lim(t)) ** 4


def asienta(t):
    """De 0 a 1 como un bloque que se desliza: arranca suave, llega pronto y se pasa apenas antes de quedarse."""
    t = _lim(t)
    if t in (0.0, 1.0):
        return t
    return 1 - math.exp(-6 * t) * (math.cos(4 * t) + 1.5 * math.sin(4 * t)) - 0.0044 * t ** 3


def _linea(p, color, ancho, relleno=None):
    p.setPen(QPen(QColor(color), ancho, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(relleno) if relleno is not None else Qt.NoBrush)


def _lleno(p, color):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))


def _girar(p, grados, x=50, y=50):
    p.translate(x, y)
    p.rotate(grados)
    p.translate(-x, -y)


def _crecer(p, k, x=50, y=50, ky=None):
    p.translate(x, y)
    p.scale(max(0.001, k), max(0.001, k if ky is None else ky))
    p.translate(-x, -y)


def _suave(c, a=95):
    return estilo.alfa(c, round(QColor(c).alpha() * a / 255))


MANGO = estilo.MANGO


# ================= Los datos =================
def _boda(p, c, t, v, d):
    s = salta(t)
    ab = 20 * (1 - s) - 3 * v
    _girar(p, -7 * v)
    _linea(p, c, 9)
    p.drawEllipse(QPointF(34 - ab, 60), 23, 23)
    p.drawEllipse(QPointF(66 + ab, 60), 23, 23)
    k = _lim(t * 2 - 0.8) * (1 + 0.18 * v)
    if k > 0:
        x = 66 + ab
        p.translate(x, 27)
        p.scale(k, k)
        _lleno(p, MANGO)
        p.drawPolygon(QPolygonF([QPointF(-13, -7), QPointF(-6, -14), QPointF(6, -14), QPointF(13, -7), QPointF(0, 10)]))


def _xv(p, c, t, v, d):
    s = salta(t)
    p.translate(0, -5 * v)
    _crecer(p, 0.35 + 0.65 * s, 50, 90, max(0.05, s))
    _girar(p, -6 * v, 50, 80)
    _lleno(p, c)
    f = QPainterPath(QPointF(17, 74))
    for x, yy in ((11, 34), (32, 53), (50, 24), (68, 53), (89, 34), (83, 74)):
        f.lineTo(x, yy)
    f.closeSubpath()
    p.setPen(QPen(QColor(c), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(f)
    _lleno(p, MANGO)
    for x, yy, r in ((11, 29, 6.5), (50, 18, 8), (89, 29, 6.5)):
        p.drawEllipse(QPointF(x, yy), r, r)
    _lleno(p, c)
    p.drawRoundedRect(QRectF(15, 82, 70, 9), 4.5, 4.5)


def _fiesta(p, c, t, v, d):
    _girar(p, 40 * (1 - frena(t)) + 18 * v)
    _crecer(p, salta(t))
    _lleno(p, c)
    f = QPolygonF()
    for i in range(10):
        r, a = (43 if i % 2 == 0 else 20), math.radians(-90 + i * 36)
        f.append(QPointF(50 + r * math.cos(a), 52 + r * math.sin(a)))
    p.setPen(QPen(QColor(c), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(f)


def _dia(p, c, t, v, d):
    """La hoja del calendario con el día; al cambiar, se voltea."""
    b = 1 - abs(1 - 2 * _lim(t)) if t < 1 else 0
    _crecer(p, 1, 50, 22, 1 - 0.85 * b)
    _girar(p, -4 * v, 50, 20)
    _lleno(p, c)
    p.drawRoundedRect(QRectF(13, 17, 74, 72), 16, 16)
    fondo = QColor(d.get("fondo") or estilo.BODA)
    n = d.get("n")
    _lleno(p, MANGO)
    p.drawRoundedRect(QRectF(29, 8, 9, 19), 4.5, 4.5)
    p.drawRoundedRect(QRectF(62, 8, 9, 19), 4.5, 4.5)
    if n:
        p.setFont(estilo.letra(45, 600, -0.03))
        m = QFontMetricsF(p.font())
        p.setPen(fondo)
        p.drawText(QPointF(50 - m.horizontalAdvance(str(n)) / 2 - 1, 73), str(n))
    else:
        _lleno(p, _suave(fondo, 150))
        for i in range(6):
            p.drawRoundedRect(QRectF(26 + (i % 3) * 18, 42 + (i // 3) * 18, 12, 12), 4, 4)


def _lugar(p, c, t, v, d):
    b = salta(t)
    sombra = 0.4 + 0.6 * _lim(b) - 0.3 * v
    _lleno(p, _suave(c, 90))
    p.drawEllipse(QPointF(50, 90), 20 * sombra, 6 * sombra)
    p.translate(0, -9 * v)
    _crecer(p, 0.3 + 0.7 * b, 50, 90, max(0.02, b))        # brota desde su punta
    f = QPainterPath(QPointF(50, 90))
    f.cubicTo(34, 66, 21, 54, 21, 36)
    f.arcTo(QRectF(21, 7, 58, 58), 180, -180)
    f.cubicTo(79, 54, 66, 66, 50, 90)
    f.addEllipse(QPointF(50, 36), 11, 11)
    f.setFillRule(Qt.OddEvenFill)
    _lleno(p, c)
    p.drawPath(f)


def _paquete(p, c, t, v, d):
    si = d.get("i", -1)
    for i, h in enumerate((30, 44, 60, 80)):
        k = salta(t * 1.7 - i * 0.2) if t < 1 else 1
        h *= max(0.05, k) * (1 + (0.1 if i == si else 0) + 0.06 * v)
        _lleno(p, MANGO if i == si else _suave(c, 120) if si >= 0 else c)
        p.drawRoundedRect(QRectF(9 + i * 21.5, 90 - h, 17, h), 6, 6)


def _pago(p, c, t, v, d):
    """Un anillo que se llena con lo pagado."""
    f = _lim(d.get("f", 0.0)) * frena(t)
    r = QRectF(15, 15, 70, 70)
    _crecer(p, 1 + 0.05 * v)
    _linea(p, _suave(c, 80), 15)
    p.drawEllipse(r)
    if f > 0.004:
        _linea(p, MANGO, 15)
        p.drawArc(r, 90 * 16, -round(360 * 16 * f))
    if d.get("q", True):
        p.setFont(estilo.letra(34, 600, 0))
        m = QFontMetricsF(p.font())
        p.setPen(QColor(c))
        p.drawText(QPointF(50 - m.horizontalAdvance("Q") / 2, 62), "Q")


def _auricular(p, c, ancho=15):
    f = QPainterPath(QPointF(27, 28))
    f.cubicTo(25, 52, 48, 76, 73, 74)
    _linea(p, c, ancho)
    p.drawPath(f)
    _lleno(p, c)
    for x, y in ((29, 27), (74, 73)):
        p.save()
        p.translate(x, y)
        p.rotate(-45)
        p.drawRoundedRect(QRectF(-16, -10.5, 32, 21), 8, 8)
        p.restore()


def _telefono(p, c, t, v, d):
    suena = math.sin(t * math.pi * 7) * 13 * (1 - _lim(t)) + 7 * v
    p.save()
    _girar(p, suena)
    _auricular(p, c)
    p.restore()
    if d.get("bien"):
        for i in range(2):
            a = _lim(t * 2.4 - 0.5 - i * 0.45)
            if a > 0:
                _linea(p, estilo.alfa(MANGO, round(255 * a)), 7)
                p.drawArc(QRectF(56 - 15 - i * 13, 44 - 15 - i * 13, 30 + i * 26, 30 + i * 26), 8 * 16, 74 * 16)


def _captura(p, c, t, v, d):
    """La foto del pago, si ya está; si no, un teléfono que la espera."""
    img = d.get("img")
    if img is not None and not img.isNull():
        k = salta(t)
        _crecer(p, 0.4 + 0.6 * k)
        _girar(p, -7 + 7 * v + 24 * (1 - k))
        marco = QRectF(23, 4, 54, 92)
        _lleno(p, "white")
        p.drawRoundedRect(marco, 9, 9)
        dentro = marco.adjusted(4, 4, -4, -4)
        f = QPainterPath()
        f.addRoundedRect(dentro, 6, 6)
        p.setClipPath(f, Qt.IntersectClip)
        esc = max(dentro.width() / img.width(), dentro.height() / img.height())
        w, h = dentro.width() / esc, dentro.height() / esc
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(dentro, img, QRectF((img.width() - w) / 2, (img.height() - h) / 2, w, h))
        return
    p.save()
    _girar(p, -4 * v)
    _linea(p, c, 8)
    p.drawRoundedRect(QRectF(26, 7, 48, 86), 13, 13)
    p.drawLine(QPointF(45, 83), QPointF(55, 83))
    p.restore()
    baja = 8 * abs(math.sin(t * math.pi * 3)) * (1 - _lim(t)) + 7 * v
    _linea(p, MANGO, 9)
    p.drawLine(QPointF(50, 25 + baja), QPointF(50, 53 + baja))
    p.drawPolyline([QPointF(39, 43 + baja), QPointF(50, 55 + baja), QPointF(61, 43 + baja)])


# ================= Lo que se puede hacer =================
def _whatsapp(p, c, t, v, d):
    _crecer(p, 1 + 0.05 * v)
    f = QPainterPath(QPointF(16, 88))
    f.lineTo(22, 68)
    f.arcTo(QRectF(12, 10, 78, 78), 205, -335)
    f.closeSubpath()
    _linea(p, c, 8)
    p.drawPath(f)
    p.save()
    _crecer(p, 0.5, 51, 49)
    _girar(p, 14 * math.sin(v * math.pi * 3) * (1 - 0.4 * v))
    _auricular(p, c, 17)
    p.restore()


def _carpeta(p, c, t, v, d):
    _lleno(p, _suave(c, 130))
    f = QPainterPath()
    f.setFillRule(Qt.WindingFill)
    f.addRoundedRect(QRectF(10, 15, 38, 30), 8, 8)
    f.addRoundedRect(QRectF(10, 23, 80, 60), 10, 10)
    p.drawPath(f)
    a, b = 40, 40 + 9 * v
    y = 40 + 12 * v
    _lleno(p, c)
    p.setPen(QPen(QColor(c), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(QPolygonF([QPointF(50 - b + 4, y), QPointF(50 + b - 4, y), QPointF(50 + a - 4, 80), QPointF(50 - a + 4, 80)]))


def _lapiz(p, c, t, v, d):
    x = 7 * math.sin(v * math.pi * 3)
    _linea(p, _suave(c, 120), 7)
    p.drawLine(QPointF(20, 88), QPointF(20 + 48 * (0.35 + 0.65 * v), 88))
    p.translate(x, 0)
    _girar(p, 45)
    _lleno(p, c)
    p.drawRoundedRect(QRectF(39, 0, 22, 14), 6, 6)
    p.drawRect(QRectF(39, 19, 22, 46))
    p.drawPolygon(QPolygonF([QPointF(39, 69), QPointF(61, 69), QPointF(50, 88)]))


def _basura(p, c, t, v, d):
    _lleno(p, c)
    f = QPainterPath(QPointF(24, 36))
    f.lineTo(76, 36)
    f.lineTo(71, 86)
    f.quadTo(70, 93, 63, 93)
    f.lineTo(37, 93)
    f.quadTo(30, 93, 29, 86)
    f.closeSubpath()
    p.drawPath(f)
    p.save()
    p.translate(0, -5 * v)
    _girar(p, -26 * v, 20, 28)
    _linea(p, c, 8)
    p.drawLine(QPointF(17, 25), QPointF(83, 25))
    p.drawPolyline([QPointF(39, 23), QPointF(41, 12), QPointF(59, 12), QPointF(61, 23)])
    p.restore()


def _copiar(p, c, t, v, d):
    s = 5 * v
    _lleno(p, _suave(c, 120))
    p.drawRoundedRect(QRectF(33 + s, 8 - s, 50, 60), 12, 12)
    _lleno(p, c)
    p.drawRoundedRect(QRectF(16 - s, 29 + s, 52, 62), 12, 12)


def _ojo(p, c, t, v, d):
    _linea(p, c, 8)
    f = QPainterPath(QPointF(8, 50))
    f.quadTo(50, 50 - 62 * (1 - 0.1 * v), 92, 50)
    f.quadTo(50, 50 + 62 * (1 - 0.1 * v), 8, 50)
    p.drawPath(f)
    _lleno(p, c)
    p.drawEllipse(QPointF(50 + 9 * math.sin(v * math.pi * 2), 50), 13 + 2 * v, 13 + 2 * v)


def _lupa(p, c, t, v, d):
    _girar(p, -14 * v)
    _linea(p, c, 11)
    p.drawEllipse(QPointF(43, 43), 27, 27)
    p.drawLine(QPointF(64, 64), QPointF(86, 86))


def _mas(p, c, t, v, d):
    _girar(p, 90 * frena(v))
    _linea(p, c, 13)
    p.drawLine(QPointF(18, 50), QPointF(82, 50))
    p.drawLine(QPointF(50, 18), QPointF(50, 82))


def _x(p, c, t, v, d):
    _girar(p, 90 * frena(v))
    _linea(p, c, 12)
    p.drawLine(QPointF(26, 26), QPointF(74, 74))
    p.drawLine(QPointF(74, 26), QPointF(26, 74))


def _volver(p, c, t, v, d):
    _linea(p, c, 13)
    p.drawPolyline([QPointF(60 - 9 * v, 20), QPointF(31 - 9 * v, 50), QPointF(60 - 9 * v, 80)])


def _hecho(p, c, t, v, d):
    """La palomita se traza."""
    a, b, e = QPointF(17, 53), QPointF(41, 76), QPointF(84, 27)
    u = frena(t) * 1.0
    _linea(p, c, 14)
    k = _lim(u / 0.36)
    p.drawLine(a, a + (b - a) * k)
    if u > 0.36:
        p.drawLine(b, b + (e - b) * _lim((u - 0.36) / 0.64))


def _deshacer(p, c, t, v, d):
    _girar(p, -50 * v)
    _linea(p, c, 11)
    p.drawArc(QRectF(20, 22, 62, 62), -120 * 16, 290 * 16)
    p.drawPolyline([QPointF(7, 33), QPointF(21, 49), QPointF(36, 34)])


def _aviso(p, c, t, v, d):
    _girar(p, 12 * math.sin(t * math.pi * 6) * (1 - _lim(t)))
    _linea(p, c, 15)
    p.drawLine(QPointF(50, 17), QPointF(50, 56))
    _lleno(p, c)
    p.drawEllipse(QPointF(50, 82), 9, 9)


def _destello(p, c, t, v, d):
    _girar(p, 90 * v)
    _lleno(p, c)
    for x, y, r in ((42, 55, 40), (82, 22, 17)):
        r *= salta(t)
        f = QPainterPath(QPointF(x, y - r))
        for a in (0, 90, 180, 270):
            q1 = QPointF(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)))
            f.quadTo(QPointF(x, y) + (q1 - QPointF(x, y)) * 0.12, q1)
        f.closeSubpath()
        p.drawPath(f)


# ================= A dónde ir =================
def _agenda(p, c, t, v, d):
    for i, (x, h) in enumerate(((9, 66), (39, 82), (69, 58))):
        h += (8 if i != 1 else -8) * v
        _lleno(p, c if i != 1 else _suave(c, 165))
        p.drawRoundedRect(QRectF(x, 91 - h, 23, h), 8, 8)


def _ajustes(p, c, t, v, d):
    for i, (y, x) in enumerate(((22, 66), (50, 34), (78, 58))):
        x += (-22 if i != 1 else 26) * v
        _linea(p, _suave(c, 120), 9)
        p.drawLine(QPointF(12, y), QPointF(88, y))
        _lleno(p, c)
        p.drawEllipse(QPointF(x, y), 12, 12)


def _viene(p, c, t, v, d):
    _lleno(p, c)
    p.drawRoundedRect(QRectF(9, 18, 30, 66), 9, 9)
    _linea(p, c, 10)
    for i in range(2):
        x = 53 + i * 21 + 5 * v
        _linea(p, _suave(c, 255 - 105 * i), 10)
        p.drawPolyline([QPointF(x, 33), QPointF(x + 15, 51), QPointF(x, 69)])


def _tarde(p, c, t, v, d):
    _linea(p, c, 10)
    p.drawEllipse(QPointF(50, 50), 37, 37)
    p.drawLine(QPointF(50, 50), QPointF(50, 27))
    a = math.radians(30 + 360 * v)
    p.drawLine(QPointF(50, 50), QPointF(50 + 17 * math.cos(a), 50 + 17 * math.sin(a)))


def _todos(p, c, t, v, d):
    s = 3 * v
    _lleno(p, c)
    for x, y in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        p.drawRoundedRect(QRectF(50 + x * (21 + s) - 15.5, 50 + y * (21 + s) - 15.5, 31, 31), 9, 9)


# ================= Los ajustes =================
def _hoja(p, r, color, rayas, n=3):
    """Una hoja con sus renglones."""
    _lleno(p, color)
    p.drawRoundedRect(r, 6, 6)
    _lleno(p, rayas)
    for i in range(n):
        p.drawRoundedRect(QRectF(r.left() + r.width() * 0.18, r.top() + 9 + i * 10,
                                 r.width() * (0.64 if i != n - 1 else 0.4), 4.5), 2.2, 2.2)


def _guardar(p, c, t, v, d):
    """La hoja cae dentro de la carpeta."""
    b = salta(t)
    _lleno(p, _suave(c, 140))
    p.drawRoundedRect(QRectF(8, 26, 38, 26), 9, 9)
    p.drawRoundedRect(QRectF(8, 34, 84, 54), 11, 11)
    _hoja(p, QRectF(25, 10 - 46 * (1 - b) - 11 * v, 50, 60), MANGO, estilo.alfa(estilo.TINTA, 120))
    _lleno(p, c)
    f = QPolygonF([QPointF(12, 54), QPointF(88, 54), QPointF(84 + 5 * v, 86), QPointF(16 - 5 * v, 86)])
    p.setPen(QPen(QColor(c), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(f)


def _terminar(p, c, t, v, d):
    """Al terminar, la carpeta se abre y enseña la hoja (on: de 0, cerrada, a 1)."""
    on = d.get("on", 1.0) * _lim(t)
    _lleno(p, _suave(c, 140))
    p.drawRoundedRect(QRectF(8, 26, 38, 26), 9, 9)
    p.drawRoundedRect(QRectF(8, 34, 84, 54), 11, 11)
    y = 40 - 36 * salta(on) - 7 * v * on
    if on > 0:
        p.save()
        p.setClipRect(QRectF(0, -40, 100, 118))
        _hoja(p, QRectF(25, y, 50, 60), "white" if QColor(c) != QColor("white") else MANGO, estilo.alfa(estilo.TINTA, 120), 2)
        p.restore()
    ab = 7 * on
    p.setPen(QPen(QColor(c), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(c))
    p.drawPolygon(QPolygonF([QPointF(12 - ab, 42 + 14 * on), QPointF(88 + ab, 42 + 14 * on), QPointF(86, 86), QPointF(14, 86)]))
    k = salta(_lim(on * 2 - 1))
    if k > 0:
        p.save()
        _crecer(p, k, 74, 70)
        _lleno(p, estilo.TINTA)
        p.drawEllipse(QPointF(74, 70), 15, 15)
        _linea(p, MANGO, 5.5)
        p.drawPolyline([QPointF(67.5, 70.5), QPointF(72, 75), QPointF(80.5, 65.5)])
        p.restore()


def _nitida(p, c, t, v, d):
    """Una foto hecha de cuadritos: con más calidad, más chicos (n: cuántos por lado)."""
    _crecer(p, 0.6 + 0.4 * salta(t))
    _girar(p, -4 + 4 * v)
    r = QRectF(9, 12, 82, 76)
    _lleno(p, c)
    p.drawRoundedRect(r, 13, 13)
    adentro = r.adjusted(7, 7, -7, -7)
    pm = _mosaico(max(3, round(d.get("n", 12))), min(1000, math.ceil(p.deviceTransform().m11() * adentro.width() / 40) * 40 or 40))
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(adentro, pm, QRectF(pm.rect()))


@lru_cache(maxsize=48)
def _mosaico(n, ancho):
    """La foto en cuadritos, de ese ancho en píxeles (son cientos: se pintan una vez, no en cada cuadro)."""
    adentro = QRectF(0, 0, 68, 62)
    pm = QPixmap(ancho, round(ancho * 62 / 68))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(ancho / 68, ancho / 68)
    lado = adentro.width() / n
    filas = math.ceil(adentro.height() / lado)
    camino = QPainterPath()
    camino.addRoundedRect(adentro, 7, 7)
    p.setClipPath(camino)
    p.fillRect(adentro, QColor("#BFD3FF"))
    p.setRenderHint(QPainter.Antialiasing, False)
    for i in range(n):
        for j in range(filas):
            x, y = (i + 0.5) / n * 100, (j + 0.5) / filas * 100
            if math.hypot(x - 30, y - 32) < 15:
                color = MANGO
            elif y > 100 - 58 * max(0.0, 1 - abs(x - 68) / 48):
                color = estilo.OTRO
            elif y > 100 - 40 * max(0.0, 1 - abs(x - 26) / 44):
                color = "#6F83D6"
            else:
                continue
            p.fillRect(QRectF(adentro.left() + i * lado, adentro.top() + j * lado, lado + 0.3, lado + 0.3), QColor(color))
    p.end()
    return pm


def _pelota(p, c, t, v, d):
    """Una pelota que bota de izquierda a derecha (fase: por dónde va, de 0 a 1; on: de 0, quieta, a 1)."""
    on, fase = d.get("on", 1.0), d.get("fase", 0.62)
    _lleno(p, _suave(c, 90))
    p.drawRoundedRect(QRectF(4, 88, 92, 6), 3, 3)

    def donde(f):
        f = _lim(f) * 3
        i = min(2, int(f))
        u = f - i
        return QPointF(14 + 72 * f / 3, 76 - (56, 36, 20)[i] * 4 * u * (1 - u) * on * (0.9 if i == 0 else 1)), min(u, 1 - u)
    if on > 0:
        for i in range(12):                       # por dónde pasó
            f = fase - (i + 1) * 0.045
            if f > 0:
                q, _ = donde(f)
                _lleno(p, _suave(c, round(120 * on * (1 - i / 12))))
                p.drawEllipse(q, 3.4 - i * 0.18, 3.4 - i * 0.18)
    q, suelo = donde(fase if on > 0 else 0.5)
    if on < 1:
        q = QPointF(q.x() * on + 50 * (1 - on), q.y() * on + 76 * (1 - on))
    achata = max(0.0, 1 - suelo * 9) * 0.26 * on * _lim(t)
    p.translate(q.x(), q.y() + 12 * achata)
    p.scale((1 + achata) * salta(t), (1 - achata) * max(0.01, salta(t)))
    _lleno(p, estilo.mezclar(c, MANGO, on))
    p.drawEllipse(QPointF(0, 0), 12, 12)


def _sol(p, c, t, v, d):
    _girar(p, 45 * v)
    _lleno(p, MANGO)
    p.drawEllipse(QPointF(50, 50), 22, 22)
    _linea(p, MANGO, 8)
    for i in range(8):
        a = math.radians(i * 45)
        p.drawLine(QPointF(50 + 34 * math.cos(a), 50 + 34 * math.sin(a)),
                   QPointF(50 + (42 + 4 * v) * math.cos(a), 50 + (42 + 4 * v) * math.sin(a)))


def _luna(p, c, t, v, d):
    _girar(p, -14 * v)
    f = QPainterPath()
    f.addEllipse(QPointF(46, 52), 36, 36)
    g = QPainterPath()
    g.addEllipse(QPointF(62, 40), 32, 32)
    _lleno(p, c)
    p.drawPath(f.subtracted(g))
    _lleno(p, MANGO)
    p.drawEllipse(QPointF(68, 34), 5 + 2 * v, 5 + 2 * v)
    p.drawEllipse(QPointF(84, 56), 3.2 + 1.5 * v, 3.2 + 1.5 * v)


def _mitad(p, c, t, v, d):
    """El del sistema: mitad día, mitad noche."""
    _girar(p, 180 * v)
    _linea(p, c, 7)
    p.drawEllipse(QPointF(50, 50), 36, 36)
    _lleno(p, c)
    f = QPainterPath(QPointF(50, 14))
    f.arcTo(QRectF(14, 14, 72, 72), 90, 180)
    f.closeSubpath()
    p.drawPath(f)


def _enlace(p, c, t, v, d):
    """Dos agendas unidas: lo de una pasa a la otra (fase: el punto que viaja; on: de 0, separadas, a 1)."""
    on, fase = d.get("on", 1.0) * _lim(t), d.get("fase", 0.25)
    lejos = 7 * (1 - on)
    for x, color, giro in ((4 - lejos, c, -9), (62 + lejos, MANGO, 9)):
        p.save()
        _girar(p, giro * (1 - on), x + 17, 55)
        _lleno(p, color if on > 0.5 or x < 30 else _suave(c, 120))
        p.drawRoundedRect(QRectF(x, 28, 34, 54), 8, 8)
        _lleno(p, estilo.alfa(estilo.TINTA, 110))
        p.drawRoundedRect(QRectF(x + 7, 37, 13, 5), 2.5, 2.5)
        p.drawRoundedRect(QRectF(x + 7, 70, 20, 5), 2.5, 2.5)
        p.restore()
    if on > 0:
        f = QPainterPath(QPointF(21, 24))
        f.cubicTo(34, 2, 66, 2, 79, 24)
        lapiz = QPen(_suave(c, round(170 * on)), 4.5, Qt.CustomDashLine, Qt.RoundCap)
        lapiz.setDashPattern([0.1, 2.3])
        p.setPen(lapiz)
        p.setBrush(Qt.NoBrush)
        p.drawPath(f)
        ida = 1 - abs(1 - 2 * fase)
        _lleno(p, c)
        p.drawEllipse(f.pointAtPercent(_lim(ida)), 7 * on, 7 * on)


def _copias(p, c, t, v, d):
    """Hojas iguales, una detrás de otra (on: de 0, una sola, a 1)."""
    on = d.get("on", 1.0) * salta(t)
    abre = on * (1 + 0.45 * v)
    for i in (2, 1):
        p.save()
        _girar(p, 11 * i * abre, 40, 92)
        p.setOpacity(p.opacity() * min(1.0, max(0.0, d.get("on", 1.0))))
        _hoja(p, QRectF(18, 16, 48, 66), estilo.mezclar(c, estilo.TINTA, 0.17 * i), QColor(0, 0, 0, 0))
        p.restore()
    _hoja(p, QRectF(18, 16, 48, 66), c, estilo.alfa(estilo.TINTA, 110), 4)
    k = salta(_lim(on * 1.6 - 0.6))
    if k > 0:
        _crecer(p, k, 66, 78)
        _lleno(p, MANGO)
        p.drawEllipse(QPointF(66, 78), 15, 15)
        _linea(p, estilo.TINTA, 5.5)
        p.drawPolyline([QPointF(59.5, 78.5), QPointF(64, 83), QPointF(72.5, 73.5)])


def _pasar(p, c, t, v, d):
    """Dos flechas en círculo: pasar todo otra vez."""
    _girar(p, 180 * v)
    _linea(p, c, 10)
    for giro in (0, 180):
        p.save()
        _girar(p, giro)
        p.drawArc(QRectF(16, 16, 68, 68), 25 * 16, 125 * 16)
        p.drawPolyline([QPointF(84, 12), QPointF(82, 35), QPointF(60, 32)])
        p.restore()


TODOS = {k[1:]: f for k, f in list(globals().items()) if k in (
    "_boda", "_xv", "_fiesta", "_dia", "_lugar", "_paquete", "_pago", "_telefono", "_captura", "_whatsapp", "_carpeta",
    "_lapiz", "_basura", "_copiar", "_ojo", "_lupa", "_mas", "_x", "_volver", "_hecho", "_deshacer", "_aviso", "_destello",
    "_agenda", "_ajustes", "_viene", "_tarde", "_todos", "_guardar", "_terminar", "_nitida", "_pelota", "_sol", "_luna",
    "_mitad", "_enlace", "_copias", "_pasar")}
TODOS["paquetes"] = _paquete


def dibujar(p, nombre, r, color, t=1.0, v=0.0, **datos):
    lado = min(r.width(), r.height())
    if lado <= 0:
        return
    p.save()
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.translate(r.center())
    p.scale(lado / 100, lado / 100)
    p.translate(-50, -50)
    TODOS[nombre](p, QColor(color), t, v, datos)
    p.restore()


def dibujar_suave(p, nombre, r, color, opacidad, t=1.0, v=0.0, **datos):
    """Como dibujar(), a medio aparecer: se pinta entero aparte, para que no se vean los cruces de sus partes."""
    if opacidad >= 1:
        return dibujar(p, nombre, r, color, t, v, **datos)
    dpr, m = p.device().devicePixelRatioF(), r.width() * 0.2
    pm = QPixmap(math.ceil((r.width() + 2 * m) * dpr), math.ceil((r.height() + 2 * m) * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    dibujar(q, nombre, QRectF(m, m, r.width(), r.height()), color, t, v, **datos)
    q.end()
    p.save()
    p.setOpacity(p.opacity() * max(0.0, opacidad))
    p.drawPixmap(QPointF(r.left() - m, r.top() - m), pm)
    p.restore()


@lru_cache(maxsize=64)
def _cifra(texto, px, peso, espacio, color, dpr):
    """Una cifra (o una coma) ya dibujada, para los números que ruedan: (imagen, cuánto avanza)."""
    f = estilo.letra(px, peso, espacio)
    m = QFontMetricsF(f)
    pm = QPixmap(math.ceil((m.horizontalAdvance(texto) + px * 0.2) * dpr), math.ceil(px * 1.24 * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QPointF(px * 0.06, px * 0.98), texto)
    p.end()
    return pm, m.horizontalAdvance(texto)


def rodar(p, punto, valor, px, color, dpr, peso=600, espacio=-0.028):
    """Un monto que cambia como un cuentakilómetros: cada cifra rueda, y arrastra a la de su izquierda al pasar de 9 a 0 (ni un poco
    antes: de 140,000 a 139,300 se leería «149,…»). punto: dónde empieza su línea de base. valor puede ir a medio camino entre
    dos enteros."""
    valor = max(0.0, valor)
    x, base = punto.x(), punto.y()
    color = QColor(color).name()

    def pieza(texto):
        return _cifra(texto, round(px), peso, espacio, color, dpr)
    pm, avance = pieza("Q")
    p.drawPixmap(QPointF(x - px * 0.06, base - px * 0.98), pm)
    x += avance
    cifras = len(str(int(valor)))
    ruedan = [valor % 1]                      # cuánto lleva rodado cada una hacia la que sigue
    for i in range(1, cifras):
        ruedan.append(ruedan[-1] if int(valor // 10 ** (i - 1)) % 10 == 9 else 0.0)
    p.save()
    p.setClipRect(QRectF(x - px * 0.1, base - px * 0.8, px * 9, px * 1.0))
    for i in range(cifras - 1, -1, -1):
        d, pasa = int(valor // 10 ** i) % 10, ruedan[i]
        a, wa = pieza(str(d))
        b, wb = pieza(str((d + 1) % 10))
        p.drawPixmap(QPointF(x - px * 0.06, base - px * 0.98 - pasa * px), a)
        if pasa > 0:
            p.drawPixmap(QPointF(x - px * 0.06, base - px * 0.98 + (1 - pasa) * px), b)
        x += wa + (wb - wa) * pasa
        if i and i % 3 == 0:
            c, wc = pieza(",")
            p.restore()
            p.drawPixmap(QPointF(x - px * 0.06, base - px * 0.98), c)
            x += wc
            p.save()
            p.setClipRect(QRectF(x - px * 0.1, base - px * 0.8, px * 9, px * 1.0))
    p.restore()


@lru_cache(maxsize=4)
def silueta(nombre, giro=-12):
    """El contorno del dibujo de un evento, en un cuadro de 100 × 100."""
    def raya(f, ancho):
        s = QPainterPathStroker()
        s.setWidth(ancho)
        s.setCapStyle(Qt.RoundCap)
        s.setJoinStyle(Qt.RoundJoin)
        return s.createStroke(f)

    def con(hacer, *datos):
        f = QPainterPath()
        getattr(f, hacer)(*datos)
        return f
    if nombre == "boda":
        partes = [raya(con("addEllipse", QPointF(x, 60), 23, 23), 9) for x in (34, 66)]
        partes.append(con("addPolygon", QPolygonF([QPointF(66 + x, 27 + y) for x, y in ((-13, -7), (-6, -14), (6, -14), (13, -7), (0, 10), (-13, -7))])))
    elif nombre == "xv":
        f = con("addPolygon", QPolygonF([QPointF(x, y) for x, y in ((17, 74), (11, 34), (32, 53), (50, 24), (68, 53), (89, 34), (83, 74), (17, 74))]))
        partes = [f, raya(f, 7), con("addRoundedRect", QRectF(15, 82, 70, 9), 4.5, 4.5)]
        partes += [con("addEllipse", QPointF(x, y), r, r) for x, y, r in ((11, 29, 6.5), (50, 18, 8), (89, 29, 6.5))]
    else:
        f = con("addPolygon", QPolygonF([QPointF(50 + r * math.cos(a), 52 + r * math.sin(a)) for r, a in (
            (43 if i % 2 == 0 else 20, math.radians(-90 + i * 36)) for i in range(11))]))
        partes = [f, raya(f, 7)]
    todo = partes[0]
    for f in partes[1:]:
        todo = todo.united(f)
    t = QTransform()
    t.translate(50, 50)
    t.rotate(giro)
    t.scale(0.82, 0.82)
    t.translate(-50, -50)
    return t.map(todo)


def marca(p, nombre, r, opacidad):
    """El dibujo enorme y casi transparente del fondo. Es un solo trazo relleno: una imagen así de grande, medio transparente,
    tarda varias veces más en ponerse."""
    color = QColor("white")
    color.setAlphaF(max(0.0, min(1.0, opacidad)))
    p.save()
    p.translate(r.topLeft())
    p.scale(r.width() / 100, r.height() / 100)
    p.fillPath(silueta(nombre), color)
    p.restore()


def del_evento(evento):
    """El dibujo de cada tipo de evento."""
    e = (evento or "").lower()
    return "xv" if "xv" in e or "quince" in e else "boda" if "boda" in e else "fiesta"


class Dibujo(QWidget):
    """Un dibujo suelto o al principio de un renglón de la frase. Salta cuando cambia y responde al señalarlo."""
    clicked = Signal()
    cambio_ancho = Signal()
    aparece = 1.0
    SIN_AIRE = True             # en la frase va pegado al borde, sin el margen de lo que se escribe

    def __init__(self, nombre, tocable=False, color="white", parent=None, **datos):
        super().__init__(parent)
        self.nombre, self.datos, self.tinta, self.tocable = nombre, datos, QColor(color), tocable
        self.t, self.v, self.px, self.color = 1.0, 0.0, 40, QColor(estilo.BODA)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not tocable)
        if tocable:
            self.setCursor(Qt.PointingHandCursor)

    def poner(self, nombre=None, saltar=True, **datos):
        nuevo = nombre or self.nombre
        if nuevo == self.nombre and all(self.datos.get(k) is x or self.datos.get(k) == x for k, x in datos.items()):
            return
        self.nombre = nuevo
        self.datos.update(datos)
        if saltar:
            self.saltar()
        else:
            self.update()

    def saltar(self, ms=620, espera=0, desde=0.0):
        """espera: ms antes de empezar (para que varios salten uno tras otro). desde: por dónde va ya (si llegó volando)."""
        def paso(x):
            self.t = max(desde, x)
            self.update()
        if self.isVisible():
            estilo.animar(self, "_ani_t", desde or -espera / ms, 1.0, round(ms * (1 - desde)) + (0 if desde else espera), paso, QEasingCurve.Linear)
        else:
            paso(1.0)

    def _paso_v(self, x):
        self.v = x
        self.update()

    def enterEvent(self, e):
        if self.tocable:
            estilo.animar(self, "_ani_v", self.v, 1.0, 220, self._paso_v)

    def leaveEvent(self, e):
        if self.tocable:
            estilo.animar(self, "_ani_v", self.v, 0.0, 260, self._paso_v)

    def gesto(self):
        """El mismo movimiento de cuando se señala, solo."""
        if not self.underMouse() or not self.tocable:
            gesto(self, "_ani_v", self._paso_v)

    def mouseReleaseEvent(self, e):
        if self.tocable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    # (lo que pide la frase)
    def poner_color(self, color):
        self.color = QColor(color)
        self.update()

    def escalar(self, px):
        self.px = px

    def medida(self):
        return math.ceil(self.px * 1.26)

    def marcar_error(self, si=True):
        if si:
            self.saltar()

    def cuadro(self):
        """Dónde se dibuja, desde su esquina."""
        lado = min(self.width(), self.height() * 0.92)
        return QRectF(0, (self.height() - lado) / 2, lado, lado)

    def paintEvent(self, e):
        p = QPainter(self)
        r = self.cuadro()
        dibujar_suave(p, self.nombre, r, self.tinta, self.aparece, self.t, self.v, fondo=self.color, **self.datos)
        p.end()


class Medidor(QWidget):
    """Una barra con lo pagado (mango), lo que se paga ahora (rayado que avanza) y lo que falta, que se dice en grande."""
    cambio_ancho = Signal()
    clicked = Signal()
    aparece = 1.0
    SIN_AIRE = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self.total, self.pagado, self.ahora = 1.0, 0.0, 0.0
        self._v = [0.0, 0.0, 0.0]            # lo que se ve: proporción pagada, proporción de ahora y lo que falta (Q)
        self.px, self.ancho, self.color, self.fase = 40, 400, QColor(estilo.BODA), 0.0
        self._luz = 1.0                      # la luz que recorre lo pagado
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def poner(self, total, pagado, ahora=0, animar=True):
        self.total, self.pagado, self.ahora = max(1.0, total), pagado, ahora
        meta = [_lim(pagado / self.total) if total > 0 else 1.0, _lim(ahora / self.total), max(total - pagado, 0.0)]
        de = list(self._v)

        def paso(t):
            self._v = [a + (b - a) * t for a, b in zip(de, meta)]
            self.fase = t
            self.update()
        if animar and self.isVisible() and meta != de:
            estilo.animar(self, "_ani", 0.0, 1.0, 460, paso, QEasingCurve.OutCubic)
        else:
            ani = getattr(self, "_ani", None)
            if ani is not None:
                ani.stop()
            paso(1.0)

    def entrar(self):
        """Se llena desde cero (al abrir el día)."""
        meta, self._v = self._v, [0.0, 0.0, self._v[2]]
        de = list(self._v)

        def paso(t):
            self._v = [a + (b - a) * t for a, b in zip(de, meta)]
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 760, paso, QEasingCurve.OutCubic)

    def gesto(self):
        """Las rayas corren y una luz recorre lo ya pagado."""
        def paso(t):
            self._luz = t
            self.fase = t * 2 if self._v[1] > 0 else self.fase
            self.update()
        estilo.animar(self, "_ani_luz", 0.0, 1.0, 1300, paso, QEasingCurve.InOutSine)

    def sumar(self):
        """Lo de ahora (las rayas) crece desde lo ya pagado; si no hay, una luz recorre la barra."""
        pagado, ahora, falta = self._v
        if ahora <= 0:
            return self.gesto()

        def paso(t):
            self._v, self.fase = [pagado, ahora * t, falta], t
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 620, paso, QEasingCurve.OutQuart)

    def poner_color(self, color):
        self.color = QColor(color)
        self.update()

    def escalar(self, px):
        self.px = px

    def llenar(self, ancho):
        self.ancho = ancho

    def medida(self):
        return math.floor(self.ancho)

    def marcar_error(self, si=True):
        pass

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.aparece)
        falta = math.ceil(self._v[2] - 0.001)
        p.setFont(estilo.letra(self.px, 600))
        texto, lado = f"Q{falta:,}", self.px * 0.95
        barra, punto, _ = self.plano(falta)
        h = barra.height()
        r = h / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 58))
        p.drawRoundedRect(barra, r, r)
        f = QPainterPath()
        f.addRoundedRect(barra, r, r)
        p.save()
        p.setClipPath(f, Qt.IntersectClip)
        a, b = barra.width() * self._v[0], barra.width() * self._v[1]
        if b > 0.5:                          # lo de ahora: rayas que corren mientras se escribe
            tramo = QRectF(barra.left(), barra.top(), max(a + b, h), h)
            p.setBrush(estilo.mezclar(MANGO, self.color, 0.42))
            p.drawRoundedRect(tramo, r, r)
            t2 = QPainterPath()
            t2.addRoundedRect(tramo, r, r)
            p.setClipPath(t2, Qt.IntersectClip)
            p.setBrush(estilo.mezclar(MANGO, self.color, 0.2))
            paso = h * 1.1
            x = barra.left() - paso * 2 + (self.fase * paso * 2) % (paso * 2)
            while x < tramo.right() + h:
                p.drawPolygon(QPolygonF([QPointF(x, barra.bottom()), QPointF(x + h, barra.top()),
                                         QPointF(x + h + paso, barra.top()), QPointF(x + paso, barra.bottom())]))
                x += paso * 2
        if a > 0.5:
            p.setBrush(QColor(MANGO))
            p.drawRoundedRect(QRectF(barra.left(), barra.top(), max(a, h), h), r, r)
            if 0 < self._luz < 1:
                x = barra.left() - h * 2 + (a + h * 2) * self._luz
                p.setClipRect(QRectF(barra.left(), barra.top(), a, h), Qt.IntersectClip)
                p.setBrush(QColor(255, 255, 255, 130))
                p.drawPolygon(QPolygonF([QPointF(x, barra.bottom()), QPointF(x + h, barra.top()),
                                         QPointF(x + h * 1.8, barra.top()), QPointF(x + h * 0.8, barra.bottom())]))
        p.restore()
        if falta <= 0:
            dibujar(p, "hecho", QRectF(punto.x(), (self.height() - lado) / 2, lado, lado), "white", self.fase)
        else:
            p.setPen(QColor("white"))
            p.drawText(punto, texto)
        p.end()

    def plano(self, falta):
        """(la barra, el punto donde empieza la cantidad, el cuadro de la palomita)."""
        m = QFontMetricsF(estilo.letra(self.px, 600))
        lado = self.px * 0.95
        fin = lado if falta <= 0 else m.horizontalAdvance(f"Q{falta:,}")
        W, H, h = max(self.width(), 1), self.height(), self.px * 0.56
        return (QRectF(0, (H - h) / 2, max(h * 2, W - fin - self.px * 0.45), h),
                QPointF(W - fin, (H - m.height()) / 2 + m.ascent()), QRectF(W - fin, (H - lado) / 2, lado, lado))


def mini(img, lado=220):
    """Una imagen chica para el dibujo de la captura."""
    return img.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not img.isNull() else img


