"""Pantalla «Paquetes»: cada paquete es una columna que crece con su precio y, adentro, sus servicios apilados como bloques.

La columna tocada se abre y dice el nombre de cada servicio. El precio se escribe, o se jala de la orilla de arriba. Un
extra se arrastra hasta un paquete y cae adentro; un servicio se arrastra afuera para quitarlo (o se toca dos veces).
Todo lo pinta _Tablero y se mueve con resortes (vida.Resorte); PaquetesInterface lleva los datos y los guarda.
El comprobante dibuja la lista de servicios al generarse, así los cambios se ven en el próximo comprobante."""
import json
import math

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

import estilo
import globos
import motor
import rutas
from dibujos import dibujar
from frase import HuecoMonto
from lista import MAX_SERVICIOS
from paneles import Elegir
from piezas import Boton
from vuelo import Bloque
from ui_agenda import escala
from ui_comun import NOMBRES_PAQUETE, aviso, q, servicio_legible
from vida import Motor, Resorte, Vida

ICONOS = ("camara", "cobertura", "album", "enmarcada", "video", "video_largo", "dron", "video_fotos", "buzon", "galeria", "usb",
          "cabina360", "chispa", "cabina_fotos", "zancos", "telefono", "espejo", "backdrop", "cabezones")
PASO = 50                    # al jalar el precio, de cuánto en cuánto cambia


def _iconos_disponibles():
    """Íconos que tiene la plantilla (los que el comprobante puede dibujar)."""
    try:
        archivo = rutas.recurso("PLANTILLAS/COMPROBANTE.json")
        return [k for k in json.loads(open(archivo, encoding="utf-8").read())["iconos"] if k in ICONOS]
    except (OSError, ValueError, KeyError):
        return list(ICONOS)


def _lim(v, a=0.0, b=1.0):
    return max(a, min(b, v))


