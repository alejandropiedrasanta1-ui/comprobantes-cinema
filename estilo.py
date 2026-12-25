"""Sistema de diseño «Cita» (diciembre de 2026): colores, letras, superficies, píldoras e íconos comunes.
Cada evento tiene su color (verde: boda · rosa: XV años · añil: los demás) y lo que toca hacer es mango.
Todo se pinta en paintEvent leyendo el tema actual, así cambia al instante con Claro/Oscuro."""
import math
import time
from functools import lru_cache
from pathlib import Path


from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QWidget
from qfluentwidgets import FluentIcon as FIF, isDarkTheme

import rutas

BODA = "#0B7A63"             # verde: bodas (y el color de acción de las pantallas claras)
XV = "#C81F66"               # rosa: XV años
OTRO = "#34479E"             # añil: conferencias, fiestas y demás eventos
MANGO = "#FFC93D"            # lo que toca hacer y lo ya pagado
TINTA = "#1B2140"            # texto y títulos
ACENTO = BODA
ROJO = "#D3262B"             # solo errores y borrar
VERDE = "#12A05C"
RADIO = 22

_OSCURO = dict(fondo="#12162C", panel="#12162C", sup="#1C2242", sup2="#232A50", sup3="#2D3663",
               borde=(255, 255, 255, 22), borde2=(255, 255, 255, 54), texto="#FFFFFF", texto2="#BCC3E0",
               texto3="#98A1C6", punto=(255, 255, 255, 14))
_CLARO = dict(fondo="#FFFFFF", panel="#FFFFFF", sup="#F1F4FB", sup2="#E7ECF8", sup3="#DBE3F4",
              borde=(27, 33, 64, 20), borde2=(27, 33, 64, 60), texto=TINTA, texto2="#525A7C",
              texto3="#656D8E", punto=(0, 0, 0, 18))

# ================= Letras =================
# Clash Display para lo grande y Poppins para lo chico. Van dentro del programa (recursos/fuentes): no hay que
# instalarlas. Segoe UI queda de respaldo por si alguien escribe un signo que no traen.
LETRA, LETRA_CHICA = "Clash Display Variable", "Poppins"
_ARCHIVOS_LETRA = ("ClashDisplay-Variable.ttf", "Poppins-Regular.ttf", "Poppins-Medium.ttf", "Poppins-SemiBold.ttf")
_letras_listas = False


def cargar_letras():
    """Una vez, después de crear la aplicación y antes de armar las pantallas."""
    global _letras_listas
    if not _letras_listas:
        for archivo in _ARCHIVOS_LETRA:
            QFontDatabase.addApplicationFont(str(rutas.recurso(f"recursos/fuentes/{archivo}")))
        _letras_listas = True


@lru_cache(maxsize=4096)       # (armar una letra cuesta casi como pintarla, y en cada cuadro se piden las mismas)
def _fuente(familia, px, peso, espacio):
    f = QFont([familia, "Segoe UI"])
    f.setPixelSize(max(8, round(px)))
    f.setWeight(QFont.Weight(peso))
    if espacio:
        f.setLetterSpacing(QFont.AbsoluteSpacing, espacio * px)
    return f


def letra(px, peso=500, espacio=-0.011):
    """Clash Display: títulos, frases y montos. espacio: separación entre letras, en proporción del tamaño."""
    return _fuente(LETRA, px, peso, espacio)


def chica(px, peso=500):
    """Poppins: textos cortos de apoyo."""
    return _fuente(LETRA_CHICA, px, peso, 0)


@lru_cache(maxsize=2048)
def que_quepa(texto, px, ancho, peso=600, espacio=-0.011, minimo=12):
    """El tamaño de letra (px o menos) con el que ese texto cabe en ese ancho."""
    while px > minimo and QFontMetricsF(letra(px, peso, espacio)).horizontalAdvance(texto) > ancho:
        px -= 1
    return px


def color_evento(evento):
    e = (evento or "").lower()
    if "xv" in e or "quince" in e:
        return XV
    return BODA if "boda" in e else OTRO


def c(nombre):
    """Color del tema actual (fondo, panel, sup, sup2, sup3, borde, borde2, texto, texto2, texto3, punto)."""
    v = (_OSCURO if isDarkTheme() else _CLARO)[nombre]
    return QColor(*v) if isinstance(v, tuple) else QColor(v)


def alfa(color, a):
    col = QColor(color)
    col.setAlpha(a)
    return col


