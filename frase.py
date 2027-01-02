"""La frase: el comprobante se llena como una oración, con espacios donde se escribe o se elige.

  Hueco          un texto (nombre, lugar, teléfono)
  HuecoFecha     un día escrito como se dice: «4 marzo», «4/3», «mañana»; ↑ y ↓ lo mueven
  HuecoMonto     quetzales: «Q3,500»; ↑ y ↓ suman o restan 100
  HuecoOpcion    una palabra que se toca (se casan / cumple XV años, el paquete…)
  HuecoCaptura   la captura del pago: clic para buscarla, Ctrl+V o arrastrarla a cualquier parte
  (cada renglón empieza con un dibujo de dibujos.py, que dice qué va ahí)
  Frase          acomoda todo en renglones, del tamaño más grande que quepa; los que aún no tocan son barras
"""
import math
import re
from datetime import date, timedelta

from PySide6.QtCore import QDate, QEasingCurve, QEvent, QPoint, QPointF, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImageReader, QLinearGradient, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QWidget

import arrastre
import estilo
import registro
from dibujos import dibujar_suave
from ui_comun import CTRL, DIAS, MESES, aviso
from paneles import Calendario

INTERLINEA = 1.36            # alto de renglón, en proporción de la letra
PAD = 0.13                   # aire a los lados de lo que se escribe, en proporción de la letra


# ================= Palabras =================
def cuando(d, hoy=None):
    """«en 25 días», «mañana», «hoy», «hace 12 días»."""
    n = (d - (hoy or date.today())).days
    if n in (0, 1, -1):
        return {0: "hoy", 1: "mañana", -1: "ayer"}[n]
    return f"en {n} días" if n > 0 else f"hace {-n} días"


def dia_corto(d, hoy=None, siempre_ano=False):
    """«4 de marzo», y con el año si no se entiende solo (más de 11 meses o ya pasó hace tiempo)."""
    lejos = siempre_ano or abs((d - (hoy or date.today())).days) > 330
    return f"{d.day} de {MESES[d.month - 1]}" + (f" de {d.year}" if lejos else "")


def entender_fecha(texto, hoy=None, pago=False):
    """El día que dice el texto, o None. Sin año: el próximo (evento) o el más cercano a hoy (pago)."""
    hoy = hoy or date.today()
    t = re.sub(r"\s+", " ", texto.lower().strip().replace("á", "a").replace("é", "e").replace("í", "i")
               .replace("ó", "o").replace("ú", "u"))
    rapidos = {"hoy": 0, "manana": 1, "mañana": 1, "pasado manana": 2, "pasado mañana": 2, "ayer": -1}
    if t in rapidos:
        return hoy + timedelta(days=rapidos[t])
    for d in DIAS:
        t = re.sub(rf"^(el )?{d.replace('é', 'e').replace('á', 'a')}\b,? ?", "", t)
    ano = None
    m = re.fullmatch(r"(?:el )?(\d{1,2})(?: de)? ?([a-zñ]{3,})\.?(?:,? (?:del?|de) (\d{2,4})|,? (\d{2,4}))?", t)
    if m:
        mes = next((i + 1 for i, n in enumerate(MESES) if n.startswith(m[2]) or (m[2] == "set" and i == 8)), None)
        if mes is None:
            return None
        dia, ano = int(m[1]), m[3] or m[4]
    else:
        m = re.fullmatch(r"(\d{1,2})[/\-. ](\d{1,2})(?:[/\-. ](\d{2}|\d{4}))?", t)
        if m:
            dia, mes, ano = int(m[1]), int(m[2]), m[3]
        elif re.fullmatch(r"\d{8}|\d{6}", t):
            dia, mes, ano = int(t[:2]), int(t[2:4]), t[4:]
        else:
            return None
    try:
        if ano:
            ano = int(ano)
            return date(ano + 2000 if ano < 100 else ano, mes, dia) if ano < 100 or 2000 <= ano < 2100 else None
        opciones = []
        for a in range(hoy.year - 1, hoy.year + 5):      # (hasta 4 años: el 29 de febrero)
            try:
                opciones.append(date(a, mes, dia))
            except ValueError:
                pass
        if pago:
            return min(opciones, key=lambda d: abs((d - hoy).days), default=None)
        return next((d for d in opciones if d >= hoy), None)
    except ValueError:
        return None


