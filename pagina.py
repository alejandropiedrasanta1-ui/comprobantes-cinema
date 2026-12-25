"""La página de un día abierto: el color del evento de lado a lado, la frase, el comprobante y los botones.
La usan «Nuevo comprobante» (ui_nuevo) y el día de un cliente (ui_cliente)."""
import math
import re
import traceback
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

import estilo
from dibujos import dibujar, frena
from frase import Frase, HuecoFecha
from piezas import Boton, Fiesta, entre, fundir
from ui_agenda import escala
from ui_comun import aviso, q
from vista import MARGEN_LIENZO, PROPORCION, Vista

SUAVES = {estilo.BODA: "#A6DDCF", estilo.XV: "#FFC4DA", estilo.OTRO: "#C7D1F7"}   # el texto fijo de la frase
ANGOSTA = 940        # por debajo se ve la frase o el comprobante, no los dos


class _Listo(QWidget):
    """«Listo.» en grande; debajo, el comprobante vuela a WhatsApp (ya está copiado) y, si falta, cuánto deben."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.k, self.t = 1.0, 1.0
        self.falta, self.parte, self.hoja = 0, 1.0, None
        self.setToolTip("Ya está copiado: pégalo en WhatsApp")

    def poner(self, falta=0, parte=1.0, hoja=None):
        """falta: lo que queda debiendo; parte: cuánto se ha pagado (0 a 1); hoja: el comprobante, en chiquito."""
        self.falta, self.parte, self.hoja = falta, parte, hoja
        self.update()

    def entrar(self):
        def paso(v):
            self.t = v
            self.update()
        estilo.animar(self, "_ani", 0.0, 1.0, 1700, paso, QEasingCurve.Linear)

    def _sube(self, p, x, base, px, texto, retraso):
        t = 1 - (1 - entre((self.t - retraso) / 0.3, 0.0, 1.0)) ** 4
        if t <= 0:
            return
        p.save()
        if t < 1:
            p.setClipRect(QRectF(-px, base - px * 1.02, self.width() + 2 * px, px * 1.32))
        p.drawText(QPointF(x, base + (1 - t) * px * 1.3), texto)
        p.restore()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        grande = min(230 * self.k, self.width() / 2.9, self.height() * 0.42)
        lado = grande * 0.62
        y = max(0.0, (self.height() - grande * 1.12 - lado * 1.2) * 0.42)
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(grande, 600, -0.035))
        self._sube(p, -grande * 0.03, y + grande * 0.86, grande, "Listo.", 0.0)
        y += grande * 1.3
        # la hoja vuela y cae dentro del globo de WhatsApp
        globo = QRectF(0, y, lado, lado)
        aparece = frena(entre((self.t - 0.14) / 0.22, 0.0, 1.0))
        vuelo = entre((self.t - 0.3) / 0.3, 0.0, 1.0)
        golpe = entre((self.t - 0.58) / 0.16, 0.0, 1.0)
        p.setOpacity(aparece)
        crece = 1 + 0.12 * math.sin(math.pi * golpe)
        g = QRectF(globo.center().x() - lado * crece / 2, globo.center().y() - lado * crece / 2, lado * crece, lado * crece)
        dibujar(p, "whatsapp", g, "white", 1.0, math.sin(math.pi * golpe))
        if self.hoja is not None and 0 < vuelo < 1:
            u = vuelo * vuelo * (3 - 2 * vuelo)
            x0, y0 = self.width() * 0.92, y - grande * 0.5
            cx = x0 + (globo.center().x() - x0) * u
            cy = y0 + (globo.center().y() - y0) * u - math.sin(math.pi * u) * grande * 0.55
            h = lado * (1.5 - 1.1 * u)
            w = h * self.hoja.width() / max(1, self.hoja.height())
            p.save()
            p.setOpacity(min(1.0, vuelo * 6) * (1 - max(0.0, u - 0.86) / 0.14))
            p.translate(cx, cy)
            p.rotate(-26 * u + 8)
            p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), self.hoja, QRectF(self.hoja.rect()))
            p.restore()
        if golpe > 0:                        # el sello de que ya está
            s = lado * 0.44 * (1 + 0.35 * math.sin(math.pi * golpe)) * min(1.0, golpe * 3)
            c = QPointF(globo.right() - lado * 0.06, globo.bottom() - lado * 0.1)
            p.setOpacity(1.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.MANGO))
            p.drawEllipse(c, s / 2, s / 2)
            dibujar(p, "hecho", QRectF(c.x() - s * 0.29, c.y() - s * 0.29, s * 0.58, s * 0.58), estilo.TINTA,
                    entre((self.t - 0.62) / 0.22, 0.0, 1.0))
        # cuánto falta: el anillo y la cantidad
        a = entre((self.t - 0.62) / 0.3, 0.0, 1.0)
        if self.falta > 0 and a > 0:
            x = globo.right() + lado * 0.62
            p.setOpacity(min(1.0, a * 2))
            dibujar(p, "pago", QRectF(x, y, lado, lado), "white", a, f=self.parte)
            px = lado * 0.66
            texto = q(self.falta)
            while px > 14 and x + lado * 1.24 + QFontMetricsF(estilo.letra(px, 600)).horizontalAdvance(texto) > self.width():
                px -= 1
            p.setFont(estilo.letra(px, 600))
            p.setPen(QColor("white"))
            p.drawText(QPointF(x + lado * 1.24, y + lado / 2 + px * 0.35), texto)
        p.end()


class PaginaFrase(QWidget):
    volver = Signal()
    titulo_cambiado = Signal()

    def __init__(self, cfg, datos_vista, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.color = estilo.BODA
        self.estado = "frase"            # «frase» o «listo» (y «paquetes» en Nuevo)
        self.viendo = False              # ventana angosta: se ve el comprobante
        self.angosta = False
        self.k = 1.0
        self.x0, self.ancho_texto, self.y_botones, self.r_texto = 0.0, 600.0, 500.0, QRectF(0, 0, 600, 400)
        self.frase = Frase(self)
        self.vista = Vista(cfg, datos_vista, self)
        self.listo = _Listo(self)
        self.listo.hide()
        self.fiesta = Fiesta(self)
        self.boton = Boton("", parent=self)
        self.b_ver = Boton("Ver comprobante", "suave", parent=self, dibujo="ojo")      # solo en ventanas angostas
        self.b_ver.clicked.connect(lambda: self.ver_comprobante(not self.viendo))
        self.b_ver.hide()
        self.b_cal = Boton("Calendario", "suave", parent=self, dibujo="dia")       # mientras se escribe una fecha
        self.b_cal.setFocusPolicy(Qt.NoFocus)
        self.b_cal.clicked.connect(self._calendario)
        self.b_cal.hide()
        self.generando = False           # desde que se toca el botón hasta que quedó guardado (o falló)
        self._fecha_activa = None
        self.secundarios = []            # los botones suaves que se ven ahora
        self.ayuda = ""
        QApplication.instance().focusChanged.connect(self._foco)

    # ---------- color ----------
    def poner_color(self, color):
        self.color = color
        self.frase.poner_color(color, SUAVES[color])
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(self.color))
        if self.ayuda and self.estado == "frase" and not (self.angosta and self.viendo):
            izq = max([b.geometry().right() for b in [self.boton, self.b_ver, self.b_cal, *self.secundarios]
                       if b.isVisible()] or [0])
            r = QRectF(izq + 26 * self.k, self.boton.y(), self._fin_texto() - izq - 26 * self.k, self.boton.height())
            self._pintar_ayuda(p, r)
        p.end()

    def _pintar_ayuda(self, p, r):
        """Una pista corta: lo que va entre corchetes se dibuja como una tecla («[Ctrl] [V]»). Si no cabe, no se pone."""
        px = max(12, 21 * self.k)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(estilo.chica(px, 500))
        m, piezas, x = QFontMetricsF(p.font()), [], 0.0
        for t in re.findall(r"\[[^\]]+\]|[^\[\]]+", self.ayuda):
            tecla = t.startswith("[")
            t = t[1:-1] if tecla else t.strip()
            if t:
                w = max(m.horizontalAdvance(t) + px * 0.9, px * 1.75) if tecla else m.horizontalAdvance(t)
                piezas.append((tecla, t, x, w))
                x += w + px * 0.38
        if x > r.width() + 2:
            return
        for tecla, t, x, w in piezas:
            c = QRectF(r.left() + x, r.center().y() - px * 0.88, w, px * 1.76)
            if tecla:
                p.setPen(QPen(QColor(255, 255, 255, 120), 1.5))
                p.setBrush(QColor(255, 255, 255, 26))
                p.drawRoundedRect(c, px * 0.42, px * 0.42)
            p.setPen(QColor(255, 255, 255, 215))
            p.drawText(c, Qt.AlignCenter if tecla else Qt.AlignLeft | Qt.AlignVCenter, t)

    def poner_ayuda(self, texto):
        if texto != self.ayuda:
            self.ayuda = texto
            self.update()

    # ---------- medidas ----------
    def _fin_texto(self):
        return self.x0 + self.ancho_texto

    def acomodar(self):
        k = self.k = escala(self)
        W, H = self.width(), self.height()
        antes, self.angosta = self.angosta, W < ANGOSTA
        if antes and not self.angosta and self.viendo:       # se agrandó viendo el comprobante: vuelve lo de la izquierda
            self.viendo = False
            self.frase.setVisible(self.estado == "frase")
            self.listo.setVisible(self.estado == "listo")
        margen = max(26, round(100 * W / 1920 * min(1.0, 1920 / W * 1.0 + 0.3)))
        sep = round(64 * k)
        px = 74 * k
        # el comprobante, a la derecha y centrado
        alto_c = min(H * 0.765, H - 48 - 70 * k)
        ancho_c = alto_c / PROPORCION
        if not self.angosta and ancho_c > W * 0.36:
            ancho_c = W * 0.36
            alto_c = ancho_c * PROPORCION
        if self.angosta:
            self.x0, self.ancho_texto = margen, W - 2 * margen
            px = max(px, min(self.ancho_texto / 17, H / 13))
        else:
            libre = W - 2 * margen - sep - ancho_c
            self.ancho_texto = min(libre, px * 16.4)
            px = min(px * 1.12, self.ancho_texto / 14.2)
            self.x0 = margen + (libre - self.ancho_texto) * 0.5      # pantallas muy anchas: todo junto, al centro
        self.boton.escalar(max(17, round(37 * k)))
        for b in (self.b_ver, self.b_cal, *self._todos_secundarios()):
            b.escalar(max(15, round(28 * k)))
        abajo = H - max(22, round(76 * k))
        self.y_botones = abajo - self.boton.height()
        arriba = 48 + round(76 * k)
        self.r_texto = QRectF(self.x0, arriba, self.ancho_texto, self.y_botones - arriba - 26 * k)
        self._poner_frase(px)
        self.listo.k = k
        self.listo.setGeometry(self.r_texto.toRect())
        m = MARGEN_LIENZO
        if self.angosta:
            alto_c = min(self.y_botones - 48 - 24 * k, (W - 60) * PROPORCION)
            ancho_c = alto_c / PROPORCION
            x, y = (W - ancho_c) / 2, 52
        else:
            x = self.x0 + self.ancho_texto + sep + (W - margen - self.x0 - self.ancho_texto - sep - ancho_c) * 0.5 \
                if self.x0 > margen else W - margen * 0.9 - ancho_c
            y = (H - alto_c) / 2 + 8
        self.vista.setGeometry(round(x) - m, round(y) - m, round(ancho_c) + 2 * m, round(alto_c) + 2 * m)
        self._visibles()

    def _poner_frase(self, px):
        self.frase.px_max = px
        self.frase.setGeometry(self.r_texto.toRect())
        self.frase.acomodar()

    def _todos_secundarios(self):
        return []

    def _visibles(self):
        """Qué se ve según el estado y el ancho, y los botones en fila."""
        solo_vista = self.angosta and self.viendo
        self.vista.setVisible(not self.angosta or self.viendo)
        if self.angosta:
            self.frase.setVisible(self.estado == "frase" and not solo_vista)
            self.listo.setVisible(self.estado == "listo" and not solo_vista)
        self.b_ver.setVisible(self.angosta and self.estado != "paquetes")
        self.b_ver.poner("Volver" if self.viendo else "Ver comprobante", dibujo="lapiz" if self.viendo else "ojo")
        self.boton.setVisible(self.estado != "paquetes")
        self.b_cal.setVisible(self.estado == "frase" and self._fecha_activa is not None and not solo_vista)
        self.secundarios = self._secundarios()
        for b in self._todos_secundarios():
            b.setVisible(b in self.secundarios)
        x = self.x0
        fila = [self.boton] + ([self.b_ver] if self.angosta and self.estado != "paquetes" else []) + \
               ([self.b_cal] if self._fecha_activa is not None and self.estado == "frase" and not solo_vista else []) + \
            self.secundarios
        for b in fila:
            b.move(round(x), round(self.y_botones + (self.boton.height() - b.height()) / 2))
            x += b.width() + 14 * self.k
        self.update()

    def _secundarios(self):
        return []

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.acomodar()

    # ---------- estados ----------
    def ver_comprobante(self, si):
        self.viendo = si
        self._visibles()

    def poner_estado(self, estado, animar=True):
        """Pasa de la frase a «Listo.» (o al revés) con un fundido corto."""
        if estado == self.estado:
            return self._visibles()
        self.estado = estado
        entra, sale = (self.listo, self.frase) if estado == "listo" else (self.frase, self.listo)
        ms = 170 if animar and self.isVisible() else 0
        fundir(sale, False, ms, lambda: self.estado == estado and not (self.angosta and self.viendo)
               and fundir(entra, True, ms + 60 if ms else 0))
        self._visibles()
        if estado == "listo" and ms:
            self.listo.entrar()
            r = self.vista.geometry() if self.vista.isVisible() else self.r_texto
            self.fiesta.lanzar(QPointF(r.center()), max(0.55, self.k), ["white", estilo.MANGO, SUAVES[self.color], estilo.TINTA])

    # ---------- foco y ayuda ----------
    def _foco(self, antes, ahora):
        if ahora is None or not self.isVisible():
            return
        propio = ahora in self.frase.huecos()
        fecha = ahora if propio and isinstance(ahora, HuecoFecha) else None
        if fecha is not self._fecha_activa:
            self._fecha_activa = fecha
            self._visibles()
        self.poner_ayuda(self.ayuda_de(ahora) if propio else self.ayuda_de(None))

    def ayuda_de(self, hueco):
        return ""

    def _calendario(self):
        if self._fecha_activa is not None:
            self._fecha_activa.calendario()

    def abrir_renglon(self, i):
        self.frase.mostrar(self.frase.hasta or 0, {*self.frase.sueltos, i})

    def siguiente(self, hueco):
        """Enter: al próximo espacio de la frase; en el último, al botón."""
        huecos = [h for h in self.frase.huecos() if h.focusPolicy() != Qt.NoFocus and h.isEnabled()]
        i = huecos.index(hueco) if hueco in huecos else -1
        if i + 1 < len(huecos):
            fila = self.frase.renglon_de(huecos[i + 1])
            if not self.frase.se_ve(fila):
                self.abrir_renglon(fila)
            huecos[i + 1].setFocus(Qt.TabFocusReason)
        else:
            self.boton.setFocus(Qt.TabFocusReason)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.volver.emit()
        else:
            super().keyPressEvent(e)

    def trabajando(self, si):
        """Generando: el botón salta y el comprobante se «imprime». Mientras tanto la página no se deja (ver app.volver)."""
        self.generando = si
        if si:
            self.setFocus()      # (al apagarse el botón, Qt pasaría el cursor al primer dato)
        self.boton.esperar(si)
        self.vista.imprimir(si)

    def terminar(self):
        """Al cerrar la ventana a medio generar: espera a que quede guardado."""
        if self.generando and self.trabajo is not None:
            self.trabajo.wait()
            QCoreApplication.sendPostedEvents(self)           # (el aviso de que terminó: guarda el pago)

    def no_se_guardo(self, ruta, error):
        """La base estaba ocupada o el disco falló: el JPG recién hecho se quita, para que al repetir no quede doble."""
        traceback.print_exception(error)
        try:
            Path(ruta).unlink(missing_ok=True)
        except OSError:
            pass
        self._poner_boton()
        aviso(self, "error", "No se guardó: toca otra vez", str(error), 9000)

    def hoja(self):
        """El comprobante que se ve, en chiquito (para que vuele a WhatsApp)."""
        img = self.vista.pix
        return None if img is None or img.isNull() else QPixmap.fromImage(
            img.scaled(420, 420, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def despues(self, ms, hacer):
        QTimer.singleShot(ms, lambda: self.isVisible() and hacer())