def tinta(color):
    """Color de un texto de estado (verde, ámbar, azul…): en el tema claro, más oscuro para que se lea
    (contraste ≥ 4.5:1 sobre blanco); en el oscuro, más claro."""
    col = QColor(color)
    return col.lighter(150) if isDarkTheme() else col.darker(135)


def mezclar(a, b, t):
    """Color intermedio entre a y b (t de 0 a 1), incluida la transparencia."""
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t), round(a.alpha() + (b.alpha() - a.alpha()) * t))


# ================= Movimiento =================
SUAVE = QEasingCurve(QEasingCurve.BezierSpline)       # sale con decisión y frena largo: para lo que cruza la pantalla
SUAVE.addCubicBezierSegment(QPointF(0.3, 0.0), QPointF(0.0, 1.0), QPointF(1.0, 1.0))
_turno = 0.0


def reservar(ms):
    """Durante estos ms algo grande se mueve: lo pesado (dibujar el comprobante) espera, para que no se trabe."""
    global _turno
    if ANIMAR:
        _turno = max(_turno, time.monotonic() + ms / 1000)


def falta_turno():
    """Cuántos ms faltan para que termine ese movimiento (0: ya)."""
    return max(0, math.ceil((_turno - time.monotonic()) * 1000))


# Animaciones cortas (150-400 ms) con salida suave: dan vida sin hacer esperar. Se pueden apagar en Ajustes.
ANIMAR = True


class _Animacion(QVariantAnimation):
    """Una animación de animar() que se reutiliza: cada llamada la reapunta (valores, duración y a quién
    avisar) en vez de crear otra, que quedaba colgada del widget para siempre (una por cada paso del mouse)."""

    def __init__(self, dueno):
        super().__init__(dueno)
        self.al_cambiar = self.al_terminar = None
        self.valueChanged.connect(self._cambio)
        self.finished.connect(self._fin)

    def _cambio(self, v):
        if self.al_cambiar is not None:
            self.al_cambiar(v)

    def _fin(self):
        if self.al_terminar is not None:
            self.al_terminar()


def animar(dueno, nombre, inicio, fin, ms, al_cambiar, curva=QEasingCurve.OutCubic, al_terminar=None):
    """Anima un número de inicio a fin y llama al_cambiar(valor) en cada cuadro. La animación vive en
    dueno.<nombre> (una por widget y nombre: la nueva reemplaza a la anterior, que se detiene). Sin
    animaciones, salta directo al final."""
    ani = getattr(dueno, nombre, None)
    if ani is not None:
        ani.stop()      # (antes de cambiar a quién avisa: si se detiene justo al final, avisa a la anterior)
    if not ANIMAR or ms <= 0:
        al_cambiar(fin)
        if al_terminar:
            al_terminar()
        return None
    if not isinstance(ani, _Animacion):
        ani = _Animacion(dueno)
        setattr(dueno, nombre, ani)
    ani.blockSignals(True)          # reapuntarla no debe llamar a nadie con los valores de la vez anterior
    ani.setDuration(ms)
    ani.setEasingCurve(curva)
    ani.setStartValue(float(inicio))
    ani.setEndValue(float(fin))
    ani.setCurrentTime(0)
    ani.blockSignals(False)
    ani.al_cambiar, ani.al_terminar = al_cambiar, al_terminar
    ani.start()
    return ani


def salto(t):
    """Pequeño «pop»: 0 → sube a ~1.08 → 1 (para marcar un cambio de estado)."""
    return 1 + 0.08 * math.sin(math.pi * max(0.0, min(1.0, t)))


# ================= Copiar lo ya dibujado =================
def calcar(p, x, y, pm):
    """Pone una imagen ya dibujada justo sobre los píxeles de la pantalla. Con Windows al 125 o 150 %, drawPixmap() la vuelve a
    escalar aunque ya venga del tamaño exacto: tarda el doble (siete veces más si va medio transparente) y a veces repite o se
    salta una fila de puntos."""
    d, w, h = pm.devicePixelRatio(), pm.width(), pm.height()
    p.scale(1 / d, 1 / d)
    (p.drawImage if isinstance(pm, QImage) else p.drawPixmap)(QRectF(round(x * d), round(y * d), w, h), pm, QRectF(0, 0, w, h))
    p.scale(d, d)