# ================= Espacios que se llenan =================
class Hueco(QLineEdit):
    """Un espacio de la frase: vacío muestra la pregunta («¿dónde?»); al entrar, una pastilla blanca."""
    cambio_ancho = Signal()
    avanzar = Signal()
    aparece = 1.0            # 0 a 1 mientras su renglón entra
    tinta = "white"          # lo escrito y su raya (sobre mango, azul noche)
    peso = 500
    flaca = 0.0              # cuánto se recorta la pastilla arriba y abajo, en proporción de la letra
    _todo = False            # está seleccionado entero
    _dentro = 0.0            # 0: con su raya · 1: la pastilla blanca (al entrar crece desde la raya)

    def __init__(self, vacio, parent=None):
        super().__init__(parent)
        self.vacio, self.px, self.color, self._error = vacio, 40, QColor(estilo.BODA), False
        self.aire = PAD
        self.setFrame(False)
        self.setStyleSheet("QLineEdit{background:transparent;border:none;padding:0}")
        self.setPlaceholderText(vacio)
        self.setAccessibleName(vacio.strip("¿?"))
        self.setContextMenuPolicy(Qt.DefaultContextMenu)
        self.textChanged.connect(self._cambio_texto)
        self.returnPressed.connect(self.avanzar)
        self.selectionChanged.connect(self._pintar_colores)
        self._pintar_colores()

    def poner_color(self, color):
        self.color = QColor(color)
        self._pintar_colores()

    def escalar(self, px):
        if px != self.px:
            self.px = px
            self.setFont(estilo.letra(px, self.peso))
            pad = max(2, round(px * self.aire))
            f = round(px * self.flaca)                       # (si no, el cursor se sale de la pastilla)
            self.setTextMargins(pad - 2, f, pad - 2, f)      # (QLineEdit ya deja 2 px)

    def _cambio_texto(self, *_):
        self._error = False
        self._pintar_colores()
        self.cambio_ancho.emit()

    def _texto_visible(self):
        return self.text() or self.placeholderText()

    def medida(self):
        m = QFontMetricsF(estilo.letra(self.px, self.peso))
        return math.ceil(m.horizontalAdvance(self._texto_visible()) + 2 * max(2, round(self.px * self.aire))) + 3

    def marcar_error(self, si=True):
        self._error = si
        self._pintar_colores()
        self.update()

    def _pintar_colores(self):
        pal = self.palette()
        t = 1.0 if self._error else self._dentro
        lleno = QColor(estilo.TINTA) if self._error else self.color
        pal.setColor(QPalette.Text, estilo.mezclar(self.tinta, lleno, t))
        pal.setColor(QPalette.PlaceholderText, estilo.mezclar(estilo.alfa(self.tinta, 190), estilo.alfa(lleno, 170), t))
        pal.setColor(QPalette.Base, Qt.transparent)
        # (todo seleccionado se tiñe la pastilla entera: solo lo escrito se veía como un bloque con orillas blancas)
        self._todo = bool(self.text()) and self.selectedText() == self.text()
        pal.setColor(QPalette.Highlight, estilo.alfa(self.color, 0 if self._todo else 38))
        pal.setColor(QPalette.HighlightedText, self.color)
        self.setPalette(pal)

    def _abrir(self, si):
        def paso(v):
            self._dentro = v
            self._pintar_colores()
            self.update()
        estilo.animar(self, "_ani_dentro", self._dentro, 1.0 if si else 0.0, 170 if si else 130, paso)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._abrir(True)
        self.cambio_ancho.emit()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self._abrir(False)
        self.cambio_ancho.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setOpacity(self.aparece)
        _pintar_hueco(p, QRectF(self.rect()), self.px, 1.0 if self._error else self._dentro, not self.text(), self._error,
                      aire=self.aire, flaca=self.flaca, pastilla=estilo.mezclar("white", self.color, 0.15 if self._todo else 0))
        if self.hasFocus() and self.aparece >= 1 and self._dentro >= 1:      # (el cursor, cuando la pastilla ya está)
            p.end()
            return super().paintEvent(e)
        # sin el cursor se pinta aquí: al cambiar de ventana (por la captura en WhatsApp) lo que estaba
        # seleccionado quedaría del mismo color que el fondo
        pal, pad = self.palette(), max(2, round(self.px * self.aire))
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(estilo.letra(self.px, self.peso))
        p.setPen(pal.color(QPalette.Text if self.text() else QPalette.PlaceholderText))
        m = QFontMetricsF(p.font())
        texto = m.elidedText(self._texto_visible(), Qt.ElideRight, self.width() - 2 * pad + 4)
        p.drawText(QPointF(pad, (self.height() - m.height()) / 2 + m.ascent()), texto)
        p.end()

    def seleccionar(self):
        """Todo seleccionado al entrar: escribir reemplaza lo que había."""
        QTimer.singleShot(0, self, lambda: self.hasFocus() and self.selectAll())


