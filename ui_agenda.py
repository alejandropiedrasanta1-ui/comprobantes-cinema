"""La agenda: lo que te deben y tus eventos, cada uno en su día. Solo salen los días que tienen evento.

Arriba, el anillo de lo cobrado con lo que te deben, el buscador y los filtros, como dibujos; abajo, una tira de días que
se desliza (rueda del mouse, flechas, arrastrándola o en su línea del tiempo). El próximo evento va en grande.
Se tocan para cobrar o ver sus comprobantes; «Nuevo comprobante» queda siempre a la derecha."""
import math
import time
from datetime import date
from types import SimpleNamespace

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QLineEdit, QWidget

import estilo
import globos
import registro
from dibujos import del_evento, dibujar, dibujar_suave, frena, marca, rodar, salta
from frase import cuando
from piezas import Boton, Fiesta, entre
from vida import Motor, Resorte, Vida, despierto, gesto
from vuelo import Barra, Bloque, Figura, Junto, Marca, Palabra, Suelta, entre_rect, pintar_barra
from ui_comun import CTRL, MESES, NOMBRES_PAQUETE, q, telefono_corto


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
        globos.ayuda(self, f"Nombre, teléfono, paquete o lugar ({CTRL}F)")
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
        self.resize(math.ceil(x - px * 0.35) if opciones else 1, math.ceil(px * 2.1))        # (termina donde terminan los días)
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
        globos.ayuda(self, next((texto for c, texto, _ in self.opciones if c == k), ""))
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
        self._sube = 1.0                     # al abrir el programa: 0 en el piso, 1 en su sitio (y entonces llega su +)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Nuevo comprobante")
        globos.ayuda(self, f"Nuevo comprobante ({CTRL}N)")

    def _paso(self, v):
        self._encima = v
        self.update()

    def gesto(self):
        if not self.underMouse():
            gesto(self, "_ani", self._paso, 760)

    def entrar(self, espera):
        """Se levanta del piso después de los días, y su + llega girando."""
        def paso(v):
            self._sube = max(0.0, v)
            self.update()
        self._sube = 0.0
        estilo.animar(self, "_ani_sube", -espera / 900, 1.0, 900 + espera, paso, QEasingCurve.Linear)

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
        r, k = self.lugar(), self.k
        if self._sube < 1:
            if self._sube <= 0:
                return
            u = salta(self._sube / 0.72)
            r.setTop(r.bottom() - r.height() * (u if u < 1 else 1 + (u - 1) * 0.2))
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

    def lugar(self):
        """La columna como se ve (levantada si se señala), desde su esquina."""
        return QRectF(self.rect()).adjusted(0, Tira.AIRE, 0, 0).translated(0, -8 * self.k * self._encima)

    def mas(self, r):
        """(centro, lado) del más en la columna r."""
        lado = 96 * self.k
        return QPointF(r.left() + 34 * self.k + lado / 2, r.top() + 46 * self.k + lado / 2), lado

    def contenido(self, p, r, mas=True):
        """El más y, si hay un comprobante a medias, de quién es (en r)."""
        k, tinta = self.k, QColor(estilo.TINTA)
        p.setPen(Qt.NoPen)
        p.setBrush(tinta)
        (c, lado), g = self.mas(r), 14 * k
        if mas:
            p.save()
            p.translate(c)
            p.rotate(90 * self._encima)
            if self._sube < 1:
                llega = max(0.001, salta((self._sube - 0.4) / 0.6))
                p.rotate(-200 * (1 - llega))
                p.scale(llega, llega)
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
    """Los días, uno al lado del otro. El próximo evento es el protagonista: más ancho y con sus datos a la vista. Todo pintado
    (sin un widget por cliente): con cientos sigue siendo fluida, porque lo escrito de cada día se dibuja una vez (_lamina).

    Se mueve con resortes: con la rueda va de día en día, arrastrada sigue con impulso y se detiene justo en un día, los días
    se separan un poco con la velocidad y en las orillas se comprimen en vez de cortarse. Debajo, la línea del tiempo: un
    punto por evento y los meses; se toca o se arrastra para ir a cualquier parte."""
    abierto = Signal(object, QRect)
    movida = Signal()                        # cambió lo que se ve

    LINEA = 66                               # lo que ocupa la línea del tiempo
    AIRE = 12                                # arriba, para que el día señalado se levante sin cortarse

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clientes, self.k = [], 1.0
        self.ancho = self.sep = 0.0
        self.proximo, self.gana = -1, 1.55   # cuál es el protagonista y cuántas veces más ancho es
        self.rx = Resorte(0.0, 150, 0.9)     # cuánto está deslizada
        self.estira = Resorte(0.0, 170, 0.8)                     # cuánto se separan los días por la velocidad (-1 a 1)
        self.lupa = Resorte(0.0, 260, 0.8)   # la línea del tiempo crece bajo el mouse
        self._alza = {}                      # id → resorte: cuánto está levantado (el señalado)
        self.golpe, self._golpeado = Resorte(0.0, 250, 0.34), None      # algo cayó en ese día: se hunde y empuja a los de al lado
        self.encima = self.foco = -1
        self._salto = 1.0                    # el dibujo del día señalado: 0 → 1 mientras salta
        self._entrada = None                 # 0 → … mientras los días se levantan uno tras otro (None: ya están)
        self._viaje, self._salen, self._nuevos, self._t_viaje = {}, [], {}, 1.0      # al buscar o filtrar: de dónde viene cada día
        self._gestos = {}                    # id → cuánto va de su gesto el dibujo de ese día
        self._late = QTimer(self)            # si hay algo hoy: un punto que late
        self._late.setInterval(40)
        self._late.timeout.connect(self._latir)
        self._fase = 0.0
        self._laminas, self._cartas, self._nombres = {}, {}, {}
        self._arrastre = None                # [x del mouse, x de la tira, velocidad, momento, ya se arrastra]
        self.sin_contenido = None            # id del día que la cortina está abriendo o cerrando
        self.barras = {}                     # id → proporción pagada que se ve ahora (se anima al cobrar)
        self.palomas = {}                    # id → cuánto va de trazada su palomita (al terminar de pagar)
        self._abajo = -1
        self.con_linea = False               # guardarle su lugar aunque lo que se ve quepa (al buscar: que nada brinque)
        self._sobraba, self._ve_linea, self.caben = False, 1.0, 1
        self._en_linea = None                # x del mouse sobre la línea del tiempo
        self._sobre_linea = False
        self._jala_linea = None              # se está arrastrando: a qué distancia del centro de la ventanita se tomó
        self.motor = Motor(self, self._paso, self._quieto)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---------- medidas ----------
    @property
    def x(self):
        return self.rx.x

    def poner(self, clientes):
        self.clientes = clientes
        hoy = date.today()
        self.proximo = next((i for i, c in enumerate(clientes) if c.fecha_evento >= hoy), -1)
        self.ver_hoy()

    def _alto(self):
        """Hasta dónde llegan los días (debajo va la línea del tiempo)."""
        return self.height() - (max(46.0, self.LINEA * self.k) if self.con_linea or self._sobra() else 0)

    def _sobra(self):
        return self._total() > self.width() + 1

    def _w(self, i):
        return self.ancho * (self.gana if i == self.proximo else 1.0)

    def _izq(self, i):
        """Dónde empieza el día i en la tira completa."""
        return i * (self.ancho + self.sep) + ((self.gana - 1) * self.ancho if 0 <= self.proximo < i else 0.0)

    def _total(self):
        n = len(self.clientes)
        return self._izq(n - 1) + self._w(n - 1) if n else 0.0

    def medir(self, k):
        self.k, self.sep = k, 16 * k
        n, W, base = len(self.clientes), self.width(), entre(366 * k, 190, 440)
        self.gana = 1.55 if W >= 800 else 1.3
        extra = self.gana - 1 if self.proximo >= 0 else 0.0
        caben = self.caben = max(1, int((W + self.sep - extra * base) // (base + self.sep)))
        if n <= caben:
            self.ancho = min((W - self.sep * max(0, n - 1)) / max(1, n + extra), 520 * k) if n else base
        else:                       # se ve un pedazo del siguiente: invita a deslizar
            self.ancho = max(180.0, (W - caben * self.sep) / (caben + extra + 0.32))
        self._deslizar(self.rx.meta, animar=False)
        sobra = self._sobra()
        if sobra != self._sobraba:           # la línea del tiempo aparece poco a poco
            self._sobraba = sobra

            def paso(v):
                self._ve_linea = v
                self.update()
            estilo.animar(self, "_ani_linea", 0.0, 1.0, 380 if sobra and self.isVisible() else 0, paso)
        self.update()

    def _limite(self):
        return max(0.0, self._total() - self.width())

    def rect_de(self, i):
        """El lugar del día i (sin lo que se estira al moverse)."""
        return QRectF(self._izq(i) - self.x, self.AIRE, self._w(i), self._alto() - self.AIRE)

    def indice(self, cliente_id):
        return next((i for i, c in enumerate(self.clientes) if c.id == cliente_id), -1)

    # ---------- movimiento ----------
    def _deslizar(self, meta, animar=True):
        self.rx.meta = entre(meta, 0.0, self._limite())
        if animar and self.isVisible():
            self.motor.despertar()
        else:
            self.rx.ya()
            self.estira.ya(0.0)
            self.update()
            self.movida.emit()

    def _paso(self, dt):
        """Un instante de lo que se mueve con resortes."""
        arrastra = self._arrastre is not None and self._arrastre[4]
        vivo = arrastra or self.rx.paso(dt)
        v = self._arrastre[2] if arrastra else self.rx.v
        if arrastra and time.monotonic() - self._arrastre[3] > 0.05:       # el mouse está quieto
            self._arrastre[2] = v = v * 0.7
        self.estira.meta = entre(v / (3600 * self.k), -1.0, 1.0) if abs(v) > 30 else 0.0
        vivo |= self.estira.paso(dt) | self.lupa.paso(dt) | self.golpe.paso(dt)
        todo, suben = vivo or self._viaje or self._entrada is not None, list(self._alza)
        for c in suben:
            r = self._alza[c]
            if r.paso(dt):
                vivo = True
            elif not r.meta:
                del self._alza[c]
        if todo or not suben:
            self.update()
        else:                                # solo sube o baja un día: los demás no se vuelven a pintar
            for i, c in enumerate(self.clientes):
                if c.id in suben:
                    self.update(self.rect_de(i).adjusted(-3, -self.AIRE, 3, 4).toAlignedRect())
        self.movida.emit()
        return vivo

    def _quieto(self):
        for r in (self.rx, self.estira, self.lupa, self.golpe, *self._alza.values()):
            r.ya()
        self._alza = {c: r for c, r in self._alza.items() if r.meta}
        self.update()
        self.movida.emit()

    def recibir(self, cliente_id):
        """El comprobante cayó en ese día."""
        self._golpeado = cliente_id
        self.golpe.v = 21.0
        self.motor.despertar()

    def alza(self, cliente_id):
        r = self._alza.get(cliente_id)
        return r.x if r is not None else 0.0

    def _cercano(self, x):
        """El día cuyo borde queda más cerca de ese lugar de la tira."""
        n = len(self.clientes)
        return min(range(n), key=lambda i: abs(self._izq(i) - x)) if n else 0

    def ver(self, i, animar=True):
        """Desliza lo justo para que el día i se vea completo."""
        if i < 0:
            return
        a, w = self._izq(i), self._w(i)
        if a < self.rx.meta:
            self._deslizar(a, animar)
        elif a + w > self.rx.meta + self.width():
            self._deslizar(a + w - self.width(), animar)
        elif not animar:
            self._deslizar(self.rx.meta, animar=False)

    def desde(self, i, animar=False):
        """El día i queda de primero."""
        self._deslizar(self._izq(max(0, i)), animar)

    def lejos_de_hoy(self):
        """¿El próximo evento quedó fuera de la vista?"""
        if not 0 <= self.proximo < len(self.clientes) or not self._sobra():
            return False
        a = self._izq(self.proximo) - self.rx.meta
        return a < -self._w(self.proximo) * 0.5 or a > self.width() - self._w(self.proximo) * 0.5

    def wheelEvent(self, e):
        fino = e.pixelDelta()
        if not fino.isNull():               # panel táctil: sigue al dedo
            self._deslizar(self.rx.meta - (fino.x() or fino.y()), animar=False)
        else:                               # rueda: de día en día (y en la orilla rebota)
            d = e.angleDelta()
            pasos = -(d.x() or d.y()) / 120
            i = entre(self._cercano(self.rx.meta) + (round(pasos) or (1 if pasos > 0 else -1)), 0, max(0, len(self.clientes) - 1))
            meta = entre(self._izq(i), 0.0, self._limite())
            if meta == self.rx.meta and self._sobra() and abs(self.rx.x - meta) < 2:
                self.rx.v = 900 * self.k * (1 if pasos > 0 else -1)
            self._deslizar(meta)
        e.accept()

    # ---------- la línea del tiempo ----------
    def _punto(self, i):
        """Dónde está el punto del día i."""
        return (self._izq(i) + self._w(i) / 2) / max(1.0, self._total()) * self.width()

    def _ventanita(self):
        """(desde, hasta) lo que se ve ahora, sobre la línea."""
        t = max(1.0, self._total())
        return self.x / t * self.width(), (self.x + self.width()) / t * self.width()

    def _y_linea(self):
        return self._alto() + (self.height() - self._alto()) * 0.42

    def _de_linea(self, x):
        """El día cuyo punto está más cerca de x."""
        n = len(self.clientes)
        return min(range(n), key=lambda i: abs(self._punto(i) - x)) if n else -1

    def _senalar_linea(self, x):
        if self.lupa.meta != float(x is not None):       # (_en_linea no sirve para saberlo: al salir se queda hasta que se encoge)
            self.lupa.meta = float(x is not None)
            self.motor.despertar()
        self._en_linea = x if x is not None else self._en_linea if self.lupa.x > 0.02 and estilo.ANIMAR else None
        self._sobre_linea = x is not None
        self.update(0, int(self._alto()) - 60, self.width(), self.height() - int(self._alto()) + 60)

    def _ir_con_linea(self, x):
        t = max(1.0, self._total())
        self._deslizar((x - self._jala_linea) / self.width() * t - self.width() / 2)

    # ---------- mouse y teclado ----------
    def _en(self, pos):
        """El día que se ve ahí ahora."""
        if pos.y() > self._alto() or not self.ancho or not 0 <= pos.x() <= self.width():
            return -1
        cuales = [i for i in range(len(self.clientes)) if self._ahora(i).contains(pos)]
        if self._viaje:                      # se están reacomodando: los que se deslizan van encima
            return next((i for i in reversed(cuales) if self.clientes[i].id in self._viaje), cuales[-1] if cuales else -1)
        return cuales[-1] if cuales else -1

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._jala_linea is not None:
            self._senalar_linea(pos.x())
            return self._ir_con_linea(pos.x())
        if self._abajo >= 0 or self._arrastre and self._arrastre[4]:
            return self._arrastrar(pos.x())
        abajo = self._sobra() and pos.y() > self._alto()
        if abajo or self._sobre_linea:
            self._senalar_linea(pos.x() if abajo else None)
        self._senalar(-1 if abajo else self._en(pos), abajo)

    def _senalar(self, i, linea=False):
        self.setCursor(Qt.PointingHandCursor if i >= 0 or linea else Qt.ArrowCursor)
        if i == self.encima:
            return
        self.encima = i
        meta = self.clientes[i].id if i >= 0 else None
        for c, r in self._alza.items():
            r.meta = float(c == meta)
        if meta is not None:
            self._alza.setdefault(meta, Resorte(0.0, 260, 0.58)).meta = 1.0
            globos.ayuda(self, self._ayuda(self.clientes[i]))

            def paso(t):
                self._salto = t
                self.update(self.rect_de(i).toAlignedRect())
            estilo.animar(self, "_ani_salto", 0.0, 1.0, 560, paso, QEasingCurve.Linear)
        else:
            globos.ayuda(self, "")
        self.motor.despertar()

    @staticmethod
    def _ayuda(c):
        return "\n".join(x for x in (c.festejado, c.evento, c.lugar, c.telefono,
                                     f"{q(c.pagado)} de {q(c.total)}") if x)

    def _arrastrar(self, x):
        a = self._arrastre
        if a is None or not self._sobra():
            return
        if not a[4] and abs(x - a[0]) > 7:              # ya no es un clic: se está arrastrando
            a[4], self._abajo = True, -1
            self.setCursor(Qt.ClosedHandCursor)
        if a[4]:
            ahora, limite = time.monotonic(), self._limite()
            nueva = a[1] - (x - a[0])
            if nueva < 0:                                # más allá de la orilla: cuesta, como una liga
                nueva = nueva * 0.3
            elif nueva > limite:
                nueva = limite + (nueva - limite) * 0.3
            dt = max(0.004, ahora - a[3])
            a[2] = a[2] * 0.6 + (nueva - self.rx.x) / dt * 0.4
            a[3] = ahora
            self.rx.x, self.rx.v, self.rx.meta = nueva, 0.0, nueva
            self.motor.despertar()
            self.update()

    def leaveEvent(self, e):
        self._senalar(-1)
        if self._sobre_linea:
            self._senalar_linea(None)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position()
        if self._sobra() and pos.y() > self._alto():
            a, b = self._ventanita()
            self._jala_linea = pos.x() - (a + b) / 2 if a <= pos.x() <= b else 0.0
            self._senalar_linea(pos.x())
            return self._ir_con_linea(pos.x())
        self._abajo = self._en(pos)
        self._arrastre = [pos.x(), self.x, 0.0, time.monotonic(), False]
        self.rx.meta, self.rx.v = entre(self.x, 0.0, self._limite()), 0.0            # (tocarla la detiene si venía con impulso)
        self.update()

    def mouseReleaseEvent(self, e):
        if self._jala_linea is not None:                 # termina justo en un día
            self._jala_linea = None
            return self._deslizar(self._izq(self._cercano(self.rx.meta)))
        a, self._arrastre = self._arrastre, None
        if a is not None and a[4]:
            self.setCursor(Qt.ArrowCursor)
            self.rx.v = a[2] if time.monotonic() - a[3] < 0.08 else 0.0
            return self._deslizar(self._izq(self._cercano(entre(self.x + self.rx.v * 0.28, 0.0, self._limite()))))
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
                self.foco = self._cercano(self.rx.meta)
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
            tocan = {cliente_id, *self._gestos}              # (el que iba a medio gesto también vuelve a su sitio)
            self._gestos = {cliente_id: v} if v > 0.001 else {}
            for i in map(self.indice, tocan):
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
        self._arrastre = self._jala_linea = self._en_linea = None
        self._sobre_linea, self.encima, self.lupa.meta = False, -1, 0.0
        for r in self._alza.values():
            r.meta = 0.0
        self.rx.meta = entre(self.rx.meta, 0.0, self._limite())
        self.motor.parar()
        self._quieto()

    def _latir(self):
        if not estilo.ANIMAR or not self.window().isActiveWindow() or not despierto():
            return
        hoy, i = date.today(), self.proximo
        if i < 0 or i >= len(self.clientes) or self.clientes[i].fecha_evento != hoy:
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
        """(rectángulo, opacidad) del dibujo enorme del fondo; None si no hay espacio libre en medio del día."""
        k = n.k
        arriba, abajo = 330 * k, n.nombre[0][1].y() - 46 * k
        if abajo - arriba < 90 * k:
            return None
        lado = min(r.width() * 1.18, (abajo - arriba) * (2.1 if n.gran else 1.5), (640 if n.gran else 460) * k)
        alza = max(entre(self.alza(c.id), 0.0, 1.3), self._gestos.get(c.id, 0.0))
        x = r.right() - lado * 0.36 - 12 * k * alza
        y = r.top() + (arriba + abajo) / 2 - 8 * k * alza
        return QRectF(x - lado / 2, y - lado / 2, lado, lado), 0.075 + 0.05 * alza

    # ---------- entrar ----------
    def entrar(self, ms=640):
        """Los días que se ven se levantan del piso uno tras otro, y luego se llenan sus barras."""
        n = min(8, len(self.clientes))
        if not n:
            return

        def paso(v):
            self._entrada = v
            self.update()

        def fin():
            self._entrada = None
            self.update()
        largo = 1.55 + 0.11 * (n - 1)
        estilo.reservar(ms * largo)
        estilo.animar(self, "_ani_entra", 0.0, largo, round(ms * largo), paso, QEasingCurve.Linear, fin)

    # ---------- reacomodarse ----------
    def _ahora(self, i):
        """Dónde se ve el día i en este momento: a medio camino si viene de otro lugar, y separado si la tira va rápido."""
        r = self.rect_de(i)
        de = self._viaje.get(self.clientes[i].id) if self._viaje else None
        if de is not None:
            return entre_rect(de, r, self._t_viaje)
        e = self.estira.x
        if abs(e) > 0.004:                   # los de atrás se quedan un poquito
            lejos = max(0.0, r.left()) if e > 0 else max(0.0, self.width() - r.right())
            r.translate(e * 20 * self.k * lejos / max(1.0, self.ancho + self.sep), 0)
        g = self.golpe.x
        if abs(g) > 0.004:
            d = i - self.indice(self._golpeado)
            if d:                            # los de al lado se apartan, cada vez menos
                r.translate((1 if d > 0 else -1) * g * 17 * self.k * 0.5 ** (abs(d) - 1), 0)
            else:
                r.translate(0, g * 11 * self.k)
        return r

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
        hoy, W = date.today(), self.width()
        primero = self._cercano(self.x) if self._entrada is not None else 0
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
            if r.right() < 2 or r.left() > W - 2 or self._entrada is None and not r.adjusted(-2, -20, 2, 4).intersects(sucio):
                continue
            j = self._nuevos.get(c.id) if self._nuevos else None
            p.setOpacity(1.0)
            lleno = 1.0
            if j is not None:                # recién llegado
                t = entre(self._t_viaje * 2.2 - min(j, 5) * 0.09 - (0.75 if self._viaje else 0.3), 0.0, 1.0)
                p.setOpacity(t)
                r.translate(0, (1 - t) ** 2 * 80 * self.k)
            if self._entrada is not None:    # se levanta del piso, y después se llena
                t = self._entrada - max(0, i - primero) * 0.11
                if t <= 0:
                    continue
                u = salta(t)
                r.setTop(r.bottom() - r.height() * (u if u < 1 else 1 + (u - 1) * 0.2))        # (arriba casi no hay lugar para pasarse)
                lleno = frena(entre((t - 0.62) / 0.85, 0.0, 1.0))
            self._dia(p, r, c, hoy, i, medida=self.rect_de(i), lleno=lleno)
        p.setOpacity(1.0)
        if self._sobra() and sucio.bottom() > self._alto() - 70:
            self._pintar_linea(p, hoy)
        p.end()

    def _pintar_linea(self, p, hoy):
        """Un punto por evento, de su color (más tenue si ya pagó); los que se ven ahora, dentro de una ventanita y más
        grandes. Bajo el mouse crecen, y el más cercano dice quién es."""
        k, y = self.k, self._y_linea()
        a, b = self._ventanita()
        n, W = len(self.clientes), self.width()
        base = entre(W / max(1, n) * 0.24, 1.6, 5.2 * max(0.8, k))
        alto = max(20.0, 30 * k)
        tenue = self._ve_linea if self._entrada is None else entre(self._entrada - 0.7, 0.0, 1.0)
        p.setOpacity(tenue)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.c("sup2") if self._jala_linea is None else estilo.c("sup3"))
        p.drawRoundedRect(QRectF(max(0.0, a), y - alto / 2, max(alto, min(W, b) - max(0.0, a)), alto), alto / 2, alto / 2)
        lupa, raton = entre(self.lupa.x, 0.0, 1.2), self._en_linea
        px = max(11, 18 * k)
        f = estilo.chica(px, 500)
        m, libre, mes_antes = QFontMetricsF(f), -1e9, None
        oscuro, colores = estilo.c("fondo").lightness() < 128, {}
        p.setFont(f)
        for i, c in enumerate(self.clientes):
            x, d = self._punto(i), c.fecha_evento
            dentro = entre((min(x - a, b - x)) / 14 + 0.5, 0.0, 1.0)
            r = base * (1 + 0.55 * dentro)
            sube = 0.0
            if raton is not None and lupa > 0.01:
                cerca = max(0.0, 1 - abs(x - raton) / (70 * k + 30))
                cerca = cerca * cerca * (3 - 2 * cerca) * lupa
                r, sube = r * (1 + 1.1 * cerca), 7 * k * cerca
            color = colores.setdefault(c.evento, estilo.mezclar(estilo.color_evento(c.evento), "white", 0.32 if oscuro else 0.0))
            if c.saldo <= 0:
                color = estilo.alfa(color, 105)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.MANGO) if i == self.proximo else color)
            p.drawEllipse(QPointF(x, y - sube), r, r)
            mes = (d.year, d.month)
            if mes != mes_antes:                          # el primero de cada mes dice cuál es (enero, también el año)
                nombre = MESES[d.month - 1][:3] + (f" {d.year}" if mes_antes is not None and mes_antes[0] != d.year else "")
                mes_antes = mes
                if x - base > libre and x + m.horizontalAdvance(nombre) < W:
                    p.setPen(estilo.mezclar(estilo.c("texto3"), estilo.c("texto"), dentro))
                    p.drawText(QPointF(x - base, self.height() - m.descent() - 1), nombre)
                    libre = x + m.horizontalAdvance(nombre) + 10
        if raton is not None and lupa > 0.05:             # quién es el que se señala
            i = self._de_linea(raton)
            c, x = self.clientes[i], self._punto(i)
            texto = f"{c.fecha_evento.day} {MESES[c.fecha_evento.month - 1][:3]}  {c.festejado}"
            f = estilo.chica(max(12, 20 * k), 600)
            m = QFontMetricsF(f)
            texto = m.elidedText(texto, Qt.ElideRight, W * 0.4)
            w, h = m.horizontalAdvance(texto) + 30 * k, m.height() + 12 * k
            r = QRectF(entre(x - w / 2, 0.0, max(0.0, W - w)), y - alto / 2 - h - 10 * k + 10 * k * (1 - lupa), w, h)
            p.setOpacity(entre(lupa, 0.0, 1.0) * tenue)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.TINTA))
            p.drawRoundedRect(r, h / 2, h / 2)
            p.setPen(QColor("white"))
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, texto)
        p.setOpacity(1.0)

    def _plano(self, w, h, c):
        """Dónde va cada cosa de un día de ese tamaño, desde su esquina. El protagonista lleva su nombre más grande."""
        k = min(self.k, w / 330, h / 640)
        gran = 0 <= self.proximo < len(self.clientes) and self.clientes[self.proximo].id == c.id and w > self.ancho * 1.2
        px, alto = (56 * k, 66 * k) if gran else (42 * k, 52 * k)
        x, ancho = 34 * k, w - 64 * k
        px, alto, renglones = self._renglones(c.festejado, px, alto, ancho, h - 432 * k)
        m = QFontMetricsF(estilo.letra(px, 600))
        y = h - 88 * k - m.descent() - len(renglones) * alto
        lado, usado = (84 if gran else 60) * k, QFontMetricsF(estilo.letra(50 * k)).horizontalAdvance(MESES[c.fecha_evento.month - 1])
        lejos = abs((c.fecha_evento - date.today()).days) > 330
        cabe = usado + (90 * k if lejos else 0) + lado + 20 * k < ancho
        # sus datos, si queda espacio entre la fecha y el nombre
        datos, arriba, paso = [], 350 * k, 54 * k
        libres = int((y - m.ascent() - 22 * k - arriba) // paso)
        if libres > 0:
            claves = list(NOMBRES_PAQUETE)
            datos = [x for x in (("lugar", c.lugar, {}), ("paquete", NOMBRES_PAQUETE.get(c.paquete, ""), dict(i=claves.index(c.paquete) if c.paquete in claves else -1)),
                                 ("telefono", telefono_corto(c.telefono), {})) if x[1]][:libres]
        return SimpleNamespace(
            k=k, x=x, ancho=ancho, px=px, lejos=lejos, gran=gran, datos=datos, y_datos=arriba, paso_datos=paso,
            nombre=[(t, QPointF(x, y + j * alto)) for j, t in enumerate(renglones)],
            cantidad=QPointF(x, y + len(renglones) * alto), hecho=(50 if gran else 38) * k,
            barra=QRectF(x, h - 66 * k, w - 68 * k, 28 * k),
            dibujo=QRectF(w - 32 * k - lado, 30 * k, lado, lado) if cabe else None)

    def _renglones(self, nombre, px, alto, ancho, libre):
        """(letra, alto de cada renglón, renglones) del nombre. Si es largo, primero se achica un poco; cortarlo es lo último."""
        clave = (nombre, round(px * 8), round(ancho * 2), round(libre * 2))
        hecho = self._nombres.get(clave)
        if hecho is None:
            if len(self._nombres) > 300:
                self._nombres.clear()
            for f in (1.0, 0.92, 0.85, 0.78, 0.72, 0.66):
                m, a = QFontMetricsF(estilo.letra(px * f, 600)), alto * f
                caben = (4 if f < 1 and libre > 5 * a else 3) if libre > 4 * a else 2
                r = partir(nombre, m, ancho, caben)
                hecho = (px * f, a, r)
                if " ".join(r) == " ".join(nombre.split()):
                    break
            self._nombres[clave] = hecho
        return hecho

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
        orilla = m.tightBoundingRect(MESES[d.month - 1]).left() - QFontMetricsF(p.font()).tightBoundingRect(str(d.day)).left()
        p.drawText(QPointF(n.x + orilla, 246 * k), str(d.day))        # el número empieza donde empieza el mes
        p.setFont(estilo.chica(32 * k, 500))
        p.drawText(QPointF(n.x, 312 * k), cuando(d, hoy))

    def _quien(self, p, c, n):
        """Quién es y cuánto debe (la palomita, si ya pagó, va aparte: se traza)."""
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(n.px, 600))
        for t, donde in n.nombre:
            p.drawText(donde, t)
        if c.saldo > 0:
            p.drawText(n.cantidad, QFontMetricsF(p.font()).elidedText(q(c.saldo), Qt.ElideRight, n.ancho))

    def _clave(self, c, w, h, hoy):
        gran = 0 <= self.proximo < len(self.clientes) and self.clientes[self.proximo].id == c.id
        return (c.id, c.festejado, c.evento, c.fecha_evento, c.saldo, c.lugar, c.telefono, c.paquete, round(w * 4), round(h * 4),
                round(self.k * 1000), self.devicePixelRatioF(), hoy, gran)

    @staticmethod
    def _tomar(guardadas, clave):
        """La imagen guardada con esa clave (o None), que pasa a ser la más reciente."""
        hecha = guardadas.pop(clave, None)
        if hecha is not None:
            guardadas[clave] = hecha
        return hecha

    @staticmethod
    def _caber(guardadas, cuantas):
        """Deja lugar para una más: salen las que llevan más tiempo sin verse (todas de golpe, habría que rehacer las que se ven)."""
        while len(guardadas) >= cuantas:
            del guardadas[next(iter(guardadas))]

    def _lamina(self, c, w, h, hoy):
        """Lo escrito de un día, ya dibujado (sin su fondo, sus datos, la barra ni sus dibujos, que se mueven solos)."""
        dpr, clave = self.devicePixelRatioF(), self._clave(c, w, h, hoy)
        hecha = self._tomar(self._laminas, clave)
        if hecha is None:
            self._caber(self._laminas, 12)
            n = self._plano(w, h, c)
            pm = QPixmap(math.ceil(w * dpr), math.ceil(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            self._fecha(p, c, hoy, n)
            self._quien(p, c, n)
            p.end()
            hecha = self._laminas[clave] = (pm, n)
        return hecha

    def _carta(self, c, w, h, hoy, vacia=False):
        """Un día quieto, completo: su color, lo escrito, sus dibujos y su barra (vacia: todavía sin llenarse, al entrar)."""
        clave = (*self._clave(c, w, h, hoy), vacia, self._lleno(c))
        guardada = self._tomar(self._cartas, clave)
        if guardada is None:
            self._caber(self._cartas, 26)
            pm, n = self._lamina(c, w, h, hoy)
            hecha = QPixmap(pm.size())
            hecha.setDevicePixelRatio(pm.devicePixelRatio())
            hecha.fill(Qt.transparent)
            p = QPainter(hecha)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            r = QRectF(0, 0, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.color_evento(c.evento)))
            p.drawRoundedRect(r, 30 * n.k, 30 * n.k)
            self._adentro(p, r, c, n, pm, r, 0.0, 0.0, 1.0, 0.0 if vacia else 1.0)
            p.end()
            guardada = self._cartas[clave] = (hecha, n)
        return guardada

    def _lleno(self, c):
        return self.barras.get(c.id, min(1.0, c.pagado / c.total) if c.total else 1.0)

    def _dia(self, p, r, c, hoy, i, vacio=True, medida=None, lleno=1.0):
        """medida: el tamaño con el que está dibujado, si ahora se ve de otro (creciendo, entrando o cambiando de lugar).
        lleno: cuánto de su barra ya se llenó (al entrar)."""
        alza = self.alza(c.id)
        if not alza and i not in (self._abajo, self.foco, -2) and c.id not in self._gestos and c.id not in self.palomas and \
                (i != self.encima or self._salto >= 1) and not (vacio and c.id == self.sin_contenido) and \
                (medida is None or abs(medida.width() - r.width()) < 0.5) and (lleno >= 1 or i != self.proximo):
            return self._dia_quieto(p, r, c, hoy, medida if medida is not None else r, lleno)
        if i == self._abajo:
            r = r.adjusted(3, 5, -3, -5)
        else:
            r = r.translated(0, -9 * self.k * alza)
        color = QColor(estilo.color_evento(c.evento))
        # en las orillas el día se comprime (sus esquinas siguen redondas), no se corta
        W = self.width() if i != -2 or vacio else 1e9
        ve = QRectF(max(r.left(), 0.0), r.top(), 0, r.height())
        ve.setRight(min(r.right(), W))
        if ve.width() < 1 or ve.height() < 1:
            return
        base = medida if medida is not None else r
        pm, n = self._lamina(c, base.width(), base.height(), hoy)
        radio = min(30 * n.k, ve.width() / 2, ve.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(color, "white", 0.07 * entre(alza, 0.0, 1.0)))
        p.drawRoundedRect(ve, radio, radio)
        if vacio and c.id == self.sin_contenido:
            return
        corta = ve.width() < r.width() - 0.5 or abs(base.width() - r.width()) > 0.5 or abs(base.height() - r.height()) > 0.5
        if corta:
            p.save()
            p.setClipRect(ve, Qt.IntersectClip)
        self._adentro(p, r, c, n, pm, ve, alza, self._gestos.get(c.id, 0.0), self._salto if i == self.encima else 1.0, lleno)
        if c.fecha_evento == hoy:
            self._late_hoy(p, c, QRectF(r.topLeft(), base.size()))
        if corta:
            p.restore()
        if vacio:
            self._orilla(p, r, ve, n, estilo.mezclar(color, "white", 0.07 * entre(alza, 0.0, 1.0)))
        if i == self.foco:
            p.setPen(QColor(estilo.MANGO))
            p.setBrush(Qt.NoBrush)
            for d in (4, 5, 6):
                p.drawRoundedRect(ve.adjusted(d, d, -d, -d), max(2.0, radio - 4), max(2.0, radio - 4))

    def _dia_quieto(self, p, r, c, hoy, base, lleno):
        """(casi todos, casi siempre) El día ya dibujado: solo se copia."""
        W = self.width()
        ve = QRectF(QPointF(max(r.left(), 0.0), r.top()), QPointF(min(r.right(), W), r.bottom()))
        if ve.width() < 1 or ve.height() < 1:
            return
        hecha, n = self._carta(c, base.width(), base.height(), hoy, vacia=lleno < 1)
        if ve.width() > r.width() - 0.5 and abs(base.height() - r.height()) < 0.5:
            estilo.calcar(p, r.x(), r.y(), hecha)
        else:                                # en la orilla, o levantándose: con sus esquinas redondas
            radio = min(30 * n.k, ve.width() / 2, ve.height() / 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.color_evento(c.evento)))
            p.drawRoundedRect(ve, radio, radio)
            estilo.calcar_redondo(p, QRectF(ve.x(), ve.y(), ve.width(), min(ve.height(), base.height())), radio, hecha, r.x(), r.y())
            if lleno < 1:
                p.save()
                p.setClipRect(ve, Qt.IntersectClip)
        if 0 < lleno < 1:                    # (al entrar) la barra y la palomita, aparte
            pintar_barra(p, n.barra.translated(r.topLeft()), self._lleno(c) * lleno, 0)
            if c.saldo <= 0:
                self._paloma(p, r.topLeft(), n, lleno)
        if lleno < 1 and not (ve.width() > r.width() - 0.5 and abs(base.height() - r.height()) < 0.5):
            p.restore()
        if c.fecha_evento == hoy:
            self._late_hoy(p, c, QRectF(r.topLeft(), base.size()))
        self._orilla(p, r, ve, n, QColor(estilo.color_evento(c.evento)))

    def _orilla(self, p, r, ve, n, color):
        """Lo que se sale de la pantalla se va perdiendo en el color de su día: ninguna letra queda cortada a la mitad."""
        aire = 26 * n.k                      # (mientras solo se corte su margen, no hay nada que perder)
        izq, der = max(0.0, ve.left() - r.left() - aire), max(0.0, r.right() - ve.right() - aire)
        if not (izq or der):
            return
        radio = min(30 * n.k, ve.width() / 2, ve.height() / 2)
        p.setPen(Qt.NoPen)
        tapa = 1 - entre((ve.width() - 40 * n.k) / (90 * n.k), 0.0, 1.0)          # casi fuera: solo queda su color
        if tapa > 0:
            p.setBrush(estilo.alfa(color, round(255 * tapa)))
            p.drawRoundedRect(ve, radio, radio)
        largos = [min(ve.width(), 120 * n.k, 2.2 * x) for x in (izq, der)]
        for largo, x0, x1 in ((largos[0], ve.left() + largos[0], ve.left()), (largos[1], ve.right() - largos[1], ve.right())):
            if largo > 1 and tapa < 1:
                g = QLinearGradient(x0, 0, x1, 0)
                g.setColorAt(0.0, estilo.alfa(color, 0))
                g.setColorAt(0.55, estilo.alfa(color, 190))
                g.setColorAt(0.85, QColor(color))
                p.save()
                p.setClipRect(QRectF(min(x0, x1), ve.top(), largo, ve.height()), Qt.IntersectClip)
                p.setBrush(g)
                p.drawRoundedRect(ve, radio, radio)
                p.restore()

    def _late_hoy(self, p, c, r):
        """Es hoy: un punto que late."""
        centro, radio = self._punto_hoy(c, r)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.alfa(estilo.MANGO, round(170 * (1 - self._fase))))
        p.drawEllipse(centro, radio * (1 + 2.4 * self._fase), radio * (1 + 2.4 * self._fase))
        p.setBrush(QColor(estilo.MANGO))
        p.drawEllipse(centro, radio, radio)

    @staticmethod
    def _paloma(p, o, n, t):
        dibujar(p, "hecho", QRectF(o.x() + n.cantidad.x(), o.y() + n.cantidad.y() - n.hecho * 0.88, n.hecho, n.hecho), estilo.MANGO, t)

    def _adentro(self, p, r, c, n, pm, ve, alza, gesto_, salto, lleno):
        """Lo que va sobre el color de un día: el dibujo del fondo, lo escrito (pm), sus datos, su dibujo y su barra."""
        o, fondo = r.topLeft(), self._marca(c, r, n)
        if fondo is not None:
            p.save()
            p.setClipRect(ve, Qt.IntersectClip)
            marca(p, del_evento(c.evento), *fondo)
            p.restore()
        estilo.calcar(p, o.x(), o.y(), pm)
        self._datos(p, o, n, 1.0 if n.gran else entre(alza, 0.0, 1.0), lleno)
        if n.dibujo is not None:             # qué se celebra: anillos, corona o estrella
            dibujar(p, del_evento(c.evento), n.dibujo.translated(o), QColor("white"), salto, gesto_)
        if c.saldo <= 0:
            t = self.palomas.get(c.id, 1.0) * lleno
            if t > 0:
                self._paloma(p, o, n, t)
        pintar_barra(p, n.barra.translated(o), self._lleno(c) * lleno, 72)

    @staticmethod
    def _datos(p, o, n, t, lleno=1.0):
        """Dónde es, qué paquete y su teléfono, uno tras otro: siempre en el protagonista; en los demás, al señalarlos."""
        if t <= 0.02 or not n.datos:
            return
        k, antes = n.k, p.opacity()
        f = estilo.chica(29 * k, 500)
        m = QFontMetricsF(f)
        p.setFont(f)
        for j, (dibujo, texto, extra) in enumerate(n.datos):
            u = entre(min(t, 0.25 + lleno * 1.4) * 1.5 - j * 0.22, 0.0, 1.0)
            if u <= 0:
                continue
            u = 1 - (1 - u) ** 3
            y = o.y() + n.y_datos + j * n.paso_datos
            x = o.x() + n.x - 26 * k * (1 - u)
            p.setOpacity(antes * u)
            dibujar(p, dibujo, QRectF(x - 2 * k, y, 36 * k, 36 * k), QColor("white"), 1.0, 0.0, **extra)
            p.setPen(QColor(255, 255, 255, 235))
            p.drawText(QPointF(x + 48 * k, y + 18 * k + (m.ascent() - m.descent()) / 2), m.elidedText(texto, Qt.ElideRight, n.ancho - 48 * k))
        p.setOpacity(antes)

    # ---------- lo que vuela a la página del día ----------
    def partes(self, c, r):
        """Dónde está cada cosa de ese día (r: su lugar), para llevarla a su página o traerla de vuelta."""
        n = self._plano(r.width(), r.height(), c)
        o = r.topLeft()

        def fecha(p):
            p.translate(o)
            self._fecha(p, c, date.today(), n)
            self._datos(p, QPointF(0, 0), n, 1.0 if n.gran else 0.0)
        return SimpleNamespace(
            dia=True, palabras=[(t, p + o, n.px, 600) for t, p in self._sueltas(n)],
            cantidad=(q(c.saldo), n.cantidad + o, n.px, 600) if c.saldo > 0 else None,
            hecho=QRectF(n.cantidad.x() + o.x(), n.cantidad.y() + o.y() - n.hecho * 0.88, n.hecho, n.hecho),
            barra=(n.barra.translated(o), self._lleno(c)),
            dibujo=n.dibujo.translated(o) if n.dibujo is not None else None, marca=self._marca(c, QRectF(r), n), fecha=fecha,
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


def actores(evento, de, a):
    """Los que viajan entre dos «partes» (la del día y la de su página). Lo que no está en las dos, no viaja."""
    abre, barra = de.dia, Barra(de.barra, a.barra)
    salen = [barra]
    if de.marca is not None and a.marca is not None:
        salen.insert(0, Marca(del_evento(evento), de.marca, a.marca))
    # el nombre: vuelan las palabras que están en el mismo puesto del mismo renglón de los dos lados (las demás se enciman al cruzarse)
    guia, quedan = None, [list(de.palabras), list(a.palabras)]

    def puestos(lado):
        renglon, i, alto, salida = -1, 0, None, []
        for x in lado:
            renglon, i = (renglon, i + 1) if x[1].y() == alto else (renglon + 1, 0)
            alto = x[1].y()
            salida.append((renglon, i))
        return salida
    for x, y, px, py in zip(de.palabras, a.palabras, puestos(de.palabras), puestos(a.palabras)):
        if x[0] == y[0] and px == py:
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
        salen.append(Figura(del_evento(evento), (de.dibujo, "white"), (a.dibujo, "white"), arco=0.9))
    return salen


class AgendaInterface(QWidget):
    abrir_cliente = Signal(object, QRect)       # (cliente, su día en esta pantalla)
    abrir_nuevo = Signal(QPointF)

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)       # pinta todo su fondo: lo que tiene detrás la ventana no se pinta para nada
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
        self.b_hoy = Boton("Lo que sigue", "suave", 24, sobre_color=False, parent=self, dibujo="dia")      # si se fue lejos: regresa
        self.b_hoy.clicked.connect(self._volver_a_hoy)
        self.b_hoy.hide()
        self._t_hoy, self._con_hoy = 0.0, False
        self.tira.movida.connect(self._ver_boton_hoy)
        self.fiesta = Fiesta(self)
        self._v_vacio, self._silueta, self._vacio, self._buscado = 0.0, 0.0, False, ""      # (las columnas vacías: cuánto se ven)
        self.vida = Vida(self, self._quienes)
        self.buscar.textChanged.connect(lambda *_: self.vida.callar())

    def _quienes(self):
        """A quién le toca hacer su gesto: los días que se ven, uno por uno, y la columna de «nuevo»."""
        t = self.tira
        if not t.clientes:
            return [self._buscar_vacio, self.nuevo.gesto]
        return [lambda k=t.clientes[i].id: t.gesto(k) for i in t.visibles()] + [self.nuevo.gesto]

    def _volver_a_hoy(self):
        self.tira.desde(self.tira.proximo, animar=True)
        self.tira.setFocus()

    def _ver_boton_hoy(self):
        """El botón sube si el próximo evento quedó fuera de la vista, y se esconde al volver a él."""
        si = self.tira.lejos_de_hoy()
        if si == self._con_hoy:
            return
        self._con_hoy = si
        if si:
            self.b_hoy.show()
        estilo.animar(self, "_ani_hoy", self._t_hoy, float(si), 420 if si else 220, self._mover_hoy,
                      QEasingCurve.OutBack if si else QEasingCurve.InCubic, None if si else lambda: self.b_hoy.hide())

    def _mover_hoy(self, t=None):
        self._t_hoy = self._t_hoy if t is None else t
        c, b = self.nuevo.geometry(), self.b_hoy
        y = self.tira.y() + self.tira._alto() + (self.tira.height() - self.tira._alto() - b.height()) / 2 + 4
        b.move(round(c.center().x() - b.width() / 2), round(y + (1 - self._t_hoy) * (self.height() - y + 4)))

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
        aire = Tira.AIRE
        arriba = estilo.cuadrar(self, 48 + 214 * k - aire) + aire
        abajo = H - max(20, round(44 * k))
        m = self.margen = estilo.cuadrar(self, m)
        w_nuevo = round(entre(292 * k, 150, 330))
        self.nuevo.k = min(k, w_nuevo / 260)
        x_nuevo = estilo.cuadrar(self, W - m - w_nuevo)
        self.nuevo.setGeometry(x_nuevo, arriba - aire, W - m - x_nuevo, abajo - arriba + aire)
        self.tira.setGeometry(m, arriba - aire, W - 2 * m - w_nuevo - round(16 * k), abajo - arriba + aire)
        self.tira.medir(k)
        self.tira.con_linea = getattr(self, "_sin_buscar", 0) > self.tira.caben      # (al buscar, la línea del tiempo guarda su lugar)
        # (la columna mango mide lo mismo que los días aunque debajo de ellos vaya la barrita)
        self.nuevo.resize(self.nuevo.width(), round(self.tira._alto()))
        px = max(14, round(24 * k))
        self.buscar.escalar(px)
        ancho_b = round(entre(420 * k, 200, 460))
        alto_b = round(px * 2.1)
        self.filtros.poner(self.filtros.opciones, self.filtro, max(14, round(23 * k)))
        self._medidas = (W - m, arriba, ancho_b, alto_b, k, m)
        self._acomodar_arriba()
        self.b_hoy.escalar(max(15, round(25 * k)))
        self._mover_hoy()
        self._ver_boton_hoy()
        self.b_todos.escalar(max(15, round(27 * k)))
        self.b_todos.move(m + round(24 * k), round(self.tira.y() + self.tira._alto() - 24 * k) - self.b_todos.height())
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
            globos.mostrar(self, "Lo que te deben", e.globalPos())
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
        estilo.llenar(p, e.rect(), estilo.c("fondo"))
        k = getattr(self, "k", 1.0)
        if e.rect().top() < self.tira.y() + Tira.AIRE:         # (al deslizar los días, lo de arriba no se vuelve a pintar)
            self._pintar_arriba(p, k)
        if self._silueta > 0.01:
            p.setOpacity(self._silueta)
            self._pintar_vacio(p, k)
        p.end()

    def _pintar_arriba(self, p, k):
        """El anillo de lo ya cobrado y, al lado, lo que te deben."""
        final = q(round(max(self.total, self._total_visto)))
        px = 152 * k
        px = estilo.que_quepa(final, px, self._ancho_titulo - px * 1.12, 600, -0.028, 24)
        base = self.tira.y() + Tira.AIRE - 58 * k
        lado = px * 0.86
        todo = sum(c.total for c in self._todos)
        debe = self._total_visto
        nada = self.total <= 0 and debe < 1
        r = QRectF(self.margen, base - px * 0.78, lado, lado)
        # en una ventana chica el buscador abierto le pasa por encima: el total le deja el lugar
        if r.right() + px * 0.2 + QFontMetricsF(estilo.letra(px, 600, -0.028)).horizontalAdvance(final) > self.buscar.x() - 6:
            p.setOpacity(1 - self.buscar.t)
        dibujar(p, "hecho" if nada and self._todos else "pago", r, estilo.c("texto"), 1.0, 0.0,
                f=max(0.0, 1 - (self.total if self._llega_total else debe) / todo) * (debe / max(1.0, self.total) if self._llega_total else 1) if todo else 0.0)
        donde = QPointF(self.margen + lado + px * 0.2, base)
        if abs(debe - self.total) > 0.01:              # cambiando: las cifras ruedan
            rodar(p, donde, debe, px, estilo.c("texto"), self.devicePixelRatioF())
        else:
            p.setFont(estilo.letra(px, 600, -0.028))
            p.setPen(estilo.c("texto"))
            p.drawText(donde, q(round(debe)))
        p.setOpacity(1.0)

    def _ver_silueta(self, vacio):
        if vacio:
            self._buscado = self.buscar.text().strip()
        if vacio == self._vacio:
            return
        self._vacio = vacio

        def paso(v):
            self._silueta = v
            self.update()
        estilo.animar(self, "_ani_silueta", self._silueta, float(vacio), 0 if not self.isVisible() else 300 if vacio else 150, paso)

    def _pintar_vacio(self, p, k):
        """Sin días que mostrar: tres columnas en silueta y qué pasó, en un dibujo."""
        t = self.tira.geometry().adjusted(0, Tira.AIRE, 0, 0)
        n, sep = 3, 16 * k
        w = min(366 * k, (t.width() - sep * (n - 1)) / n)
        texto, alto = self._buscado, self.tira._alto() - Tira.AIRE
        for i in range(n):
            r = QRectF(t.x() + i * (w + sep), t.y(), w, alto)
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(estilo.c("texto"), 15 - 4 * i))
            p.drawRoundedRect(r, 30 * k, 30 * k)
        c = QRectF(t.x() + w / 2 - 75 * k, t.y() + alto / 2 - 75 * k, 150 * k, 150 * k)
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
                self.tira._entrada, self._llega_total = 0.0, True
                QTimer.singleShot(90, self.tira.entrar)
                self.nuevo.entrar(90 + 70 * min(7, self.tira.caben + 1))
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

    _llega_total = False                    # contando desde cero, al abrir el programa: el anillo se llena con la cuenta

    def _poner_total(self, total):
        self.total = total
        if not self.isVisible() or getattr(self, "_congelado", False):
            if not getattr(self, "_congelado", False):
                self._total_visto = total
            return

        def paso(v):
            self._total_visto = v
            self._llega_total = self._llega_total and v != total
            self.update(0, 0, self.width(), self.tira.y())
        estilo.animar(self, "_ani_total", self._total_visto, total, 1050, paso, QEasingCurve.InOutCubic)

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
        sin_buscar = {"viene": viene, "deben": deben, "todos": self._todos}[self.filtro]
        self._sin_buscar = len(sin_buscar)
        lista = registro.buscar(self._todos, texto) if texto else sin_buscar
        antes = [c.id for c in self.tira.clientes]
        cambia = [c.id for c in lista] != antes
        estaban = self.tira.donde_estan() if cambia and mover and self.isVisible() and not getattr(self, "_congelado", False) else None
        self.tira.poner(list(lista))
        nadie = bool(self._todos) and not lista
        if nadie and self.b_todos.isHidden():
            self.b_todos.asomar(260)         # (después de que se vayan los días)
        self.b_todos.setVisible(nadie)
        self._ver_silueta(not lista)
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

    # ---------- de una pestaña a otra ----------
    def bloques(self):
        """Los días que se ven y la columna mango, para transformarse en los bloques de otra pantalla (piezas.Telon.transformar)."""
        t, salen = self.tira, []
        for i in range(len(t.clientes)):
            r = t._ahora(i)
            r = QRectF(QPointF(max(r.left(), 0.0), r.top()), QPointF(min(r.right(), t.width()), r.bottom()))
            if r.width() > 12:
                salen.append(Bloque(r.translated(QPointF(t.pos())), estilo.color_evento(t.clientes[i].evento), min(30 * t.k, r.width() / 2)))
        return salen + [Bloque(self.nuevo.lugar().translated(QPointF(self.nuevo.pos())), estilo.MANGO, 30 * self.nuevo.k)] if salen else []

    def entrar(self):
        """Los bloques ya son los días: sus dibujos hacen su gesto, uno tras otro."""
        for j, i in enumerate(self.tira.visibles()):
            QTimer.singleShot(60 * j, self, lambda k=self.tira.clientes[i].id: self.isVisible() and self.tira.gesto(k))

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
        self.tira.recibir(cliente_id)
        fin = min(1.0, c.pagado / c.total) if c.total else 1.0
        if fin >= 1 > self.tira.barras[cliente_id]:          # terminó de pagar: se llena, se traza su palomita y se celebra
            self.tira.palomas = {cliente_id: 0.0}
            QTimer.singleShot(620, self, lambda: self._festejar(cliente_id))

        def paso(v):
            self.tira.barras = {cliente_id: v}
            self.tira.update()
        estilo.animar(self.tira, "_ani_barra", self.tira.barras[cliente_id], fin, 700, paso, QEasingCurve.InOutCubic,
                      lambda: self.tira.barras.clear())

    def _festejar(self, cliente_id):
        def paso(v):
            self.tira.palomas = {cliente_id: v} if v < 1 else {}
            self.tira.update()
        estilo.animar(self.tira, "_ani_paloma", 0.0, 1.0, 520, paso, QEasingCurve.Linear)
        i = self.tira.indice(cliente_id)
        if i >= 0 and self.isVisible():
            r = self.tira.rect_de(i).translated(QPointF(self.tira.pos()))
            c = self.tira.clientes[i]
            self.fiesta.lanzar(QPointF(r.center().x(), r.top() + r.height() * 0.55), max(0.5, self.k),
                               ["white", estilo.MANGO, estilo.color_evento(c.evento), estilo.OTRO, estilo.XV])
            self.tira.recibir(cliente_id)

    def enfocar_busqueda(self):
        self.buscar.setFocus()
        self.buscar.selectAll()