def calcar_trozo(p, r, pm, dx=0.0, dy=0.0):
    """Como calcar(), solo la parte que cae en r. La esquina de la imagen va en (dx, dy)."""
    d = pm.devicePixelRatio()
    ox, oy = round(dx * d), round(dy * d)
    x0, y0 = max(ox, math.floor(r.left() * d)), max(oy, math.floor(r.top() * d))
    x1, y1 = min(ox + pm.width(), math.ceil(r.right() * d)), min(oy + pm.height(), math.ceil(r.bottom() * d))
    if x1 <= x0 or y1 <= y0:
        return
    p.scale(1 / d, 1 / d)
    (p.drawImage if isinstance(pm, QImage) else p.drawPixmap)(QRectF(x0, y0, x1 - x0, y1 - y0), pm, QRectF(x0 - ox, y0 - oy, x1 - x0, y1 - y0))
    p.scale(d, d)


def calcar_redondo(p, r, radio, pm, dx, dy):
    """calcar_trozo() sin salirse de las esquinas redondas de r (por franjas: mucho más barato que recortar con un trazo). Se queda
    un punto adentro de la orilla: lo que falta es del color que ya esté debajo."""
    n, d = 6, pm.devicePixelRatio()
    r = QRectF(QPointF(math.ceil(r.left() * d) / d + 1 / d, math.ceil(r.top() * d) / d + 1 / d),
               QPointF(math.floor(r.right() * d) / d - 1 / d, math.floor(r.bottom() * d) / d - 1 / d))
    if r.width() <= 0 or r.height() <= 0:
        return
    radio = min(radio, r.width() / 2, r.height() / 2)
    x, y0, w, y1 = r.x(), r.top(), r.width(), r.bottom()
    antes = 0.0
    for i in range(n) if radio >= 2 else ():
        ahora = round(radio * (i + 1) / n * d) / d
        mete = math.ceil((radio - math.sqrt(max(0.0, radio * radio - (radio - antes) ** 2))) * d) / d      # (lo más que se mete esa franja)
        calcar_trozo(p, QRectF(x + mete, y0 + antes, w - 2 * mete, ahora - antes), pm, dx, dy)
        calcar_trozo(p, QRectF(x + mete, y1 - ahora, w - 2 * mete, ahora - antes), pm, dx, dy)
        antes = ahora
    calcar_trozo(p, QRectF(x, y0 + antes, w, y1 - y0 - 2 * antes), pm, dx, dy)


# ================= Íconos =================
# Íconos de línea blancos (recursos/iconos/*.png, hechos con Higgsfield); se tiñen al color que haga falta.
_CARPETA_ICONOS = "recursos/iconos"
_cache_iconos = {}
RESPALDO = {"camara": FIF.CAMERA, "video": FIF.VIDEO, "corona": FIF.CERTIFICATE, "diamante": FIF.CERTIFICATE,
            "recibo": FIF.DOCUMENT, "calendario": FIF.CALENDAR, "carpeta": FIF.FOLDER, "personas": FIF.PEOPLE,
            "ajustes": FIF.SETTING, "album": FIF.ALBUM, "galeria": FIF.PHOTO, "usb": FIF.SAVE,
            "video_largo": FIF.MOVIE, "video_fotos": FIF.MOVIE, "dron": FIF.AIRPLANE, "buzon": FIF.MICROPHONE,
            "enmarcada": FIF.PHOTO, "cabina360": FIF.SYNC, "chispa": FIF.BRIGHTNESS, "cobertura": FIF.HEART}