def _pintar_hueco(p, r, px, activo, vacio, error=False, sutil=False, aire=PAD, flaca=0.0, pastilla="white"):
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    t = float(activo)
    if t >= 1:
        p.setBrush(QColor(estilo.MANGO if error else pastilla))
        p.drawRoundedRect(r.adjusted(0, px * flaca, 0, -px * flaca), px * 0.19, px * 0.19)
        return
    m = QFontMetricsF(estilo.letra(px))
    y = (r.height() - m.height()) / 2 + m.ascent() + px * 0.197          # (debajo de la cola de la Q y de la coma: no las corta)
    g = max(1.5, px * (0.04 if sutil else 0.05))
    a, pad = 110 if sutil else 130 if vacio else 235, px * aire
    raya = QRectF(r.left() + pad, y, r.width() - 2 * pad, g)
    if t > 0:                    # de la raya a la pastilla
        r = r.adjusted(0, px * flaca, 0, -px * flaca)
        raya = QRectF(raya.x() + (r.x() - raya.x()) * t, raya.y() + (r.y() - raya.y()) * t,
                      raya.width() + (r.width() - raya.width()) * t, raya.height() + (r.height() - raya.height()) * t)
        a, g = a + (255 - a) * t, g + (px * 0.38 - g) * t
    p.setBrush(QColor(255, 255, 255, round(a)))
    p.drawRoundedRect(raya, g / 2, g / 2)


class HuecoMonto(Hueco):
    """Quetzales enteros. value() / setValue() / valueChanged, como un SpinBox."""
    valueChanged = Signal(int)

    def __init__(self, vacio="Q0", parent=None):
        super().__init__(vacio, parent)
        self._valor = 0
        self.textEdited.connect(self._escrito)

    def value(self):
        return self._valor

    def setValue(self, v):
        v = max(0, int(v))
        cambio = v != self._valor
        self._valor = v
        texto = f"Q{v:,}" if v or self.hasFocus() else ""
        if self.text() != texto:
            self.setText(texto)
        if cambio:
            self.valueChanged.emit(v)

    def _escrito(self, texto):
        """Las comas se ponen solas y el cursor queda junto al mismo número."""
        tras = sum(ch.isdigit() for ch in texto[self.cursorPosition():])
        digitos = re.sub(r"\D", "", texto)[:7]
        self.setText(f"Q{int(digitos):,}" if digitos else "Q")
        t = self.text()
        pos, quedan = len(t), tras
        while pos > 1 and quedan:
            pos -= 1
            quedan -= t[pos].isdigit()
        self.setCursorPosition(pos)
        v = int(digitos or 0)
        if v != self._valor:
            self._valor = v
            self.valueChanged.emit(v)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.seleccionar()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.setText(f"Q{self._valor:,}" if self._valor else "")

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.setValue(self._valor + (100 if e.key() == Qt.Key_Up else -100))
        else:
            super().keyPressEvent(e)


