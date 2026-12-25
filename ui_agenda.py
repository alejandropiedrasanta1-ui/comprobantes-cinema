"""La agenda: lo que te deben y tus eventos, cada uno en su día. Solo salen los días que tienen evento.

Arriba, el anillo de lo cobrado con lo que te deben, el buscador y los filtros, como dibujos; abajo, una tira de días que se desliza (rueda del mouse, flechas o la barrita).
Se tocan para cobrar o ver sus comprobantes; «Nuevo comprobante» queda siempre a la derecha."""
import math
import time
from datetime import date
from types import SimpleNamespace

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QLineEdit, QToolTip, QWidget

import estilo
import registro
from dibujos import marca, del_evento, dibujar, dibujar_suave
from frase import cuando
from piezas import Boton, entre
from vida import Vida, despierto, gesto
from vuelo import Barra, Figura, Junto, Marca, Palabra, Suelta, entre_rect, pintar_barra
from ui_comun import CTRL, MESES, q


def escala(w):
    """Tamaño de todo lo de una pantalla según la ventana (el diseño es de 1920 × 1080)."""
    return entre(min(w.width() / 1920, w.height() / 1080), 0.5, 1.25)


def partir(texto, m, ancho, renglones):
    """El texto en renglones que caben; si sobra, el último termina en «…»."""
    salida, actual = [], ""
    for palabra in texto.split():
        junto = f"{actual} {palabra}".strip()
        if actual and m.horizontalAdvance(junto) > ancho:
            salida.append(actual)
            actual = palabra
        else:
            actual = junto
    salida.append(actual)
    if len(salida) > renglones:
        salida = salida[:renglones - 1] + [" ".join(salida[renglones - 1:])]
    return [m.elidedText(r, Qt.ElideRight, ancho) for r in salida]


class _Buscar(QLineEdit):
    """El buscador: una lupa que se abre al tocarla (o con Ctrl+F) y se guarda sola si no se escribió nada."""
    abre = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrame(False)
        self.setAccessibleName("Buscar cliente")
        self.setClearButtonEnabled(False)
        self.t, self._v = 0.0, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.textChanged.connect(self._abrir)
        self.setToolTip(f"Nombre, teléfono, paquete o lugar ({CTRL}F)")
        self.setStyleSheet("QLineEdit{background:transparent;border:none;padding:0}")
        self.escalar(24)

    def _abrir(self, *_):
        meta = 1.0 if self.hasFocus() or self.text() else 0.0
        self.setCursor(Qt.IBeamCursor if meta else Qt.PointingHandCursor)

        def paso(v):
            self.t = v
            self.abre.emit(v)
            self.update()
        if meta != getattr(self, "_meta", 0.0):
            self._meta = meta
            estilo.animar(self, "_ani", self.t, meta, 300, paso)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._abrir()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self._abrir()

    def _senal(self, v):
        self._v = v
        self.update()

    def enterEvent(self, e):
        super().enterEvent(e)
        estilo.animar(self, "_ani_v", self._v, 1.0, 200, self._senal)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        estilo.animar(self, "_ani_v", self._v, 0.0, 200, self._senal)

    def escalar(self, px):
        self.px = px
        self.setTextMargins(round(px * 1.9), 0, 0, 0)
        self.setFont(estilo.chica(px, 500))
        pal = self.palette()
        pal.setColor(pal.ColorRole.Text, estilo.c("texto"))
        pal.setColor(pal.ColorRole.PlaceholderText, estilo.c("texto3"))
        pal.setColor(pal.ColorRole.Highlight, QColor(estilo.MANGO))
        pal.setColor(pal.ColorRole.HighlightedText, QColor(estilo.TINTA))
        self.setPalette(pal)

    def paintEvent(self, e):
        if self.t > 0.3:
            super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lado = self.px * 1.15
        x = self.px * 0.12 + (self.height() - lado) / 2 * (1 - self.t)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.alfa(estilo.c("texto"), round((16 + 16 * self._v) * (1 - self.t))))
        p.drawEllipse(QRectF(0, 0, self.height(), self.height()))
        p.fillRect(QRectF(0, self.height() - 2.5, self.width() * self.t, 2.5), estilo.c("texto"))
        dibujar(p, "lupa", QRectF(x, (self.height() - lado) / 2, lado, lado), estilo.c("texto"), 1.0, max(self._v, 0.0))
        p.end()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.text():
            self.clear()
        else:
            super().keyPressEvent(e)


class _Filtros(QWidget):
    """Lo que viene, los pasados que deben y todos: un dibujo y cuántos son. El nombre sale al señalarlos."""
    elegido = Signal(str)
    DIBUJOS = {"viene": "viene", "deben": "tarde", "todos": "todos"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.opciones, self.actual, self.px = [], "viene", 20
        self._zonas, self._encima, self._v = {}, None, {}
        self._antes, self._t = "viene", 1.0         # de cuál a cuál va la pastilla del elegido
        self.setMouseTracking(True)

    def poner(self, opciones, actual, px):
        if actual != self.actual:
            self._antes = self.actual

            def paso(t):
                self._t = t
                self.update()
            estilo.animar(self, "_ani_p", 0.0, 1.0, 380 if self.isVisible() else 0, paso, QEasingCurve.Linear)
        self.opciones, self.actual, self.px = opciones, actual, px
        m, x, self._zonas = QFontMetricsF(estilo.chica(px, 600)), 0.0, {}
        for clave, _, n in opciones:
            w = m.horizontalAdvance(str(n)) + px * 2.9
            self._zonas[clave] = QRectF(x, 0, w, px * 2.1)
            x += w + px * 0.35
        self.resize(math.ceil(x) + 2 if opciones else 1, math.ceil(px * 2.1))
        self.update()

    def _en(self, pos):
        return next((k for k, r in self._zonas.items() if r.adjusted(-6, 0, 6, 0).contains(pos)), None)

    def mouseMoveEvent(self, e):
        self._senalar(self._en(e.position()))

    def leaveEvent(self, e):
        self._senalar(None)

    def _senalar(self, k):
        if k == self._encima:
            return
        self._encima = k
        self.setCursor(Qt.PointingHandCursor if k else Qt.ArrowCursor)
        self.setToolTip(next((texto for c, texto, _ in self.opciones if c == k), ""))
        de = dict(self._v)

        def paso(t):
            self._v = {c: de.get(c, 0.0) + (float(c == self._encima) - de.get(c, 0.0)) * t for c in self._zonas}
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 220, paso)

    def mousePressEvent(self, e):
        k = self._en(e.position())
        if k:
            self.elegido.emit(k)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        px, t = self.px, self._t
        if self.actual in self._zonas:
            b = self._zonas[self.actual]
            a = self._zonas.get(self._antes, b)
            rapido, lento = 1 - (1 - t) ** 4, t * t * (3 - 2 * t)
            izq, der = (lento, rapido) if b.x() > a.x() else (rapido, lento)
            x0, x1 = a.left() + (b.left() - a.left()) * izq, a.right() + (b.right() - a.right()) * der
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.c("texto"))
            p.drawRoundedRect(QRectF(x0, b.top(), x1 - x0, b.height()), b.height() / 2, b.height() / 2)
        for clave, _, n in self.opciones:
            r, activo, v = self._zonas[clave], clave == self.actual, self._v.get(clave, 0.0)
            si = entre(t * 2 - 0.7, 0.0, 1.0) if activo else entre(1 - t * 2.4, 0.0, 1.0) if clave == self._antes else 0.0
            tinta = estilo.mezclar(estilo.mezclar(estilo.c("texto3"), estilo.c("texto"), v), estilo.c("fondo"), si)
            p.setPen(Qt.NoPen)
            if not activo and v > 0:
                p.setBrush(estilo.alfa(estilo.c("texto"), round(20 * v)))
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            lado = px * 1.02
            dibujar(p, self.DIBUJOS[clave], QRectF(r.left() + px * 0.75, r.center().y() - lado / 2, lado, lado), tinta, 1.0,
                    max(v, math.sin(math.pi * t) if activo else 0.0))
            p.setFont(estilo.chica(px, 600))
            p.setPen(tinta)
            p.drawText(r.adjusted(px * 2.12, 0, 4, 0), Qt.AlignLeft | Qt.AlignVCenter, str(n))
        p.end()


