"""Los paneles que se abren sobre una pantalla: nacen del botón que los llama, crecen, y al elegir regresan a él.

  Calendario   el mes, con un punto en los días que ya tienen evento
  Elegir       cuadritos con dibujo para escoger (los extras de un cliente, los servicios de un paquete); los que tienen
               varias opciones las enseñan deslizándose, y «Otro» se escribe ahí mismo

Trabajan sobre una foto de la ventana (lo de abajo no se vuelve a pintar) y se cierran con Esc o tocando afuera."""
import calendar
import math
import time
from datetime import date, timedelta

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

import estilo
import globos
from dibujos import dibujar, salta
from vuelo import entre_rect

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]


CALMA = 0.35                 # segundos: recién abierto (o cambiado) un panel, el segundo clic de un doble clic no elige nada


def _lim(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def cerrar_paneles(ventana):
    """Los que estén abiertos se quitan ya (se cambia de pantalla o de tamaño: su foto ya no sirve)."""
    for p in ventana.findChildren(Panel):
        p.quitar()


class Panel(QWidget):
    """desde: el rectángulo (en la ventana) del que nace."""

    def __init__(self, ventana, desde):
        super().__init__(ventana)
        self.hide()
        for otro in ventana.findChildren(Panel):
            if otro is not self:
                otro.quitar()
        ventana.installEventFilter(self)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.desde, self.t, self.entra = QRectF(desde), 0.0, 0.0
        self.zonas, self._encima, self._v = [], None, {}      # [(rectángulo, clave)], la señalada y cuánto lo está cada una
        self.sigue = ventana.focusWidget()                    # a quién se le regresa el cursor
        self.fondo = ventana.grab()
        self.f = _lim(min(ventana.width() / 1500, ventana.height() / 860), 0.74, 1.25)
        self.setGeometry(ventana.rect())
        self._cerrando = False

    # ---------- abrir y cerrar ----------
    def medida(self):
        return 400.0, 400.0

    def _caja(self):
        w, h = self.medida()
        m = 18.0
        x = _lim(self.desde.center().x() - w / 2, m, max(m, self.width() - w - m))
        abajo = self.desde.bottom() + 12
        y = abajo if abajo + h + m <= self.height() else self.desde.top() - 12 - h
        return QRectF(x, _lim(y, 52, max(52, self.height() - h - m)), w, h)

    def abrir(self):
        self.caja, self._desde_cuando = self._caja(), time.monotonic()

        def paso(v):
            self.t = _lim(v / 0.62)
            self.entra = _lim((v - 0.28) / 0.72)
            self.update()
        self.show()
        self.raise_()
        self.setFocus()
        estilo.animar(self, "_ani", 0.0, 1.0, 560, paso, QEasingCurve.Linear)
        return self

    def cerrar(self, al_cerrar=None):
        if self._cerrando:
            return
        self._cerrando = True

        def paso(v):
            self.t, self.entra = v, min(self.entra, v)
            self.update()

        def fin():
            self.quitar()
            if al_cerrar:
                al_cerrar()
        estilo.animar(self, "_ani", 1.0, 0.0, 210, paso, QEasingCurve.OutCubic, fin)

    def eventFilter(self, quien, e):
        if e.type() == QEvent.Resize and self.isVisible():
            QTimer.singleShot(0, self, self.quitar)
        return False

    def quitar(self):
        if self.parent() is None:
            return
        self.parent().removeEventFilter(self)
        ani = getattr(self, "_ani", None)
        if ani is not None:
            ani.stop()
        self.hide()
        self.setParent(None)
        self.deleteLater()
        try:
            if self.sigue is not None and self.sigue.isVisible():
                self.sigue.setFocus()
        except RuntimeError:                 # ya no existe
            pass

    # ---------- mouse y teclado ----------
    def _en(self, pos):
        return next((k for r, k in reversed(self.zonas) if r.contains(pos)), None)

    def _senalar(self, k):
        if k == self._encima:
            return
        self._encima = k
        self.setCursor(Qt.PointingHandCursor if k is not None else Qt.ArrowCursor)
        globos.ayuda(self, self.ayuda(k) if k is not None else "")
        de = dict(self._v)

        def paso(t):
            self._v = {c: v for c in {*de, k} if c is not None and (v := de.get(c, 0.0) + (float(c == k) - de.get(c, 0.0)) * t) > 0.004}
            self.update(self.caja.toAlignedRect())
        estilo.animar(self, "_ani_v", 0.0, 1.0, 180, paso)

    def ayuda(self, k):
        return ""

    def mouseMoveEvent(self, e):
        self._senalar(self._en(e.position()))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self._cerrando or time.monotonic() - self._desde_cuando < CALMA:
            return
        if not self.caja.contains(e.position()):
            return self.cerrar()
        k = self._en(e.position())
        if k is not None:
            self.tocar(k)

    def tocar(self, k):
        pass

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cerrar()
        else:
            super().keyPressEvent(e)

    # ---------- pintar ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        estilo.calcar(p, 0, 0, self.fondo)
        estilo.llenar(p, self.rect(), QColor(10, 14, 34, round(120 * self.t)))
        u = salta(self.t) if not self._cerrando else self.t
        r = entre_rect(self.desde, self.caja, u)
        radio = 17 + (30 * self.f - 17) * _lim(u)
        camino = QPainterPath()
        camino.addRoundedRect(r, radio, radio)
        p.setPen(Qt.NoPen)
        estilo.sombra(p, r, radio, 30 * self.f, 9 * self.f, 52 * self.t)
        p.setBrush(QColor(estilo.TINTA))
        p.drawPath(camino)
        if self.t > 0.2:
            p.setClipPath(camino)
            p.setOpacity(_lim((self.t - 0.2) / 0.5))
            p.translate(r.center() - self.caja.center())
            self.zonas = []
            self.contenido(p, self.caja)
        p.end()

    def contenido(self, p, r):
        pass

    def salto(self, i, paso=0.05):
        """Cuánto ha entrado el número i (van uno tras otro)."""
        return salta(_lim(self.entra * 1.9 - i * paso))

    def _boton(self, p, c, lado, dibujo, clave, giro=0):
        """Un botón redondo chico."""
        v = self._v.get(clave, 0.0)
        r = QRectF(c.x() - lado / 2, c.y() - lado / 2, lado, lado)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, round(26 + 34 * v)))
        p.drawEllipse(r)
        p.save()
        p.translate(c)
        p.rotate(giro)
        a = lado * 0.25
        dibujar(p, dibujo, QRectF(-a, -a, 2 * a, 2 * a), "white", 1.0, v)
        p.restore()
        self.zonas.append((r, clave))