class HuecoFecha(Hueco):
    """Un día. getDate() / setDate() / dateChanged, como un calendario; vacia: aún no se ha puesto.
    pago=True: el día del pago («hoy», «el 20 de diciembre»); si no, el del evento («jueves 4 de marzo»)."""
    dateChanged = Signal(QDate)

    def __init__(self, vacio="Día", pago=False, mayuscula=False, parent=None):
        super().__init__(vacio, parent)
        self.pago, self.mayuscula = pago, mayuscula
        self._fecha = None          # (en un pago, None es hoy: aunque el programa quede abierto de un día para otro)
        self.textEdited.connect(self._escrito)
        self._mostrar()

    @property
    def vacia(self):
        return self._fecha is None

    def dia(self):
        return self._fecha or date.today()

    def getDate(self):
        d = self.dia()
        return QDate(d.year, d.month, d.day)

    def setDate(self, qd):
        self._poner(qd.toPython() if isinstance(qd, QDate) else qd)

    def vaciar(self):
        self._fecha = None
        self._mostrar()

    def _poner(self, d):
        cambio = d != self.dia() or self.vacia and not self.pago
        self._fecha = None if self.pago and d == date.today() else d
        self._mostrar()
        if cambio:
            self.dateChanged.emit(self.getDate())

    def _largo(self):
        d = self.dia() if self.pago else self._fecha
        if d is None:
            return ""
        if self.pago:
            n = (d - date.today()).days
            t = "hoy" if n == 0 else "ayer" if n == -1 else f"el {dia_corto(d)}"
            return t[0].upper() + t[1:] if self.mayuscula else t
        return f"{DIAS[d.weekday()]} {dia_corto(d)}"

    def _corto(self):
        d = self.dia() if self.pago else self._fecha
        if d is None:
            return ""
        corto = dia_corto(d).replace(" de ", " ")
        # si así se entendería otro año (un día que ya pasó), se dice el año
        return corto if entender_fecha(corto, pago=self.pago) == d else dia_corto(d, siempre_ano=True).replace(" de ", " ")

    def _mostrar(self):
        self.setText(self._corto() if self.hasFocus() else self._largo())

    def _escrito(self, texto):
        d = entender_fecha(texto, pago=self.pago)
        if d is not None and (d != self.dia() or self.vacia and not self.pago):
            self._fecha = None if self.pago and d == date.today() else d
            self.dateChanged.emit(self.getDate())

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._mostrar()
        self.seleccionar()

    def focusOutEvent(self, e):
        texto = self.text()
        escrito = bool(texto.strip()) and texto != self._corto()       # (si solo se pasó por aquí, no se vuelve a interpretar)
        d = entender_fecha(texto, pago=self.pago) if escrito else None
        super().focusOutEvent(e)
        if d is not None:
            self._poner(d)
        elif escrito and self._fecha is None and not self.pago:      # no se entendió: queda a la vista y marcado
            self.marcar_error(True)
        else:
            self._mostrar()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            self._poner(self.dia() + timedelta(days=1 if e.key() == Qt.Key_Up else -1))
            self.selectAll()
        else:
            super().keyPressEvent(e)

    def calendario(self):
        """Para quien prefiere elegirlo con el mouse. Los días que ya tienen evento llevan un punto de su color."""
        ventana, ocupados = self.window(), {}
        if not self.pago:
            try:
                ocupados = {c.fecha_evento: estilo.color_evento(c.evento) for c in registro.clientes()}
            except Exception:                # base ocupada un instante: sin los puntos
                pass
        desde = QRectF(QPointF(self.mapTo(ventana, QPoint(0, 0))), QSizeF(self.size()))
        return Calendario(ventana, desde, self.dia(), self._poner, ocupados).abrir()


class HuecoOpcion(QWidget):
    """Una palabra de la frase que se toca. sutil: se lee como parte del texto y apenas se nota que cambia."""
    clicked = Signal()
    cambio_ancho = Signal()
    enfocado = Signal()
    aparece = 1.0

    def __init__(self, vacio, sutil=False, parent=None):
        super().__init__(parent)
        self.vacio, self.sutil, self.px, self.color = vacio, sutil, 40, QColor(estilo.BODA)
        self._texto, self._error, self._encima, self.activo = "", False, False, False
        self.setFocusPolicy(Qt.NoFocus if sutil else Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(vacio.strip("¿?"))

    def text(self):
        return self._texto

    def setText(self, texto):
        if texto != self._texto:
            self._texto, self._error = texto, False
            self.update()
            self.cambio_ancho.emit()

    def poner_color(self, color):
        self.color = QColor(color)
        self.update()

    def escalar(self, px):
        self.px = px
        self.update()

    def _texto_visible(self):
        return self._texto or self.vacio

    def medida(self):
        return math.ceil(QFontMetricsF(estilo.letra(self.px)).horizontalAdvance(self._texto_visible())
                         + 2 * max(2, round(self.px * PAD))) + 1

    def marcar_error(self, si=True):
        self._error = si
        self.update()

    def enterEvent(self, e):
        self._encima = True
        self.update()

    def leaveEvent(self, e):
        self._encima = False
        self.update()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()
        if e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.OtherFocusReason):
            self.enfocado.emit()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setOpacity(self.aparece)
        dentro = (self.hasFocus() or self.activo or self._error or (self._encima and not self.sutil)) and self.isEnabled()
        r = QRectF(self.rect())
        _pintar_hueco(p, r, self.px, 1.0 if dentro else 0.0, not self._texto, self._error, self.sutil and not self._encima)
        tinta = (QColor(estilo.TINTA) if self._error else self.color) if dentro else QColor("white")
        if self.sutil and not dentro and not self._encima:
            tinta = estilo.alfa(tinta, 214)
        if not self._texto:
            tinta = estilo.alfa(tinta, 170 if dentro else 190)
        p.setFont(estilo.letra(self.px))
        p.setPen(tinta)
        m = QFontMetricsF(estilo.letra(self.px))
        p.drawText(QPointF(max(2, round(self.px * PAD)), (r.height() - m.height()) / 2 + m.ascent()), self._texto_visible())
        p.end()


