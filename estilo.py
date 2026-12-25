"""Sistema de diseño «Cita» (diciembre de 2026): colores, letras, superficies, píldoras e íconos comunes.
Cada evento tiene su color (verde: boda · rosa: XV años · añil: los demás) y lo que toca hacer es mango.
Todo se pinta en paintEvent leyendo el tema actual, así cambia al instante con Claro/Oscuro."""
from pathlib import Path

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QSizePolicy, QWidget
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


def fuente_numeros(px, peso=QFont.DemiBold, base=None):
    """Letra para montos: cifras tabulares (todas del mismo ancho) y peso fuerte."""
    f = QFont(base) if base else QFont()
    f.setPixelSize(px)
    f.setWeight(peso)
    try:
        f.setFeature(QFont.Tag("tnum"), 1)
    except (AttributeError, TypeError):
        pass
    return f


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


class Icono(QWidget):
    """Ícono de línea pintado (cambia de color con el tema si no se fija uno)."""

    def __init__(self, nombre, tam=18, color=None, fondo=None, caja=None, parent=None):
        super().__init__(parent)
        self.nombre, self.tam, self.color, self.fondo = nombre, tam, color, fondo
        lado = caja or tam
        self.setFixedSize(lado, lado)

    def poner(self, nombre=None, color=None):
        if nombre:
            self.nombre = nombre
        if color:
            self.color = color
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.fondo:
            p.setPen(Qt.NoPen)
            p.setBrush(alfa(self.fondo, 38))
            p.drawRoundedRect(QRectF(self.rect()), 10, 10)
        pm = pixmap_icono(self.nombre, self.color or c("texto2"), self.tam, self.devicePixelRatioF() or 2)
        x = (self.width() - self.tam) / 2
        y = (self.height() - self.tam) / 2
        p.drawPixmap(QPointF(x, y), pm)
        p.end()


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


class Pildora(QWidget):
    """Etiqueta redondeada pintada (estado, conteo, sello). Fondo = color con transparencia.
    Al cambiar de color (p. ej. «Falta…» → «Listo») hace un pequeño salto y funde los colores."""

    def __init__(self, texto, color=None, solida=False, icono_nombre=None, tam_letra=12, alto=24, parent=None):
        super().__init__(parent)
        self.texto, self.color, self.solida, self.icono_nombre = texto, color, solida, icono_nombre
        self.tam_letra, self.alto = tam_letra, alto
        self._color_previo = None
        self._t = 1.0
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._medir()

    def _color_actual(self, color):
        return QColor(color) if color else c("texto2")

    def poner(self, texto=None, color=None):
        """Cambia el texto y el color (None = gris neutro)."""
        if color == self.color and (texto is None or texto == self.texto):
            return   # igual que antes: sin medir ni repintar (se llama en cada tecla)
        cambia_color = color != self.color
        if cambia_color:
            self._color_previo = self._color_actual(self.color)
            self.color = color
        if texto is not None:
            self.texto = texto
        self._medir()
        if cambia_color and self.isVisible():
            animar(self, "_ani", 0.0, 1.0, 320, self._paso)
        else:
            self._t = 1.0
            self.update()

    def _paso(self, v):
        self._t = v
        self.update()

    def _fuente(self):
        f = QFont(self.font())
        f.setPixelSize(self.tam_letra)
        f.setWeight(QFont.DemiBold)
        return f

    def _medir(self):
        from PySide6.QtGui import QFontMetrics
        ancho = QFontMetrics(self._fuente()).horizontalAdvance(self.texto) + 20
        if self.icono_nombre:
            ancho += self.tam_letra + 5
        self.setFixedSize(ancho, self.alto)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self._color_actual(self.color)
        if self._t < 1.0 and self._color_previo is not None:
            color = mezclar(self._color_previo, color, self._t)
            esc = salto(self._t)
            p.translate(self.width() / 2, self.height() / 2)
            p.scale(esc, esc)
            p.translate(-self.width() / 2, -self.height() / 2)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.solida:
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            texto = QColor("white")
        else:
            p.setPen(QPen(alfa(color, 70 if isDarkTheme() else 90), 1))
            p.setBrush(alfa(color, 34 if isDarkTheme() else 30))
            texto = tinta(color) if self.color else c("texto2")
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        x = 10
        if self.icono_nombre:
            lado = self.tam_letra + 1
            p.drawPixmap(QPointF(x, (self.alto - lado) / 2), pixmap_icono(self.icono_nombre, texto, lado))
            x += lado + 5
        p.setFont(self._fuente())
        p.setPen(texto)
        p.drawText(QRectF(x, 0, self.width() - x - 8, self.alto), Qt.AlignVCenter | Qt.AlignLeft, self.texto)
        p.end()


class Separador(QWidget):
    def __init__(self, vertical=False, parent=None):
        super().__init__(parent)
        self.vertical = vertical
        if vertical:
            self.setFixedWidth(1)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), c("borde"))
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