class Titular(QWidget):
    """El título grande de una pantalla, con la letra de Cita."""

    def __init__(self, texto, parent=None):
        super().__init__(parent)
        self.texto, self.px = texto, 80
        self.escalar(80)

    def escalar(self, px):
        self.px = px
        self.setFixedHeight(round(px * 1.12))
        self.update()

    def paintEvent(self, e):
        dpr = self.devicePixelRatioF()
        clave = (self.texto, self.px, estilo.c("texto").rgba(), dpr)
        if getattr(self, "_clave", None) != clave:           # (está encima del tablero: en cada cuadro solo se copia)
            f = estilo.letra(self.px, 600, -0.028)
            pm = QPixmap(math.ceil((QFontMetricsF(f).horizontalAdvance(self.texto) + self.px * 0.2) * dpr), math.ceil(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            d = QPainter(pm)
            d.setRenderHint(QPainter.TextAntialiasing)
            d.setFont(f)
            d.setPen(estilo.c("texto"))
            d.drawText(QPointF(self.px * 0.06, self.px * 0.86), self.texto)
            d.end()
            self._pm, self._clave = pm, clave
        p = QPainter(self)
        estilo.calcar(p, -self.px * 0.1, 0, self._pm)
        p.end()


class _Bloque:
    """Un servicio dentro de su columna (o el + de agregar). x, y: desde la esquina de abajo a la izquierda de la columna."""
    __slots__ = ("item", "titulo", "detalle", "icono", "x", "y", "w", "h", "entra", "v", "cae", "espera", "armado", "sale")

    def __init__(self, item=None):
        self.item = item
        self.titulo, self.detalle = servicio_legible(item[0], item[1]) if item else ("", "Agregar servicio")
        self.icono = item[2] if item else None
        self.x, self.y, self.w, self.h = Resorte(z=0.8), Resorte(z=0.7), Resorte(z=0.9), Resorte(z=0.9)
        self.entra, self.v = Resorte(1.0, 260, 0.55), Resorte(0.0, 320, 0.8)
        self.cae, self.espera = False, 0.0          # cayendo · segundos que faltan para que le toque caer
        self.armado = self.sale = False             # tocado una vez (otro toque lo quita) · ya se quitó: se encoge


class _Columna:
    def __init__(self, clave):
        self.clave, self.nombre = clave, NOMBRES_PAQUETE.get(clave, clave.title())
        self.x, self.w, self.h = Resorte(z=0.86), Resorte(z=0.86), Resorte(k=190, z=0.66)
        self.alza, self.abre = Resorte(0.0, 260, 0.6), Resorte(0.0, 230, 0.95)
        self.num, self.letra = Resorte(0.0, 90, 1.0), Resorte(60.0, 210, 0.95)     # el precio que se ve y su tamaño
        self.v, self.px = Resorte(0.0, 300, 0.9), 14.0        # px: la letra de los servicios, la misma en toda la columna
        self.espera, self.luz = 0.0, 1.0            # segundos para levantarse · la luz que la recorre al guardar
        self.bloques, self.mas, self.van = [], _Bloque(), []        # van: los quitados que se están encogiendo


class _Extra:
    def __init__(self, extra):
        precios = [p for _, p in extra["opciones"]]
        self.extra, self.titulo, self.icono = extra, extra["titulo"], extra["icono"]
        self.precio = "" if not precios else q(min(precios)) + (f" a {q(max(precios))}" if max(precios) != min(precios) else "")
        self.desde = min(precios, default=0)
        self.r = QRectF()
        self.corre, self.v = Resorte(0.0, 150, 0.72), Resorte(0.0, 300, 0.7)       # de lado, al entrar · señalado
        self.espera = 0.0


class _Fantasma:
    """Lo que se lleva arrastrando: sigue al mouse con un poco de retraso y se ladea con la velocidad."""

    def __init__(self, que, icono, r, dentro):
        self.que, self.icono, self.casa, self.dentro = que, icono, QPointF(r.center()), dentro
        self.x, self.y = Resorte(r.center().x(), 420, 0.78), Resorte(r.center().y(), 420, 0.78)
        self.crece, self.suelto, self.quita = Resorte(1.0, 300, 0.6), False, Resorte(0.0, 300, 0.9)
        self.crece.meta = 1.12


class _Precio(HuecoMonto):
    """El campo que aparece sobre el precio al tocarlo: con su misma letra y sin taparle el nombre al paquete."""
    termino = Signal()
    peso, flaca = 600, 0.07

    def __init__(self, parent):
        super().__init__(parent=parent)
        self.aire, self.antes = 0.05, 0
        self.hide()
        self.avanzar.connect(self.termino)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.termino.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:                 # se arrepintió: como estaba
            self.setValue(self.antes)
            self.termino.emit()
        else:
            super().keyPressEvent(e)
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            e.accept()                               # (si no, le llega también al tablero, que lo volvería a abrir)


class _Tablero(QWidget):
    """Las columnas y, debajo, los extras."""
    BORDE, AIRE, CABEZA = 26, 8, 154        # del borde a los bloques · entre bloques · nombre y precio

    def __init__(self, pagina):
        super().__init__(pagina)
        self.setAttribute(Qt.WA_OpaquePaintEvent)          # pinta su fondo: lo de atrás no se vuelve a pintar en cada cuadro
        self.pagina, self.k, self.dpr = pagina, 1.0, 1.0
        self._hechos = {}                          # textos y bloques ya dibujados (ver _guardado)
        self.columnas = [_Columna(c) for c in pagina.editado]
        self.extras = [_Extra(e) for e in pagina.cfg.get("extras", [])]
        destacado = pagina.cfg.get("paquete_destacado", "COMPLETO")
        self.destacado = destacado if destacado in pagina.editado else None
        self.abierta = self.destacado or next(iter(pagina.editado), None)
        self.margen, self.techo, self.piso, self.alto = 40.0, 160.0, 600.0, 440.0
        self.zona, self.sel = None, -1             # lo señalado · el bloque elegido con el teclado
        self.fantasma = self._agarre = None
        self.escala_fija = None                    # (menor, mayor) mientras se jala un precio
        self.estrella, self.en_piso, self.px_extra = 0.0, False, 14      # en_piso: a punto de entrar, todavía vacía
        self.paradas = False
        self.motor = Motor(self, self.paso, self.asentar)
        self.editor = _Precio(self)
        self.editor.valueChanged.connect(self._escrito)
        self.editor.termino.connect(self._fin_editar)
        self._editando = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Paquetes")
        self.sincronizar(animar=False)

    # ================= Datos =================
    def col(self, clave):
        return next(c for c in self.columnas if c.clave == clave)

    def sincronizar(self, animar=True, desde=None):
        """Los bloques, según lo editado: los que siguen se quedan (y se deslizan), los nuevos caen y los demás se encogen.
        desde: (columna, punto) si el nuevo se soltó ahí."""
        for c in self.columnas:
            estaban, nuevos = list(c.bloques), []
            for item in self.pagina.editado[c.clave]["incluye"]:
                b = next((b for b in estaban if b.item == list(item)), None)
                if b is None:
                    b = _Bloque(list(item))
                    b.entra.ya(0.0)
                    b.entra.meta, b.cae = 1.0, True
                    if desde is not None and desde[0] == c.clave:
                        b.x.ya(desde[1].x() - c.x.x - 20 * self.k)
                        b.y.ya(self.piso - desde[1].y())
                    else:
                        b.y.ya(max(80.0, c.h.x - self.CABEZA * self.k * 0.7))
                        b.x.ya(self.BORDE * self.k)
                    b.w.ya(40 * self.k)
                    b.h.ya(40 * self.k)
                    b.x.v = 1.0            # (todavía no sabe su sitio: _metas se lo da y llega con el resorte)
                else:
                    estaban.remove(b)
                nuevos.append(b)
            for b in estaban:
                b.sale, b.entra.meta = True, 0.0
            c.van += estaban
            c.bloques = nuevos
            c.num.meta = float(self.pagina.editado[c.clave]["precio"])
        self._metas()
        if animar:
            self.motor.despertar()
        else:
            self.asentar()

    # ================= Medidas =================
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.acomodar()

    def acomodar(self):
        """Otro tamaño de ventana: todo a su lugar, sin moverse."""
        k = self.k = escala(self)
        W, H = self.width(), self.height()
        self.margen = max(26, round(64 * k * min(1.4, max(1.0, W / H / 1.7778))))
        ancho, n, sep = W - 2 * self.margen, max(1, len(self.extras)), 12 * k
        filas = 1 if (ancho - sep * (n - 1)) / n >= 138 else 2
        por, alto = math.ceil(n / filas), max(50.0, 84 * k) if filas == 1 else max(44.0, 70 * k)
        abajo = H - max(18, 40 * k)
        w = (ancho - sep * (por - 1)) / por
        for i, x in enumerate(self.extras):
            x.r = QRectF(self.margen + (i % por) * (w + sep), abajo - (filas - i // por) * alto - (filas - 1 - i // por) * sep, w, alto)
        self.piso = (abajo - filas * alto - (filas - 1) * sep if self.extras else abajo) - 22 * k
        self.techo = 48 + round(16 * k) + max(40, 118 * k) * 1.12 + 20 * k
        self.alto = max(120.0, self.piso - self.techo)
        # el nombre de los extras: del mismo tamaño en todos (0: angosto, en dos renglones y sin precio)
        libre = w - alto * 0.94 - 8 * k
        self.px_extra = min((estilo.que_quepa(x.titulo, alto * 0.27, libre, 500, minimo=8) for x in self.extras), default=14)
        if self.px_extra < 13 or libre < 110:
            self.px_extra = 0
        self._metas()
        self.asentar()
        if self.en_piso:
            self._al_piso()

    def _reparto(self, w, n, abierta, h):
        """(columnas, ancho, alto) de los bloques para que n quepan en una columna de ese ancho. h: lo que mide por su precio:
        si ahí caben más grandes, crecen; si no caben ni chicos, la columna se estira hasta donde se puede."""
        k, g = self.k, self.AIRE * self.k
        util, otros = w - 2 * self.BORDE * k, (self.CABEZA + self.BORDE) * k

        def cabe(alto, libre):
            minimo = max(150.0, 232 * k) * (0.7 + 0.3 * min(1.3, alto / max(1.0, 54 * k))) if abierta else alto
            cols = max(1, int((util + g) // (minimo + g)))
            return cols if math.ceil(n / cols) * (alto + g) <= libre else 0
        comodo, grande = max(30.0, (54 if abierta else 62) * k), (74 if abierta else 92) * k
        alto = grande
        while alto > comodo and not cabe(alto, h - otros - 18 * k):
            alto -= 1.0
        while alto > (23 if abierta else 16) and not cabe(alto, self.alto - otros):
            alto -= 1.0
        cols = cabe(alto, self.alto - otros)
        if not cols and abierta:                     # ventana chica: ni con renglones finos; van solo los dibujos
            return self._reparto(w, n, False, h)
        cols = cols or max(1, int((util + g) // (alto + g)))
        lleno = (util - g * (cols - 1)) / cols       # de orilla a orilla: el último termina donde termina la columna
        return cols, lleno if abierta else min(lleno, alto * 1.3), alto

    def _metas(self):
        """A dónde va cada cosa, según lo que está abierto y los precios."""
        if not self.columnas:
            return
        k, g, sep = self.k, self.AIRE * self.k, 16 * self.k
        ancho, n = self.width() - 2 * self.margen, len(self.columnas)
        crece = 2.05 if self.width() >= 900 else 1.75
        parte = (ancho - sep * (n - 1)) / (n - 1 + crece)
        precios = [self.pagina.editado[c.clave]["precio"] for c in self.columnas]
        menor, mayor = self.escala_fija or (min(precios), max(precios))
        x = float(self.margen)
        for c, precio in zip(self.columnas, precios):
            abierta = c.clave == self.abierta
            w = parte * (crece if abierta else 1)
            f = (precio - menor) / (mayor - menor) if mayor > menor else 0.7
            f = _lim(f, -0.35, 1.12) if self.escala_fija else _lim(f)
            h = self.alto * (0.52 + 0.48 * f)
            cols, bw, bh = self._reparto(w, len(c.bloques) + 1, abierta, h)
            for i, b in enumerate([*c.bloques, c.mas]):
                b.x.meta = self.BORDE * k + (i % cols) * (bw + g)
                b.y.meta = self.BORDE * k + (i // cols) * (bh + g)
                b.w.meta, b.h.meta = (bh if b is c.mas and bw > bh * 1.5 else bw), bh
            if bw > bh * 1.5:                            # con nombres: del tamaño en que cabe el más largo
                c.px, libre = _lim(bh * 0.33, 10.5, 21.0), bw - bh * 0.98 - 14 * k
                largo = max((QFontMetricsF(estilo.chica(40)).horizontalAdvance(b.titulo) / 40 for b in c.bloques), default=0)
                c.px = math.floor(max(10.5, min(c.px, libre / largo if largo else c.px)))
            filas = math.ceil((len(c.bloques) + 1) / cols)
            pide = self.CABEZA * k + self.BORDE * k + filas * (bh + g) + 6 * k
            c.x.meta, c.w.meta, c.abre.meta = x, w, float(abierta)
            c.h.meta = max(min(pide, self.alto), h)
            c.num.meta = float(precio)
            c.letra.meta = estilo.que_quepa(q(max(precio, 1000)), 84 * k, w - 2 * self.BORDE * k - 4 * k, 600, minimo=16)
            x += w + sep
        self._sitio_editor()

    def _resortes(self):
        for c in self.columnas:
            yield from (c.x, c.w, c.h, c.alza, c.abre, c.num, c.letra, c.v)
            for b in (*c.bloques, c.mas):
                yield from (b.x, b.y, b.w, b.h, b.entra, b.v)
        for x in self.extras:
            yield from (x.corre, x.v)

    def asentar(self):
        """Todo en su sitio, de una vez."""
        self.motor.parar()
        for c in self.columnas:
            c.van, c.espera, c.luz = [], 0.0, 1.0
            for b in (*c.bloques, c.mas):
                b.cae, b.espera, b.entra.meta = False, 0.0, 1.0
        for x in self.extras:
            x.espera, x.corre.meta = 0.0, 0.0
        for r in self._resortes():
            r.ya()
        if self.fantasma is not None and self.fantasma.suelto:
            self.fantasma = None
        self._sitio_editor()
        self.update()

    # ================= Movimiento =================
    def paso(self, dt):
        """Un instante de todo lo que se mueve. True si algo sigue moviéndose."""
        vivo, k, abajo = False, self.k, self.fantasma is not None or any(x.espera > 0 or x.corre.x for x in self.extras)
        for c in self.columnas:
            if c.espera > 0:
                c.espera = max(0.0, c.espera - dt)
                vivo = True
                continue
            for r in (c.x, c.w, c.h, c.alza, c.abre, c.num, c.letra, c.v):
                vivo |= r.paso(dt)
            if c.luz < 1:
                c.luz = min(1.0, c.luz + dt / 0.75)
                vivo = True
            for b in (*c.bloques, c.mas):
                if b.espera > 0:
                    b.espera = max(0.0, b.espera - dt)
                    vivo = True
                    continue
                for r in (b.x, b.w, b.h, b.v, b.entra):
                    vivo |= r.paso(dt)
                if b.cae:                                       # cae y rebota un par de veces
                    b.y.v -= 5200 * k * dt
                    b.y.x += b.y.v * dt
                    if b.y.x <= b.y.meta and b.y.v < 0:
                        b.y.x, b.y.v = b.y.meta, -b.y.v * 0.34
                        if b.y.v < 190 * k:
                            b.cae = False
                            b.y.ya()
                    vivo = True
                else:
                    vivo |= b.y.paso(dt)
            for b in c.van:
                b.entra.paso(dt)
                vivo = True
            c.van = [b for b in c.van if b.entra.x > 0.03]
        for x in self.extras:
            if x.espera > 0:
                x.espera = max(0.0, x.espera - dt)
                vivo = True
                continue
            antes = x.corre.x, x.v.x
            vivo |= x.corre.paso(dt) | x.v.paso(dt)
            abajo |= antes != (x.corre.x, x.v.x)               # (también el último pasito, cuando ya llega)
        f = self.fantasma
        if f is not None:
            f.x.paso(dt)
            f.y.paso(dt)
            f.crece.paso(dt)
            f.quita.paso(dt)
            if f.suelto and f.crece.x < 0.05 or f.suelto and f.crece.meta > 0 and math.hypot(f.x.x - f.x.meta, f.y.x - f.y.meta) < 3:
                self.fantasma = None
            vivo = True
        if self.estrella > 0:
            self.estrella = max(0.0, self.estrella - dt / 1.1)
            vivo = True
        self._sitio_editor()
        if abajo or not vivo:
            self.update()
        else:                                      # los extras están quietos: solo las columnas
            self.update(0, max(0, int(self.techo - 90 * k)), self.width(), math.ceil(self.piso - max(0, self.techo - 90 * k)) + 2)
        return vivo

    def preparar(self, paradas=False):
        """Antes de llegar a la pantalla: las columnas en el piso, vacías. paradas: ya en su sitio (los bloques de la otra pantalla
        se vuelven ellas); solo les faltan sus servicios."""
        self.en_piso, self.paradas = True, paradas
        self.asentar()
        self._al_piso()

    def _al_piso(self):
        for c in self.columnas:
            if not self.paradas:
                c.h.x, c.num.x, c.espera = 0.0, 0.0, 9e9
            for b in (*c.bloques, c.mas):
                b.entra.x, b.espera = 0.0, 9e9
        for x in self.extras if not self.paradas else ():
            x.corre.x, x.espera = 1.0, 9e9

    def entrar(self):
        """Las columnas se levantan una tras otra, los servicios les caen adentro y los extras llegan rodando."""
        self.en_piso = False
        for i, c in enumerate(self.columnas):
            c.espera = 0.0 if self.paradas else 0.02 + i * 0.08
            for j, b in enumerate((*c.bloques, c.mas)):
                b.entra.ya(0.35 if self.paradas else 0.0)
                b.entra.meta, b.cae, b.espera = 1.0, True, (0.0 if self.paradas else 0.26) + i * 0.045 + j * 0.032
                b.x.ya()
                # (nacen justo debajo del precio: más arriba le pasaban por encima)
                b.y.x, b.y.v = max(b.y.meta + 14 * self.k, c.h.meta - self.CABEZA * self.k - b.h.meta), 0.0
        for j, x in enumerate(self.extras if not self.paradas else ()):
            x.corre.ya(1.0)
            x.corre.meta, x.espera = 0.0, 0.3 + j * 0.05
        self.update()
        self.motor.despertar()

    def ola(self):
        """Guardado: las columnas dan un salto, una tras otra, y las cruza una luz."""
        for i, c in enumerate(self.columnas):
            QTimer.singleShot(90 * i, self, lambda c=c: self._saltar(c))

    def _saltar(self, c):
        c.alza.v, c.luz = 420 * self.k, 0.0
        for b in c.bloques:
            self._brinca(b, 260 + 40 * (c.bloques.index(b) % 4))
        self.motor.despertar()

    def _brinca(self, b, v=560):
        if not b.cae and not b.espera and estilo.ANIMAR:
            b.cae, b.y.v = True, v * self.k
            self.update()                          # (se aplasta antes de saltar: ese cuadro también)
            self.motor.despertar()

    # ---------- con vida ----------
    def gestos(self):
        """A quién le toca: un bloque de cada paquete, la estrella y los extras."""
        self._ronda = getattr(self, "_ronda", 0) + 1
        salen = []
        for c in self.columnas:
            if c.bloques:
                salen.append(lambda b=c.bloques[self._ronda % len(c.bloques)]: self._brinca(b))
        if self.destacado:
            salen.append(self._girar)
        return salen + [lambda x=x: self._asomar(x) for x in self.extras]

    def _girar(self):
        self.estrella = 1.0
        self.motor.despertar()

    def _asomar(self, x):
        x.v.v = 9.0
        self.motor.despertar()

    # ================= Dónde está cada cosa =================
    def rect_columna(self, c):
        return QRectF(c.x.x, self.piso - c.h.x - c.alza.x, c.w.x, c.h.x + c.alza.x)

    def rect_bloque(self, c, b):
        return QRectF(c.x.x + b.x.x, self.piso - c.alza.x - b.y.x - b.h.x, b.w.x, b.h.x)

    def _rect_precio(self, c):
        k, r = self.k, self.rect_columna(c)
        w = QFontMetricsF(estilo.letra(100, 600)).horizontalAdvance(q(max(0, round(c.num.x)))) * c.letra.x / 100
        base = r.top() + 128 * k
        return QRectF(r.left() + self.BORDE * k, base - c.letra.x * 0.8, w, c.letra.x)

    def _rect_volver(self, c):
        """El botón de dejarlo como al principio."""
        k, r = self.k, self.rect_columna(c)
        lado = max(24.0, 40 * k)
        x = r.right() - 20 * k - lado - ((lado + 6 * k) if c.clave == self.destacado else 0)
        return QRectF(x, r.top() + 20 * k, lado, lado)

    def _en(self, pos):
        for x in self.extras:
            if x.r.contains(pos):
                return ("extra", x)
        for c in self.columnas:
            r = self.rect_columna(c)
            if not r.adjusted(0, -10, 0, 0).contains(pos):
                continue
            if self.pagina.cambio(c.clave) and self._rect_volver(c).contains(pos):
                return ("volver", c)
            if pos.y() < r.top() + 12:
                return ("orilla", c)
            if self._rect_precio(c).adjusted(-6, -4, 10, 8).contains(pos):
                return ("precio", c)
            for b in (c.mas, *c.bloques):
                if self.rect_bloque(c, b).contains(pos):
                    return ("mas", c) if b is c.mas else ("bloque", c, b)
            return ("columna", c)
        return None

    def _columna_en(self, pos):
        """Sobre qué paquete se está soltando. Un extra, también en el aire de arriba (es fácil atinarle); un servicio, solo
        adentro: en el aire es que se está quitando."""
        if self.fantasma is not None and self.fantasma.dentro is not None:
            return next((c for c in self.columnas if self.rect_columna(c).adjusted(-4, -8, 4, 8).contains(pos)), None)
        return next((c for c in self.columnas if c.x.x <= pos.x() <= c.x.x + c.w.x and self.techo - 30 <= pos.y() <= self.piso + 12), None)

    # ================= Mouse =================
    def _ayuda(self, z):
        if z is None:
            return ""
        que, x = z[0], z[1]
        if que == "extra":
            return f"{x.titulo}\n" + "\n".join(f"{t}: {q(p)}" for t, p in x.extra["opciones"]) + f"\n\nArrástralo a un paquete, o tócalo: va a {self.col(self.abierta).nombre}"
        if que == "bloque":
            b = z[2]
            return f"{b.titulo}\n{b.detalle}" if b.detalle else b.titulo
        return {"mas": f"Caben {MAX_SERVICIOS}" if len(x.bloques) >= MAX_SERVICIOS else "Agregar servicio", "volver": "Como al principio",
                "precio": "Toca para escribirlo", "orilla": "Jala para cambiar el precio"}.get(que, "")

    def _senalar(self, z):
        if z == self.zona:
            return
        antes, self.zona = self.zona, z
        for vieja, meta in ((antes, 0.0), (z, 1.0)):
            if vieja is None:
                continue
            que = vieja[0]
            if que == "extra":
                vieja[1].v.meta = meta
            elif que == "bloque":
                vieja[2].v.meta = meta
                if not meta:
                    vieja[2].armado = False
            elif que == "mas":
                vieja[1].mas.v.meta = meta
        for c in self.columnas:
            c.v.meta = float(z is not None and z[1] is c)
        self.setCursor({None: Qt.ArrowCursor, "extra": Qt.OpenHandCursor, "bloque": Qt.PointingHandCursor, "orilla": Qt.SizeVerCursor,
                        "precio": Qt.IBeamCursor}.get(z[0] if z else None, Qt.PointingHandCursor))
        globos.ayuda(self, self._ayuda(z))
        self.motor.despertar()

    def mouseMoveEvent(self, e):
        pos, a = e.position(), self._agarre
        if a is None:
            return self._senalar(self._en(pos))
        zona, inicio = a[0], a[1]
        if self.fantasma is None and zona[0] in ("extra", "bloque") and (pos - inicio).manhattanLength() > 8:
            self._levantar(zona)
        if self.fantasma is not None:
            f = self.fantasma
            f.x.meta, f.y.meta = pos.x(), pos.y()
            en = self._columna_en(pos)
            for c in self.columnas:
                c.alza.meta = 18 * self.k if c is en and c is not f.dentro else 0.0
            f.quita.meta = float(f.dentro is not None and en is None)
            self.motor.despertar()
        elif zona[0] == "orilla":
            c = zona[1]
            if self.escala_fija is None:
                if abs(pos.y() - inicio.y()) < 4:
                    return
                precios = [self.pagina.editado[x.clave]["precio"] for x in self.columnas]
                self.escala_fija = (min(precios), max(max(precios), min(precios) + 500))
            menor, mayor = self.escala_fija
            por_px = (mayor - menor) / (self.alto * 0.48)
            v = max(0, round((a[2] + (inicio.y() - pos.y()) * por_px) / PASO) * PASO)
            if v != self.pagina.editado[c.clave]["precio"]:
                self.pagina.poner_precio(c.clave, v)
                self._metas()
                self.motor.despertar()

    def _levantar(self, zona):
        if zona[0] == "extra":
            x = zona[1]
            r = QRectF(x.r.left(), x.r.top(), x.r.height(), x.r.height())
            self.fantasma = _Fantasma(zona, x.icono, r, None)
        else:
            _, c, b = zona
            b.armado = False
            self.fantasma = _Fantasma(zona, b.icono, self.rect_bloque(c, b), c)
        self.setCursor(Qt.ClosedHandCursor)
        globos.callar(self)
        self.motor.despertar()

    def mousePressEvent(self, e):
        self.setFocus()
        self.sel = -1
        if e.button() != Qt.LeftButton or self.fantasma is not None:
            return
        z = self._en(e.position())
        if z is not None:
            self._agarre = (z, QPointF(e.position()), self.pagina.editado[z[1].clave]["precio"] if z[0] == "orilla" else 0)

    def mouseReleaseEvent(self, e):
        a, self._agarre = self._agarre, None
        if a is None:
            return
        zona, pos = a[0], e.position()
        if self.fantasma is not None:
            self._soltar(pos)
        elif self.escala_fija is not None:                    # se soltó el precio: todas se acomodan a la escala nueva
            self.escala_fija = None
            self._metas()
            self.motor.despertar()
        elif self._en(pos) is not None and self._en(pos)[:1] + self._en(pos)[1:] == zona:
            self._tocar(zona)
        self._senalar(self._en(pos))

    def leaveEvent(self, e):
        if self._agarre is None:
            self._senalar(None)

    def hideEvent(self, e):
        """Se dejó la página: nada a medio arrastrar ni a medio escribir."""
        super().hideEvent(e)
        self.fantasma = self._agarre = self.escala_fija = None
        for c in self.columnas:
            c.alza.meta = 0.0
        self._fin_editar()
        self._senalar(None)
        self._metas()
        self.asentar()

    def _soltar(self, pos):
        f, en = self.fantasma, self._columna_en(pos)
        f.suelto = True
        for c in self.columnas:
            c.alza.meta = 0.0
        if f.que[0] == "extra":
            if en is not None:
                self.fantasma = None
                self.pagina.sumar_extra(en.clave, f.que[1].extra, QPointF(pos))
            else:
                f.x.meta, f.y.meta = f.casa.x(), f.casa.y()
        else:
            _, c, b = f.que
            if en is None:                                    # afuera: se quita
                f.crece.meta = 0.0
                if b in c.bloques:
                    self.pagina.quitar(c.clave, c.bloques.index(b))
            else:
                f.x.meta, f.y.meta = f.casa.x(), f.casa.y()
                if en is not c:                               # en otro paquete: también lo lleva
                    f.crece.meta = 0.0
                    self.pagina.agregar(en.clave, b.item, motor.precio_item(self.pagina.cfg, b.item), QPointF(pos))      # (un extra, con su precio)
        self.motor.despertar()

    def _tocar(self, z):
        que, x = z[0], z[1]
        if que == "extra":
            r = x.r
            self.pagina.sumar_extra(self.abierta, x.extra, None, QRectF(r.left(), r.top(), r.height(), r.height()))
        elif que == "bloque":
            c, b = z[1], z[2]
            if c.clave != self.abierta:
                self.abrir(c.clave)
            elif b.armado:
                self.pagina.quitar(c.clave, c.bloques.index(b))
            else:
                b.armado = True
                b.v.v = 6.0
                self.motor.despertar()
        elif que == "mas":
            self.pagina.elegir_servicio(x.clave, self.rect_bloque(x, x.mas))
        elif que == "volver":
            self.pagina.restablecer(x.clave)
        elif que == "precio":
            self.editar(x.clave)
        else:
            self.abrir(x.clave)

    def abrir(self, clave):
        """La columna se ensancha y sus servicios dicen su nombre; las demás se angostan."""
        if clave != self.abierta:
            self.abierta, self.sel = clave, -1
            self._metas()
            self.motor.despertar()

    # ================= Precio =================
    def editar(self, clave):
        c = self.col(clave)
        self.abrir(clave)
        self._editando = c
        mango = clave == self.destacado
        self.editor.tinta = estilo.TINTA if mango else "white"
        self.editor.poner_color(estilo.TINTA if mango else self.color(c))
        self.editor.blockSignals(True)
        self.editor.antes = self.pagina.editado[clave]["precio"]
        self.editor.setValue(self.editor.antes)
        self.editor.blockSignals(False)
        self._sitio_editor()
        self.editor.show()
        self.editor.setFocus()

    def _sitio_editor(self):
        c = getattr(self, "_editando", None)
        if c is None:
            return
        self.editor.escalar(max(14, round(c.letra.x)))
        r = self._rect_precio(c)
        h = math.ceil(QFontMetricsF(estilo.letra(self.editor.px)).height())
        base = self.rect_columna(c).top() + 128 * self.k
        self.editor.setGeometry(round(r.left() - self.editor.px * 0.05), round(base - QFontMetricsF(estilo.letra(self.editor.px)).ascent()),
                                min(self.editor.medida() + 6, round(c.w.x - r.left() + c.x.x)), h)

    def _escrito(self, v):
        if self._editando is not None:
            self.pagina.poner_precio(self._editando.clave, v)
            self._metas()
            self.motor.despertar()

    def _fin_editar(self):
        if self._editando is not None:
            self._editando.num.ya()
            self._editando = None
            self.editor.hide()
            self.setFocus()
            self.update()

    # ================= Teclado =================
    def keyPressEvent(self, e):
        c, k = self.col(self.abierta), e.key()
        i = self.columnas.index(c)
        if k in (Qt.Key_Left, Qt.Key_Right):
            self.abrir(self.columnas[_lim(i + (1 if k == Qt.Key_Right else -1), 0, len(self.columnas) - 1)].clave)
        elif k in (Qt.Key_Up, Qt.Key_Down) and c.bloques:
            self.sel = _lim(self.sel + (1 if k == Qt.Key_Up else -1), 0, len(c.bloques) - 1)
            globos.ayuda(self, "")
            self._brinca(c.bloques[self.sel], 300)
            self.update()
        elif k in (Qt.Key_Delete, Qt.Key_Backspace) and 0 <= self.sel < len(c.bloques):
            self.pagina.quitar(c.clave, self.sel)
            self.sel = min(self.sel, len(c.bloques) - 1)
        elif k in (Qt.Key_Plus, Qt.Key_Insert):
            self.pagina.elegir_servicio(c.clave, self.rect_bloque(c, c.mas))
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self.editar(c.clave)
        else:
            super().keyPressEvent(e)

    # ================= Pintar =================
    def color(self, c):
        """El verde se va haciendo más hondo con cada paquete; el más vendido, en mango."""
        if c.clave == self.destacado:
            return QColor(estilo.MANGO)
        i, n = self.columnas.index(c), max(1, len(self.columnas) - 1)
        t = i / n
        return estilo.mezclar(estilo.BODA, "white", 0.13 * (1 - t * 2)) if t < 0.5 else estilo.mezclar(estilo.BODA, estilo.TINTA, 0.5 * (t - 0.33) / 0.67)

    def _guardado(self, clave, w, h, pintar):
        """Un pedacito que se dibuja una vez y después solo se copia. pintar(p) lo dibuja desde su esquina."""
        clave = (*clave, round(w * 2), round(h * 2), self.dpr)
        pm = self._hechos.get(clave)
        if pm is None:
            if len(self._hechos) > 220:
                self._hechos.clear()
            pm = QPixmap(max(1, math.ceil(w * self.dpr)), max(1, math.ceil(h * self.dpr)))
            pm.setDevicePixelRatio(self.dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
            pintar(p)
            p.end()
            self._hechos[clave] = pm
        return pm

    def _texto(self, p, punto, texto, fuente, color, tam=None):
        """Un texto por su línea de base. tam: a qué tamaño se ve ahora, si va cambiando (se estira el ya dibujado)."""
        m = QFontMetricsF(fuente)
        w, h = m.horizontalAdvance(texto) + 6, m.height() + 4
        color = QColor(color)

        def pintar(d):
            d.setFont(fuente)
            d.setPen(color)
            d.drawText(QPointF(2, m.ascent() + 2), texto)
        pm = self._guardado(("t", texto, fuente.pixelSize(), fuente.weight(), fuente.family(), color.rgba()), w, h, pintar)
        f = 1.0 if tam is None else tam / fuente.pixelSize()
        if abs(f - 1) < 0.002:
            estilo.calcar(p, punto.x() - 2, punto.y() - m.ascent() - 2, pm)
        else:
            t = pm.deviceIndependentSize()
            p.drawPixmap(QRectF(punto.x() - 2 * f, punto.y() - (m.ascent() + 2) * f, t.width() * f, t.height() * f), pm, QRectF(pm.rect()))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.dpr = self.devicePixelRatioF()
        estilo.llenar(p, e.rect(), estilo.c("fondo"))
        if e.rect().top() <= self.piso:
            for c in self.columnas:
                if self.rect_columna(c).adjusted(-20 * self.k, -90 * self.k, 20 * self.k, 4).intersects(QRectF(e.rect())):
                    self._pintar_columna(p, c)
        if e.rect().bottom() >= self.piso + 4:
            for x in self.extras:
                self._pintar_extra(p, x)
        if self.fantasma is not None:
            self._pintar_fantasma(p, self.fantasma)
        p.end()

    def _pintar_columna(self, p, c):
        k, r = self.k, self.rect_columna(c)
        if r.height() < 2:
            return
        color, mango = self.color(c), c.clave == self.destacado
        tinta = QColor(estilo.TINTA) if mango else QColor("white")
        radio = min(30 * k, r.height() / 2)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(color, "white", 0.05 * c.v.x * (1 - c.abre.x)))
        p.drawRoundedRect(r, radio, radio)
        if self.zona is not None and self.zona[0] == "orilla" and self.zona[1] is c or self.escala_fija and self._agarre and self._agarre[0][1] is c:
            p.setBrush(estilo.alfa(tinta, 150))                    # la orilla se puede jalar
            p.drawRoundedRect(QRectF(r.center().x() - 24 * k, r.top() + 9 * k, 48 * k, 5 * k), 2.5 * k, 2.5 * k)
        p.setClipRect(r)
        if c.luz < 1:
            h, camino = r.height(), QPainterPath()
            camino.addRoundedRect(r, radio, radio)
            p.save()
            p.setClipPath(camino)
            x = r.left() - h * 0.5 + (r.width() + h * 0.7) * c.luz
            p.setBrush(estilo.alfa("white", 70))
            p.drawPolygon([QPointF(x + h * 0.25, r.top()), QPointF(x + h * 0.37, r.top()), QPointF(x + h * 0.12, r.bottom()), QPointF(x, r.bottom())])
            p.restore()
        # nombre y precio
        x = r.left() + self.BORDE * k
        aire = (52 * k if mango else 0) + (48 * k if self.pagina.cambio(c.clave) else 0)
        px = estilo.que_quepa(c.nombre, 34 * k, max(40.0, c.w.meta - 2 * self.BORDE * k - aire), 500, minimo=11)
        self._texto(p, QPointF(x, r.top() + 54 * k), c.nombre, estilo.letra(px, 500), tinta)
        if self._editando is not c:
            cuenta = abs(c.num.x - c.num.meta) > 1
            texto, donde = q(max(0, round(c.num.x / 10) * 10 if cuenta else c.num.meta)), QPointF(x, r.top() + 128 * k)
            if cuenta:                                             # (cada cuadro es otro número: no se guarda)
                p.setPen(tinta)
                p.setFont(estilo.letra(c.letra.x, 600))
                p.drawText(donde, texto)
            else:
                self._texto(p, donde, texto, estilo.letra(c.letra.meta, 600), tinta, c.letra.x)
            si = self.zona is not None and self.zona[0] == "precio" and self.zona[1] is c
            if c.num.x > 20:
                p.setPen(Qt.NoPen)
                p.setBrush(estilo.alfa(tinta, 235 if si else 90))
                y, g = r.top() + 128 * k + c.letra.x * 0.197, max(1.5, c.letra.x * 0.045)
                p.drawRoundedRect(QRectF(x, y, self._rect_precio(c).width(), g), g / 2, g / 2)
        # los servicios
        for b in (*c.van, *c.bloques, c.mas):
            self._pintar_bloque(p, c, b, color, tinta, mango)
        p.restore()
        lado = max(24.0, 40 * k)
        if mango and r.height() > 60 * k:                          # el más vendido: su estrella
            s = QRectF(r.right() - 20 * k - lado, r.top() + 20 * k, lado, lado)
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.TINTA))
            p.drawEllipse(s)
            p.translate(s.center())
            p.rotate(-144 * math.sin(self.estrella * math.pi / 2) if self.estrella else 0)
            a = lado * 0.3
            dibujar(p, "fiesta", QRectF(-a, -a, 2 * a, 2 * a), estilo.MANGO)
            p.restore()
        if self.pagina.cambio(c.clave) and r.height() > 60 * k:
            s = self._rect_volver(c)
            si = self.zona is not None and self.zona[0] == "volver" and self.zona[1] is c
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(tinta, 70 if si else 34))
            p.drawEllipse(s)
            a = s.width() * 0.27
            dibujar(p, "deshacer", s.adjusted(a, a, -a, -a), tinta, 1.0, float(si))
        f = self.fantasma
        if c.alza.meta > 0 and f is not None:                      # se va a soltar aquí: cuánto suma
            self._etiqueta(p, r, f, c)

    def _etiqueta(self, p, r, f, c):
        lleno = len(c.bloques) >= MAX_SERVICIOS
        texto = f"Caben {MAX_SERVICIOS}" if lleno else f"desde +{q(f.que[1].desde)}" if f.que[0] == "extra" else "+1"
        k = self.k
        p.setFont(estilo.letra(max(13, 26 * k), 600))
        w = QFontMetricsF(p.font()).horizontalAdvance(texto) + 36 * k
        h = max(26.0, 46 * k)
        s = QRectF(r.center().x() - w / 2, r.top() - h - 10 * k, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.c("texto"))
        p.drawRoundedRect(s, h / 2, h / 2)
        p.setPen(estilo.c("fondo"))
        p.drawText(s, Qt.AlignCenter, texto)

    def _pintar_bloque(self, p, c, b, color, tinta, mango):
        if b.entra.x <= 0.02 or b.espera > 0:
            return
        k, r = self.k, self.rect_bloque(c, b)
        en_mano = self.fantasma is not None and self.fantasma.que[0] == "bloque" and self.fantasma.que[2] is b and not b.sale
        quieto = (abs(b.v.x) < 0.003 and b.w.x == b.w.meta and b.h.x == b.h.meta and c.abre.x == c.abre.meta
                  and not b.armado and not b.sale and not en_mano and not (self.hasFocus() and self.sel >= 0) and len(c.bloques) < MAX_SERVICIOS)
        # al tocar el fondo se aplasta un poquito
        choca = _lim(1 - (b.y.x - b.y.meta) / (16 * k)) * _lim(abs(b.y.v) / (900 * k)) * 0.16 if b.cae else 0.0
        if quieto and not getattr(self, "_dibujando", False):
            def pintar(d):
                self._dibujando = True
                d.translate(-r.topLeft())
                self._pintar_bloque(d, c, b, color, tinta, mango)
                self._dibujando = False
            clave = ("b", b.titulo, b.icono, tinta.rgba(), c.abre.x, c.px)
            pm = self._guardado(clave, r.width(), r.height(), pintar)
            s = _lim(b.entra.x, 0.02, 1.3)
            if abs(s - 1) < 0.012 and choca < 0.012:            # (menos de un píxel: no se nota)
                return estilo.calcar(p, r.x(), r.y(), pm)
            p.save()                                               # llegando o rebotando: el mismo dibujo, estirado
            p.translate(r.center())
            p.scale(s * (1 + choca), s * (1 - choca))
            p.drawPixmap(QRectF(-r.width() / 2, -r.height() / 2, pm.width() / self.dpr, pm.height() / self.dpr), pm, QRectF(pm.rect()))
            return p.restore()
        v, abre = b.v.x, c.abre.x if b is not c.mas else 0.0
        sel = self.hasFocus() and self.sel >= 0 and c.clave == self.abierta and self.sel < len(c.bloques) and c.bloques[self.sel] is b
        p.save()
        if b.sale:
            p.setOpacity(_lim(b.entra.x))
        elif en_mano:
            p.setOpacity(0.3)
        p.translate(r.center())
        if getattr(self, "_dibujando", False):
            s, choca = 1.0, 0.0
        else:
            s = _lim(b.entra.x, 0.02, 1.3) * (1 + 0.05 * v)
        p.scale(s * (1 + choca), s * (1 - choca))
        p.translate(-r.center())
        radio = min(r.height() * 0.3, 18 * k)
        lleno = len(c.bloques) >= MAX_SERVICIOS and b is c.mas
        if b.armado:
            fondo, linea = QColor(estilo.TINTA if mango else estilo.MANGO), QColor(estilo.MANGO if mango else estilo.TINTA)
        else:
            fondo, linea = estilo.alfa(tinta, round((26 if mango else 34) + 34 * _lim(v))), QColor(tinta)
        p.setPen(QPen(tinta, 2) if sel else Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(r, radio, radio)
        lado = r.height() * 0.54
        sobra = max(0.0, r.width() - r.height())      # al centro si es solo el dibujo; a la izquierda cuando lleva su nombre
        ci = QPointF(r.left() + r.height() / 2 + max(0.0, min(sobra / 2, r.height() * 0.3 - sobra / 2)), r.center().y())
        q_ = QRectF(ci.x() - lado / 2, ci.y() - lado / 2, lado, lado)
        if b.armado:
            dibujar(p, "x", q_.adjusted(lado * 0.1, lado * 0.1, -lado * 0.1, -lado * 0.1), linea)
        elif b is c.mas:
            if lleno:
                p.setOpacity(0.35)
            dibujar(p, "mas", q_.adjusted(lado * 0.08, lado * 0.08, -lado * 0.08, -lado * 0.08), estilo.TINTA if mango else estilo.MANGO, 1.0, _lim(v))
        else:
            p.save()
            p.translate(ci)
            p.rotate(-8 * math.sin(math.pi * _lim(v)))
            fuente = estilo.pixmap_icono(b.icono, linea, max(12, round(b.h.meta * 0.54)))
            p.drawPixmap(QRectF(-lado / 2, -lado / 2, lado, lado), fuente, QRectF(fuente.rect()))
            p.restore()
            if abre > 0.35 and r.width() > r.height() * 1.5:
                p.setClipRect(r.adjusted(0, 0, -6 * k, 0), Qt.IntersectClip)
                ve = _lim((abre - 0.35) / 0.6) if c.abre.meta else _lim((abre - 0.72) / 0.28)      # (al cerrarse se van antes de cruzarse)
                # (el que se guarda dibujado va entero: si se guardaba a medio entrar, el nombre quedaba casi borrado)
                p.setOpacity(p.opacity() * ve * (1.0 if getattr(self, "_dibujando", False) else _lim(b.entra.x)))
                f = estilo.chica(c.px, 500)
                m = QFontMetricsF(f)
                # (se mide con el ancho al que va, para que el nombre no se corte distinto mientras crece; al cerrarse se va borrando)
                self._texto(p, QPointF(r.left() + r.height() * 0.98, r.center().y() + (m.ascent() - m.descent()) / 2),
                            m.elidedText(b.titulo, Qt.ElideRight, max(b.w.meta, b.w.x) - b.h.meta * 0.98 - 10 * k), f, linea)
        p.restore()

    def _pintar_extra(self, p, x):
        """Quieto se copia ya dibujado; señalado, entrando o en la mano, se dibuja."""
        en_mano = self.fantasma is not None and self.fantasma.que[0] == "extra" and self.fantasma.que[1] is x
        if x.corre.x or abs(x.v.x) > 0.002 or en_mano:
            return self._dibujar_extra(p, x)

        def pintar(d):
            d.translate(-x.r.topLeft())
            self._dibujar_extra(d, x)
        estilo.calcar(p, x.r.x(), x.r.y(), self._guardado(("x", x.titulo, self.px_extra), x.r.width(), x.r.height(), pintar))

    def _dibujar_extra(self, p, x):
        k, v = self.k, x.v.x
        en_mano = self.fantasma is not None and self.fantasma.que[0] == "extra" and self.fantasma.que[1] is x and not self.fantasma.suelto
        r = x.r.translated(x.corre.x * (self.width() - x.r.left() + 60), -5 * k * _lim(v, -1, 1.5))
        if r.left() > self.width():
            return
        h, blanco = r.height(), QColor("white")
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(estilo.OTRO, "white", 0.08 * _lim(v)))
        p.drawRoundedRect(r, h * 0.27, h * 0.27)
        lado, solo = h * 0.6, r.width() < h * 2.1
        ci = QPointF(r.center().x() if solo else r.left() + h * 0.5, r.center().y())
        p.save()
        p.translate(ci)
        p.rotate(200 * x.corre.x - 9 * v)                    # llega rodando
        p.scale(1 + 0.1 * _lim(v, -1, 1.5), 1 + 0.1 * _lim(v, -1, 1.5))
        if en_mano:
            p.setOpacity(0.3)
        p.setBrush(estilo.alfa(blanco, 36))
        p.drawRoundedRect(QRectF(-lado / 2, -lado / 2, lado, lado), lado * 0.28, lado * 0.28)
        i = lado * 0.6
        fuente = estilo.pixmap_icono(x.icono, blanco, max(12, round(i)))
        p.drawPixmap(QRectF(-i / 2, -i / 2, i, i), fuente, QRectF(fuente.rect()))
        p.restore()
        if not solo:
            xt, ancho = r.left() + h * 0.94, r.width() - h * 0.94 - 8 * k
            p.setPen(blanco)
            if not self.px_extra:                                                          # angosto: en dos renglones
                p.setFont(estilo.chica(_lim(h * 0.22, 11, 14), 500))
                p.drawText(QRectF(xt, r.top() + 2, ancho, h - 4), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, x.titulo)
            else:
                p.setFont(estilo.letra(self.px_extra, 500))
                p.drawText(QPointF(xt, r.center().y() - h * 0.05), x.titulo)
                p.setPen(estilo.alfa(blanco, 205))
                p.setFont(estilo.chica(_lim(h * 0.19, 11, 17), 500))
                p.drawText(QPointF(xt, r.center().y() + h * 0.25), QFontMetricsF(p.font()).elidedText(x.precio, Qt.ElideRight, ancho))
        p.restore()

    def _pintar_fantasma(self, p, f):
        k = self.k
        lado = max(44.0, 82 * k)
        p.save()
        p.translate(f.x.x, f.y.x)
        p.rotate(_lim(f.x.v * 0.018, -20, 20))
        s = max(0.01, f.crece.x)
        p.scale(s, s)
        r = QRectF(-lado / 2, -lado / 2, lado, lado)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 46))
        p.drawRoundedRect(r.translated(0, 7 * k), lado * 0.28, lado * 0.28)
        base = QColor(estilo.OTRO) if f.que[0] == "extra" else self.color(f.dentro)
        quita = _lim(f.quita.x)
        p.setBrush(estilo.mezclar(base, estilo.ROJO, quita))
        p.drawRoundedRect(r, lado * 0.28, lado * 0.28)
        i = lado * 0.52
        tinta = QColor(estilo.TINTA) if f.dentro is not None and f.dentro.clave == self.destacado and quita < 0.5 else QColor("white")
        if quita > 0.5:
            dibujar(p, "basura", QRectF(-i / 2, -i / 2, i, i), tinta, 1.0, quita)
        else:
            fuente = estilo.pixmap_icono(f.icono, tinta, max(12, round(i)))
            p.drawPixmap(QRectF(-i / 2, -i / 2, i, i), fuente, QRectF(fuente.rect()))
        p.restore()


class PaquetesInterface(QWidget):
    precios_cambiados = Signal()      # precios o servicios guardados: «Nuevo comprobante» se actualiza

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setObjectName("paquetes")
        self.cfg = cfg
        self.defecto = motor.config_por_defecto()["paquetes"]
        # copia editable de cada paquete (se guarda con «Guardar»)
        self.editado = {k: {"precio": int(p["precio"]), "incluye": [list(i) for i in p.get("incluye", [])]}
                        for k, p in cfg["paquetes"].items()}
        self.armada = False             # (lo que tarda se arma con el programa quieto: ver app.Ventana._armar_paginas)
        self.titulo = self.tablero = None
        self._t_boton = 0.0             # «Guardar»: 0 escondido a la derecha, 1 en su sitio

    # ---------- armado ----------
    def armar_un_paso(self):
        """Arma la página. True si falta algo (nunca: se arma de una vez, es una sola pieza)."""
        if not self.armada:
            self.armada = True
            self.tablero = _Tablero(self)
            self.titulo = Titular("Paquetes", self)
            self.titulo.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.b_guardar = Boton("Guardar", px=22, sobre_color=False, parent=self, dibujo="hecho")
            self.b_guardar.clicked.connect(self.guardar)
            self.b_guardar.hide()
            self.vida = Vida(self, self.tablero.gestos, 1700)
            for w in (self.tablero, self.titulo):
                w.show()
            self._acomodar()
            self._contar_cambios()
        return False

    def _acomodar(self):
        k = escala(self)
        m = max(26, round(64 * k * min(1.4, max(1.0, self.width() / self.height() / 1.7778))))
        self.tablero.setGeometry(self.rect())
        self.titulo.escalar(max(40, 118 * k))
        self.titulo.setGeometry(m, 48 + round(16 * k), round(self.width() * 0.6), self.titulo.height())
        self.titulo.raise_()
        self.b_guardar.escalar(max(17, round(30 * k)))
        self.b_guardar.raise_()
        self._margen = m
        self._mover_boton(self._t_boton)

    def _mover_boton(self, t):
        self._t_boton = t
        b = self.b_guardar
        y = self.titulo.y() + (self.titulo.height() - b.height()) / 2 + 6
        b.move(round(self.width() - (self._margen + b.width()) * t), round(y))

    def showEvent(self, e):
        self.armar_un_paso()
        super().showEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.armada:
            self._acomodar()

    def paintEvent(self, e):
        p = QPainter(self)
        estilo.llenar(p, self.rect(), estilo.c("fondo"))
        p.end()

    def preparar(self, con_bloques=False):
        """Antes de llegar: las columnas en el piso (con_bloques: ya paradas). entrar(): se levantan y se llenan."""
        self.armar_un_paso()
        if self.tablero.size() != self.size():
            self._acomodar()
        self.tablero.preparar(con_bloques)

    def bloques(self):
        """Las columnas y, chicos, los extras (ver ui_agenda.AgendaInterface.bloques)."""
        t = self.tablero
        return [Bloque(t.rect_columna(c), t.color(c), min(30 * t.k, c.h.x / 2)) for c in t.columnas if c.h.x > 12] + \
            [Bloque(x.r, estilo.OTRO, x.r.height() * 0.27, chico=True) for x in t.extras]

    def entrar(self):
        self.tablero.entrar()

    # ---------- cambios ----------
    def cambio(self, clave):
        """¿Ese paquete es distinto del original?"""
        d, e = self.defecto.get(clave, {}), self.editado[clave]
        return e["incluye"] != d.get("incluye") or e["precio"] != d.get("precio")

    def poner_precio(self, clave, valor):
        self.editado[clave]["precio"] = int(valor)
        self._contar_cambios()

    def _catalogo(self, clave):
        """Servicios de los otros paquetes (y de los originales) que este paquete todavía no tiene."""
        tiene = {tuple(i[:2]) for i in self.editado[clave]["incluye"]}
        vistos, lista = set(tiene), []
        fuentes = [p.get("incluye", []) for p in self.defecto.values()] + [p["incluye"] for p in self.editado.values()]
        extras = {(e["titulo"], motor.item_extra(e, i)[1]) for e in self.cfg.get("extras", []) for i in range(len(e["opciones"]))}
        for incluye in fuentes:
            for item in incluye:
                k = tuple(item[:2])
                if k not in vistos and k not in extras:
                    vistos.add(k)
                    lista.append(list(item))
        return lista

    def _en_ventana(self, r):
        return QRectF(QPointF(self.tablero.mapTo(self.window(), QPoint(0, 0))) + r.topLeft(), QSizeF(r.size()))

    def elegir_servicio(self, clave, r):
        """El +: servicios de los otros paquetes, o uno escrito."""
        if len(self.editado[clave]["incluye"]) >= MAX_SERVICIOS:
            return aviso(self, "warning", f"Caben {MAX_SERVICIOS} servicios")
        self.tablero.abrir(clave)
        items = []
        for item in self._catalogo(clave):
            titulo, detalle = servicio_legible(item[0], item[1])
            items.append(dict(titulo=titulo, icono=item[2], nota=detalle, corta=detalle.lower(), dato=item))
        for i in items:                             # los que se llaman igual dicen solo en qué se distinguen («2h»)
            iguales = [o["nota"].lower().split() for o in items if o["titulo"] == i["titulo"]]
            comun = next((n for n in range(min(map(len, iguales)), 0, -1) if len({tuple(o[:n]) for o in iguales}) == 1), 0)
            if len(iguales) > 1 and comun:
                i["corta"] = " ".join(i["nota"].lower().split()[comun:])

        def escrito(titulo, detalle, icono):
            self.agregar(clave, [titulo, f"({detalle})" if detalle and not detalle.startswith("(") else detalle, icono])
        Elegir(self.window(), self._en_ventana(r), items, lambda item, _: self.agregar(clave, item), otro=(_iconos_disponibles(), escrito)).abrir()

    def sumar_extra(self, clave, extra, desde=None, r=None):
        """Un extra al paquete: si tiene varias opciones, se elige cuál. desde: dónde se soltó."""
        if len(self.editado[clave]["incluye"]) >= MAX_SERVICIOS:
            return aviso(self, "warning", f"Caben {MAX_SERVICIOS} servicios")

        def sumar(_, i):
            self.agregar(clave, motor.item_extra(extra, i), motor.precio_extra(extra, i), desde)
        opciones = [(t, f"+{q(precio)}") for t, precio in extra["opciones"]]
        if len(opciones) == 1:
            return sumar(None, 0)
        if r is None:
            r = QRectF(desde.x() - 30, desde.y() - 30, 60, 60)
        Elegir(self.window(), self._en_ventana(r), [dict(titulo=extra["titulo"], icono=extra["icono"], dato=None, opciones=opciones)], sumar).abrir()

    def agregar(self, clave, item, precio=0, desde=None):
        incluye, item = self.editado[clave]["incluye"], list(item)
        if item in incluye or len(incluye) >= MAX_SERVICIOS:
            if item in incluye:                      # ya lo tiene: ese bloque salta
                c = self.tablero.col(clave)
                self.tablero._brinca(c.bloques[incluye.index(item)], 700)
            return
        incluye[:] = motor.con_extras(incluye, [item])    # antes de «Memoria USB y link» (la entrega va al final)
        if precio:
            self.editado[clave]["precio"] = int(self.editado[clave]["precio"] + precio)
        self._cambiado((clave, desde) if desde is not None else None)

    def quitar(self, clave, i):
        incluye = self.editado[clave]["incluye"]
        if not 0 <= i < len(incluye):
            return
        precio = motor.precio_item(self.cfg, incluye.pop(i))      # si era un extra, su precio se descuenta
        if precio:
            self.editado[clave]["precio"] = int(max(self.editado[clave]["precio"] - precio, 0))
        self._cambiado()

    def restablecer(self, clave):
        """Como venía en el programa."""
        d = self.defecto.get(clave, {})
        self.editado[clave] = {"precio": int(d.get("precio", self.editado[clave]["precio"])), "incluye": [list(i) for i in d.get("incluye", [])]}
        self._cambiado()

    def _cambiado(self, desde=None):
        self.vida.callar()
        self.tablero.sincronizar(desde=desde)
        self._contar_cambios()

    # ---------- guardar ----------
    def hay_cambios(self):
        return any(self.editado[k]["precio"] != int(p["precio"]) or self.editado[k]["incluye"] != p.get("incluye", [])
                   for k, p in self.cfg["paquetes"].items())

    def _contar_cambios(self):
        """«Guardar» entra por la derecha cuando hay algo que guardar."""
        if not self.armada:
            return
        si = self.hay_cambios()
        if si == (not self.b_guardar.isHidden() and not getattr(self, "_guardado", False)):
            return
        self._guardado = False
        if si:
            self.b_guardar.poner("Guardar")
            self.b_guardar.show()
            estilo.animar(self, "_ani_boton", self._t_boton, 1.0, 420, self._mover_boton, QEasingCurve.OutBack, self.b_guardar.brillar)
        else:
            self._irse(0)

    def _irse(self, espera):
        def irse():
            if not self.hay_cambios():
                estilo.animar(self, "_ani_boton", self._t_boton, 0.0, 260, self._mover_boton, QEasingCurve.InCubic,
                              lambda: (self.b_guardar.hide(), setattr(self, "_guardado", False)))
        QTimer.singleShot(espera, self, irse) if espera and estilo.ANIMAR else irse()

    def guardar(self):
        self.tablero._fin_editar()                    # (con el precio abierto, un Esc de después regresaría el viejo)
        if not self.hay_cambios():
            return
        nuevos = {}
        for clave, e in self.editado.items():
            nuevos[clave] = {"precio": e["precio"]}
            if e["incluye"] != self.defecto.get(clave, {}).get("incluye"):   # solo si cambió: así una lista
                nuevos[clave]["incluye"] = e["incluye"]                     # nueva del programa sí llega
            self.cfg["paquetes"][clave]["precio"] = e["precio"]
            self.cfg["paquetes"][clave]["incluye"] = [list(i) for i in e["incluye"]]
        motor.guardar_preferencia("paquetes", nuevos)
        import puente_reservas
        puente_reservas.publicar_paquetes(self.cfg)   # Cinema Reservas usa los mismos paquetes
        self.precios_cambiados.emit()
        self._guardado = True                         # el botón lo dice un momento y se va; las columnas lo celebran
        self.b_guardar.poner("Guardado")
        self.tablero.ola()
        self._irse(1300)