class HuecoCaptura(HuecoOpcion):
    """La captura del pago. La ventana entera la recibe (arrastrar) y se la entrega con usar()."""
    cambiada = Signal(str)
    arrastrada = Signal(bool)            # alguien trae una imagen por encima de la ventana (o ya la soltó o se fue)

    def __init__(self, parent=None):
        super().__init__("Captura", parent=parent)
        self.ruta = ""
        self.clicked.connect(self.buscar)

    def limpiar(self):
        self.ruta = ""
        self.setText("")

    def _arrastre(self, encima):
        """La ventana avisa mientras alguien arrastra una imagen por encima."""
        if encima != self.activo:
            self.activo = encima
            self.arrastrada.emit(encima)
        self.update()

    def buscar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Captura del pago", "", "Imágenes (*.jpg *.jpeg *.png *.webp *.bmp)")
        if ruta:
            self.usar(ruta)

    def pegar(self):
        """Ctrl+V: una imagen copiada (WhatsApp Web › clic derecho › Copiar imagen), un archivo copiado en el
        Explorador/Finder o la dirección de una imagen de internet."""
        ruta, url = arrastre.imagen_de_mime(QApplication.clipboard().mimeData())
        if ruta or url:
            return arrastre.entregar(self, ruta, url)
        aviso(self, "warning", "No hay imagen copiada")

    def sin_imagen(self, descarga=False):
        """El arrastre o lo pegado no trajo una imagen que se pueda usar."""
        if descarga:
            aviso(self, "warning", "No se pudo descargar", f"Copia la imagen y pégala con {CTRL}V", 7000)
        else:
            aviso(self, "warning", "No llegó la imagen", f"Cópiala y pégala con {CTRL}V", 7000)

    def usar(self, ruta):
        lector = QImageReader(str(ruta))
        if not lector.canRead():
            aviso(self, "error", "Esa imagen no abre")
            return
        self.ruta = str(ruta)
        self.setText("Captura")
        self.cambiada.emit(self.ruta)


