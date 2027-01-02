"""Piezas de «Cita»: el botón redondeado, la cortina que abre y cierra un día, el menú de arriba, el fundido y la fiesta
de piezas al terminar un comprobante."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QWidget
from qframelesswindow.titlebar import MaximizeButton
from qframelesswindow.titlebar.title_bar_buttons import TitleBarButtonState

import estilo
import globos
from dibujos import asienta, dibujar
from vuelo import Hoja, Mas, emparejar, entre_rect, pintar_agua


def entre(v, minimo, maximo):
    return max(minimo, min(maximo, v))


def fundir(w, mostrar, ms=200, al_terminar=None):
    """Muestra u oculta un widget con un fundido corto (sin efecto mientras está quieto: no gasta)."""
    efecto = w.graphicsEffect()
    if efecto is None:
        efecto = QGraphicsOpacityEffect(w)
        efecto.setOpacity(1.0 if w.isVisible() else 0.0)
        w.setGraphicsEffect(efecto)
    inicio = efecto.opacity() if w.isVisible() else 0.0
    if mostrar:
        efecto.setOpacity(inicio)
        w.show()
    efecto.setEnabled(True)

    def fin():
        efecto.setEnabled(False)
        if not mostrar:
            w.hide()
        if al_terminar:
            al_terminar()
    estilo.animar(w, "_ani_fundir", inicio, 1.0 if mostrar else 0.0, ms, efecto.setOpacity, QEasingCurve.OutCubic, fin)


class Boton(QAbstractButton):
    """Botón redondeado. tipo «mango»: la acción principal; «suave»: las demás; «peligro»: borrar.
    Con un dibujo, los suaves son redondos y su nombre sale al señalarlos (menos con palabra=True); en los otros, el dibujo va
    junto a la palabra.
    Al cambiar de texto, lo de antes sube y lo nuevo llega de abajo, y cambia de ancho deslizándose (medido avisa, para
    acomodar a los de al lado). asomar(): aparece con un brinquito.
    palomear(): se vuelve una palomita un momento (copiado, abierto…). esperar(): puntos que saltan mientras trabaja.
    aguardar(): los puntos van en lugar de su dibujo y se puede seguir tocando (algo está pasando en otro lado).
    Si no está listo (poner(listo=False)) se ve apagado pero se puede tocar: así lleva a lo que falta."""

    medido = Signal()

    def __init__(self, texto, tipo="mango", px=26, sobre_color=True, parent=None, dibujo=None, palabra=False):
        super().__init__(parent)
        self.tipo, self.px, self.sobre_color, self.listo, self.palabra = tipo, px, sobre_color, True, palabra
        self.dibujo, self._palomita, self._fase = dibujo, None, 0.0
        self._t_espera = self._t_aguarda = None
        self._encima = 0.0
        self._onda, self._toque, self._brillo = 1.0, QPointF(), 1.0      # al tocarlo y cuando llama la atención
        self._pasos, self._lleno = None, 0.0      # (hechos, cuántos): en vez del texto se ven puntos que se llenan
        self._gira, self._antes, self._asoma = 1.0, ("", None), 1.0      # al cambiar lo que dice, y al aparecer
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.poner(texto)
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def poner(self, texto=None, listo=None, pasos=None, dibujo=None):
        otro = (texto is not None and texto != self.text()) or (dibujo is not None and dibujo != self.dibujo)
        if self.isVisible() and not pasos and (otro or self._pasos):
            self._antes = ("", None) if self._pasos else (self.text(), self.dibujo)

            def gira(v):
                self._gira = v
                self.update()
            estilo.animar(self, "_ani_gira", 0.0, 1.0, 280, gira, QEasingCurve.OutQuart)
        if dibujo is not None and dibujo != self.dibujo:
            self.dibujo = dibujo
            self._crecer()
            self.update()
        if pasos != self._pasos:
            self._pasos = pasos
            globos.ayuda(self, texto or "" if pasos else "")
            if pasos:
                estilo.animar(self, "_ani_pasos", self._lleno, pasos[0], 260, self._llenar)
            self.updateGeometry()
            self._crecer()
        if listo is not None and listo != self.listo:
            self.listo = listo
            self.update()
        if texto is not None and texto != self.text():
            self.setText(texto)
            self.setAccessibleName(texto)
            if self._redondo():
                globos.ayuda(self, texto)
            self.updateGeometry()
            self._crecer()

    def asomar(self, retraso=0):
        """Aparece creciendo un poquito de más y se asienta. retraso (ms): para que varios lleguen uno tras otro."""
        def paso(v):
            t = max(0.0, v) - 1
            self._asoma = 1 + 2.4 * t ** 3 + 1.4 * t * t
            self.update()
        estilo.animar(self, "_ani_asoma", -retraso / 260, 1.0, 260 + retraso, paso, QEasingCurve.Linear)

    def _redondo(self):
        return bool(self.dibujo) and self.tipo == "suave" and not self.palabra

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if self.isDown():
            self._toque = e.position()

            def paso(v):
                self._onda = v
                self.update()
            estilo.animar(self, "_ani_onda", 0.0, 1.0, 420, paso, QEasingCurve.OutCubic)

    def brillar(self):
        """Una luz lo cruza (y su dibujo hace su gesto): esto es lo que sigue."""
        if self.isDown() or not self.isEnabled() or self._t_espera is not None:
            return
        base = self._encima

        def paso(v):
            self._brillo = v
            self._encima = max(base, math.sin(math.pi * v))
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 950, paso, QEasingCurve.InOutSine, lambda: self._paso(float(self.underMouse())))

    def _luces(self, p, r, tinta):
        """La onda desde donde se tocó y la luz que cruza."""
        if self._onda >= 1 and not (0 < self._brillo < 1 and self.tipo == "mango"):
            return
        camino = QPainterPath()
        camino.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.save()
        p.setClipPath(camino)
        p.setPen(Qt.NoPen)
        if self._onda < 1:
            p.setBrush(estilo.alfa(tinta, round(46 * (1 - self._onda))))
            radio = r.width() * 1.05 * self._onda
            p.drawEllipse(self._toque, radio, radio)
        if 0 < self._brillo < 1 and self.tipo == "mango":
            h = r.height()
            x = r.left() - h * 1.6 + (r.width() + h * 2.6) * self._brillo
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawPolygon([QPointF(x + h * 0.55, r.top()), QPointF(x + h * 1.05, r.top()),
                           QPointF(x + h * 0.5, r.bottom()), QPointF(x, r.bottom())])
        p.restore()

    def palomear(self):
        """Ya quedó: el dibujo se vuelve una palomita y al rato regresa."""
        def paso(v):
            self._palomita = v
            self.update()

        def volver():
            self._palomita = None
            self.update()
        estilo.animar(self, "_ani_ok", 0.0, 1.0, 420, paso, QEasingCurve.Linear,
                      lambda: QTimer.singleShot(1300, self, volver))

    def esperar(self, si):
        """Tres puntos que saltan mientras se trabaja."""
        if si and self._t_espera is None:
            self._t_espera = QTimer(self)
            self._t_espera.timeout.connect(self._saltar)
            self._t_espera.start(16)
        elif not si and self._t_espera is not None:
            self._t_espera.stop()
            self._t_espera.deleteLater()
            self._t_espera, self._fase = None, 0.0
        self.setEnabled(not si)
        self.update()

    def aguardar(self, si):
        """Los tres puntos, chiquitos, en lugar del dibujo."""
        if si and self._t_aguarda is None:
            self._palomita = None
            self._t_aguarda = QTimer(self)
            self._t_aguarda.timeout.connect(self._saltar)
            if estilo.ANIMAR:
                self._t_aguarda.start(33)
        elif not si and self._t_aguarda is not None:
            self._t_aguarda.stop()
            self._t_aguarda.deleteLater()
            self._t_aguarda = None
        self.update()

    def _puntos(self, p, r, tinta):
        p.setPen(Qt.NoPen)
        p.setBrush(tinta)
        t = time.monotonic() if estilo.ANIMAR else 0.0
        for i in range(3):
            sube = max(0.0, math.sin(t * 6.5 - i * 0.8)) * r.height() * 0.24
            p.drawEllipse(QPointF(r.center().x() + (i - 1) * r.width() * 0.36, r.center().y() + r.height() * 0.06 - sube),
                          r.width() * 0.12, r.width() * 0.12)

    def _saltar(self):
        self._fase += 0.016
        self.update()

    def _crecer(self):
        """Al ancho que pide lo que dice ahora: deslizándose si se está viendo."""
        meta = self.sizeHint()
        if not self.isVisible() or meta.height() != self.height() or abs(meta.width() - self.width()) < 3:
            ani = getattr(self, "_ani_ancho", None)
            if ani is not None:
                ani.stop()
            self.resize(meta)
            return self.medido.emit()

        def paso(w):
            self.resize(round(w), self.height())
            self.medido.emit()
        estilo.animar(self, "_ani_ancho", self.width(), meta.width(), 260, paso)

    def _llenar(self, v):
        self._lleno = v
        self.update()

    def escalar(self, px):
        if px != self.px:
            self.px = px
            self.updateGeometry()
            self.resize(self.sizeHint())

    def _letra(self):
        return estilo.letra(self.px, 600, 0) if self.tipo != "suave" else estilo.chica(self.px * 0.86, 500)

    def sizeHint(self):
        if self._redondo():
            lado = math.ceil(self.px * 2.3)
            return QSize(lado, lado)
        ancho = QFontMetricsF(self._letra()).horizontalAdvance(self.text()) if not self._pasos else \
            self._pasos[1] * self.px * 0.86 - self.px * 0.4
        if self.dibujo and not self._pasos:
            ancho += self.px * 1.35
        lado = self.px * (1.3 if self.tipo != "suave" else 0.85)
        return QSize(math.ceil(ancho + 2 * lado), math.ceil(self.px * (2.65 if self.tipo != "suave" else 2.3 if self.palabra else 2.2)))

    def minimumSizeHint(self):
        return self.sizeHint()

    def _paso(self, v):
        self._encima = v
        self.update()

    def enterEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 1.0, 240 if self.dibujo else 120, self._paso)

    def leaveEvent(self, e):
        estilo.animar(self, "_ani", self._encima, 0.0, 240 if self.dibujo else 180, self._paso)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._asoma != 1:
            if self._asoma <= 0:
                return p.end()
            k = 0.7 + 0.3 * self._asoma
            p.setOpacity(min(1.0, self._asoma * 1.5))
            p.translate(r.center())
            p.scale(k, k)
            p.translate(-r.center())
        if self.isDown():
            d = r.height() * 0.02
            r.adjust(d * 2, d, -d * 2, -d)
        blanco = QColor("white")
        if self._palomita is not None and self.tipo == "suave":
            fondo, tinta = QColor(estilo.MANGO), QColor(estilo.TINTA)
        elif self.tipo == "peligro":
            fondo, tinta = estilo.mezclar(estilo.ROJO, "white", 0.1 * self._encima), blanco
        elif self.tipo == "mango" and self.listo and self.isEnabled():
            fondo, tinta = estilo.mezclar(estilo.MANGO, "#FFD768", self._encima), QColor(estilo.TINTA)
        elif self.sobre_color:
            base = 52 if self.tipo == "mango" else 30
            fondo, tinta = estilo.alfa(blanco, int(base + 26 * self._encima)), blanco
        else:
            fondo, tinta = estilo.mezclar(estilo.c("sup2"), estilo.c("sup3"), self._encima), estilo.c("texto")
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        self._luces(p, r, tinta)
        if self.hasFocus():
            p.setPen(QPen(blanco if self.sobre_color else estilo.c("texto"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self._t_espera is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(blanco)
            for i in range(3):
                sube = max(0.0, math.sin(self._fase * 7.5 - i * 0.75)) * self.px * 0.42
                p.drawEllipse(QPointF(r.center().x() + (i - 1) * self.px * 0.8, r.center().y() + self.px * 0.12 - sube),
                              self.px * 0.22, self.px * 0.22)
            p.end()
            return
        if self._pasos:
            p.setPen(Qt.NoPen)
            for i in range(self._pasos[1]):          # un punto por dato: los que ya están, en mango
                v = entre(self._lleno - i, 0.0, 1.0)
                radio = self.px * (0.19 + 0.05 * v + 0.1 * math.sin(math.pi * v))
                c = QPointF(r.center().x() + (i - (self._pasos[1] - 1) / 2) * self.px * 0.86, r.center().y())
                p.setBrush(estilo.mezclar(estilo.alfa(blanco, 120), estilo.MANGO, v) if v else estilo.alfa(blanco, 120))
                p.drawEllipse(c, radio, radio)
            p.end()
            return
        if self._gira < 1:                   # lo de antes se va por arriba y lo nuevo llega de abajo
            t, base, alto = self._gira, p.opacity(), r.height() * 0.6
            camino = QPainterPath()
            camino.addRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setClipPath(camino)
            if t < 0.55:
                p.setOpacity(base * (1 - t / 0.55))
                self._contenido(p, r.translated(0, -alto * t), tinta, *self._antes)
            p.setOpacity(base * t)
            r = r.translated(0, alto * (1 - t))
        self._contenido(p, r, tinta, self.text(), self.dibujo)
        p.end()

    def _contenido(self, p, r, tinta, texto, dibujo):
        """El dibujo y la palabra (o solo el dibujo, en los redondos)."""
        if self._redondo():
            lado = r.height() * 0.5
            c = QRectF(r.center().x() - lado / 2, r.center().y() - lado / 2, lado, lado)
            dibujar(p, "hecho" if self._palomita is not None else dibujo, c, tinta,
                    self._palomita if self._palomita is not None else 1.0, self._encima)
            return
        r = QRectF(r)
        p.setFont(self._letra())
        p.setPen(tinta)
        if dibujo:
            lado = self.px * 1.05
            ancho = QFontMetricsF(p.font()).horizontalAdvance(texto) + self.px * 1.35
            x = r.center().x() - ancho / 2
            c = QRectF(x, r.center().y() - lado / 2, lado, lado)
            if self._t_aguarda is not None:
                self._puntos(p, c, tinta)
            else:
                dibujar(p, "hecho" if self._palomita is not None else dibujo, c, tinta,
                        self._palomita if self._palomita is not None else 1.0, self._encima)
            r.setLeft(x + self.px * 1.35)
            p.setPen(tinta)
            p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, texto)
        else:
            p.drawText(r, Qt.AlignCenter, texto)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)


class Fiesta(QWidget):
    """Al terminar un comprobante: unos rayos salen de la orilla de la hoja y saltan papelitos que el aire frena, voltea y mece
    hasta que caen."""
    DURA, CUANTOS, RAYOS = 2500, 48, 18

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.s, self.centro, self.k, self.colores, self.orilla = 0.0, QPointF(), 1.0, [], QRectF()
        self.hide()

    def lanzar(self, centro, k, colores, orilla=None):
        """orilla: el rectángulo del que salen los rayos."""
        if not estilo.ANIMAR:
            return
        self.centro, self.k, self.colores = centro, k, [(QColor(c), QColor(c).darker(122)) for c in colores]
        self.orilla = QRectF(orilla) if orilla is not None else QRectF()
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

        def paso(v):
            zona = self._zona()
            self.s = v
            self.update(zona.united(self._zona()))      # (solo donde hay piezas: lo demás no se vuelve a pintar)
        estilo.animar(self, "_ani", 0.0, self.DURA / 1000, self.DURA, paso, QEasingCurve.Linear, self.hide)

    def _piezas(self):
        """(número, x, y, lado) de las que se ven en este momento."""
        k = self.k
        for i in range(self.CUANTOS):
            s = self.s - (i % 3) * 0.05                       # salen en tres golpes
            if s <= 0:
                continue
            v, a = (1150 + (i * i * 61 + i * 173) % 2250) * k, math.radians(-90 + (i * i * 29 + i * 71) % 176 - 88)
            f = (1 - math.exp(-3.4 * s)) / 3.4                # (el aire las frena: suben de golpe y bajan flotando)
            y = self.centro.y() + math.sin(a) * v * f + (560 + (i * 37) % 260) * k * (s - f)
            x = self.centro.x() + math.cos(a) * v * f + math.sin(s * (2.6 + i % 4 * 0.7) + i) * 26 * k * min(1.0, s * 1.4)
            lado = (25 + (i * 7) % 5 * 5) * k * entre(s * 9, 0.0, 1.0) * entre((self.DURA / 1000 - self.s) * 3, 0.0, 1.0)
            if y <= self.height() + lado * 2 and lado > 0.5:
                yield i, x, y, lado

    def _rayos(self):
        """(número, de dónde, a dónde, grueso): cortos, alrededor de la orilla, en el primer medio segundo."""
        r, k = self.orilla, self.k
        t = self.s / 0.52
        if r.isNull() or not 0 < t < 1:
            return
        sale, largo = 1 - (1 - t) ** 3, math.sin(math.pi * t ** 0.7) * 62 * k
        for i in range(self.RAYOS):
            a = 2 * math.pi * (i + 0.5) / self.RAYOS
            co, se = math.cos(a), math.sin(a)
            d = min(r.width() / 2 / max(1e-6, abs(co)), r.height() / 2 / max(1e-6, abs(se))) + (16 + 84 * sale) * k
            de = r.center() + QPointF(co * d, se * d)
            yield i, de, de + QPointF(co * largo, se * largo) * (1.0 if i % 2 else 0.6), (7 if i % 2 else 5) * k

    def _zona(self):
        zona = QRegion()
        for _, x, y, lado in self._piezas():
            m = lado * 0.95 + 3
            zona += QRect(int(x - m), int(y - m), int(2 * m) + 2, int(2 * m) + 2)
        for _, a, b, g in self._rayos():
            zona += QRectF(a, b).normalized().adjusted(-g - 2, -g - 2, g + 2, g + 2).toAlignedRect()
        return zona

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        s = self.s
        for i, a, b, g in self._rayos():
            p.setPen(QPen(self.colores[1 if i % 2 else 0][0], g, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)
        p.setPen(Qt.NoPen)
        for i, x, y, lado in self._piezas():
            p.save()
            p.translate(x, y)
            p.rotate((i * 31 + (1 if i % 2 else -1) * 190 * s) % 360)
            vuelta = math.cos(s * (5 + i % 5 * 1.3) + i)       # se voltean en el aire: por detrás son más oscuras
            p.scale(1, max(0.12, abs(vuelta)))
            p.setBrush(self.colores[i % len(self.colores)][vuelta < 0])
            if i % 4 == 0:
                p.drawEllipse(QPointF(0, 0), lado * 0.5, lado * 0.5)
            elif i % 4 == 1:
                p.drawRoundedRect(QRectF(-lado * 0.5, -lado * 0.5, lado, lado), lado * 0.27, lado * 0.27)
            elif i % 4 == 2:
                p.drawRoundedRect(QRectF(-lado * 0.65, -lado * 0.27, lado * 1.3, lado * 0.54), lado * 0.27, lado * 0.27)
            else:
                p.drawPolygon([QPointF(lado * 0.6, 0), QPointF(-lado * 0.45, -lado * 0.55), QPointF(-lado * 0.45, lado * 0.55)])
            p.restore()
        p.end()


class Telon(QWidget):
    """Lo que se mueve entre pantallas, por encima de todo: el día tocado crece hasta ser su página (abrir) y la página se
    encoge hasta ser su día (cerrar), con su nombre, su barra y su dibujo volando de un lugar a otro (vuelo.py); la columna
    mango hace lo mismo con «Nuevo comprobante» (que con el teclado, desde otra pantalla, se abre en círculo); entre Agenda,
    Paquetes y Ajustes los bloques de una se transforman en los de la otra (transformar); y el tema cambia en círculo (destapar).

    Trabaja sobre fotos de las pantallas y es opaca: mientras se mueve, lo de abajo no se vuelve a pintar."""
    ABRE, CIERRA, PASA, CAMBIA = 430, 480, 340, 540

    def __init__(self, ventana):
        super().__init__(ventana)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._limpiar()
        self.hide()

    def _limpiar(self):
        self.fondo = self.encima = self.color_final = None      # fotos: lo que queda debajo y lo que se va
        self.color, self.actores = QColor(estilo.BODA), []
        self.u = self.tiempo = 0.0                # por dónde va lo que se mueve · el tiempo que lleva (parejo)
        self.caja, self.radio, self.circ, self.lado, self.hueco, self.pares = None, 0.0, None, 0, False, None

    def ocupado(self):
        return self.isVisible()

    def quitar(self):
        """La ventana queda a la vista ya (si algo falló a medio camino, que no se quede tapada)."""
        ani = getattr(self, "_ani", None)
        if ani is not None:
            ani.stop()
        self.hide()
        self._limpiar()

    def _empezar(self, ms):
        estilo.reservar(ms + 60)
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.parentWidget().titleBar.raise_()
        self.show()

    def _mover(self, ms, fin, curva=None):
        curva = QEasingCurve(curva or estilo.SUAVE)

        def paso(t):
            self.tiempo, self.u = t, curva.valueForProgress(t)
            self.update()

        def terminar():
            try:
                fin()
            finally:
                self.hide()
                self._limpiar()
        self.u = self.tiempo = 0.0
        self.repaint()                    # el primer cuadro ya, antes de contar el tiempo
        estilo.animar(self, "_ani", 0.0, 1.0, ms, paso, QEasingCurve.Linear, terminar)

    # ---------- abrir ----------
    def abrir(self, fondo, color, desde, radio, sale, actores, al_llenar, color_inicio=None):
        """fondo: foto de la agenda; desde: el día; sale: pintar(p) lo del día que se desvanece; color_inicio: si no empieza del
        color de la página (la columna mango)."""
        if not estilo.ANIMAR:
            return al_llenar()
        self._limpiar()
        self.fondo, self.color, self.actores = fondo, QColor(color), actores
        self.color_final = color_inicio
        self.caja, self.radio, self._sale = (QRectF(desde), None), radio, sale
        self._empezar(self.ABRE)
        self._mover(self.ABRE, al_llenar)

    def circulo(self, fondo, color, centro, al_llenar, actores=()):
        if not estilo.ANIMAR:
            return al_llenar()
        self._limpiar()
        self.fondo, self.color, self.actores = fondo, QColor(color), actores
        w, h = self.parentWidget().width(), self.parentWidget().height()
        self.circ = (QPointF(centro), max(math.hypot(centro.x() - x, centro.y() - y) for x in (0, w) for y in (0, h)))
        self._empezar(self.ABRE)
        self._mover(self.ABRE, al_llenar, QEasingCurve.InOutCubic)

    # ---------- cerrar ----------
    def cubrir(self, foto):
        """Tapa la ventana con la foto de la página que se cierra, mientras debajo se prepara la agenda."""
        if not estilo.ANIMAR:
            return
        self._limpiar()
        self.encima = foto
        self._empezar(self.CIERRA)
        self.repaint()

    def cerrar(self, fondo, color, hasta, radio, entra, actores, al_llegar, color_final=None):
        """hasta: el día donde termina (None: solo se desvanece); entra: pintar(p) lo del día que va apareciendo;
        color_final: si no termina del color de la página (la columna mango)."""
        if not estilo.ANIMAR:
            return al_llegar()
        self.fondo, self.color, self.actores = fondo, QColor(color), actores
        self.color_final = color_final
        self.caja, self.radio, self._sale = (None, QRectF(hasta) if hasta is not None else None), radio, entra
        self._mover(self.CIERRA if hasta is not None else 220, al_llegar)

    # ---------- de lado y en círculo al revés ----------
    def pasar(self, antes, despues, lado, al_llegar):
        """De una pantalla principal a otra. lado: 1 si está a la derecha en el menú, -1 si a la izquierda."""
        if not estilo.ANIMAR:
            return al_llegar()
        self._limpiar()
        self.fondo, self.encima, self.lado = despues, antes, lado
        self._empezar(self.PASA)
        self._mover(self.PASA, al_llegar, QEasingCurve.Linear)

    def transformar(self, antes, despues, lado, bloques, al_llegar):
        """Los bloques de una pantalla se vuelven los de la otra: viajan, se parten o se juntan, y su color nuevo los llena desde
        abajo. antes y despues: fotos; bloques: (los de antes, los de después), ver vuelo.Bloque; lado: por dónde empieza la ola."""
        if not estilo.ANIMAR:
            return al_llegar()
        if not all(any(not b.chico for b in x) for x in bloques):          # (la agenda vacía no tiene bloques)
            return self.pasar(antes, despues, lado, al_llegar)
        self._limpiar()
        self.fondo, self.encima, self.lado = despues, antes, lado
        pares = emparejar(*bloques)
        w = max(1.0, float(self.parentWidget().width()))
        espera = [0.16 * (x[1].center().x() / w if lado < 0 else 1 - x[1].center().x() / w) for x in pares]
        self.pares = list(zip(pares, espera))
        self.arriba = [min(b.r.top() for b in x) for x in bloques]          # (de ahí para arriba, el título)
        self.abajo = [max(b.r.bottom() for b in x) for x in bloques]        # (y de ahí para abajo, lo demás)
        self._empezar(self.CAMBIA)
        self._mover(self.CAMBIA, al_llegar, QEasingCurve.Linear)

    def _pintar_cambio(self, p, u):
        """(transformar) Un cuadro."""
        if u <= 0:
            return estilo.calcar(p, 0, 0, self.encima)
        w, h, fondo = self.width(), self.height(), estilo.c("fondo")
        estilo.llenar(p, self.rect(), fondo)
        sale, llega = entre(1 - u / 0.24, 0.0, 1.0), entre((u - 0.3) / 0.36, 0.0, 1.0)
        llega = 1 - (1 - llega) ** 3
        for foto, visto, sube, arriba, abajo in ((self.encima, sale, -18 * (1 - sale), self.arriba[0], self.abajo[0]),
                                                 (self.fondo, llega, 26 * (1 - llega), self.arriba[1], self.abajo[1])):
            if visto > 0:
                p.setOpacity(visto)
                for y0, y1, d in ((0, math.floor(arriba) - 1, round(sube)), (math.ceil(abajo) + 1, h, 0)):
                    if y1 > y0:
                        estilo.calcar_trozo(p, QRectF(0, y0 + d, w, y1 - y0), foto, 0, d)
        p.setPen(Qt.NoPen)
        for (de, a, era, es, antes, despues), espera in self.pares:
            t = asienta((u - espera) / 0.8)
            r = entre_rect(de, a, t)
            if r.width() < 2 or r.height() < 2:
                continue
            radio = min(era.radio + (es.radio - era.radio) * min(1.0, t), r.width() / 2, r.height() / 2)
            llega = (u - espera - 0.3) / 0.24
            if despues and llega >= 1 and r.width() <= es.r.width() + 0.5 and r.height() <= es.r.height() + 0.5:
                p.setOpacity(1.0)                              # (ya es como en la foto)
                p.setPen(Qt.NoPen)
                p.setBrush(es.color)
                p.drawRoundedRect(r, radio, radio)
                self._trozo(p, self.fondo, es, r, radio, 1.0)
                continue
            p.setOpacity(1.0)
            p.setPen(Qt.NoPen)
            p.setBrush(es.color if t >= 0.995 else era.color)
            p.drawRoundedRect(r, radio, radio)
            visto = 1 - (u - espera * 0.5) / 0.2               # lo escrito: lo de antes se va…
            if antes and visto > 0 and t < 0.995:
                self._trozo(p, self.encima, era, r, radio, min(1.0, visto))
                p.setOpacity(1.0)
            if era.color != es.color and 0 < t < 0.995:        # …el color nuevo sube como agua y lo tapa…
                pintar_agua(p, r, radio, es.color, t * 1.15)
            if despues and llega > 0:                          # …y lo de ahora llega
                self._trozo(p, self.fondo, es, r, radio, min(1.0, llega))
        p.setOpacity(1.0)

    @staticmethod
    def _trozo(p, foto, bloque, r, radio, visto):
        """Lo que ese bloque tiene dentro en la foto, pegado a la esquina de donde va ahora."""
        caja = QRectF(r.x(), r.y(), min(r.width(), bloque.r.width()), min(r.height(), bloque.r.height()))
        if caja.height() > 1:
            p.setOpacity(visto)
            estilo.calcar_redondo(p, caja, radio, foto, r.x() - bloque.r.x(), r.y() - bloque.r.y())

    def destapar(self, antes, despues, centro, al_terminar=None):
        """Lo nuevo se abre en círculo sobre lo de antes (cambiar de tema, o de boda a XV años)."""
        if not estilo.ANIMAR:
            return al_terminar and al_terminar()
        self._limpiar()
        w, h = self.parentWidget().width(), self.parentWidget().height()
        self.fondo, self.encima, self.hueco = antes, despues, True
        self.circ = (QPointF(centro), max(math.hypot(centro.x() - x, centro.y() - y) for x in (0, w) for y in (0, h)))
        self._empezar(self.ABRE + 60)
        self._mover(self.ABRE + 60, al_terminar or (lambda: None), QEasingCurve.InOutCubic)

    def _crecido(self):
        """(cómo está el día en este cuadro, su lugar en la agenda, t: 0 = es el día · 1 = es la página)."""
        de, a = self.caja
        chico, t = (de, self.u) if a is None else (a, 1 - self.u)
        return QRectF(chico.x() * (1 - t), chico.y() * (1 - t), chico.width() + (self.width() - chico.width()) * t,
                      chico.height() + (self.height() - chico.height()) * t), chico, t

    # ---------- pintar ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        u, w = self.u, self.width()
        if self.hueco:                                        # destapar
            estilo.calcar(p, 0, 0, self.fondo)
            p.setPen(Qt.NoPen)
            # (Qt ya cuenta con la escala de la pantalla: dividirla aquí otra vez, con Windows al 125 o 150 %, la achicaba y repetía)
            p.setBrush(QBrush(self.encima))
            p.drawEllipse(self.circ[0], self.circ[1] * u, self.circ[1] * u)
            return p.end()
        if self.pares is not None:                            # transformar
            self._pintar_cambio(p, u)
            return p.end()
        if self.lado:                                         # pasar
            # lo de antes se va de lado y, ya sin él, llega lo nuevo (nunca se ven encimadas)
            estilo.llenar(p, self.rect(), estilo.c("fondo"))
            d, corte = min(110.0, w * 0.06) * self.lado, 0.36
            if u < corte:
                p.setOpacity(1 - u / corte)
                estilo.calcar(p, -d * 0.5 * u / corte, 0, self.encima)
            else:
                t = 1 - (1 - (u - corte) / (1 - corte)) ** 3
                p.setOpacity(min(1.0, t * 1.5))
                estilo.calcar(p, d * (1 - t), 0, self.fondo)
            return p.end()
        if self.caja is None and self.circ is None:           # cubrir
            estilo.calcar(p, 0, 0, self.encima)
            return p.end()
        if self.caja is not None and self.caja != (None, None):      # (solo lo que el día todavía no tapa)
            g, h = self._crecido()[0].adjusted(self.radio, self.radio, -self.radio, -self.radio).toRect(), self.height()
            for franja in (QRectF(0, 0, w, g.top()), QRectF(0, g.bottom() + 1, w, h - g.bottom() - 1),
                           QRectF(0, g.top(), g.left(), g.height()), QRectF(g.right() + 1, g.top(), w - g.right() - 1, g.height())):
                estilo.calcar_trozo(p, franja, self.fondo)
        else:
            estilo.calcar(p, 0, 0, self.fondo)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        if self.circ is not None:
            p.drawEllipse(self.circ[0], self.circ[1] * u, self.circ[1] * u)
            p.setClipRegion(QRegion(QRectF(self.circ[0].x() - self.circ[1] * u, self.circ[0].y() - self.circ[1] * u,
                                           2 * self.circ[1] * u, 2 * self.circ[1] * u).toRect(), QRegion.Ellipse))
            for actor in self.actores:
                actor.pintar(p, u, self.tiempo)
            return p.end()
        de, a = self.caja
        if a is None and de is None:                          # cerrar sin día: se desvanece la página
            p.setOpacity(1 - u)
            estilo.calcar(p, 0, 0, self.encima)
            return p.end()
        abre = a is None
        r, chico, t = self._crecido()
        radio = self.radio * (1 - t)
        if self.color_final is None:
            p.drawRoundedRect(r, radio, radio)
        else:                                                 # la columna mango: un color sube dentro del otro
            uno, otro = (self.color_final, self.color) if abre else (self.color, self.color_final)
            p.setBrush(QColor(uno))
            p.drawRoundedRect(r, radio, radio)
            pintar_agua(p, r, radio, otro, self.tiempo / 0.5)
        dura = 0.16 if self.actores else 0.4                  # (si algo vuela, los renglones se quitan antes de estorbarle)
        if not abre and self.encima is not None and u < dura:  # la página se va
            p.setOpacity(1 - u / dura)
            estilo.calcar_redondo(p, r, radio, self.encima, 0, 0)
            p.setOpacity(1.0)
        visto = entre(1 - t / (0.45 if abre else 0.7), 0.0, 1.0)                 # lo propio del día (mes, número…) se va o llega con él
        if visto > 0 and self._sale is not None:
            p.save()
            p.setClipRect(r)
            p.setOpacity(visto)
            p.translate(r.topLeft() - chico.topLeft())
            self._sale(p)
            p.restore()
        for actor in self.actores:
            if getattr(actor, "con_tiempo", False):
                if abre:                                      # (la hoja llega dentro de su página, no por encima de la agenda)
                    p.setClipRect(r)
                actor.pintar(p, u, self.tiempo)
                p.setClipping(False)
            else:
                actor.pintar(p, u)
        p.end()


class BotonVentana(MaximizeButton):
    """Minimizar («min»), agrandar («max») o cerrar («x»): a la altura del menú y con su misma pastilla, que se enciende al
    señalarlo. Ocupa todo el alto de la barra: en la esquina se atina sin apuntar."""

    def __init__(self, cual, nombre, parent=None):
        super().__init__(parent)
        self.cual, self.tinta, self._v = cual, QColor(estilo.TINTA), 0.0
        self.setFixedSize(46, 48)
        self.setFocusPolicy(Qt.NoFocus)           # (no le quita el cursor a lo que se está escribiendo)
        self.setAccessibleName(nombre)

    def setNormalColor(self, color):
        self.tinta = QColor(color)
        self.update()

    def setState(self, state):
        self._state = state

        def paso(v):
            self._v = v
            self.update()
        estilo.animar(self, "_ani", self._v, float(state != TitleBarButtonState.NORMAL), 160, paso)
        self.update()

    def mouseReleaseEvent(self, e):
        sigue = self.cual != "min" and self.rect().contains(e.position().toPoint())
        self.setState(TitleBarButtonState.HOVER if sigue else TitleBarButtonState.NORMAL)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        v, abajo, cierra = self._v, self.isPressed(), self.cual == "x"
        r = QRectF(3, 6, 40, 36)
        if v > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(estilo.ROJO, round(255 * v)) if cierra else estilo.alfa(self.tinta, round((56 if abajo else 30) * v)))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.translate(r.center())
        if abajo:
            p.scale(0.86, 0.86)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(estilo.mezclar(self.tinta, "white", v if cierra else 0), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.cual == "min":
            p.drawLine(QPointF(-5, 0), QPointF(5, 0))
        elif cierra:
            p.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5))
            p.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5))
        elif not self._isMax:
            p.drawRoundedRect(QRectF(-5, -5, 10, 10), 2.5, 2.5)
        else:                                     # ya está grande: dos hojas
            p.drawRoundedRect(QRectF(-5.5, -2.5, 8, 8), 2, 2)
            detras = QPainterPath(QPointF(-2.5, -5.5))
            detras.lineTo(3.5, -5.5)
            detras.quadTo(5.5, -5.5, 5.5, -3.5)
            detras.lineTo(5.5, 2.5)
            p.drawPath(detras)
        p.end()


class Menu(QWidget):
    """El menú de arriba, dentro de la barra de título: Agenda, Paquetes y Ajustes como dibujos (el de ahora se abre y dice
    su nombre); con un día abierto, la flecha para volver y qué día es."""
    elegido = Signal(str)
    volver = Signal()
    OPCIONES = (("agenda", "Agenda"), ("paquetes", "Paquetes"), ("ajustes", "Ajustes"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.actual, self.titulo, self.blanco = "agenda", None, False
        self._abre = {k: float(k == self.actual) for k, _ in self.OPCIONES}      # cuánto está abierto cada uno
        self._senal = {}                                                            # cuánto se está señalando
        self._encima = None
        self._zonas = {}
        self._antes, self._t = "agenda", 1.0         # de cuál a cuál va la pastilla, y por dónde
        self._llega, self._dice = 1.0, 1.0           # lo nuevo que entra: la flecha con su día, o los dibujos · el texto
        self.setMouseTracking(True)
        self.setFixedHeight(48)
        self._medir()

    def poner(self, actual=None, titulo=None, blanco=False):
        """titulo: None con las pantallas principales; el texto del día abierto si hay uno."""
        cambia = actual is not None and actual != self.actual
        otro, dice = (titulo is None) != (self.titulo is None), titulo != self.titulo
        if cambia:
            self._antes = self.actual
        self.actual, self.titulo, self.blanco = actual or self.actual, titulo, blanco
        if cambia:
            de = dict(self._abre)

            def paso(t):
                self._t = t
                u = 1 - (1 - t) ** 3
                self._abre = {k: v + (float(k == self.actual) - v) * u for k, v in de.items()}
                self._medir()
                self.update()
            estilo.animar(self, "_ani", 0.0, 1.0, 420, paso, QEasingCurve.Linear)
        if otro or dice and titulo is not None:
            def llegar(t):
                self._llega = t if otro else 1.0
                self._dice = t
                self.update()
            estilo.animar(self, "_ani_llega", 0.0, 1.0, 380, llegar, QEasingCurve.OutCubic)
        self._medir()
        self.update()

    def _medir(self):
        self._zonas, x = {}, 0.0
        if self.titulo is None:
            m = QFontMetricsF(estilo.chica(15, 600))
            for clave, texto in self.OPCIONES:
                w = 40 + (m.horizontalAdvance(texto) + 14) * self._abre[clave]
                self._zonas[clave] = QRectF(x, 6, w, 36)
                x += w + 4
        else:
            self._zonas["volver"] = QRectF(0, 6, 40, 36)
            x = 52 + QFontMetricsF(estilo.chica(15, 500)).horizontalAdvance(self.titulo) + 8
        self.setFixedWidth(math.ceil(x) + 2)

    def _pastilla(self):
        """El fondo del elegido: al cambiar, su borde de adelante sale primero y el de atrás lo alcanza (se estira)."""
        a, b, t = self._zonas[self._antes], self._zonas[self.actual], self._t
        if t >= 1 or self._antes == self.actual:
            return b
        rapido, lento = 1 - (1 - t) ** 4, t * t * (3 - 2 * t)
        izq, der = (lento, rapido) if b.x() > a.x() else (rapido, lento)
        x0, x1 = a.left() + (b.left() - a.left()) * izq, a.right() + (b.right() - a.right()) * der
        flaca = 4 * math.sin(math.pi * t)
        return QRectF(x0, b.top() + flaca, max(20.0, x1 - x0), b.height() - 2 * flaca)

    def _en(self, pos):
        return next((k for k, r in self._zonas.items() if r.contains(pos)), None)

    def _senalar(self, k):
        if k == self._encima:
            return
        self._encima = k
        self.setCursor(Qt.PointingHandCursor if k else Qt.ArrowCursor)
        globos.ayuda(self, {**dict(self.OPCIONES), "volver": "Agenda"}.get(k, "") if k != self.actual or self.titulo is not None else "")
        de = dict(self._senal)

        def paso(t):
            self._senal = {c: de.get(c, 0.0) + (float(c == self._encima) - de.get(c, 0.0)) * t
                           for c in {*de, *self._zonas}}
            self.update()
        estilo.animar(self, "_ani_s", 0.0, 1.0, 220, paso)

    def mouseMoveEvent(self, e):
        self._senalar(self._en(e.position()))

    def leaveEvent(self, e):
        self._senalar(None)

    def mousePressEvent(self, e):
        k = self._en(e.position()) if e.button() == Qt.LeftButton else None
        if k == "volver":
            self.volver.emit()
        elif k:
            self.elegido.emit(k)
        else:
            e.ignore()          # fuera de los dibujos se mueve la ventana, como en el resto de la barra

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        base = QColor("white") if self.blanco else estilo.c("texto")
        opciones = self.OPCIONES if self.titulo is None else (("volver", ""),)
        p.setPen(Qt.NoPen)
        if self.titulo is None:
            p.setBrush(estilo.alfa(base, 26))
            r = self._pastilla().adjusted(0, 1, 0, -1)
            p.drawRoundedRect(r, min(17, r.height() / 2), min(17, r.height() / 2))
        for i, (clave, texto) in enumerate(opciones):
            r, a, s = self._zonas[clave], self._abre.get(clave, 0.0), self._senal.get(clave, 0.0)
            llega = entre(self._llega * 1.4 - i * 0.2, 0.0, 1.0)          # la flecha, o los dibujos uno tras otro
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(base, round((34 * llega if clave == "volver" else 0) + 22 * s)))
            p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 17, 17)
            v = max(s, math.sin(math.pi * self._t) if clave == self.actual and self.titulo is None else 0.0)
            lado = 18 * (0.5 + 0.5 * llega)
            x = r.left() + 20 + (14 if clave == "volver" else 0) * (1 - llega)
            dibujar(p, clave, QRectF(x - lado / 2, r.center().y() - lado / 2, lado, lado),
                    estilo.alfa(base, round((255 if clave == "volver" else 150 + 105 * max(a, s)) * llega)), 1.0, v)
            if a > 0.02:
                p.save()
                p.setClipRect(r.adjusted(0, 0, -8, 0))
                p.setFont(estilo.chica(15, 600))
                p.setPen(estilo.alfa(base, round(255 * a)))
                p.drawText(r.adjusted(38, 0, 60, 0), Qt.AlignLeft | Qt.AlignVCenter, texto)
                p.restore()
        if self.titulo:
            p.setFont(estilo.chica(15, 500))
            p.setPen(estilo.alfa(base, round(225 * self._dice)))
            p.setClipRect(QRectF(0, 8, self.width(), 32))
            p.drawText(QRectF(52, 6 + 16 * (1 - self._dice), self.width(), 36), Qt.AlignLeft | Qt.AlignVCenter, self.titulo)
        p.end()


class Aviso(QWidget):
    """Un aviso corto: sube una bolita con su dibujo y se despliega. Hay uno a la vez; se toca para quitarlo."""
    TIPOS = {"success": ("hecho", estilo.MANGO, estilo.TINTA), "info": ("destello", "#FFFFFF", estilo.TINTA),
             "warning": ("aviso", estilo.MANGO, estilo.TINTA), "error": ("x", estilo.ROJO, "#FFFFFF")}
    ANCHO = 470

    def __init__(self, ventana, tipo, titulo, texto=""):
        super().__init__(ventana)
        for otro in ventana.findChildren(Aviso):
            if otro is not self:
                otro.hide()
                otro.deleteLater()
        self.tipo, self.titulo, self.texto, self.t, self.d, self.abre = tipo, titulo, texto, 0.0, 0.0, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{titulo}. {texto}")
        a = QFontMetricsF(estilo.chica(16, 600)).horizontalAdvance(titulo)
        m = QFontMetricsF(estilo.chica(14, 500))
        self._renglones = []
        for parrafo in texto.split("\n") if texto else ():
            actual = ""
            for palabra in parrafo.split():
                junto = f"{actual} {palabra}".strip()
                if actual and m.horizontalAdvance(junto) > self.ANCHO - 100:
                    self._renglones.append(actual)
                    actual = palabra
                else:
                    actual = junto
            self._renglones.append(actual)
        self._renglones = [m.elidedText(r, Qt.ElideMiddle, self.ANCHO - 90) for r in self._renglones[:4]]
        ancho = max([a, *(m.horizontalAdvance(r) for r in self._renglones)])
        self.resize(math.ceil(min(ancho, self.ANCHO) + 100), 60 + 20 * len(self._renglones))
        self._sube = 0               # cuánto más arriba, si abajo están los botones de la página
        self.acomodar()

    def acomodar(self):
        """A su sitio, sin tapar los botones de la página que se ve (también al cambiar de página o de tamaño)."""
        ventana, self._sube = self.parentWidget(), 0
        pagina = ventana.actual() if hasattr(ventana, "actual") else None
        if hasattr(pagina, "zona_botones"):
            z = pagina.zona_botones()
            z.moveTopLeft(pagina.mapTo(ventana, z.topLeft()))
            mio = QRect((ventana.width() - self.width()) // 2, ventana.height() - self.height() - 26, self.width(), self.height())
            if z.adjusted(-12, 0, 12, 0).intersects(mio):
                self._sube = max(0, mio.bottom() - z.top() + 12)
        self._sitio()

    def _sitio(self):
        v = self.parentWidget()
        y = v.height() - self.height() - 26 - self._sube
        self.move((v.width() - self.width()) // 2, round(y + (1 - self.t) * (self.height() * 0.4 if self._sube else self.height() + 40)))

    def mostrar(self, ms):
        def paso(v):
            t = v - 1
            self.t = 1 + 2.2 * t ** 3 + 1.2 * t * t
            self._sitio()

        def dibujo(v):
            self.d = min(1.0, v * 1.5)
            self.abre = 1 - (1 - entre((v - 0.3) / 0.7, 0.0, 1.0)) ** 4
            self.update()
        self.show()
        self.raise_()
        estilo.animar(self, "_ani", 0.0, 1.0, 360, paso, QEasingCurve.Linear)
        estilo.animar(self, "_ani_d", 0.0, 1.0, 760, dibujo, QEasingCurve.Linear)
        QTimer.singleShot(ms, self, self.quitar)

    def quitar(self):
        def paso(v):                 # se recoge y baja
            self.abre = min(self.abre, entre((v - 0.4) / 0.6, 0.0, 1.0))
            self.t = entre(v / 0.5, 0.0, 1.0)
            self._sitio()
            self.update()
        estilo.animar(self, "_ani", 1.0, 0.0, 340, paso, QEasingCurve.InOutQuad, lambda: (self.hide(), self.deleteLater()))

    def mousePressEvent(self, e):
        self.quitar()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        visto = entre(self.t * 2, 0.0, 1.0) if self._sube else 1.0
        p.setOpacity(visto)
        r = QRectF(self.rect()).adjusted(3, 2, -3, -4)
        w, h = 54 + (r.width() - 54) * self.abre, 54 + (r.height() - 54) * self.abre
        r = QRectF(r.center().x() - w / 2, r.bottom() - h, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 26))
        p.drawRoundedRect(r.translated(0, 2.5), 27, 27)
        p.setBrush(QColor(estilo.TINTA))
        p.drawRoundedRect(r, 27, 27)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 27, 27)
        nombre, fondo, tinta = self.TIPOS.get(self.tipo, self.TIPOS["info"])
        c = QRectF(r.left() + 10, r.top() + 9, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawEllipse(c)
        dibujar(p, nombre, c.adjusted(9, 9, -9, -9), tinta, self.d)
        if self.abre < 0.05:
            return p.end()
        p.setClipRect(r.adjusted(0, 0, -14, 0))
        p.setOpacity(self.abre * visto)
        p.setPen(QColor("white"))
        p.setFont(estilo.chica(16, 600))
        p.drawText(QRectF(r.left() + 60, r.top(), self.width() - 82, 54), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.titulo, Qt.ElideRight, self.width() - 86))
        p.setFont(estilo.chica(14, 500))
        p.setPen(QColor(255, 255, 255, 190))
        for i, t in enumerate(self._renglones):
            p.drawText(QPointF(r.left() + 60, r.top() + 52 + i * 20), t)
        p.end()
