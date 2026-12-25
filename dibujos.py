"""Los dibujos de la interfaz: van en vez de palabras y se mueven.

  dibujar(p, nombre, r, color, t, v, **datos)   pinta uno dentro del rectángulo r
      t: entrada, de 0 a 1 (aparecer, saltar o llenarse)        v: de 0 a 1 mientras se señala
  Dibujo      un dibujo como widget (también dentro de la frase); con «clicked» si se toca
  Medidor     lo pagado, lo que se paga ahora y lo que falta, en una barra

Muchos dicen el dato: el calendario trae el día, las barras el paquete elegido, el anillo cuánto se ha pagado y
la captura es la foto misma. Todos se dibujan en un cuadro de 100 × 100."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QWidget

import estilo


def _lim(x):
    return max(0.0, min(1.0, x))


def salta(t):
    """De 0 a 1 pasándose un poquito, como algo que cae en su lugar."""
    t = _lim(t) - 1
    return 1 + 2.7 * t ** 3 + 1.7 * t * t


def frena(t):
    return 1 - (1 - _lim(t)) ** 4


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
    y = -46 * (1 - salta(t)) - 5 * v
    p.translate(0, y)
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
    p.translate(0, -60 * (1 - b) - 9 * v)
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


TODOS = {k[1:]: f for k, f in list(globals().items()) if k in (
    "_boda", "_xv", "_fiesta", "_dia", "_lugar", "_paquete", "_pago", "_telefono", "_captura", "_whatsapp", "_carpeta",
    "_lapiz", "_basura", "_copiar", "_ojo", "_lupa", "_mas", "_x", "_volver", "_hecho", "_deshacer", "_aviso", "_destello",
    "_agenda", "_ajustes", "_viene", "_tarde", "_todos")}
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

    def saltar(self, ms=620):
        def paso(x):
            self.t = x
            self.update()
        if self.isVisible():
            estilo.animar(self, "_ani_t", 0.0, 1.0, ms, paso, QEasingCurve.Linear)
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

    def paintEvent(self, e):
        p = QPainter(self)
        lado = min(self.width(), self.height() * 0.92)
        r = QRectF(0, (self.height() - lado) / 2, lado, lado)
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
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def poner(self, total, pagado, ahora=0, animar=True):
        self.total, self.pagado, self.ahora = max(1.0, total), pagado, ahora
        meta = [_lim(pagado / self.total), _lim(ahora / self.total), max(total - pagado, 0.0)]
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
        m = QFontMetricsF(p.font())
        texto = f"Q{falta:,}"
        lado = self.px * 0.95
        fin = lado if falta <= 0 else m.horizontalAdvance(texto)
        W, h = self.width(), self.px * 0.56
        barra = QRectF(0, (self.height() - h) / 2, max(h * 2, W - fin - self.px * 0.45), h)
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
        p.restore()
        x = W - fin
        if falta <= 0:
            dibujar(p, "hecho", QRectF(x, (self.height() - lado) / 2, lado, lado), "white", self.fase)
        else:
            p.setPen(QColor("white"))
            p.drawText(QPointF(x, (self.height() - m.height()) / 2 + m.ascent()), texto)
        p.end()


def mini(img, lado=220):
    """Una imagen chica para el dibujo de la captura."""
    return img.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not img.isNull() else img


