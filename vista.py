"""La vista del comprobante: se dibuja sola mientras se escribe (en un hilo) y tiene zoom.

Rueda del mouse: zoom hacia el puntero · arrastrar: moverse · doble clic: ajustar / 200 %."""
import math
import threading
import time
import traceback

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QObject, QPointF, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal, Slot)
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QVBoxLayout, QWidget
from qfluentwidgets import SmoothScrollArea

import estilo
import globos
import motor

PROPORCION = 3508 / 2480       # A4 vertical
MARGEN_LIENZO = 22       # espacio alrededor del comprobante para su sombra
LADO_MAX = 5262          # 1,5 × la hoja: con zoom (y en Retina) la vista se dibuja más grande y no se pixelea
LADO_RAPIDO = 1600       # mientras se escribe, la vista se dibuja como mucho de este lado (× la escala de la
                         # pantalla); la nítida, al dejar de escribir
ESPERA_VISTA_MS = 120    # escribiendo: la vista se pide este tiempo después de la última tecla…
TOPE_VISTA_MS = 350      # …pero nunca pasa más que esto sin una vista nueva
NITIDA_MS = 450          # sin teclas por este tiempo = ya no se está escribiendo
ZOOM_MIN, ZOOM_MAX = 1.0, 4.0   # 1 = ajustada a su lugar


def pintar_papel(p, r):
    """La hoja todavía sin imprimir: solo se adivina, muy clarito, lo que va a llevar."""
    w, h = r.width(), r.height()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FBFCFE"))
    p.drawRect(r)
    p.setBrush(QColor("#E6E9F2"))
    p.drawRect(QRectF(r.left(), r.top(), w, h * 0.17))
    g = h * 0.011
    for x, y, ancho in ((0.13, 0.235, 0.3), (0.55, 0.235, 0.3), (0.24, 0.325, 0.5), (0.24, 0.355, 0.24),
                        *((0.24, 0.475 + i * 0.058, 0.32 - 0.05 * (i % 3)) for i in range(6)), (0.13, 0.81, 0.24), (0.5, 0.81, 0.13)):
        p.drawRoundedRect(QRectF(r.left() + w * x, r.top() + h * y, w * ancho, g), g / 2, g / 2)
    p.drawRoundedRect(QRectF(r.left() + w * 0.71, r.top() + h * 0.46, w * 0.2, h * 0.29), g, g)
    p.setBrush(QColor("#D9DDEA"))
    p.drawRoundedRect(QRectF(r.left() + w * 0.14, r.top() + h * 0.85, w * 0.67, h * 0.07), g, g)