class _Nuevo(QWidget):
    """La columna mango de la derecha."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.k, self.borrador, self._encima, self._abajo = 1.0, "", 0.0, False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Nuevo comprobante")
        self.setToolTip(f"Nuevo comprobante ({CTRL}N)")

    def _paso(self, v):
        self._encima = v
        self.update()

    def gesto(self):
        if not self.underMouse():
            gesto(self, "_ani", self._paso, 760)

    def enterEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 1.0, 220, self._paso)

    def leaveEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 0.0, 260, self._paso)

    def mousePressEvent(self, e):
        self._abajo = e.button() == Qt.LeftButton
        self.update()

    def mouseReleaseEvent(self, e):
        dentro = self._abajo and self.rect().contains(e.position().toPoint())
        self._abajo = False
        self.update()
        if dentro:
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r, k = QRectF(self.rect()).adjusted(0, Tira.AIRE, 0, 0), self.k
        r.translate(0, -8 * k * self._encima)
        if self._abajo:
            r.adjust(3, 5, -3, -5)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(estilo.MANGO, "#FFD768", self._encima))
        p.drawRoundedRect(r, 30 * k, 30 * k)
        self.contenido(p, r)
        if self.hasFocus():
            p.setPen(QColor(estilo.TINTA))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(5, 5, -5, -5), 26 * k, 26 * k)
        p.end()

    def contenido(self, p, r):
        """El más y, si hay un comprobante a medias, de quién es (en r)."""
        k, tinta = self.k, QColor(estilo.TINTA)
        p.setPen(Qt.NoPen)
        p.setBrush(tinta)
        lado, g = 96 * k, 14 * k
        c = QPointF(r.left() + 34 * k + lado / 2, r.top() + 46 * k + lado / 2)
        p.save()
        p.translate(c)
        p.rotate(90 * self._encima)
        p.drawRoundedRect(QRectF(-lado / 2, -g / 2, lado, g), g / 2, g / 2)
        p.drawRoundedRect(QRectF(-g / 2, -lado / 2, g, lado), g / 2, g / 2)
        p.restore()
        p.setPen(tinta)
        ancho = r.width() - 60 * k
        px = estilo.que_quepa("comprobante", 34 * k, ancho, minimo=9)
        p.setFont(estilo.letra(px, 600))
        m = QFontMetricsF(p.font())
        textos = partir(self.borrador, m, ancho, 3) if self.borrador else []      # a medias: de quién
        if textos:
            lado = 50 * k
            dibujar(p, "lapiz", QRectF(r.left() + 32 * k, r.bottom() - 48 * k - len(textos) * px * 1.25 - lado, lado, lado),
                    tinta, 1.0, self._encima)
            p.setPen(tinta)
        y = r.bottom() - 40 * k - m.descent() - (len(textos) - 1) * px * 1.25
        for i, t in enumerate(textos):
            p.drawText(QPointF(r.left() + 34 * k, y + i * px * 1.25), t)


class Tira(QWidget):
    """Los días, uno al lado del otro. Todo pintado (sin un widget por cliente): con cientos sigue siendo fluida, porque lo
    escrito de cada día se dibuja una vez (_lamina) y deslizarlo es solo moverlo. Se desliza con la rueda, las flechas, la
    barrita o arrastrando los días, que siguen un poco con el impulso."""
    abierto = Signal(object, QRect)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clientes, self.k = [], 1.0
        self.ancho = self.sep = 0.0
        self.x = self._meta = 0.0            # cuánto está deslizada
        self.encima = self.foco = -1
        self._salto = 1.0                    # el dibujo del día señalado: 0 → 1 mientras salta
        self._alza = {}                      # id → cuánto está levantado (0 a 1): el señalado
        self._entrada = None                 # 0 → … mientras los días van entrando uno tras otro (None: ya están)
        self._viaje, self._salen, self._nuevos, self._t_viaje = {}, [], {}, 1.0      # al buscar o filtrar: de dónde viene cada día
        self._gestos = {}                    # id → cuánto va de su gesto el dibujo de ese día
        self._late = QTimer(self)            # si hay algo hoy: un punto que late
        self._late.setInterval(40)
        self._late.timeout.connect(self._latir)
        self._fase = 0.0
        self._laminas = {}
        self._arrastre = None                # [x del mouse, x de la tira, velocidad, momento] si se está arrastrando
        self.sin_contenido = None            # id del día que la cortina está abriendo o cerrando
        self.barras = {}                     # id → proporción pagada que se ve ahora (se anima al cobrar)
        self._abajo = -1
        self._pos_barra = None               # arrastrando la barrita
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---------- medidas ----------
    BARRITA = 26
    AIRE = 12                               # arriba, para que el día señalado se levante sin cortarse

    def _alto(self):
        """Hasta dónde llegan los días (debajo va la barrita)."""
        return self.height() - (self.BARRITA * self.k if self._sobra() else 0)

    def _sobra(self):
        return self._total() > self.width() + 1

    def _total(self):
        n = len(self.clientes)
        return n * self.ancho + max(0, n - 1) * self.sep

    def medir(self, k):
        self.k, self.sep = k, 16 * k
        n, W, base = len(self.clientes), self.width(), entre(366 * k, 190, 440)
        caben = max(1, int((W + self.sep) // (base + self.sep)))
        if n <= caben:
            self.ancho = min((W - self.sep * max(0, n - 1)) / max(1, n), 520 * k) if n else base
        else:                       # se ve un pedazo del siguiente: invita a deslizar
            self.ancho = max(190.0, (W - caben * self.sep) / (caben + 0.32))
        self._deslizar(self._meta, animar=False)
        self.update()

    def _limite(self):
        return max(0.0, self._total() - self.width())

    def rect_de(self, i):
        return QRectF(i * (self.ancho + self.sep) - self.x, self.AIRE, self.ancho, self._alto() - self.AIRE)

    def indice(self, cliente_id):
        return next((i for i, c in enumerate(self.clientes) if c.id == cliente_id), -1)

    # ---------- deslizar ----------
    def _deslizar(self, meta, animar=True, ms=300):
        self._meta = entre(meta, 0.0, self._limite())

        def paso(v):
            self.x = v
            self.update()
        if animar and self.isVisible():
            estilo.animar(self, "_ani_x", self.x, self._meta, ms, paso, QEasingCurve.OutQuart)
        else:
            ani = getattr(self, "_ani_x", None)
            if ani is not None:
                ani.stop()
            paso(self._meta)

    def ver(self, i, animar=True):
        """Desliza lo justo para que el día i se vea completo."""
        if i < 0:
            return
        a = i * (self.ancho + self.sep)
        if a < self._meta:
            self._deslizar(a, animar)
        elif a + self.ancho > self._meta + self.width():
            self._deslizar(a + self.ancho - self.width(), animar)

    def desde(self, i):
        """El día i queda de primero."""
        self._deslizar(max(0, i) * (self.ancho + self.sep), animar=False)

    def wheelEvent(self, e):
        fino = e.pixelDelta()
        if not fino.isNull():               # panel táctil: sigue al dedo
            self._deslizar(self._meta - (fino.x() or fino.y()), animar=False)
        else:
            d = e.angleDelta()
            self._deslizar(self._meta - (d.x() or d.y()) / 120 * (self.ancho + self.sep))
        e.accept()

    # ---------- mouse y teclado ----------
    def _en(self, pos):
        if pos.y() > self._alto() or not self.ancho:
            return -1
        if self._viaje or self._nuevos:      # se están reacomodando: el que se ve ahí ahora (los que se deslizan van encima)
            cuales = [i for i in range(len(self.clientes)) if self._ahora(i).contains(pos)]
            return next((i for i in reversed(cuales) if self.clientes[i].id in self._viaje), cuales[-1] if cuales else -1)
        i = int((pos.x() + self.x) // (self.ancho + self.sep))
        return i if 0 <= i < len(self.clientes) and self.rect_de(i).contains(pos) else -1

    def _riel(self):
        """(riel, pulgar) de la barrita."""
        g = max(5.0, 8 * self.k)
        riel = QRectF(0, self.height() - g, self.width(), g)
        w = max(60.0, riel.width() * self.width() / max(1.0, self._total()))
        x = (riel.width() - w) * (self.x / self._limite() if self._limite() else 0)
        return riel, QRectF(x, riel.top(), w, g)

    def mouseMoveEvent(self, e):
        if self._pos_barra is not None:
            riel, pulgar = self._riel()
            libre = max(1.0, riel.width() - pulgar.width())
            self._deslizar((e.position().x() - self._pos_barra) / libre * self._limite(), animar=False)
            return
        if self._abajo >= 0 or self._arrastre and self._arrastre[4]:
            return self._arrastrar(e.position().x())
        i = self._en(e.position())
        if i != self.encima:
            self.encima = i
            self._alzar()
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.setToolTip(self._ayuda(self.clientes[i]) if i >= 0 else "")
            if i >= 0:
                def paso(t):
                    self._salto = t
                    self.update(self.rect_de(i).toAlignedRect())
                estilo.animar(self, "_ani_salto", 0.0, 1.0, 560, paso, QEasingCurve.Linear)
            self.update()

    @staticmethod
    def _ayuda(c):
        return "\n".join(x for x in (c.festejado, c.evento, c.lugar, c.telefono,
                                     f"{q(c.pagado)} de {q(c.total)}") if x)

    def _alzar(self):
        """El señalado se levanta y el anterior baja."""
        de = dict(self._alza)
        meta = self.clientes[self.encima].id if 0 <= self.encima < len(self.clientes) else None

        def paso(t):
            self._alza = {k: v for k in {*de, meta} if k is not None
                          and ((v := de.get(k, 0.0) + (float(k == meta) - de.get(k, 0.0)) * t) > 0.002)}
            self.update()
        estilo.animar(self, "_ani_alza", 0.0, 1.0, 200, paso)

    def _arrastrar(self, x):
        a = self._arrastre
        if a is None or not self._sobra():
            return
        if not a[4] and abs(x - a[0]) > 7:              # ya no es un clic: se está arrastrando
            a[4], self._abajo = True, -1
            self.setCursor(Qt.ClosedHandCursor)
        if a[4]:
            ahora = time.monotonic()
            nueva = entre(a[1] - (x - a[0]), 0.0, self._limite())
            dt = max(0.004, ahora - a[3])
            a[2] = a[2] * 0.6 + (nueva - self.x) / dt * 0.4
            a[3] = ahora
            self._deslizar(nueva, animar=False)

    def leaveEvent(self, e):
        self.encima = -1
        self._alzar()
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self._sobra() and e.position().y() > self._alto():
            riel, pulgar = self._riel()
            if not pulgar.adjusted(0, -12, 0, 6).contains(e.position()):
                libre = max(1.0, riel.width() - pulgar.width())
                self._deslizar((e.position().x() - pulgar.width() / 2) / libre * self._limite())
                self._pos_barra = pulgar.width() / 2
            else:
                self._pos_barra = e.position().x() - pulgar.x()
            return
        self._abajo = self._en(e.position())
        self._arrastre = [e.position().x(), self.x, 0.0, time.monotonic(), False]
        self._deslizar(self.x, animar=False)            # (tocarla la detiene si venía con impulso)
        self.update()

    def mouseReleaseEvent(self, e):
        self._pos_barra = None
        a, self._arrastre = self._arrastre, None
        if a is not None and a[4]:
            self.setCursor(Qt.ArrowCursor)
            if time.monotonic() - a[3] < 0.08 and abs(a[2]) > 120:       # se soltó en movimiento: sigue y frena
                self._deslizar(self.x + a[2] * 0.32, ms=720)
            return
        i, self._abajo = self._abajo, -1
        self.update()
        if i >= 0 and i == self._en(e.position()):
            self._abrir(i)

    def _abrir(self, i):
        self.ver(i, animar=False)
        self.abierto.emit(self.clientes[i], self.rect_de(i).toRect())

    def keyPressEvent(self, e):
        n = len(self.clientes)
        if e.key() in (Qt.Key_Left, Qt.Key_Right) and n:
            if self.foco < 0:
                self.foco = round(self.x / (self.ancho + self.sep))
            else:
                self.foco = entre(self.foco + (1 if e.key() == Qt.Key_Right else -1), 0, n - 1)
            self.ver(self.foco)
            self.update()
        elif e.key() == Qt.Key_Home and n:
            self.foco = 0
            self.ver(0)
        elif e.key() == Qt.Key_End and n:
            self.foco = n - 1
            self.ver(n - 1)
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and 0 <= self.foco < n:
            self._abrir(self.foco)
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e):
        self.foco = -1
        self.update()

    # ---------- con vida ----------
    def visibles(self):
        return [i for i in range(len(self.clientes)) if self.rect_de(i).left() >= -2 and self.rect_de(i).right() <= self.width() + 2]

    def gesto(self, cliente_id):
        """El dibujo de ese día hace su gesto."""
        i = self.indice(cliente_id)
        if i < 0 or i == self.encima:
            return

        def paso(v):
            self._gestos = {cliente_id: v} if v > 0.001 else {}
            i = self.indice(cliente_id)
            if i >= 0:
                self.update(self.rect_de(i).toAlignedRect())
        gesto(self, "_ani_gesto", paso, 1000)

    def showEvent(self, e):
        super().showEvent(e)
        self.ver_hoy()

    def ver_hoy(self):
        """El punto que late, solo si hay algo hoy."""
        hoy = date.today()
        if estilo.ANIMAR and self.isVisible() and any(c.fecha_evento == hoy for c in self.clientes):
            if not self._late.isActive():
                self._late.start()
        else:
            self._late.stop()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._late.stop()

    def _latir(self):
        if not estilo.ANIMAR or not self.window().isActiveWindow() or not despierto():
            return
        hoy = date.today()
        i = next((i for i, c in enumerate(self.clientes) if c.fecha_evento >= hoy), -1)
        if i < 0 or self.clientes[i].fecha_evento != hoy:
            return
        self._fase = (self._fase + 0.04 / 1.7) % 1.0
        while i < len(self.clientes) and self.clientes[i].fecha_evento == hoy:
            c, r = self._punto_hoy(self.clientes[i], self.rect_de(i))
            self.update(QRectF(c.x() - r * 4, c.y() - r * 4, r * 8, r * 8).toAlignedRect())
            i += 1

    def _punto_hoy(self, c, r):
        """(centro, radio) del punto que late junto a «hoy»."""
        n = self._plano(r.width(), r.height(), c)
        ancho = QFontMetricsF(estilo.chica(32 * n.k, 500)).horizontalAdvance("hoy")
        return QPointF(r.left() + n.x + ancho + 26 * n.k, r.top() + 301 * n.k), 7.5 * n.k

    def _marca(self, c, r, n):
        """(rectángulo, opacidad) del dibujo enorme del fondo; None si no hay espacio libre en medio del día. Al deslizar la
        tira va un poco más despacio que su día, como algo que está más atrás."""
        k = n.k
        arriba, abajo = 330 * k, n.nombre[0][1].y() - 46 * k
        if abajo - arriba < 90 * k:
            return None
        lado = min(r.width() * 1.18, (abajo - arriba) * 1.5, 460 * k)
        alza = max(self._alza.get(c.id, 0.0), self._gestos.get(c.id, 0.0))
        lejos = (r.center().x() - self.width() / 2) / max(1, self.width())
        x = r.right() - lado * 0.36 - 74 * k * lejos - 12 * k * alza
        y = r.top() + (arriba + abajo) / 2 - 8 * k * alza
        return QRectF(x - lado / 2, y - lado / 2, lado, lado), 0.075 + 0.05 * alza

    # ---------- entrar ----------
    def entrar(self, ms=520):
        """Los días que se ven suben uno tras otro."""
        n = min(8, len(self.clientes))
        if not n:
            return

        def paso(v):
            self._entrada = v
            self.update()

        def fin():
            self._entrada = None
            self.update()
        largo = 1 + 0.11 * (n - 1)
        estilo.reservar(ms * largo)
        estilo.animar(self, "_ani_entra", 0.0, largo, round(ms * largo), paso, QEasingCurve.Linear, fin)

    # ---------- reacomodarse ----------
    def _ahora(self, i):
        """Dónde se ve el día i en este momento (si viene de otro lugar, a medio camino)."""
        r = self.rect_de(i)
        de = self._viaje.get(self.clientes[i].id) if self._viaje else None
        return r if de is None else entre_rect(de, r, self._t_viaje)

    def donde_estan(self):
        """{id: (cliente, su lugar)} de los que se ven, para reacomodar() después de cambiar la lista."""
        vista = QRectF(self.rect())
        return {c.id: (c, r) for i, c in enumerate(self.clientes) if (r := self._ahora(i)).intersects(vista)}

    def reacomodar(self, antes, ms=440):
        """La lista cambió: los que se quedan se deslizan a su nuevo lugar, los que ya no están se encogen y los nuevos
        suben."""
        vista = QRectF(self.rect())
        siguen = {c.id for i, c in enumerate(self.clientes) if self.rect_de(i).intersects(vista)}
        self._viaje = {k: r for k, (_, r) in antes.items() if k in siguen}
        self._salen = [(c, r) for k, (c, r) in antes.items() if k not in siguen]
        self._nuevos = {k: j for j, k in enumerate(c.id for c in self.clientes if c.id in siguen and c.id not in antes)}

        def paso(t):
            self._t_viaje = t
            self.update()

        def fin():
            self._viaje, self._salen, self._nuevos = {}, [], {}
            self.update()
        estilo.reservar(ms)
        estilo.animar(self, "_ani_viaje", 0.0, 1.0, ms, paso, estilo.SUAVE, fin)

    # ---------- pintar ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        hoy = date.today()
        primero = int(self.x // (self.ancho + self.sep)) if self.ancho else 0
        for c, r in self._salen:
            t = min(1.0, self._t_viaje * 1.7)
            if t < 1:
                p.save()
                p.setOpacity(1 - t)
                p.translate(r.center())
                p.scale(1 - 0.12 * t, 1 - 0.12 * t)
                p.translate(-r.center())
                self._dia(p, r, c, hoy, -2)
                p.restore()
        orden, sucio = list(enumerate(self.clientes)), QRectF(e.rect())       # (solo los días que hay que repintar)
        if self._viaje:                      # los que se deslizan, encima de los que van llegando
            orden.sort(key=lambda x: x[1].id in self._viaje)
        for i, c in orden:
            r = self._ahora(i)
            if r.right() < 0 or r.left() > self.width() or not self._entrada and not r.adjusted(-2, -20, 2, 4).intersects(sucio):
                continue
            j = self._nuevos.get(c.id) if self._nuevos else None
            p.setOpacity(1.0)
            if j is not None:                # recién llegado
                t = entre(self._t_viaje * 2.2 - min(j, 5) * 0.09 - (0.75 if self._viaje else 0.3), 0.0, 1.0)
                p.setOpacity(t)
                r.translate(0, (1 - t) ** 2 * 80 * self.k)
            if self._entrada is not None:
                t = entre(self._entrada - max(0, i - primero) * 0.11, 0.0, 1.0)
                t = 1 - (1 - t) ** 4
                p.setOpacity(min(1.0, t * 1.6))
                r.translate(0, (1 - t) * 90 * self.k)
            self._dia(p, r, c, hoy, i, medida=self.rect_de(i) if c.id in self._viaje else None)
        p.setOpacity(1.0)
        if self._sobra():
            riel, pulgar = self._riel()
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.c("sup2"))
            p.drawRoundedRect(riel, riel.height() / 2, riel.height() / 2)
            p.setBrush(estilo.c("texto3") if self._pos_barra is None else estilo.c("texto"))
            p.drawRoundedRect(pulgar, riel.height() / 2, riel.height() / 2)
        p.end()

    def _plano(self, w, h, c):
        """Dónde va cada cosa de un día de ese tamaño, desde su esquina."""
        k = min(self.k, w / 330, h / 640)
        x, ancho, px = 34 * k, w - 64 * k, 42 * k
        m = QFontMetricsF(estilo.letra(px, 600))
        renglones = partir(c.festejado, m, ancho, 3 if h - 432 * k > 4 * 52 * k else 2)
        y = h - 88 * k - m.descent() - len(renglones) * 52 * k
        lado, usado = 60 * k, QFontMetricsF(estilo.letra(50 * k)).horizontalAdvance(MESES[c.fecha_evento.month - 1])
        lejos = abs((c.fecha_evento - date.today()).days) > 330
        cabe = usado + (90 * k if lejos else 0) + lado + 20 * k < ancho
        return SimpleNamespace(
            k=k, x=x, ancho=ancho, px=px, lejos=lejos,
            nombre=[(t, QPointF(x, y + j * 52 * k)) for j, t in enumerate(renglones)],
            cantidad=QPointF(x, y + len(renglones) * 52 * k), hecho=38 * k,
            barra=QRectF(x, h - 66 * k, w - 68 * k, 28 * k),
            dibujo=QRectF(w - 32 * k - lado, 30 * k, lado, lado) if cabe else None)

    def _fecha(self, p, c, hoy, n):
        """El mes, el número y cuánto falta."""
        k, blanco, d = n.k, QColor("white"), c.fecha_evento
        p.setPen(blanco)
        p.setFont(estilo.letra(50 * k))
        m = QFontMetricsF(p.font())
        p.drawText(QPointF(n.x, 28 * k + m.ascent()), MESES[d.month - 1])
        if n.lejos:                      # otro año: se dice, chiquito
            w = m.horizontalAdvance(MESES[d.month - 1] + " ")
            p.setFont(estilo.chica(28 * k, 500))
            p.setPen(estilo.alfa(blanco, 215))
            p.drawText(QPointF(n.x + w + 4 * k, 28 * k + m.ascent()), str(d.year))
            p.setPen(blanco)
        p.setFont(estilo.letra(200 * k, 600, -0.045))
        p.drawText(QPointF(n.x - 10 * k, 246 * k), str(d.day))
        p.setFont(estilo.chica(32 * k, 500))
        p.drawText(QPointF(n.x, 312 * k), cuando(d, hoy))

    def _quien(self, p, c, n):
        """Quién es y cuánto debe (o una palomita)."""
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(n.px, 600))
        for t, donde in n.nombre:
            p.drawText(donde, t)
        if c.saldo > 0:
            p.drawText(n.cantidad, QFontMetricsF(p.font()).elidedText(q(c.saldo), Qt.ElideRight, n.ancho))
        else:
            dibujar(p, "hecho", QRectF(n.cantidad.x(), n.cantidad.y() - n.hecho * 0.88, n.hecho, n.hecho), estilo.MANGO)

    def _lamina(self, c, w, h, hoy):
        """El día ya dibujado (sin la barra ni el dibujo del evento, que se mueven solos)."""
        dpr = self.devicePixelRatioF()
        clave = (c.id, c.festejado, c.evento, c.fecha_evento, c.saldo, round(w * 4), round(h * 4), round(self.k * 1000), dpr, hoy)
        hecha = self._laminas.get(clave)
        if hecha is None:
            if len(self._laminas) > 32:
                self._laminas.clear()
            n = self._plano(w, h, c)
            pm = QPixmap(math.ceil(w * dpr), math.ceil(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.color_evento(c.evento)))
            p.drawRoundedRect(QRectF(0, 0, w, h), 30 * n.k, 30 * n.k)
            self._fecha(p, c, hoy, n)
            self._quien(p, c, n)
            p.end()
            hecha = self._laminas[clave] = (pm, n)
        return hecha

    def _lleno(self, c):
        return self.barras.get(c.id, min(1.0, c.pagado / c.total) if c.total else 1.0)

    def _dia(self, p, r, c, hoy, i, vacio=True, medida=None):
        """medida: el tamaño con el que se dibuja si va cambiando de ancho (así se dibuja una vez y solo se recorta)."""
        alza = self._alza.get(c.id, 0.0)
        if i == self._abajo:
            r = r.adjusted(3, 5, -3, -5)
        else:
            r = r.translated(0, -8 * self.k * alza)
        if vacio and c.id == self.sin_contenido:
            k = min(self.k, r.width() / 330, r.height() / 640)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.color_evento(c.evento)))
            p.drawRoundedRect(r, 30 * k, 30 * k)
            return
        recorta = medida is not None and abs(medida.width() - r.width()) + abs(medida.height() - r.height()) > 0.5
        pm, n = self._lamina(c, *((medida.width(), medida.height()) if recorta else (r.width(), r.height())), hoy)
        if recorta:
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.color_evento(c.evento)))
            p.drawRoundedRect(r, 30 * n.k, 30 * n.k)
            p.setClipRect(r.adjusted(0, 0, -16 * n.k, 0), Qt.IntersectClip)
        p.drawPixmap(r.topLeft(), pm)
        fondo = self._marca(c, r, n)
        if fondo is not None:
            donde, tenue = fondo
            p.save()
            p.setClipRect(r, Qt.IntersectClip)
            p.setOpacity(p.opacity() * tenue)
            p.drawPixmap(donde.topLeft(), marca(del_evento(c.evento), round(donde.width()), self.devicePixelRatioF()))
            p.restore()
        if c.fecha_evento == hoy:            # es hoy: un punto que late
            centro, radio = self._punto_hoy(c, r)
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(estilo.MANGO, round(170 * (1 - self._fase))))
            p.drawEllipse(centro, radio * (1 + 2.4 * self._fase), radio * (1 + 2.4 * self._fase))
            p.setBrush(QColor(estilo.MANGO))
            p.drawEllipse(centro, radio, radio)
        if alza > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, round(20 * alza)))
            p.drawRoundedRect(r, 30 * n.k, 30 * n.k)
        if i == self.foco:
            p.setPen(QColor(estilo.MANGO))
            p.setBrush(Qt.NoBrush)
            for d in (4, 5, 6):
                p.drawRoundedRect(r.adjusted(d, d, -d, -d), 26 * n.k, 26 * n.k)
        if n.dibujo is not None:         # qué se celebra: anillos, corona o estrella
            dibujar(p, del_evento(c.evento), n.dibujo.translated(r.topLeft()), QColor("white"),
                    self._salto if i == self.encima else 1.0, self._gestos.get(c.id, 0.0))
        pintar_barra(p, n.barra.translated(r.topLeft()), self._lleno(c), 72)
        if recorta:
            p.restore()

    # ---------- lo que vuela a la página del día ----------
    def partes(self, c, r):
        """Dónde está cada cosa de ese día (r: su lugar), para llevarla a su página o traerla de vuelta."""
        n = self._plano(r.width(), r.height(), c)
        o = r.topLeft()
        return SimpleNamespace(
            dia=True, palabras=[(t, p + o, n.px, 600) for t, p in self._sueltas(n)],
            cantidad=(q(c.saldo), n.cantidad + o, n.px, 600) if c.saldo > 0 else None,
            hecho=QRectF(n.cantidad.x() + o.x(), n.cantidad.y() + o.y() - n.hecho * 0.88, n.hecho, n.hecho),
            barra=(n.barra.translated(o), self._lleno(c)),
            dibujo=n.dibujo.translated(o) if n.dibujo is not None else None, marca=self._marca(c, QRectF(r), n),
            fecha=lambda p: (p.translate(o), self._fecha(p, c, date.today(), n)),
            todo=lambda p: self._dia(p, QRectF(r), c, date.today(), -2, vacio=False))

    @staticmethod
    def _sueltas(n):
        """El nombre, palabra por palabra, con su punto."""
        m, salen = QFontMetricsF(estilo.letra(n.px, 600)), []
        for renglon, donde in n.nombre:
            x = 0.0
            for palabra in renglon.split(" "):
                salen.append((palabra, QPointF(donde.x() + x, donde.y())))
                x += m.horizontalAdvance(palabra + " ")
        return salen


def actores(evento, de, a, dpr=1.0):
    """Los que viajan entre dos «partes» (la del día y la de su página). Lo que no está en las dos, no viaja."""
    abre, barra = de.dia, Barra(de.barra, a.barra)
    salen = [barra]
    if de.marca is not None and a.marca is not None:
        salen.insert(0, Marca(del_evento(evento), de.marca, a.marca, dpr))
    # el nombre: vuelan las palabras que están en el mismo renglón de los dos lados
    guia, quedan = None, [list(de.palabras), list(a.palabras)]
    alturas = [sorted({x[1].y() for x in lado}) for lado in quedan]
    for x, y in zip(de.palabras, a.palabras):
        if x[0] == y[0] and alturas[0].index(x[1].y()) == alturas[1].index(y[1].y()):
            vuela = Palabra(x[0], x[1:], y[1:])
            guia = guia or vuela
            salen.append(vuela)
            quedan[0].remove(x)
            quedan[1].remove(y)
    salen += [Suelta(x[0], x[1:], lado.dia, abre, guia) for lado, sobran in zip((de, a), quedan) for x in sobran]
    if de.cantidad and a.cantidad:
        salen.append(Junto(Palabra(a.cantidad[0], de.cantidad[1:], a.cantidad[1:]), barra, abre))
    elif not de.cantidad and not a.cantidad:
        salen.append(Junto(Figura("hecho", (de.hecho, estilo.MANGO if abre else "white"),
                                  (a.hecho, "white" if abre else estilo.MANGO)), barra, abre))
    if de.dibujo is not None and a.dibujo is not None:
        salen.append(Figura(del_evento(evento), (de.dibujo, "white"), (a.dibujo, "white")))
    return salen


class AgendaInterface(QWidget):
    abrir_cliente = Signal(object, QRect)       # (cliente, su día en esta pantalla)
    abrir_nuevo = Signal(QPointF)

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setObjectName("agenda")
        self.cfg = cfg
        self._todos = []                # todos los clientes de la última lectura de la base
        self.filtro = "viene"
        self.total = 0.0                # lo que te deben
        self._total_visto = 0.0         # el número que se ve (cuenta al cambiar)
        self._firma = None              # registro.firma() de la última lectura
        self._clave_datos = None        # (firma, día): si no cambió, no se relee
        self._firma_archivo = None      # fecha/tamaño del archivo en la última revisión (ver _vigilar)
        self._sucio = True
        self._vueltas = 0
        self._primera = True

        self.buscar = _Buscar(self)
        self.buscar.textChanged.connect(lambda *_: self._t_buscar.start())
        self._t_buscar = QTimer(self)
        self._t_buscar.setSingleShot(True)
        self._t_buscar.setInterval(150)
        self._t_buscar.timeout.connect(lambda: self._aplicar())
        self.filtros = _Filtros(self)
        self.filtros.elegido.connect(self._filtrar)
        self.tira = Tira(self)
        self.tira.abierto.connect(lambda c, r: self.abrir_cliente.emit(c, r.translated(self.tira.pos())))
        self.nuevo = _Nuevo(self)
        self.nuevo.clicked.connect(self._pedir_nuevo)
        self.b_todos = Boton("Ver todos", "suave", 24, sobre_color=False, parent=self, dibujo="todos")
        self.buscar.abre.connect(lambda _: self._acomodar_arriba())
        self.b_todos.clicked.connect(self._quitar_filtros)
        self.b_todos.hide()
        self._v_vacio = 0.0
        self.vida = Vida(self, self._quienes)
        self.buscar.textChanged.connect(lambda *_: self.vida.callar())

    def _quienes(self):
        """A quién le toca hacer su gesto: los días que se ven, uno por uno, y la columna de «nuevo»."""
        t = self.tira
        if not t.clientes:
            return [self._buscar_vacio, self.nuevo.gesto]
        return [lambda k=t.clientes[i].id: t.gesto(k) for i in t.visibles()] + [self.nuevo.gesto]

    def _buscar_vacio(self):
        """(Sin días a la vista) La lupa da una vuelta buscando."""
        def paso(t):
            self._v_vacio = t if t < 1 else 0.0
            self.update(self.tira.geometry())
        estilo.animar(self, "_ani_vacio", 0.0, 1.0, 1700, paso, QEasingCurve.InOutSine)

    # ---------- medidas ----------
    def _acomodar(self):
        k = self.k = escala(self)
        m = self.margen = max(26, round(64 * k * min(1.4, max(1.0, self.width() / self.height() / 1.7778))))
        W, H = self.width(), self.height()
        arriba = 48 + round(214 * k)
        abajo = H - max(20, round(44 * k))
        w_nuevo = round(entre(292 * k, 150, 330))
        self.nuevo.k = min(k, w_nuevo / 260)
        aire = Tira.AIRE
        self.nuevo.setGeometry(W - m - w_nuevo, arriba - aire, w_nuevo, abajo - arriba + aire)
        self.tira.setGeometry(m, arriba - aire, W - 2 * m - w_nuevo - round(16 * k), abajo - arriba + aire)
        self.tira.medir(k)
        # (la columna mango mide lo mismo que los días aunque debajo de ellos vaya la barrita)
        self.nuevo.resize(w_nuevo, round(self.tira._alto()))
        px = max(14, round(24 * k))
        self.buscar.escalar(px)
        ancho_b = round(entre(420 * k, 200, 460))
        alto_b = round(px * 2.1)
        self.filtros.poner(self.filtros.opciones, self.filtro, max(14, round(23 * k)))
        self._medidas = (W - m, arriba, ancho_b, alto_b, k, m)
        self._acomodar_arriba()
        self.b_todos.escalar(max(15, round(27 * k)))
        self.b_todos.move(m + round(24 * k), abajo - round(24 * k) - self.b_todos.height())
        self.update()

    def _acomodar_arriba(self):
        """Los filtros a la derecha y la lupa a su izquierda, que se abre hacia el total."""
        derecha, arriba, ancho_b, alto_b, k, m = self._medidas
        self.filtros.move(derecha - self.filtros.width(), arriba - round(46 * k) - self.filtros.height())
        alto_b = self.filtros.height() if self.filtros.opciones else alto_b
        w = round(alto_b + (ancho_b - alto_b) * self.buscar.t)
        y = self.filtros.y() if self.filtros.opciones else arriba - round(46 * k) - alto_b
        self.buscar.setGeometry(self.filtros.x() - round(12 * k) - w, y, w, alto_b)
        # el total usa lo que queda a la izquierda (con la lupa cerrada: abrirla no lo achica, lo tapa un momento)
        self._ancho_titulo = self.filtros.x() - round(12 * k) - alto_b - m - round(40 * k)
        self.update(0, 0, self.width(), arriba)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar()

    def event(self, e):
        if e.type() == QEvent.ToolTip and e.pos().y() < self.tira.y() and e.pos().x() < self._ancho_titulo:
            QToolTip.showText(e.globalPos(), "Lo que te deben", self)
            return True
        return super().event(e)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() in (QEvent.PaletteChange, QEvent.StyleChange) and hasattr(self, "k"):
            QTimer.singleShot(0, self._acomodar)

    # ---------- pintar ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), estilo.c("fondo"))
        k = getattr(self, "k", 1.0)
        # el anillo de lo ya cobrado y, al lado, lo que te deben
        final = q(round(max(self.total, self._total_visto)))
        px = 152 * k
        px = estilo.que_quepa(final, px, self._ancho_titulo - px * 1.12, 600, -0.028, 24)
        base = self.tira.y() + Tira.AIRE - 58 * k
        lado = px * 0.86
        todo = sum(c.total for c in self._todos)
        debe = self._total_visto
        nada = self.total <= 0 and debe < 1
        r = QRectF(self.margen, base - px * 0.78, lado, lado)
        dibujar(p, "hecho" if nada and self._todos else "pago", r, estilo.c("texto"), 1.0, 0.0,
                f=max(0.0, 1 - debe / todo) if todo else 0.0)
        p.setFont(estilo.letra(px, 600, -0.028))
        p.setPen(estilo.c("texto"))
        p.drawText(QPointF(self.margen + lado + px * 0.2, base), q(round(debe)))
        if not self.tira.clientes:
            self._pintar_vacio(p, k)
        p.end()

    def _pintar_vacio(self, p, k):
        """Sin días que mostrar: tres columnas en silueta y qué pasó, en un dibujo."""
        t = self.tira.geometry().adjusted(0, Tira.AIRE, 0, 0)
        n, sep = 3, 16 * k
        w = min(366 * k, (t.width() - sep * (n - 1)) / n)
        texto = self.buscar.text().strip()
        for i in range(n):
            r = QRectF(t.x() + i * (w + sep), t.y(), w, t.height())
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(estilo.c("texto"), 15 - 4 * i))
            p.drawRoundedRect(r, 30 * k, 30 * k)
        c = QRectF(t.x() + w / 2 - 75 * k, t.y() + t.height() / 2 - 75 * k, 150 * k, 150 * k)
        u = self._v_vacio * 2 * math.pi
        if not self._todos:                  # todavía no hay nadie: lo que va a ir aquí
            for i, nombre in enumerate(("boda", "xv", "fiesta")):
                v = max(0.0, math.sin(u - i * 0.9)) if u else 0.0
                dibujar_suave(p, nombre, c.translated(i * (w + sep), 0), estilo.c("texto"), 0.42 - 0.12 * i, 1.0, v)
            return
        if texto:                            # la lupa busca en círculos
            c.translate(34 * k * math.sin(u), 26 * k * math.sin(2 * u) * 0.7)
        dibujar_suave(p, "lupa" if texto else "hecho" if self.filtro == "deben" else "agenda", c, estilo.c("texto"), 0.55)
        if texto and self._todos:
            p.setFont(estilo.letra(44 * k, 500))
            m = QFontMetricsF(p.font())
            p.setPen(estilo.c("texto"))
            p.drawText(QRectF(t.x() + 20 * k, c.bottom() + 16 * k, w - 40 * k, 70 * k), Qt.AlignCenter,
                       m.elidedText(f"«{texto}»", Qt.ElideRight, w - 40 * k))

    # ---------- datos ----------
    def showEvent(self, e):
        super().showEvent(e)
        if self._clave_datos is None:
            self.refrescar()            # la primera vez, antes de pintarse
            if estilo.ANIMAR and self.tira.clientes:
                self.tira._entrada = 0.0
                QTimer.singleShot(90, self.tira.entrar)
        else:                           # las demás, después: si nada cambió, ni se relee
            QTimer.singleShot(0, lambda: self.isVisible() and self.refrescar(forzar=self._sucio))
        if not hasattr(self, "_t_vigia"):
            self._t_vigia = QTimer(self)    # Cinema Reservas puede agregar o cambiar clientes mientras tanto
            self._t_vigia.timeout.connect(self._vigilar)
        self._t_vigia.start(3000)

    def hideEvent(self, e):
        super().hideEvent(e)
        if hasattr(self, "_t_vigia"):
            self._t_vigia.stop()
        registro.soltar()               # mientras no se ve, historial.db no queda abierto

    def datos_cambiados(self):
        """Otra pantalla (o Cinema Reservas) guardó algo: se relee ya si se ve; si no, al volver."""
        self._sucio = True
        if self.isVisible():
            self.refrescar()

    def _vigilar(self):
        """Cada 3 s mientras se ve: primero la fecha del archivo (instantáneo, sin abrir la base); solo si cambió
        —o cada 30 s, por si acaso— se consulta la firma. Si Reservas tiene la base ocupada, a la próxima."""
        self._vueltas += 1
        fa = registro.firma_archivo()
        if fa == self._firma_archivo and self._vueltas % 10 and not self._sucio:
            return
        self.refrescar(forzar=self._sucio)

    espera = False                  # se está mostrando a alguien recién borrado, hasta que su página regrese a su día

    def refrescar(self, *_, forzar=True):
        """Lee el historial en una sola vuelta. forzar=False: si nada cambió, no hace nada."""
        if self.espera:
            return
        fa = registro.firma_archivo()
        try:
            firma = registro.firma()
            clave = (firma, date.today())
            if not forzar and clave == self._clave_datos:
                self._firma_archivo = fa
                return
            todos = registro.clientes()
        except Exception:               # base ocupada (Cinema Reservas escribiendo): se reintenta después
            self._sucio = True
            return
        self._sucio = False
        self._clave_datos, self._firma_archivo = clave, fa
        self._todos = sorted(todos, key=lambda c: (c.fecha_evento, c.id))
        self._poner_total(sum(c.saldo for c in todos))
        self._aplicar()
        if self._primera and self._todos:
            self._primera = False
            self._ir_a_hoy()

    def _poner_total(self, total):
        self.total = total
        if not self.isVisible() or getattr(self, "_congelado", False):
            if not getattr(self, "_congelado", False):
                self._total_visto = total
            return

        def paso(v):
            self._total_visto = v
            self.update(0, 0, self.width(), self.tira.y())
        estilo.animar(self, "_ani_total", self._total_visto, total, 620, paso, QEasingCurve.InOutCubic)

    def _aplicar(self, mover=True):
        """Búsqueda y filtro sobre los clientes ya leídos (escribir en el buscador no toca la base)."""
        self._t_buscar.stop()
        hoy = date.today()
        viene = [c for c in self._todos if c.fecha_evento >= hoy]
        deben = [c for c in self._todos if c.fecha_evento < hoy and c.saldo > 0]
        if self.filtro == "deben" and not deben:
            self.filtro = "viene"
        opciones = [("viene", "Lo que viene", len(viene))]
        if deben:
            opciones.append(("deben", "Pasados que deben", len(deben)))
        opciones.append(("todos", "Todos", len(self._todos)))
        self.filtros.opciones = opciones if self._todos else []
        texto = self.buscar.text().strip()
        lista = registro.buscar(self._todos, texto) if texto else \
            {"viene": viene, "deben": deben, "todos": self._todos}[self.filtro]
        antes = [c.id for c in self.tira.clientes]
        cambia = [c.id for c in lista] != antes
        estaban = self.tira.donde_estan() if cambia and mover and self.isVisible() and not getattr(self, "_congelado", False) else None
        self.tira.clientes = list(lista)
        self.tira.ver_hoy()
        self.b_todos.setVisible(bool(self._todos) and not lista)
        self._acomodar()
        if texto and cambia:
            self.tira.desde(0)
        if estaban is not None and self.tira._entrada is None:
            self.tira.reacomodar(estaban)

    def _ir_a_hoy(self):
        hoy = date.today()
        i = next((i for i, c in enumerate(self.tira.clientes) if c.fecha_evento >= hoy), len(self.tira.clientes) - 1)
        self.tira.desde(i)

    def _filtrar(self, clave):
        estaban = self.tira.donde_estan()
        self.filtro = clave
        if self.buscar.text():
            self.buscar.blockSignals(True)
            self.buscar.clear()
            self.buscar.blockSignals(False)
            self.buscar._abrir()
        self._aplicar(mover=False)
        if clave == "deben":
            self.tira.desde(len(self.tira.clientes))      # el más reciente a la vista
        else:
            self._ir_a_hoy()
        if self.isVisible():
            self.tira.reacomodar(estaban)

    def _quitar_filtros(self):
        self._filtrar("todos" if self.filtro != "todos" or not self.buscar.text() else "viene")

    # ---------- abrir y cerrar un día ----------
    def _pedir_nuevo(self):
        self.abrir_nuevo.emit(QPointF(self.nuevo.geometry().center()))

    def poner_borrador(self, nombre):
        if nombre != self.nuevo.borrador:
            self.nuevo.borrador = nombre
            self.nuevo.update()

    def preparar_vuelta(self, cliente_id):
        """La foto de la página tapa la pantalla: se relee, se deja a la vista el día y se dice dónde está (o None).
        El total y su barra se quedan como estaban hasta terminar_vuelta()."""
        antes = {c.id: (min(1.0, c.pagado / c.total) if c.total else 1.0) for c in self._todos}
        self._congelado = True
        self.refrescar(forzar=self._sucio)           # (con «espera» no se relee)
        if cliente_id is None:
            return None
        i = self.tira.indice(cliente_id)
        if i < 0:                       # con el filtro o la búsqueda de ahora no saldría
            self.buscar.blockSignals(True)
            self.buscar.clear()
            self.buscar.blockSignals(False)
            self.buscar._abrir()
            for filtro in ("viene", "deben", "todos"):
                self.filtro = filtro
                self._aplicar()
                i = self.tira.indice(cliente_id)
                if i >= 0:
                    break
        if i < 0:
            return None
        self.tira.ver(i, animar=False)
        self.tira.barras = {cliente_id: antes.get(cliente_id, 0.0)}
        return self.tira.rect_de(i).toRect().translated(self.tira.pos())

    def terminar_vuelta(self, cliente_id):
        """La cortina ya es el día: su barra se llena y el total cuenta."""
        self._congelado = False
        self._poner_total(self.total)
        c = next((c for c in self._todos if c.id == cliente_id), None)
        if c is None or cliente_id not in self.tira.barras:
            return
        fin = min(1.0, c.pagado / c.total) if c.total else 1.0

        def paso(v):
            self.tira.barras = {cliente_id: v}
            self.tira.update()
        estilo.animar(self.tira, "_ani_barra", self.tira.barras[cliente_id], fin, 700, paso, QEasingCurve.InOutCubic,
                      lambda: self.tira.barras.clear())

    def enfocar_busqueda(self):
        self.buscar.setFocus()
        self.buscar.selectAll()

