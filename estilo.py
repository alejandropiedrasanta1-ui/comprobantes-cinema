"""Sistema de diseño «Cita» (diciembre de 2026): colores, letras, superficies, píldoras e íconos comunes.
Cada evento tiene su color (verde: boda · rosa: XV años · añil: los demás) y lo que toca hacer es mango.
Todo se pinta en paintEvent leyendo el tema actual, así cambia al instante con Claro/Oscuro."""
import math
import time
from functools import lru_cache
from pathlib import Path


from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPainter, QPen, QPixmap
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
    al_cambiar(float(inicio))       # desde ya: si esperaba a su primer cuadro, un instante se veía todo como al final (un parpadeo)
    ani.start()
    return ani


# ================= Copiar lo ya dibujado =================
def sombra(p, r, radio, ancho, baja=0.0, fuerza=46):
    """Una sombra que se va perdiendo alrededor de r (por anillos: no hace falta desenfocar nada)."""
    n, r = max(3, round(ancho / 2)), r.translated(0, baja)
    g = ancho / n
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, round(fuerza)))
    p.drawRoundedRect(r, radio, radio)
    p.setBrush(Qt.NoBrush)
    for i in range(n):
        d = g * (i + 0.5)
        p.setPen(QPen(QColor(0, 0, 0, round(fuerza * (1 - (i + 0.5) / n) ** 2)), g))
        p.drawRoundedRect(r.adjusted(-d, -d, d, d), radio + d, radio + d)
    p.restore()


def llenar(p, r, color):
    """Un fondo hasta la orilla. Con Windows al 125 o 150 % la ventana puede terminar a medio punto: ese último punto quedaba mitad y
    mitad con lo que hubiera antes (una línea gris al cerrar un panel)."""
    suave = p.testRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.fillRect(QRectF(r).adjusted(-1, -1, 1, 1), color)
    p.setRenderHint(QPainter.Antialiasing, suave)


def cuadrar(w, v):
    """La medida entera más cercana a v que cae justo sobre un punto de la pantalla (al 150 %, las pares): ahí las orillas salen nítidas."""
    d, v = w.devicePixelRatioF(), round(v)
    return next((v + i for i in (0, 1, -1, 2, -2) if abs((v + i) * d - round((v + i) * d)) < 0.001), v)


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