class _Lienzo(QWidget):
    """El comprobante flotando sobre el panel, con sombra suave (pintada: no frena la vista en vivo).
    Cada vista nueva reemplaza a la anterior al instante, sin mezclarlas (un fundido cruzado dejaba ver
    los textos viejos debajo de los nuevos: «efecto fantasma»). La hoja llega en blanco con su página (ver Vista.vaciar) y la
    primera se imprime en ella; si no llegó en blanco, entra subiendo."""

    MOLDE = 40                 # lado de las esquinas del molde de la sombra (cubre sus curvas y su corrimiento)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pm = None         # la imagen (QImage) ya escalada al tamaño en pantalla (nítida)
        self.fuente = None     # la imagen original (QImage): se usa mientras el zoom está animándose
        self.escalando = False
        self.en_blanco = False      # hay una hoja sin imprimir, esperando la primera imagen
        self._entrada = 1.0    # 0 → 1: la primera imagen sube y aparece
        self.banda = None      # 0 → 1: por dónde va la luz mientras se genera (None: no se está generando)
        self._imprimiendo = False
        self._pasar, self._vieja, self._hacia, self._hoja = 0, None, 1, 1.0      # al cambiar de comprobante (ver Vista.pasar)
        self._barrer, self._barrida = False, 1.0      # lo que cambió se revela de arriba abajo (ver Vista.barrer)
        self._foco = self._flash = 0.0      # las esquinas de la cámara que enfocan, y el flash al quedar listo

    def vaciar(self, tam=None):
        """tam: el tamaño de la hoja en blanco que se queda en su lugar (None: nada)."""
        for nombre in ("_ani_e", "_ani_barrida", "_ani_hoja"):
            ani = getattr(self, nombre, None)
            if ani is not None:
                ani.stop()
        self.pm = self.fuente = self._vieja = None
        self.escalando, self.en_blanco, self._entrada, self._hoja, self._barrida = False, tam is not None, float(tam is not None), 1.0, 1.0
        if tam is not None:
            self.resize(round(tam[0]) + 2 * MARGEN_LIENZO, round(tam[1]) + 2 * MARGEN_LIENZO)
        self.update()

    def foto(self):
        """La hoja como se ve, con su sombra (para que vuele: ver vuelo.Hoja)."""
        dpr = self.devicePixelRatioF()
        pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self._pintar(p)
        p.end()
        return pm

    def escalar(self, ancho, alto):
        """Un cuadro del zoom animado: solo cambia el tamaño en pantalla y dibuja la imagen original
        escalada al vuelo (rápido). Al terminar, poner() deja la imagen nítida de ese tamaño."""
        self.escalando = True
        m = MARGEN_LIENZO
        self.resize(round(ancho) + 2 * m, round(alto) + 2 * m)
        self.update()

    def poner(self, pm):
        anterior = self.pm
        self.pm = pm
        self.escalando = False
        m = MARGEN_LIENZO
        tam = pm.deviceIndependentSize().toSize()
        self.resize(tam.width() + 2 * m, tam.height() + 2 * m)
        if anterior is not None and self._pasar and self.isVisible():
            self._vieja, self._hacia = anterior, self._pasar

            def hoja(v):
                self._hoja = v
                self.update()

            def ya():
                self._vieja = None
            estilo.animar(self, "_ani_hoja", 0.0, 1.0, 340, hoja, QEasingCurve.OutQuart, ya)
        elif (anterior is None and self.en_blanco or self._barrer and anterior is not None and anterior.size() == pm.size()) and self.isVisible():
            self._vieja = anterior           # (None: se imprime en la hoja en blanco)

            def baja(v):
                self._barrida = v
                self.update()

            def listo():
                self._vieja, self.en_blanco = None, False
            estilo.animar(self, "_ani_barrida", 0.0, 1.0, 420, baja, QEasingCurve.InOutSine, listo)
        self._pasar, self._barrer = 0, False
        if anterior is None and self._entrada < 1:
            estilo.animar(self, "_ani_e", 0.0, 1.0, 520, self._paso_e, QEasingCurve.OutQuart)
        else:
            self.update()

    def _paso_e(self, v):
        self._entrada = v
        self.update()

    def _sombra(self):
        """La sombra (8 capas redondeadas, cara de pintar en Retina) se dibuja una vez por tamaño y tema,
        no en cada vista ni en cada cuadro del zoom."""
        dpr = self.devicePixelRatioF()
        clave = (self.width(), self.height(), dpr)
        if getattr(self, "_sombra_clave", None) != clave:
            pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            self._pintar_sombra(q, self.width(), self.height())
            q.end()
            self._sombra_pm, self._sombra_clave = pm, clave
        return self._sombra_pm

    def _sombra_estirada(self, p):
        """La sombra durante el zoom animado (el tamaño cambia en cada cuadro): un molde chico, hecho una vez por
        tema y pantalla, estirado por partes (esquinas tal cual, bordes y centro estirados), en vez de pintar
        sus 8 capas redondeadas en cada cuadro. Los bordes de la sombra son parejos: queda igual."""
        dpr = self.devicePixelRatioF()
        c = self.MOLDE
        lado = 2 * c + 8
        clave = (dpr)
        if getattr(self, "_molde_clave", None) != clave:
            pm = QPixmap(round(lado * dpr), round(lado * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            self._pintar_sombra(q, lado, lado)
            q.end()
            self._molde, self._molde_clave = pm, clave
        w, h = self.width(), self.height()
        if w < 2 * c or h < 2 * c:
            self._pintar_sombra(p, w, h)
            return
        k = dpr                     # el molde está en píxeles reales
        xs, ws = (0, c, w - c), (c, w - 2 * c, c)            # destino: columnas y filas
        ys, hs = (0, c, h - c), (c, h - 2 * c, c)
        sx, sw = (0, c, lado - c), (c, lado - 2 * c, c)      # origen (molde, px lógicos)
        for x, ancho, ox, oancho in zip(xs, ws, sx, sw):
            for y, alto, oy, oalto in zip(ys, hs, sx, sw):
                p.drawPixmap(QRectF(x, y, ancho, alto), self._molde, QRectF(ox * k, oy * k, oancho * k, oalto * k))

    def _pintar_sombra(self, q, ancho, alto):
        q.setPen(Qt.NoPen)
        m = MARGEN_LIENZO
        r = QRectF(m, m, ancho - 2 * m, alto - 2 * m)
        oscuro = True             # siempre va sobre un color: sombra marcada
        for i in range(8):                       # capas cada vez más anchas y tenues
            a = 22 - i * 2.6 if oscuro else 12 - i * 1.4
            if a <= 0:
                break
            q.setBrush(QColor(0, 0, 0, int(a)))
            g = 2 + i * 2.2
            q.drawRoundedRect(r.adjusted(-g, -g + 6, g, g + 6), 6 + g, 6 + g)

    def paintEvent(self, e):
        if self.pm or self.en_blanco or self.escalando and self.fuente is not None:
            p = QPainter(self)
            self._pintar(p)
            p.end()

    def _pintar(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        m = MARGEN_LIENZO
        r = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        if self._entrada < 1:
            p.setOpacity(self._entrada)
            p.translate(0, 46 * (1 - self._entrada))
        if self._hoja < 1 and self._vieja is not None and not self.escalando:      # otra hoja: la de antes se va por detrás
            t, c = self._hoja, r.center()
            p.save()
            if t * 3.4 >= 1:                 # (la nueva ya la tapa: basta con dibujarle la orilla)
                p.setClipRegion(QRegion(self.rect()) - QRegion(r.adjusted(66, 66, -66, -66).toRect()))
            p.setOpacity(1 - t)
            p.translate(c + QPointF(-self._hacia * 30 * t, 0))
            p.rotate(-self._hacia * 1.5 * t)
            p.scale(1 - 0.08 * t, 1 - 0.08 * t)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height()), self._vieja, QRectF(self._vieja.rect()))
            p.restore()
            p.setOpacity(min(1.0, t * 3.4))          # (casi enseguida opaca: que no se mezclen los textos)
            p.translate(c + QPointF(self._hacia * 40 * (1 - t), 0))
            p.rotate(self._hacia * 2.2 * (1 - t))
            p.scale(0.92 + 0.08 * t, 0.92 + 0.08 * t)
            p.translate(-c)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self._flash > 0:                  # el golpe de la cámara: se encoge un poquito y regresa
            k = 1 - 0.05 * math.sin(math.pi * min(1.0, self._flash * 1.25))
            p.translate(self.width() / 2, self.height() / 2)
            p.scale(k, k)
            p.translate(-self.width() / 2, -self.height() / 2)
        if self.escalando:   # zoom animándose: el tamaño cambia en cada cuadro (sombra estirada del molde)
            self._sombra_estirada(p)
        else:                # (solo lo que asoma alrededor: debajo de la hoja no se ve)
            s, w, h = self._sombra(), self.width(), self.height()
            for franja in (QRectF(0, 0, w, m + 1), QRectF(0, h - m - 1, w, m + 1), QRectF(0, m + 1, m + 1, h - 2 * m - 2),
                           QRectF(w - m - 1, m + 1, m + 1, h - 2 * m - 2)):
                estilo.calcar_trozo(p, franja, s)
        if self.escalando and self.fuente is not None and not self.fuente.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)   # zoom animándose: la original, al vuelo
            p.drawImage(r, self.fuente, QRectF(self.fuente.rect()))
        elif self.pm is None:
            pintar_papel(p, r)
        elif self._barrida < 1 and (self._vieja is not None or self.en_blanco) and self._hoja >= 1:      # una luz baja y deja atrás lo nuevo
            y = r.top() + r.height() * self._barrida
            if self._vieja is not None:
                estilo.calcar_trozo(p, QRectF(r.left(), y, r.width(), r.bottom() - y + 1), self._vieja, r.x(), r.y())
            else:
                pintar_papel(p, r)
            estilo.calcar_trozo(p, QRectF(r.left(), r.top(), r.width() + 1, y - r.top()), self.pm, r.x(), r.y())
            h = r.height() * 0.09
            luz = QLinearGradient(0, y - h, 0, y)
            luz.setColorAt(0, QColor(255, 201, 61, 0))
            luz.setColorAt(1, QColor(255, 201, 61, 120))
            p.fillRect(QRectF(r.left(), max(r.top(), y - h), r.width(), min(h, y - r.top())), luz)
        else:
            estilo.calcar(p, r.x(), r.y(), self.pm)
        if self.banda is not None:           # generando: una luz baja por el papel, como si se imprimiera
            p.setClipRect(r)
            y, h = r.top() + r.height() * (self.banda * 1.3 - 0.15), r.height() * 0.2
            luz = QLinearGradient(0, y - h, 0, y + 3)
            luz.setColorAt(0, QColor(255, 201, 61, 0))
            luz.setColorAt(0.9, QColor(255, 201, 61, 105))
            luz.setColorAt(1, QColor(255, 255, 255, 235))
            p.fillRect(QRectF(r.left(), y - h, r.width(), h + 3), luz)
            p.setClipping(False)
        if self._foco > 0:                   # el visor: cuatro esquinas que se cierran sobre el papel
            d, largo = 16 + 34 * (1 - self._foco), min(r.width(), r.height()) * 0.11
            c = r.adjusted(d, d, -d, -d)
            p.setPen(QPen(QColor(255, 201, 61, round(255 * min(1.0, self._foco * 2))), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            for x, y, sx, sy in ((c.left(), c.top(), 1, 1), (c.right(), c.top(), -1, 1),
                                 (c.left(), c.bottom(), 1, -1), (c.right(), c.bottom(), -1, -1)):
                p.drawPolyline([QPointF(x + largo * sx, y), QPointF(x, y), QPointF(x, y + largo * sy)])
        if self._flash > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, round(240 * self._flash ** 1.6)))
            p.drawRect(r)

    def disparar(self):
        """La foto: un flash y ya está."""
        def paso(v):
            self._flash = v
            self.update()
        estilo.animar(self, "_ani_flash", 1.0, 0.0, 520, paso, QEasingCurve.OutQuad)

    def imprimir(self, si):
        """La luz va y viene hasta que se le dice que ya; termina la pasada que lleva."""
        self._imprimiendo = si

        def enfocar(v):
            self._foco = v
            self.update()
        estilo.animar(self, "_ani_foco", self._foco, float(si), 520 if si else 160, enfocar, QEasingCurve.OutBack if si else QEasingCurve.OutCubic)
        if si and self.banda is None:
            self._pasada()

    def _pasada(self):
        def paso(v):
            self.banda = v
            self.update()

        def fin():
            if self._imprimiendo and estilo.ANIMAR:
                self._pasada()
            else:
                self.banda = None
                self.update()
        estilo.animar(self, "_ani_banda", 0.0, 1.0, 720, paso, QEasingCurve.InOutSine, fin)