class Calendario(Panel):
    """ocupados: {día: color} de los que ya tienen evento."""

    def __init__(self, ventana, desde, dia, al_elegir, ocupados=None):
        super().__init__(ventana, desde)
        self.dia, self.al_elegir, self.ocupados = dia, al_elegir, ocupados or {}
        self.mes, self.antes, self.pasa, self.lado = dia.replace(day=1), None, 1.0, 1
        self.meses = False                 # se está eligiendo el mes

    def medida(self):
        return 7 * 54 * self.f + 52 * self.f, 112 * self.f + 6 * 50 * self.f + 24 * self.f

    def elegir(self):
        """El día elegido: se cierra y se avisa."""
        d = self.dia
        self.cerrar(lambda: self.al_elegir(d))

    def ir(self, mes, meses=None):
        """A otro mes (o a otro año, si se están viendo los meses): lo de antes se va de lado."""
        mes = mes.replace(day=1)
        if not 2000 <= mes.year <= 2100:
            return
        self.antes, self.lado = (self.mes, self.meses), 1 if mes > self.mes else -1
        self.mes = mes
        if meses is not None:
            self.meses, self._desde_cuando = meses, time.monotonic()

        def paso(v):
            self.pasa = v
            self.update(self.caja.toAlignedRect())
        estilo.animar(self, "_ani_mes", 0.0, 1.0, 340, paso, QEasingCurve.OutQuad)

    def _otro(self, n):
        if self.meses:
            return self.mes.replace(year=self.mes.year + n)
        m = self.mes.year * 12 + self.mes.month - 1 + n
        return date(m // 12, m % 12 + 1, 1)

    def tocar(self, k):
        if k == "antes" or k == "despues":
            self.ir(self._otro(1 if k == "despues" else -1))
        elif k == "titulo":
            self.ir(self.mes, meses=not self.meses)
        elif isinstance(k, date):
            if self.meses:
                self.ir(k, meses=False)
            else:
                self._poner(k)
                self.elegir()

    def _poner(self, d):
        """El círculo se desliza hasta ese día."""
        self.dia = d
        if d.replace(day=1) != self.mes:
            self.ir(d)
        self.update(self.caja.toAlignedRect())

    def keyPressEvent(self, e):
        k = e.key()
        paso = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -7, Qt.Key_Down: 7}.get(k)
        if paso is not None:
            self._poner(self.dia + timedelta(days=paso))
        elif k in (Qt.Key_PageUp, Qt.Key_PageDown):
            self.ir(self._otro(1 if k == Qt.Key_PageDown else -1))
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.elegir()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        if self.pasa >= 1 and e.angleDelta().y():
            self.ir(self._otro(-1 if e.angleDelta().y() > 0 else 1))

    def ayuda(self, k):
        return {"antes": "Antes", "despues": "Después", "titulo": "Elegir el mes"}.get(k, "") if isinstance(k, str) else ""

    def contenido(self, p, r):
        f = self.f
        x, y = r.left() + 26 * f, r.top()
        # el mes (se toca para ver los doce) y las flechas
        titulo = str(self.mes.year) if self.meses else MESES[self.mes.month - 1]
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(34 * f, 600))
        ancho = QFontMetricsF(p.font()).horizontalAdvance(titulo)
        p.drawText(QPointF(x + 6 * f, y + 56 * f), titulo)
        if not self.meses:
            p.setFont(estilo.chica(17 * f, 500))
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QPointF(x + ancho + 16 * f, y + 56 * f), str(self.mes.year))
        self.zonas.append((QRectF(x, y + 20 * f, ancho + 70 * f, 48 * f), "titulo"))
        self._boton(p, QPointF(r.right() - 90 * f, y + 45 * f), 42 * f, "volver", "antes")
        self._boton(p, QPointF(r.right() - 42 * f, y + 45 * f), 42 * f, "volver", "despues", giro=180)
        cuerpo = QRectF(r.left() + 6 * f, y + 78 * f, r.width() - 12 * f, r.height() - 84 * f)
        p.setClipRect(cuerpo, Qt.IntersectClip)
        ve = p.opacity()
        if self.pasa < 1 and self.antes is not None:
            zonas = self.zonas
            self.zonas = []
            sale, entra = _lim(self.pasa / 0.45), _lim((self.pasa - 0.4) / 0.6)       # uno se va y luego llega el otro
            if sale < 1:
                p.save()
                p.setOpacity(ve * (1 - sale))
                p.translate(-self.lado * 60 * f * sale, 0)
                self._cuerpo(p, x, y, *self.antes)
                p.restore()
            self.zonas = zonas
            p.setOpacity(ve * entra)
            p.translate(self.lado * 60 * f * (1 - entra), 0)
        self._cuerpo(p, x, y, self.mes, self.meses)

    def _cuerpo(self, p, x, y, mes, meses):
        f, hoy = self.f, date.today()
        w = 54 * f
        if meses:
            for i in range(12):
                m = mes.replace(month=i + 1)
                r = QRectF(x + (i % 3) * 126 * f, y + 92 * f + (i // 3) * 82 * f, 120 * f, 74 * f)
                si, v = (m.year, m.month) == (self.dia.year, self.dia.month), self._v.get(m, 0.0)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(estilo.MANGO) if si else QColor(255, 255, 255, round(18 + 34 * v)))
                p.drawRoundedRect(r, 20 * f, 20 * f)
                p.setPen(QColor(estilo.TINTA if si else "white"))
                p.setFont(estilo.letra(estilo.que_quepa(MESES[i], 21 * f, r.width() - 12 * f, 500), 500))
                p.drawText(r, Qt.AlignCenter, MESES[i])
                self.zonas.append((r, m))
            return
        p.setFont(estilo.chica(14 * f, 600))
        p.setPen(QColor(255, 255, 255, 120))
        for i, letra in enumerate("LMXJVSD"):
            p.drawText(QRectF(x + i * w, y + 80 * f, w, 28 * f), Qt.AlignCenter, letra)
        primero = mes - timedelta(days=mes.weekday())
        dias = calendar.monthrange(mes.year, mes.month)[1] + mes.weekday()
        semanas = -(-dias // 7)
        h = 300 * f / semanas                   # (las semanas de ese mes se reparten el alto: nunca sobra un hueco abajo)
        for i in range(semanas * 7):
            d = primero + timedelta(days=i)
            if d.month != mes.month:
                continue
            c = QPointF(x + (i % 7) * w + w / 2, y + 112 * f + (i // 7) * h + h / 2)
            k = self.salto(i // 7 + i % 7, 0.045)
            si, v = d == self.dia, self._v.get(d, 0.0)
            radio = 21.5 * f * k
            p.setPen(Qt.NoPen)
            if si or v > 0:
                p.setBrush(QColor(estilo.MANGO) if si else QColor(255, 255, 255, round(46 * v)))
                p.drawEllipse(c, radio, radio)
            if d == hoy and not si:
                p.setPen(QPen(QColor(estilo.MANGO), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, radio - 1, radio - 1)
            p.setFont(estilo.letra(max(8, 21 * f * max(0.3, k)), 600 if si or d == hoy else 500, 0))
            p.setPen(QColor(estilo.TINTA) if si else QColor(255, 255, 255, 255 if d >= hoy else 130))
            p.drawText(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), Qt.AlignCenter, str(d.day))
            if d in self.ocupados:                  # ese día ya hay evento
                p.setPen(Qt.NoPen)
                p.setBrush(estilo.mezclar(self.ocupados[d], "white", 0.0 if si else 0.3))
                p.drawEllipse(QPointF(c.x(), c.y() + 15 * f), 3 * f * k, 3 * f * k)
            self.zonas.append((QRectF(c.x() - w / 2, c.y() - h / 2, w, h), d))


class Elegir(Panel):
    """items: [dict(titulo, icono, nota="", opciones=[(texto, precio)], dato)]; al_elegir(dato, opción o None).
    puestos: [(título, ícono)] de los que ya están, con su × (al_quitar(i)). otro: (íconos, al_escribir(título, detalle,
    ícono)) si además se puede escribir uno."""
    LADO, ALTO, SEP = 152, 124, 10

    def __init__(self, ventana, desde, items, al_elegir, puestos=(), al_quitar=None, otro=None):
        super().__init__(ventana, desde)
        self.items, self.al_elegir = list(items), al_elegir
        self.puestos, self.al_quitar, self.otro = list(puestos), al_quitar, otro
        self.directo = len(self.items) == 1 and not otro and not puestos       # uno solo: se abre en sus opciones
        self.pagina, self.antes, self.pasa = 0 if self.directo else None, None, 1.0      # None: los cuadritos; un número: sus opciones; «otro»
        self.y = self._meta = 0.0                                  # cuánto se ha bajado
        self.icono = otro[0][0] if otro else None
        self.campos = []

    # ---------- medidas ----------
    def _columnas(self):
        n = len(self.items) + bool(self.otro)
        caben = int((min(self.width() - 60, 1080 * self.f) - 48 * self.f) // ((self.LADO + self.SEP) * self.f))
        return max(2, min(caben, max(3, math.ceil(math.sqrt(n * 1.9)))))

    def _pastillas(self):
        """Dónde va cada uno de los que ya están puestos (desde la esquina): en fila, y si no caben, en otra."""
        f, m = self.f, QFontMetricsF(estilo.chica(14 * self.f, 600))
        ancho = self._columnas() * (self.LADO + self.SEP) * f - self.SEP * f
        x = y = 0.0
        salen = []
        for titulo, _ in self.puestos:
            w = min(ancho, m.horizontalAdvance(titulo) + 72 * f)
            if x and x + w > ancho:
                x, y = 0.0, y + 62 * f
            salen.append(QRectF(x, y, w, 54 * f))
            x += w + 8 * f
        return salen

    def _arriba(self):
        """Lo que ocupan los que ya están puestos."""
        p = self._pastillas()
        return p[-1].bottom() + 18 * self.f if p else 0.0

    def _total(self):
        n = len(self.items) + bool(self.otro)
        return self._arriba() + -(-n // self._columnas()) * (self.ALTO + self.SEP) * self.f - self.SEP * self.f + 48 * self.f

    def medida(self):
        f, c = self.f, self._columnas()
        if self.directo:
            return 470 * f, (112 + 58 * len(self.items[0]["opciones"])) * f
        return c * (self.LADO + self.SEP) * f - self.SEP * f + 48 * f, min(self._total(), self.height() - 84.0)

    # ---------- ir y venir ----------
    def ir(self, pagina):
        self.antes, self.pagina, self._desde_cuando = self.pagina, pagina, time.monotonic()
        for c in self.campos:
            c.setVisible(False)

        def paso(v):
            self.pasa = v
            self.update(self.caja.toAlignedRect())

        def fin():
            if self.pagina == "otro":
                self._poner_campos()
        self._v = {}
        estilo.animar(self, "_ani_pag", 0.0, 1.0, 340, paso, QEasingCurve.OutQuad, fin)

    def _poner_campos(self):
        from frase import Hueco
        if not self.campos:
            for vacio in ("Nombre", "Detalle"):
                h = Hueco(vacio, self)
                h.poner_color(estilo.TINTA)
                h.setMaxLength(60)
                h.avanzar.connect(self._siguiente)
                self.campos.append(h)
        f, r = self.f, self.caja
        for i, h in enumerate(self.campos):
            h.escalar(round((34 if not i else 24) * f))
            h.setGeometry(round(r.left() + 88 * f), round(r.top() + (22 + 54 * i) * f), round(r.width() - 200 * f), round(48 * f - 8 * f * i))
            h.show()
        self.campos[0].setFocus()

    def _siguiente(self):
        if self.campos[0].hasFocus() and self.campos[0].text().strip():
            self.campos[1].setFocus()
        else:
            self._escrito()

    def _escrito(self):
        titulo, detalle = (h.text().strip() for h in self.campos)
        if not titulo:
            self.campos[0].marcar_error()
            return self.campos[0].setFocus()
        icono = self.icono
        self.cerrar(lambda: self.otro[1](titulo, detalle, icono))

    def cerrar(self, al_cerrar=None):
        for c in self.campos:
            c.hide()
        super().cerrar(al_cerrar)

    def tocar(self, k):
        que, i = k
        if que == "item":
            item = self.items[i]
            if len(item.get("opciones") or ()) > 1:
                self.ir(i)
            else:
                self.cerrar(lambda: self.al_elegir(item["dato"], 0 if item.get("opciones") else None))
        elif que == "opcion":
            item = self.items[self.pagina]
            self.cerrar(lambda: self.al_elegir(item["dato"], i))
        elif que == "quitar":
            self.cerrar(lambda: self.al_quitar(i))
        elif que == "otro":
            self.ir("otro")
        elif que == "volver":
            self.cerrar() if self.directo else self.ir(None)
        elif que == "icono":
            self.icono = self.otro[0][i]
            self.update(self.caja.toAlignedRect())
        elif que == "listo":
            self._escrito()

    def ayuda(self, k):
        que, i = k
        if que == "item":
            return self.items[i].get("nota", "")
        return {"volver": "Volver", "quitar": "Quitar", "listo": "Agregar"}.get(que, "")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.pagina is not None and not self.directo:
            self.ir(None)
            self.setFocus()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        if self.pagina is not None:
            return
        self._meta = _lim(self._meta - e.angleDelta().y() * 0.9, 0.0, max(0.0, self._total() - self.caja.height()))

        def paso(v):
            self.y = v
            self.update(self.caja.toAlignedRect())
        estilo.animar(self, "_ani_y", self.y, self._meta, 260, paso)

    # ---------- pintar ----------
    def contenido(self, p, r):
        ve = p.opacity()
        if self.pasa < 1:
            lado = 1 if self.pagina is not None else -1
            sale, entra = _lim(self.pasa / 0.45), _lim((self.pasa - 0.4) / 0.6)
            if sale < 1:
                p.save()
                p.setOpacity(ve * (1 - sale))
                p.translate(-lado * 60 * self.f * sale, 0)
                self._una(p, r, self.antes)
                p.restore()
            self.zonas = []
            p.setOpacity(ve * entra)
            p.translate(lado * 60 * self.f * (1 - entra), 0)
        self._una(p, r, self.pagina)

    def _una(self, p, r, pagina):
        if pagina is None:
            self._cuadritos(p, r)
        elif pagina == "otro":
            self._formulario(p, r)
        else:
            self._opciones(p, r, self.items[pagina])

    def _cuadritos(self, p, r):
        f, cols = self.f, self._columnas()
        w, h, sep = self.LADO * f, self.ALTO * f, self.SEP * f
        x0, y0 = r.left() + 24 * f, r.top() + 24 * f - self.y
        for i, ((titulo, icono), c) in enumerate(zip(self.puestos, self._pastillas())):          # los que ya están, con su ×
            c = c.translated(x0, y0)
            v = self._v.get(("quitar", i), 0.0)
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.mezclar(estilo.MANGO, "white", 0.25 * v))
            p.drawRoundedRect(c, 27 * f, 27 * f)
            lado = 26 * f
            if v > 0.5:
                dibujar(p, "x", QRectF(c.left() + 17 * f, c.center().y() - 9 * f, 18 * f, 18 * f), estilo.TINTA)
            else:
                p.drawPixmap(QPointF(c.left() + 13 * f, c.center().y() - lado / 2), estilo.pixmap_icono(icono, QColor(estilo.TINTA), round(lado)))
            p.setPen(QColor(estilo.TINTA))
            p.setFont(estilo.chica(14 * f, 600))
            t = QFontMetricsF(p.font()).elidedText(titulo, Qt.ElideRight, c.width() - 60 * f)
            p.drawText(c.adjusted(48 * f, 0, -8 * f, 0), Qt.AlignLeft | Qt.AlignVCenter, t)
            self.zonas.append((c, ("quitar", i)))
        y0 += self._arriba()
        titulos = [x["titulo"] for x in self.items]
        for i, item in enumerate([*self.items, *([None] if self.otro else [])]):
            c = QRectF(x0 + (i % cols) * (w + sep), y0 + (i // cols) * (h + sep), w, h)
            if c.bottom() < r.top() or c.top() > r.bottom():
                continue
            clave = ("item", i) if item else ("otro", 0)
            v, k = self._v.get(clave, 0.0), max(0.01, self.salto(i, 0.035))
            p.save()
            p.translate(c.center())
            p.scale(k, k)
            p.translate(-c.center())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, round(20 + 34 * v)))
            p.drawRoundedRect(c, 20 * f, 20 * f)
            lado = 42 * f
            ci = QPointF(c.center().x(), c.top() + 42 * f - 5 * f * v)
            if item:
                p.save()
                p.translate(ci)
                p.rotate(-7 * v)
                p.drawPixmap(QPointF(-lado / 2, -lado / 2), estilo.pixmap_icono(item["icono"], QColor("white"), round(lado)))
                p.restore()
            else:
                dibujar(p, "lapiz", QRectF(ci.x() - lado * 0.4, ci.y() - lado * 0.4, lado * 0.8, lado * 0.8), estilo.MANGO, 1.0, v)
            donde = QRectF(c.left() + 8 * f, c.top() + 72 * f, w - 16 * f, 44 * f)
            if item and titulos.count(item["titulo"]) > 1 and item.get("corta"):          # hay otro que se llama igual
                self._dos_renglones(p, item["titulo"], donde.adjusted(0, 0, 0, -20 * f), 14.5 * f, uno=True)
                self._dos_renglones(p, item["corta"], donde.adjusted(0, 22 * f, 0, 0), 12.5 * f, uno=True, tenue=True)
            else:
                self._dos_renglones(p, item["titulo"] if item else "Otro", donde, 14.5 * f)
            p.restore()
            self.zonas.append((c.intersected(r), clave))

    @staticmethod
    def _dos_renglones(p, texto, r, px, uno=False, tenue=False):
        p.setPen(QColor(255, 255, 255, 165 if tenue else 255))
        p.setFont(estilo.chica(px, 500))
        m, renglones, actual = QFontMetricsF(p.font()), [], ""
        for palabra in texto.split():
            junto = f"{actual} {palabra}".strip()
            if actual and m.horizontalAdvance(junto) > r.width() and not uno:
                renglones.append(actual)
                actual = palabra
            else:
                actual = junto
        renglones.append(actual)
        if len(renglones) > 2:
            renglones = [renglones[0], " ".join(renglones[1:])]
        alto = px * 1.28
        y = r.top() + (r.height() - alto * len(renglones)) / 2 + m.ascent() * 0.95
        for i, t in enumerate(renglones):
            t = m.elidedText(t, Qt.ElideRight, r.width())
            p.drawText(QPointF(r.center().x() - m.horizontalAdvance(t) / 2, y + i * alto), t)

    def _opciones(self, p, r, item):
        """Las de un extra: cada una con su precio, en renglones grandes."""
        f = self.f
        self._boton(p, QPointF(r.left() + 48 * f, r.top() + 48 * f), 46 * f, "volver", ("volver", 0))
        p.drawPixmap(QPointF(r.left() + 88 * f, r.top() + 32 * f), estilo.pixmap_icono(item["icono"], QColor(estilo.MANGO), round(32 * f)))
        p.setPen(QColor("white"))
        p.setFont(estilo.letra(estilo.que_quepa(item["titulo"], 30 * f, r.width() - 160 * f, 600), 600))
        p.drawText(QRectF(r.left() + 132 * f, r.top() + 24 * f, r.width() - 150 * f, 48 * f), Qt.AlignLeft | Qt.AlignVCenter, item["titulo"])
        n = len(item["opciones"])
        libre = r.height() - 112 * f
        cols = 1 if n * 58 * f <= libre + 8 else 2
        filas = -(-n // cols)
        alto = min(58 * f, libre / filas)
        ancho = (r.width() - 48 * f - 10 * f * (cols - 1)) / cols
        for i, (texto, precio) in enumerate(item["opciones"]):
            c = QRectF(r.left() + 24 * f + (i // filas) * (ancho + 10 * f), r.top() + 92 * f + (i % filas) * alto, ancho, alto - 8 * f)
            v = self._v.get(("opcion", i), 0.0)
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.mezclar(QColor(255, 255, 255, 22), estilo.MANGO, v))
            p.drawRoundedRect(c, c.height() / 2, c.height() / 2)
            p.setPen(estilo.mezclar("white", estilo.TINTA, v))
            p.setFont(estilo.letra(21 * f, 600))
            w = QFontMetricsF(p.font()).horizontalAdvance(precio)
            p.drawText(c.adjusted(0, 0, -20 * f, 0), Qt.AlignRight | Qt.AlignVCenter, precio)
            p.setFont(estilo.chica(16.5 * f, 500))
            t = QFontMetricsF(p.font()).elidedText(texto, Qt.ElideRight, c.width() - w - 54 * f)
            p.drawText(c.adjusted(22 * f, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, t)
            self.zonas.append((c, ("opcion", i)))

    def _formulario(self, p, r):
        """Uno que no está: su nombre, su detalle y su dibujo."""
        f = self.f
        self._boton(p, QPointF(r.left() + 48 * f, r.top() + 48 * f), 46 * f, "volver", ("volver", 0))
        v = self._v.get(("listo", 0), 0.0)
        c = QPointF(r.right() - 58 * f, r.top() + 58 * f)
        radio = 32 * f * (1 + 0.06 * v)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(estilo.MANGO, "white", 0.2 * v))
        p.drawEllipse(c, radio, radio)
        dibujar(p, "hecho", QRectF(c.x() - 15 * f, c.y() - 15 * f, 30 * f, 30 * f), estilo.TINTA, 1.0, v)
        self.zonas.append((QRectF(c.x() - radio, c.y() - radio, 2 * radio, 2 * radio), ("listo", 0)))
        iconos = self.otro[0]
        arriba, ancho, alto = r.top() + 136 * f, r.width() - 48 * f, r.height() - 156 * f
        cols = next((k for k in range(5, 40) if -(-len(iconos) // k) * (ancho / k) <= alto), 20)
        s = min(ancho / cols, 104 * f)
        for i, icono in enumerate(iconos):
            q = QRectF(r.left() + 24 * f + (i % cols) * s, arriba + (i // cols) * s, s - 7 * f, s - 7 * f)
            si, v = icono == self.icono, self._v.get(("icono", i), 0.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.MANGO) if si else QColor(255, 255, 255, round(20 + 36 * v)))
            p.drawRoundedRect(q, 15 * f, 15 * f)
            lado = q.width() * 0.52
            p.drawPixmap(QPointF(q.center().x() - lado / 2, q.center().y() - lado / 2),
                         estilo.pixmap_icono(icono, QColor(estilo.TINTA if si else "white"), round(lado)))
            self.zonas.append((q, ("icono", i)))