def pixmap_icono(nombre, color, tam=20, dpr=2.0):
    """El ícono de línea teñido de un color, del tamaño pedido (en px lógicos)."""
    clave = (nombre, QColor(color).name(QColor.HexArgb), tam, dpr)
    if clave in _cache_iconos:
        return _cache_iconos[clave]
    archivo = Path(rutas.recurso(f"{_CARPETA_ICONOS}/{nombre}.png"))
    lado = int(tam * dpr)
    pm = QPixmap(lado, lado)
    pm.fill(Qt.transparent)
    if archivo.exists():
        base = QPixmap(str(archivo)).scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap((lado - base.width()) // 2, (lado - base.height()) // 2, base)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor(color))
        p.end()
    else:
        respaldo = RESPALDO.get(nombre, FIF.INFO)
        p = QPainter(pm)
        respaldo.render(p, QRectF(0, 0, lado, lado), fill=QColor(color).name())
        p.end()
    pm.setDevicePixelRatio(dpr)
    _cache_iconos[clave] = pm
    return pm


def icono(nombre, color=None, tam=20):
    """QIcon de línea para botones (color por defecto: el del texto del tema)."""
    return QIcon(pixmap_icono(nombre, color or c("texto"), tam))


# ================= Superficies =================
class Tarjeta(QFrame):
    """Superficie redondeada con borde fino. Opcional: franja de color arriba (acento), anillo de
    selección, y clic (cursor de mano + señal clicked). Al pasar el mouse se ilumina y el anillo
    de selección aparece con un fundido suave (animados)."""
    clicked = Signal()

    def __init__(self, parent=None, acento=None, clicable=False, nivel=1, radio=RADIO):
        super().__init__(parent)
        self.acento = QColor(acento) if acento else None
        self.seleccionada = False
        self.resaltada = False      # p. ej. el paquete más vendido: borde del color de acento
        self.clicable = clicable
        self.nivel = nivel          # 1 = superficie, 2 = un poco más clara
        self.radio = radio
        self._encima = False
        self._t_encima = 0.0        # 0 → 1 al pasar el mouse
        self._t_sel = 0.0           # 0 → 1 al quedar elegida
        self._t_res = 0.0           # 0 → 1 al resaltarse
        self.setAttribute(Qt.WA_StyledBackground, False)
        if clicable:
            self.setCursor(Qt.PointingHandCursor)

    def _poner_t(self, campo, v):
        setattr(self, campo, v)
        self.update()

    def marcar(self, si):
        if si == self.seleccionada and self._t_sel in (0.0, 1.0):
            return
        self.seleccionada = si
        animar(self, "_ani_sel", self._t_sel, 1.0 if si else 0.0, 260 if si else 180,
               lambda v: self._poner_t("_t_sel", v))

    def resaltar(self, si):
        if si == self.resaltada:
            return
        self.resaltada = si
        animar(self, "_ani_res", self._t_res, 1.0 if si else 0.0, 240, lambda v: self._poner_t("_t_res", v))

    def enterEvent(self, e):
        self._encima = True
        if self.clicable:
            animar(self, "_ani_encima", self._t_encima, 1.0, 140, lambda v: self._poner_t("_t_encima", v))
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._encima = False
        if self.clicable:
            animar(self, "_ani_encima", self._t_encima, 0.0, 220, lambda v: self._poner_t("_t_encima", v))
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if self.clicable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        base = c("sup2" if self.nivel == 2 else "sup")
        claro = c("sup3" if self.nivel == 2 else "sup2")
        # (si se fijó .resaltada directamente, sin animar, se dibuja tal cual)
        t_res = self._t_res if hasattr(self, "_ani_res") else (1.0 if self.resaltada else 0.0)
        fondo = mezclar(base, claro, self._t_encima * (1 - self._t_sel))
        if self._t_sel > 0:
            p.setPen(Qt.NoPen)
            for i, a in enumerate((10, 6, 3)):          # brillo suave alrededor
                p.setBrush(alfa(ACENTO, int(a * self._t_sel)))
                p.drawRoundedRect(r.adjusted(-2 - 2 * i, -2 - 2 * i, 2 + 2 * i, 2 + 2 * i),
                                  self.radio + 2 + 2 * i, self.radio + 2 + 2 * i)
        p.setPen(QPen(mezclar(c("borde"), c("borde2"), self._t_encima), 1))
        p.setBrush(fondo)
        p.drawRoundedRect(r, self.radio, self.radio)
        if self.acento:
            camino = QPainterPath()
            camino.addRoundedRect(r, self.radio, self.radio)
            p.setClipPath(camino)
            p.setPen(Qt.NoPen)
            p.setBrush(self.acento)
            p.drawRect(QRectF(r.left(), r.top(), r.width(), 3))
            p.setClipping(False)
        anillo = max(self._t_sel, t_res)
        if anillo > 0:
            color = QColor(ACENTO) if self._t_sel >= t_res else alfa(self.acento or QColor(ACENTO), 150)
            p.setPen(QPen(alfa(color, int(color.alpha() * anillo)), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(0.6, 0.6, -0.6, -0.6), self.radio, self.radio)
        p.end()


class Palomita(QWidget):
    """Marca de «incluido», dibujada (no el signo ✓: Segoe UI no lo trae; ver app.configurar_letra)."""

    def __init__(self, color=VERDE, parent=None):
        super().__init__(parent)
        self.color = color
        self.setFixedSize(12, 18)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(self.color), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(1.5, 9.6), QPointF(4.7, 12.8), QPointF(10.5, 5.6)])
        p.end()