class _HiloVista(QObject):
    """La vista en vivo se dibuja en UN hilo que dura todo el programa (antes: un hilo nuevo por cada vista).
    Si llega un pedido mientras dibuja, al terminar sigue con el más reciente (los viejos se descartan).
    Avisa con señales que la ventana recibe en su propio hilo. Hilo «daemon»: nunca impide cerrar el programa."""
    lista = Signal(int, QImage)
    fallo = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cond = threading.Condition()
        self._pedido = None
        self._ocupado = False
        self._fin = False
        self._hilo = None

    def pedir(self, n, datos, cfg, lado):
        with self._cond:
            self._pedido = (n, datos, cfg, lado)
            self._ocupado = True
            if self._hilo is None:
                self._hilo = threading.Thread(target=self._bucle, name="vista-en-vivo", daemon=True)
                self._hilo.start()
            self._cond.notify()

    def isRunning(self):
        """(como QThread.isRunning) True mientras hay una vista pedida o dibujándose."""
        with self._cond:
            return self._ocupado

    def parar(self, espera=3.0):
        """Al cerrar la ventana: termina el hilo (espera a la vista que se esté dibujando)."""
        with self._cond:
            self._fin = True
            self._pedido = None
            self._cond.notify_all()
        if self._hilo is not None and self._hilo is not threading.current_thread():
            self._hilo.join(espera)

    def _bucle(self):
        while True:
            with self._cond:
                while self._pedido is None and not self._fin:
                    self._cond.wait()
                if self._fin:
                    self._ocupado = False
                    return
                n, datos, cfg, lado = self._pedido
                self._pedido = None
            try:
                img, error = motor.generar_vista(datos, cfg, lado), None
            except Exception as e:  # se muestra en la ventana
                traceback.print_exc()
                img, error = None, str(e) or e.__class__.__name__
            with self._cond:
                if self._fin:
                    self._ocupado = False
                    return
                self._ocupado = self._pedido is not None
            try:
                if error is None:
                    self.lista.emit(n, img)
                else:
                    self.fallo.emit(n, error)
            except RuntimeError:     # la ventana ya no existe
                return