# ================= La frase =================
class Frase(QWidget):
    """Renglones de texto y espacios. lineas: [[«María», hueco, " en "…], …]: cada texto se pinta en el color suave;
    ("dato", texto) va en blanco. Usa la letra más grande que quepa en su tamaño (hasta px_max).

    hasta: cuántos renglones se ven (None: todos), más los de «sueltos». Los demás son barras suaves, para no abrumar:
    se van volviendo frase con mostrar(), y si se toca una, avisa con tocada(renglón)."""
    PX_MIN = 22
    tocada = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lineas, self._pintar, self.px, self.px_max = [], [], 0, 74
        self.suave, self.color = QColor("#A6DDCF"), QColor(estilo.BODA)
        self._pendiente = False
        self.hasta, self.sueltos = None, frozenset()
        self._puestas, self._entrando, self._barras, self._encima = None, {}, {}, -1
        self._volo = None                    # el dibujo que llegó volando: ya está en su sitio
        self._luz = 1.0                      # la luz que recorre los renglones que faltan
        self._vistas, self._corre, self._corrido = {}, {}, 0.0      # dónde se ve cada cosa, y las que van corriéndose
        self.setMouseTracking(True)

    def poner_color(self, color, suave):
        self.suave, self.color = QColor(suave), QColor(color)
        for h in self.huecos():
            h.poner_color(color)
        self.update()

    def huecos(self):
        return [x for linea in self.lineas for x in linea if isinstance(x, QWidget)]

    def poner(self, lineas):
        antes = set(self.huecos())
        self.lineas, self._vistas = lineas, {}
        ahora = self.huecos()
        for h in antes - set(ahora):
            h.hide()
        previo = None
        for h in ahora:
            if h.parentWidget() is not self:
                h.setParent(self)
            if not getattr(h, "_conectado", False):
                h._conectado = True
                h.cambio_ancho.connect(self.pedir_acomodo)
            if h.color != self.color:            # (la frase pudo cambiar de color antes de tener sus huecos)
                h.poner_color(self.color)
            h.setVisible(hasattr(h, "SIN_AIRE") or self.se_ve(self.renglon_de(h)))
            if previo is not None:
                QWidget.setTabOrder(previo, h)
            previo = h
        self.acomodar()

    # ---------- renglones que van apareciendo ----------
    def renglon_de(self, hueco):
        return next((i for i, linea in enumerate(self.lineas) if any(x is hueco for x in linea)), -1)

    def se_ve(self, i):
        return self.hasta is None or i < self.hasta or i in self.sueltos

    def mostrar(self, hasta, sueltos=(), animar=True):
        """Se ven los primeros «hasta» renglones y los «sueltos»; los que no se veían entran subiendo."""
        antes = {i for i in range(len(self.lineas)) if self.se_ve(i)}
        self.hasta, self.sueltos = min(hasta, len(self.lineas)), frozenset(sueltos)
        nuevos = [i for i in range(len(self.lineas)) if self.se_ve(i) and i not in antes]
        if nuevos and animar and self.isVisible():
            self._entran(nuevos)
        elif not nuevos and len(antes) > sum(map(self.se_ve, range(len(self.lineas)))):
            self._entrando = {}
        self.acomodar()

    def faltan(self):
        """[(barra, fuerza, [(su dibujo ya pintado, dónde)])] de los renglones que todavía no se ven, en la página: para que lleguen
        con ella (vuelo.Renglones)."""
        o, filas, dpr = QPointF(self.pos()), [], self.devicePixelRatioF()
        for i, r in self._barras.items():
            dibujos = []
            for x in self.lineas[i]:
                if hasattr(x, "cuadro"):
                    c = x.cuadro()
                    pm = QPixmap(math.ceil(x.width() * dpr), math.ceil(x.height() * dpr))
                    pm.setDevicePixelRatio(dpr)
                    pm.fill(Qt.transparent)
                    p = QPainter(pm)
                    dibujar_suave(p, x.nombre, c, x.tinta, 0.34, 1.0, 0.0, fondo=x.color, **x.datos)
                    p.end()
                    dibujos.append((pm, QPointF(x.pos()) + o))
            filas.append((r.translated(o), max(12, 34 - 5 * (i - self.hasta)), dibujos))
        return filas

    def entrar(self, desde=0, cada=0.2, volo=None):
        """Los renglones suben uno tras otro (al abrir la página). desde: los anteriores ya están en su sitio. cada: cuánto
        espera cada uno al anterior. volo: el dibujo que llegó volando con la página, igual que los renglones que faltan."""
        self._volo = volo
        self._entran([i for i in range(desde, len(self.lineas)) if self.se_ve(i)], cada)
        for i, linea in enumerate(self.lineas[desde:]):
            for x in linea:
                if volo is not None and (x is volo or not self.se_ve(desde + i)):
                    if x is volo:
                        x.saltar(620, desde=0.4)       # (vuelo.Mas.LLEGA: le falta la piedra)
                elif hasattr(x, "saltar"):             # y sus dibujos saltan a su lugar, uno tras otro
                    x.saltar(620, round(300 * cada) * i)

    def palabras(self, fila):
        """[(palabra, su punto en la página)] de lo escrito en blanco en ese renglón."""
        if self._puestas is None:
            return []
        puestas, m, alto_r = self._puestas
        return [(que, QPointF(x, y + (alto_r - m.height()) / 2 + m.ascent()) + QPointF(self.pos()))
                for tipo, que, x, y, w, f in puestas if tipo == "dato" and f == fila]

    def gesto(self):
        """Una luz baja por los renglones que faltan: por ahí se sigue."""
        def paso(t):
            self._luz = t
            self.update()
        estilo.animar(self, "_ani_luz", 0.0, 1.0, 1500, paso, QEasingCurve.InOutSine)

    def _entran(self, filas, cada=0.2):
        retraso = {f: i * cada for i, f in enumerate(filas)}
        self._entrando = dict.fromkeys(retraso, 0.0)
        largo = 1.0 + max(retraso.values(), default=0)

        def paso(v):
            self._entrando = {f: 1 - (1 - max(0.0, min(1.0, v - r))) ** 4 for f, r in retraso.items()}
            self._colocar()

        def fin():
            self._entrando = {}
            self._colocar()
        estilo.animar(self, "_ani_entra", 0.0, largo, round(480 * largo), paso, QEasingCurve.Linear, fin)

    def _barra_en(self, pos):
        return next((i for i, r in self._barras.items()
                     if QRectF(0, r.top(), r.right(), r.height()).adjusted(0, -10, 0, 10).contains(pos)), -1)

    def mouseMoveEvent(self, e):
        i = self._barra_en(e.position())
        if i != self._encima:
            self._encima = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self._encima = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._barra_en(e.position())
        if i >= 0:
            self.tocada.emit(i)

    def pedir_acomodo(self):
        if not self._pendiente:              # varios cambios a la vez (limpiar, pegar): se acomoda una sola vez
            self._pendiente = True
            QTimer.singleShot(0, self._acomodo_pedido)

    def _acomodo_pedido(self):
        self._pendiente = False
        self.acomodar()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.acomodar()

    def _grupos(self, linea, m, px):
        """Un renglón partido en grupos que no se cortan: [(espacio antes, [(qué, texto o hueco, ancho)])]."""
        grupos, pegado, espacio = [], False, False
        for item in linea:
            if isinstance(item, QWidget):
                item.escalar(px)
                if hasattr(item, "llenar"):        # (el medidor ocupa todo el renglón)
                    item.llenar(self.width())
                piezas = [("hueco", item, item.medida())]
            else:
                tipo, texto = item if isinstance(item, tuple) else ("texto", item)
                piezas = []
                for trozo in re.findall(r"\s+|\S+", texto):
                    piezas.append((None, None, 0) if trozo.isspace() else (tipo, trozo, m.horizontalAdvance(trozo)))
            for pieza in piezas:
                if pieza[0] is None:
                    pegado, espacio = False, True
                    continue
                if pegado and grupos:
                    grupos[-1][1].append(pieza)
                else:
                    grupos.append((espacio, [pieza]))
                pegado, espacio = True, False
        return grupos

    def _probar(self, px, corta=False):
        """(alto, cabe, renglones partidos, piezas colocadas, …) con la letra de ese tamaño. corta: un dato larguísimo se queda en lo
        que mide su renglón (con «…»; al escribir en él, se desliza), en vez de achicar toda la frase por él."""
        m = QFontMetricsF(estilo.letra(px))
        esp, alto_r, W = m.horizontalAdvance(" ") + px * 0.035, px * INTERLINEA, self.width()
        y, puestas, cabe, partidos = 0.0, [], True, 0
        for fila, linea in enumerate(self.lineas):
            x = sangria = 0.0                # (lo que no cabe sigue abajo alineado con lo escrito, no debajo del dibujo)
            for n_grupo, (espacio, grupo) in enumerate(self._grupos(linea, m, px)):
                ancho = sum(w for _, _, w in grupo)
                # lo que se escribe trae su propio aire a los lados: el espacio de afuera es más corto
                def con_aire(pieza):
                    return pieza[0] == "hueco" and not hasattr(pieza[1], "SIN_AIRE")
                hueco_antes = bool(puestas) and con_aire(puestas[-1]) and x > 0
                sep = (esp - (px * PAD * 0.75 if hueco_antes != con_aire(grupo[0]) else 0)
                       if espacio and x > 0 else 0)
                if corta and x > 0 and len(grupo) == 1 and isinstance(grupo[0][1], QLineEdit) and x + sep + ancho > W >= 2 * (x + sep):
                    ancho = W - x - sep
                    grupo = [(*grupo[0][:2], ancho)]
                if n_grupo == 1 and hasattr(linea[0], "SIN_AIRE"):
                    sangria = x + sep + (px * PAD if con_aire(grupo[0]) else 0)
                if x > sangria and x + sep + ancho > W:
                    x, sep, y, partidos = sangria, 0, y + alto_r, partidos + 1
                if x == sangria and con_aire(grupo[0]) and (not sangria or partidos and sep == 0):
                    sep = -px * PAD          # al empezar el renglón, el texto queda alineado con los de arriba
                x += sep
                for n, (tipo, que, w) in enumerate(grupo):
                    if n and tipo != "hueco" and grupo[n - 1][0] == "hueco":
                        x -= px * PAD * 0.8          # el punto, junto a la última letra
                    if tipo == "hueco" and w > W:
                        w, cabe = W, False
                    elif tipo != "hueco" and x + w > W + 1:             # una palabra más larga que el renglón
                        que, w, cabe = m.elidedText(que, Qt.ElideRight, W - x), W - x, False
                    puestas.append((tipo, que, x, y, w, fila))
                    x += w
            y += alto_r
        return y, cabe, partidos, puestas, m, alto_r

    def acomodar(self):
        if self.width() < 40 or self.height() < 40 or not self.lineas:
            return
        mayor = px = max(self.PX_MIN, round(self.px_max))
        elegido = None
        while True:
            intento = (px, *self._probar(px, px <= mayor * 0.74))
            _, alto, cabe, partidos, *_ = intento
            entra = alto <= self.height() and cabe
            if entra and elegido is None:
                elegido = intento            # el más grande que entra…
            if (entra and not partidos) or px <= self.PX_MIN:
                if elegido is None or (entra and not partidos):
                    elegido = intento        # …o uno un poco más chico sin renglones partidos
                break
            if elegido is not None and px < mayor * 0.74:
                break
            px = max(self.PX_MIN, px - max(1, round(px * 0.04)))
        px, _, _, _, puestas, m, alto_r = elegido
        self._probar(px, px <= mayor * 0.74)                     # (deja los huecos medidos con ese tamaño)
        igual = px == self.px and self.isVisible() and not self._entrando
        self.px, self._puestas = px, (puestas, m, alto_r)
        self._correr(igual)
        self._colocar()

    @staticmethod
    def _llaves(puestas):
        """Cada cosa con su nombre: el espacio mismo, o qué texto es de su renglón."""
        n = {}
        for pieza in puestas:
            if pieza[0] == "hueco":
                yield pieza[1], pieza
            else:
                n[pieza[5]] = n.get(pieza[5], 0) + 1
                yield (pieza[5], n[pieza[5]]), pieza

    def _correr(self, igual):
        """Un dato creció o se acortó: lo que va a su derecha se corre a su nuevo lugar en vez de brincar."""
        self._corre = {}
        if igual:
            for llave, (_, _, x, y, *_) in self._llaves(self._puestas[0]):
                antes = self._vistas.get(llave)
                if antes is not None and abs(antes[1] - y) < 0.5 and abs(antes[0] - x) > 1:
                    self._corre[llave] = antes[0] - x
        if self._corre:
            def paso(v):
                self._corrido = v
                self._colocar()
            estilo.animar(self, "_ani_corre", 1.0, 0.0, 190, paso, QEasingCurve.OutCubic)

    def _colocar(self):
        """Pone cada cosa en su sitio; los renglones que están entrando, un poco más abajo y a medio aparecer."""
        if self._puestas is None:
            return
        puestas, m, alto_r = self._puestas
        self._pintar, self._barras = [], {}
        h_hueco = math.ceil(m.height())
        for llave, (tipo, que, x, y, w, fila) in self._llaves(puestas):
            x += self._corre.get(llave, 0.0) * self._corrido
            self._vistas[llave] = (x, y)
            ve, t = self.se_ve(fila), self._entrando.get(fila, 1.0)
            base = y + (alto_r - m.height()) / 2 + m.ascent() + (1 - t) * alto_r * 0.24
            if que is self._volo:
                base, t = base - (1 - t) * alto_r * 0.24, 1.0
            if hasattr(que, "SIN_AIRE"):          # el dibujo del renglón se ve siempre: apagado mientras no le toca
                que.setGeometry(round(x), round(base - m.ascent()), math.ceil(w), h_hueco)
                t = t if ve else 0.34
                if que.aparece != t:
                    que.aparece = t
                    que.update()
                continue
            if tipo == "hueco":
                que.setGeometry(round(x), round(base - m.ascent()), math.ceil(w), h_hueco)
                if que.isVisibleTo(self) != ve:
                    que.setVisible(ve)
                if que.aparece != t:
                    que.aparece = t
                    que.update()
            elif ve:
                self._pintar.append((tipo, que, QPointF(x, base), t))
            if not ve:                        # (si el renglón se parte en dos, una sola barra: la de arriba)
                r = self._barras.setdefault(fila, QRectF(x, y + alto_r * 0.31, 0, self.px * 0.46))
                if abs(r.top() - (y + alto_r * 0.31)) < 1:
                    r.setRight(max(r.right(), x + w))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(estilo.letra(self.px or 40))
        for tipo, texto, donde, t in self._pintar:
            p.setOpacity(t)
            p.setPen(QColor("white") if tipo == "dato" else self.suave)
            p.drawText(donde, texto)
        p.setOpacity(1.0)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for n, (i, r) in enumerate(self._barras.items()):
            base = 74 if i == self._encima else max(12, 34 - 5 * (i - self.hasta))
            x = self._luz * 1.9 - n * 0.12              # por dónde va la luz en este renglón (0 a 1)
            if 0 < self._luz < 1 and -0.3 < x < 1.3:
                luz = QLinearGradient(r.left(), 0, r.right(), 0)
                for d, a in ((-0.28, base), (0.0, base + 66), (0.28, base)):
                    luz.setColorAt(max(0.0, min(1.0, x + d)), QColor(255, 255, 255, a if 0 <= x + d <= 1 or not d else base))
                p.setBrush(luz)
            else:
                p.setBrush(QColor(255, 255, 255, base))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.end()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.FontChange:
            self.pedir_acomodo()