class Vista(QWidget):
    """El comprobante de una pantalla. datos(): los datos de ahora para dibujarlo en vivo, o None si no hay que
    dibujar nada. mostrar(): una imagen ya terminada (la vista en vivo espera hasta el próximo cambio)."""
    vista_nueva = Signal()

    def __init__(self, cfg, datos, parent=None):
        super().__init__(parent)
        self.cfg, self.datos = cfg, datos
        self._motor = _HiloVista(self)            # un solo hilo dibuja todas las vistas de esta pantalla
        self._motor.lista.connect(self._llego, Qt.QueuedConnection)
        self._motor.fallo.connect(self._no_salio, Qt.QueuedConnection)
        self.ocupada = False        # hay una vista en camino (hasta que llega o falla)
        self.pendiente = False
        self.fija = False           # se ve una imagen terminada: las vistas que lleguen tarde se descartan
        self.n = 0
        self._barre = None        # desde qué vista se revela con la luz (ver barrer)
        self.hay = False            # ya se vio alguna
        self.error = ""
        self.pix = None
        self._ultimo_cambio = 0.0   # time.monotonic() del último cambio (hace poco = se está escribiendo)
        self._lista = None          # (imagen, (w, h), la misma ya reducida a la pantalla)
        self.zoom = 1.0             # el que se ve ahora
        self._zoom_meta = 1.0       # a dónde va (la rueda anima de self.zoom hacia aquí)
        self._zoom_ancla = QPointF()
        self._zoom_prop = (0.5, 0.5)
        self._ani_zoom = QVariantAnimation(self)
        self._ani_zoom.setDuration(180)
        self._ani_zoom.setEasingCurve(QEasingCurve.OutCubic)
        self._ani_zoom.valueChanged.connect(self._zoom_visual)
        self._ani_zoom.finished.connect(self._zoom_listo)
        self._arrastrando = None

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.area = SmoothScrollArea()
        self.area.setStyleSheet("QScrollArea{background:transparent;border:none}")
        self.area.viewport().setStyleSheet("background:transparent")
        self.area.setAlignment(Qt.AlignCenter)
        self.lienzo = _Lienzo()
        self.lienzo.setStyleSheet("background:transparent")
        self.area.setWidget(self.lienzo)
        self.area.setWidgetResizable(False)
        self.area.setFocusPolicy(Qt.NoFocus)
        for w in (self.lienzo, self.area.viewport()):
            w.installEventFilter(self)
        v.addWidget(self.area)
        globos.ayuda(self, "")

        # El primer cambio después de una pausa se ve en seguida (el temporizador en 0 junta los que llegan a la
        # vez). Mientras se escribe, la vista se pide ESPERA_VISTA_MS después de la última tecla, y el tope evita
        # que una racha de teclas la posponga.
        self.temporizador = self._reloj(ESPERA_VISTA_MS, self.dibujar)
        self.tope = self._reloj(TOPE_VISTA_MS, self.dibujar)
        self._t_nitida = self._reloj(NITIDA_MS, self._pedir_nitida)

    def _reloj(self, ms, hacer):
        t = QTimer(self)
        t.setSingleShot(True)
        t.setInterval(ms)
        t.timeout.connect(hacer)
        return t

    # ---------- pedir vistas ----------
    def cambio(self):
        """Cambió un dato: pide la vista nueva."""
        self.fija = False
        ahora = time.monotonic()
        pausa = ahora - self._ultimo_cambio > TOPE_VISTA_MS / 1000 and not self.ocupada
        self._ultimo_cambio = ahora
        self._t_nitida.start()
        if pausa:
            self.temporizador.start(0)
        elif not (self.temporizador.isActive() and self.temporizador.interval() == 0):
            self.temporizador.start(ESPERA_VISTA_MS)
            if not self.tope.isActive():
                self.tope.start()

    def escribiendo(self):
        return time.monotonic() - self._ultimo_cambio < NITIDA_MS / 1000

    def quieta(self, segundos):
        return time.monotonic() - self._ultimo_cambio > segundos and not self.ocupada and not self._zoom_animandose()

    def isRunning(self):
        return self._motor.isRunning()

    def vaciar(self, en_blanco=False):
        """Sin comprobante hasta que llegue el siguiente (no se ve el del cliente anterior). en_blanco: mientras, la hoja en
        blanco está en su lugar y el siguiente se imprime en ella; si no, entra subiendo."""
        self._ajustado()
        self.lienzo.vaciar(self._tam() if en_blanco else None)
        self.pix, self.hay = None, False

    def foto(self):
        """(la hoja como se ve, su lugar en la página), o (None, None) si no hay ninguna."""
        if self.lienzo.pm is None and not self.lienzo.en_blanco:
            return None, None
        w, h = self.lienzo.width(), self.lienzo.height()          # (centrada en píxeles enteros, como la pone el área)
        return self.lienzo.foto(), QRectF(self.x() + (self.width() - w) // 2, self.y() + (self.height() - h) // 2, w, h)

    def dibujar(self):
        self.temporizador.stop()
        self.tope.stop()
        if self.fija:
            return
        if estilo.falta_turno():        # algo grande se está moviendo: dibujar ahora lo trabaría
            return self.temporizador.start(estilo.falta_turno())
        if self.ocupada:
            self.pendiente = True
            return
        datos = self.datos()
        if datos is None:
            return
        self.pendiente = False
        self.ocupada = True
        self.n += 1
        lado = self._lado()
        if self.escribiendo():      # mientras se escribe, como mucho LADO_RAPIDO (rápida); la nítida, al parar
            lado = min(lado, int(LADO_RAPIDO * self.devicePixelRatioF()))
        self._motor.pedir(self.n, datos, self.cfg, lado)

    def _pedir_nitida(self):
        if not self.fija and self.pix is not None and max(self.pix.width(), self.pix.height()) + 48 < self._lado():
            self.dibujar()

    @Slot(int, QImage)
    def _llego(self, n, imagen):
        self.ocupada = False
        if not self.fija:
            self.hay, self.error = True, ""
            if self._barre is not None and n > self._barre:      # (la que ya venía en camino no trae el cambio)
                self.lienzo._barrer, self._barre = True, None
            self._poner(imagen)
            self.vista_nueva.emit()
        if self.pendiente:
            self.dibujar()

    @Slot(int, str)
    def _no_salio(self, n, msg):
        self.ocupada = False
        self.error = msg
        if self.pendiente:           # el dato cambió mientras tanto: se reintenta con el nuevo
            self.dibujar()

    def mostrar(self, imagen, pantalla=None, tam=None):
        """Una imagen terminada (QImage o ruta). pantalla: la misma ya reducida a tam (hecha en otro hilo)."""
        self.quieta_mientras()
        if not isinstance(imagen, QImage):
            imagen = QImage(str(imagen))
        if imagen.isNull():
            return False
        self._lista = (imagen, tam, pantalla) if pantalla is not None else None
        self._ajustado()
        self.hay = True
        self._poner(imagen)
        return True

    def quieta_mientras(self):
        """Viene una imagen terminada en camino: que no se dibuje nada en vivo mientras llega."""
        self.fija = True
        for t in (self.temporizador, self.tope, self._t_nitida):
            t.stop()

    def entrar(self):
        """El comprobante que ya está sube y aparece."""
        estilo.animar(self.lienzo, "_ani_e", 0.0, 1.0, 380, self.lienzo._paso_e, QEasingCurve.OutQuart)

    def pasar(self, hacia):
        """La próxima imagen es otro comprobante: entra por ese lado (1: derecha, -1: izquierda) encima del que se ve."""
        self.lienzo._pasar = hacia

    def barrer(self):
        """Lo próximo que se dibuje con los datos de ahora se revela con una luz que baja (otro paquete, la captura…). Lo que se
        va escribiendo no: eso se ve al instante."""
        self._barre = self.n

    def imprimir(self, si):
        """Mientras se genera el comprobante (ver _Lienzo.imprimir)."""
        self.lienzo.imprimir(si)

    def disparar(self):
        self.lienzo.disparar()

    def parar(self):
        self._motor.parar()

    # ---------- tamaño y zoom ----------
    def _poner(self, imagen):
        self.pix = imagen
        if self._lista is not None and self._lista[0] is not imagen:
            self._lista = None
        self.lienzo.fuente = imagen
        self._ajustar()

    def _ajustado(self):
        """Vuelve al 100 % sin animación (otra imagen)."""
        self._ani_zoom.stop()
        self.zoom = self._zoom_meta = 1.0

    def _tam(self):
        """Ancho y alto (px lógicos) del comprobante ajustado a su lugar: el 100 % del zoom."""
        m = 2 * MARGEN_LIENZO
        ancho = min(max(self.width() - m, 60), max(self.height() - m, 60) / PROPORCION)
        return ancho, ancho * PROPORCION

    def tam_pantalla(self):
        dpr = self.devicePixelRatioF()
        ancho, alto = self._tam()
        return int(ancho * self.zoom * dpr), int(alto * self.zoom * dpr)

    def _lado(self):
        """Lado mayor (píxeles reales) que hace falta para verse nítida con el zoom actual."""
        return int(max(600, min(max(self._tam()[1], 400) * self.zoom * self.devicePixelRatioF(), LADO_MAX)))

    def _zoom_animandose(self):
        return self._ani_zoom.state() == QAbstractAnimation.Running

    def _ajustar(self):
        pix = self.pix
        if pix is None or pix.isNull() or not self.isVisible():
            return
        if self._zoom_animandose():   # a mitad del zoom: se dibuja la original; la nítida va al final
            self.lienzo.update()
            return
        dpr = self.devicePixelRatioF()
        w, h = self.tam_pantalla()
        if self.zoom > 1.001 and pix.height() < h - 1:
            self.lienzo.escalar(w / dpr, h / dpr)      # ampliada más que la imagen: al vuelo
        else:
            lista = self._lista
            if abs(pix.height() - h) <= 1 and abs(pix.width() - w) <= 2:
                img = pix            # ya viene del tamaño justo: escalarla solo la suaviza
            elif lista is not None and lista[1] == (w, h):
                img = lista[2]
            else:
                img = pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            img.setDevicePixelRatio(dpr)
            self.lienzo.poner(img)
        self.lienzo.setCursor(Qt.OpenHandCursor if self.zoom > 1.001 else Qt.ArrowCursor)
        if not self.fija and max(pix.width(), pix.height()) + 48 < self._lado():
            if self.escribiendo():
                self._t_nitida.start()      # se está escribiendo: la nítida cuando paren las teclas
            else:
                self.temporizador.start(0)  # la ventana creció o hay zoom: pedir la vista más nítida

    def poner_zoom(self, factor, ancla=None):
        """Cambia el zoom manteniendo quieto el punto bajo el mouse (ancla, en coordenadas del visor)."""
        meta = round(min(ZOOM_MAX, max(ZOOM_MIN, factor)), 3)
        if abs(meta - self._zoom_meta) < 0.001 and abs(meta - self.zoom) < 0.001:
            return
        self._zoom_meta = meta
        vp = self.area.viewport()
        ancla = QPointF(ancla) if ancla is not None else QPointF(vp.width() / 2, vp.height() / 2)
        m = MARGEN_LIENZO
        iw, ih = max(self.lienzo.width() - 2 * m, 1), max(self.lienzo.height() - 2 * m, 1)
        self._zoom_ancla = ancla
        self._zoom_prop = ((ancla.x() - self.lienzo.x() - m) / iw, (ancla.y() - self.lienzo.y() - m) / ih)
        self._ani_zoom.stop()
        if self.pix is not None and not self.pix.isNull() and estilo.ANIMAR:
            self._ani_zoom.setStartValue(float(self.zoom))
            self._ani_zoom.setEndValue(float(meta))
            self._ani_zoom.start()
        else:
            self._zoom_visual(meta)
            self._zoom_listo()

    def _zoom_visual(self, z):
        self.zoom = z
        if self.pix is None or self.pix.isNull():
            return
        ancho, alto = self._tam()
        self.lienzo.escalar(ancho * z, alto * z)
        m = MARGEN_LIENZO
        (px, py), a = self._zoom_prop, self._zoom_ancla
        self.area.horizontalScrollBar().setValue(round(px * (self.lienzo.width() - 2 * m) + m - a.x()))
        self.area.verticalScrollBar().setValue(round(py * (self.lienzo.height() - 2 * m) + m - a.y()))

    def _zoom_listo(self):
        if self._zoom_animandose():
            return
        self.zoom = self._zoom_meta
        h, v = self.area.horizontalScrollBar().value(), self.area.verticalScrollBar().value()
        self._ajustar()
        self.area.horizontalScrollBar().setValue(h)
        self.area.verticalScrollBar().setValue(v)

    def alternar_zoom(self, ancla=None):
        self.poner_zoom(1.0 if self._zoom_meta > 1.001 else 2.0, ancla)

    def eventFilter(self, obj, e):
        if obj in (self.lienzo, self.area.viewport()):
            t = e.type()

            def punto():
                pos = e.position().toPoint()
                return QPointF(self.area.viewport().mapFrom(obj, pos) if obj is self.lienzo else pos)
            if t == QEvent.Wheel and self.pix is not None:      # rueda: zoom hacia el puntero
                pasos = e.angleDelta().y() / 120                # touchpad: fracciones pequeñas, igual de suave
                if pasos:
                    self.poner_zoom(self._zoom_meta * (1.2 ** pasos), punto())
                return True
            if t == QEvent.MouseButtonDblClick and e.button() == Qt.LeftButton:
                self.alternar_zoom(punto())
                return True
            if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton and self.zoom > 1.001:
                self._arrastrando = (e.globalPosition(), self.area.horizontalScrollBar().value(),
                                     self.area.verticalScrollBar().value())
                self.lienzo.setCursor(Qt.ClosedHandCursor)
                return True
            if t == QEvent.MouseMove and self._arrastrando:
                inicio, hx, vy = self._arrastrando
                d = e.globalPosition() - inicio
                self.area.horizontalScrollBar().setValue(int(hx - d.x()))
                self.area.verticalScrollBar().setValue(int(vy - d.y()))
                return True
            if t == QEvent.MouseButtonRelease and self._arrastrando:
                self._arrastrando = None
                self.lienzo.setCursor(Qt.OpenHandCursor)
                return True
        return super().eventFilter(obj, e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._ajustar)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._ajustar)
