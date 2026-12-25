"""«Nuevo comprobante»: se llena una frase y el comprobante se arma al lado mientras se escribe.

Cada renglón es un dibujo y el dato: los anillos (o la corona de XV) y el nombre, el calendario y el día, el mapa y el
lugar, las barras y el paquete, el anillo de lo pagado y la reserva, el teléfono y la captura. No sale todo de golpe: se ve
hasta el dato que toca y lo demás son barras que se abren al avanzar (o al tocarlas). Enter pasa al espacio que sigue; los puntos del botón son los datos que ya están y, tocándolo, lleva al que falta."""
import math

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QSizeF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

import enviar
import estilo
import motor
import registro
import respaldo
from dibujos import cae, del_evento, Dibujo, salta
from frase import Hueco, HuecoCaptura, HuecoFecha, HuecoMonto, HuecoOpcion, cuando
from lista import MAX_SERVICIOS
from pagina import PaginaFrase
from paneles import Elegir
from piezas import Boton, fundir
from ui_comun import (CTRL, NOMBRES_PAQUETE, Trabajo, abrir, abrir_carpeta_si_toca, aviso, copiar_imagen,
                      digitos_telefono, formatear_telefono, q, telefono_corto)


class _Barras(QWidget):
    """Los paquetes como barras que suben: mientras más alta, más cuesta. Clic, ← → o 1-4; Enter para seguir."""
    elegido = Signal(str)
    cerrar = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg, self._actual, self.k, self.t = cfg, None, 1.0, 0.0
        self._antes, self.vierte = None, 1.0      # la que estaba elegida se vacía mientras la nueva se llena
        self._encima, self.extras = -1, []        # extras: [(nombre, ícono)] de este cliente
        self.subiendo, self.elige, self.ola, self.cayendo = True, 0.0, -1.0, 1.0      # cayendo: 0 a 1, los servicios al abrir
        self._laminas = {}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    @property
    def actual(self):
        return self._actual

    @actual.setter
    def actual(self, clave):
        if clave == self._actual:
            return
        self._antes, self._actual = self._actual, clave

        def paso(v):
            self.vierte = v
            self.update()
        estilo.animar(self, "_ani_vierte", 0.0, 1.0, 460 if self.isVisible() and self.t > 0.9 else 0, paso, QEasingCurve.OutCubic)

    def _liquido(self, r, lleno):
        """La parte de la barra que ya está llena, con su olita."""
        y = r.bottom() - 60 - (r.height() - 60) * lleno
        ola = 9 * self.k * math.sin(math.pi * self.vierte)
        camino = QPainterPath(QPointF(r.left(), r.bottom()))
        for n in range(13):
            x = r.left() + r.width() * n / 12
            camino.lineTo(QPointF(x, y + ola * math.sin(n / 12 * 2 * math.pi + self.vierte * 9)))
        camino.lineTo(QPointF(r.right(), r.bottom()))
        camino.closeSubpath()
        return camino

    def mover(self, abrir, al_terminar=None):
        """al_terminar: al cerrar, cuando las barras ya van a medio irse (para que lo que sigue no espere en blanco)."""
        estilo.reservar(460)
        falta = [al_terminar]

        def ya():
            hacer, falta[0] = falta[0], None
            if hacer:
                hacer()

        def paso(v):
            self.t = v
            self.update()
            if not abrir and v < 0.45:
                ya()

        def caer(v):
            self.cayendo = v
            self.update()
        self.subiendo = abrir
        estilo.animar(self, "_ani_caen", 0.0 if abrir else 1.0, 1.0, 1150 if abrir else 0, caer, QEasingCurve.Linear)
        if abrir:
            self.show()
            self.raise_()
            self.setFocus()
        estilo.animar(self, "_ani", self.t, 1.0 if abrir else 0.0, 560 if abrir else 280, paso,
                      QEasingCurve.Linear if abrir else QEasingCurve.InCubic,
                      None if abrir else lambda: (ya(), self.hide()))

    def _cajas(self):
        paq = self.cfg["paquetes"]
        n, sep, W, H = len(paq), 18 * self.k, self.width(), self.height()
        w = (W - sep * (n - 1)) / max(1, n)
        techo = H - self.y0
        mayor = max((float(p["precio"]) for p in paq.values()), default=1) or 1
        for i, (clave, p) in enumerate(paq.items()):
            alto = min(techo, 300 * self.k + p["precio"] / mayor * (techo - 300 * self.k))
            t = max(0.0, min(1.0, self.t * 1.3 - i * 0.1))
            t = salta(t) if self.subiendo else t                # al subir se pasan un poquito y regresan
            brinco = 16 * self.k * math.sin(math.pi * self.elige) if clave == self.actual else 0
            if self.ola >= 0:
                brinco += 13 * self.k * max(0.0, math.sin(math.pi * max(0.0, min(1.0, self.ola * 2.2 - i * 0.36))))
            yield clave, p, QRectF(i * (w + sep), H - alto * t - brinco, w, alto + 60)

    @property
    def y0(self):
        return 118 * self.k

    def _en(self, pos):
        return next((i for i, (_, _, r) in enumerate(self._cajas()) if r.contains(pos)), -1)

    def mouseMoveEvent(self, e):
        self._encima = self._en(e.position())
        self.setCursor(Qt.PointingHandCursor if self._encima >= 0 else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, e):
        self._encima = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._en(e.position())
        if i >= 0:
            self.elegido.emit(list(self.cfg["paquetes"])[i])

    def keyPressEvent(self, e):
        claves = list(self.cfg["paquetes"])
        i = claves.index(self.actual) if self.actual in claves else -1
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            i = max(0, i - 1) if e.key() == Qt.Key_Left else min(len(claves) - 1, i + 1)
            self.elegido.emit(claves[i])
            QTimer.singleShot(0, lambda: self.parent().quedarse())
        elif Qt.Key_1 <= e.key() < Qt.Key_1 + len(claves):
            self.elegido.emit(claves[e.key() - Qt.Key_1])
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Escape, Qt.Key_Tab):
            self.cerrar.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = self.k
        p.setOpacity(max(0.0, min(1.0, self.t * 2.4 - 1.4)))
        x, lado = 0.0, 62 * k
        for nombre, icono in self.extras:          # los extras del cliente, arriba
            if x + lado > self.width() - self.libre:
                break
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.MANGO))
            p.drawRoundedRect(QRectF(x, 34 * k, lado, lado), 18 * k, 18 * k)
            s = lado * 0.6
            p.drawPixmap(QPointF(x + (lado - s) / 2, 34 * k + (lado - s) / 2), estilo.pixmap_icono(icono, estilo.TINTA, round(s)))
            x += lado + 10 * k
        p.setOpacity(1.0)
        fondo = estilo.mezclar(self.parent().color, "white", 0.16)
        for i, (clave, paq, r) in enumerate(self._cajas()):
            if r.top() >= self.height():
                continue
            si, encima = clave == self.actual, i == self._encima
            if self.vierte < 1 and (si or clave == self._antes):      # se llena de mango desde el piso, o se vacía
                self._barra(p, i, clave, paq, r, False, encima, fondo)
                p.save()
                p.setClipPath(self._liquido(r, self.vierte if si else 1 - self.vierte))
                self._barra(p, i, clave, paq, r, True, encima, fondo)
                p.restore()
            else:
                self._barra(p, i, clave, paq, r, si, encima, fondo)
        p.end()

    def _barra(self, p, i, clave, paq, r, si, encima, fondo):
        """Una barra; al abrir, sus servicios le van cayendo adentro."""
        if self.cayendo >= 1:
            return p.drawPixmap(r.topLeft(), self._lamina(clave, paq, r, si, encima, fondo))
        p.drawPixmap(r.topLeft(), self._lamina(clave, paq, r, si, encima, fondo, vacia=True))
        tinta = QColor(estilo.TINTA) if si else QColor("white")
        for j, (icono, b) in enumerate(self._bloques(paq, r)):
            u = (self.cayendo * 1.28 - 0.26 - i * 0.07 - j * 0.03) / 0.46
            if u > 0:
                p.setOpacity(min(1.0, u * 5))
                self._bloque(p, icono, b.translated(r.left(), r.top() - cae(u) * max(0.0, b.top() - 140 * self.k)), tinta)
        p.setOpacity(1.0)

    def _bloques(self, paq, r):
        """[(ícono, su lugar desde la esquina de la barra)]: apilados desde abajo, como en la página Paquetes."""
        k, incluye = self.k, paq.get("incluye", [])
        g, borde, util = 8 * k, 24 * k, r.width() - 48 * k
        alto = r.height() - 60                       # (la barra sigue 60 px debajo de la ventana)
        s = self._lado(util, g, borde)
        cols = max(1, int((util + g) // (s + g)))
        return [(x[2], QRectF(borde + (j % cols) * (s + g), alto - borde - (j // cols + 1) * (s + g) + g, s, s)) for j, x in enumerate(incluye)]

    def _lado(self, util, g, borde):
        """Lo más grande que pueden ser los bloques para que quepan en todas las barras (iguales en todas)."""
        k, s = self.k, max(26.0, 72 * self.k)
        cajas = [(len(paq.get("incluye", [])), r.height() - 60 - 150 * k - borde) for _, paq, r in self._cajas()]
        while s > 14 and any(math.ceil(n / max(1, int((util + g) // (s + g)))) * (s + g) > libre for n, libre in cajas):
            s -= 1.0
        return s

    @staticmethod
    def _bloque(p, icono, b, tinta):
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.alfa(tinta, 34))
        p.drawRoundedRect(b, b.width() * 0.3, b.width() * 0.3)
        lado = round(b.width() * 0.56)
        p.drawPixmap(QPointF(b.center().x() - lado / 2, b.center().y() - lado / 2), estilo.pixmap_icono(icono, tinta, lado))

    def gesto(self):
        """Una tras otra dan un saltito."""
        def paso(t):
            self.ola = t if t < 1 else -1.0
            self.update()
        estilo.animar(self, "_ani_ola", 0.0, 1.0, 1300, paso, QEasingCurve.Linear)

    def brincar(self):
        """La elegida da un salto."""
        def paso(v):
            self.elige = v
            self.update()
        estilo.animar(self, "_ani_elige", 0.0, 1.0, 320, paso, QEasingCurve.OutQuad, lambda: paso(0.0))

    def _lamina(self, clave, paq, r, si, encima, fondo, vacia=False):
        """Una barra ya dibujada (se hace una vez; al subir solo se mueve)."""
        dpr, k = self.devicePixelRatioF(), self.k
        incluye = paq.get("incluye", [])
        llave = (clave, paq["precio"], tuple(x[2] for x in incluye), round(r.width()), round(r.height()), si, encima, fondo.name(), dpr, vacia)
        pm = self._laminas.get(llave)
        if pm is not None:
            return pm
        if len(self._laminas) > 16:
            self._laminas.clear()
        pm = QPixmap(math.ceil(r.width() * dpr), math.ceil(r.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        blanco = QColor("white")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(estilo.MANGO) if si else estilo.mezclar(fondo, "white", 0.12 if encima else 0))
        p.drawRoundedRect(QRectF(0, 0, r.width(), r.height()), 26 * k, 26 * k)
        tinta = QColor(estilo.TINTA) if si else blanco
        p.setPen(tinta)
        x, ancho = 24 * k, r.width() - 40 * k
        precio, nombre = q(paq["precio"]), NOMBRES_PAQUETE.get(clave, clave.title())
        p.setFont(estilo.letra(estilo.que_quepa(precio, 57 * k, ancho), 600))
        p.drawText(QPointF(x, 76 * k), precio)
        p.setFont(estilo.letra(estilo.que_quepa(nombre, 40 * k, ancho, 500, minimo=11)))
        p.drawText(QPointF(x, 128 * k), nombre)
        for icono, b in () if vacia else self._bloques(paq, r):          # lo que incluye
            self._bloque(p, icono, b, tinta)
        p.end()
        self._laminas[llave] = pm
        return pm

    libre = 0        # lo que ocupa el botón de extras a la derecha


class NuevoInterface(PaginaFrase):
    registrado = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(cfg, lambda: self._datos(para_vista=True), parent)
        self.setObjectName("nuevo")
        self.paquete = None
        self.evento = next(iter(cfg["eventos"]))
        self.extras = []            # [(clave, opción)]: solo para este cliente
        self.ultimo = None          # último comprobante generado (JPG final)
        self.cliente_id = None      # para corregir sin duplicar si se vuelve a generar
        self.trabajo = None
        self._mitad_ultimo = None   # la mitad para copiar, ya hecha en el hilo
        self._forma = None          # cómo está armada la frase (para no rehacerla en cada tecla)

        self.d_evento = Dibujo("boda", tocable=True)
        self.d_evento.setToolTip("Boda o XV años")
        self.d_dia, self.d_lugar, self.d_paquete = Dibujo("dia"), Dibujo("lugar"), Dibujo("paquete")
        self.d_pago, self.d_telefono, self.d_captura = Dibujo("pago"), Dibujo("telefono"), Dibujo("captura")
        self.festejado = Hueco("Nombre")
        self.fecha_evento = HuecoFecha("Día")
        self.lugar = Hueco("Lugar")
        self.cual = HuecoOpcion("Paquete")
        self.total = HuecoMonto()
        self.mas = HuecoOpcion("")
        self.reserva = HuecoMonto()
        self.fecha_pago = HuecoFecha(pago=True)
        self.telefono = Hueco("Teléfono")
        self.zona = HuecoCaptura()
        for h in (self.festejado, self.lugar):
            h.setMaxLength(80)
        self.telefono.setMaxLength(24)
        self.telefono.editingFinished.connect(lambda: self.telefono.setText(telefono_corto(self.telefono.text())))

        self.barras = _Barras(cfg, self)
        self.barras.elegido.connect(self._tocar_paquete)
        self.barras.cerrar.connect(self.cerrar_paquetes)
        self._t_cerrar = QTimer(self)          # al elegir, un instante para verlo y se vuelve a la frase
        self._t_cerrar.setSingleShot(True)
        self._t_cerrar.setInterval(650)
        self._t_cerrar.timeout.connect(self.cerrar_paquetes)
        self.b_extra = Boton("Extra", "suave", parent=self, dibujo="mas")
        self.b_extra.setToolTip("Cabina 360, zancos, espejo mágico… solo para este cliente: suma a su total")
        self.b_extra.setFocusPolicy(Qt.NoFocus)
        self.b_extra.clicked.connect(self._menu_extras)
        self.b_extra.hide()
        self.b_wa = Boton("Enviar", "suave", parent=self, dibujo="whatsapp", palabra=True)
        self.b_wa.clicked.connect(self.whatsapp)
        self.b_wa.medido.connect(self._alinear)
        self.b_abrir = Boton("Abrir", "suave", parent=self, dibujo="ojo")
        self.b_abrir.clicked.connect(lambda: abrir(self.ultimo))
        self.b_corregir = Boton("Corregir", "suave", parent=self, dibujo="lapiz")
        self.b_corregir.clicked.connect(self.corregir)
        for b in self._todos_secundarios():
            b.hide()

        self.boton.clicked.connect(self._tocar_boton)
        self.d_evento.clicked.connect(self._cambiar_evento)
        self.cual.clicked.connect(self.abrir_paquetes)
        self.cual.enfocado.connect(lambda: self.estado == "frase" and not self.paquete and self.abrir_paquetes())
        self.mas.clicked.connect(self._menu_extras)
        for h in (self.festejado, self.fecha_evento, self.lugar, self.total, self.reserva, self.fecha_pago, self.telefono):
            h.avanzar.connect(lambda h=h: self.siguiente(h))
        for s in (self.festejado.textChanged, self.lugar.textChanged, self.telefono.textChanged,
                  self.fecha_evento.dateChanged, self.fecha_pago.dateChanged, self.total.valueChanged,
                  self.reserva.valueChanged, self.zona.cambiada):
            s.connect(self._cambio)
        self.zona.cambiada.connect(lambda _: self.estado == "frase" and self.boton.setFocus())
        self.zona.cambiada.connect(self._poner_foto)
        self.zona.arrastrada.connect(self.traen_captura)
        self._abiertos = set()      # espacios cuyo renglón se abrió tocándolo, antes de que le tocara
        self.frase.hasta = 1
        self.frase.tocada.connect(self._tocar_renglon)
        self._poner_reserva()
        self.poner_evento(self.evento)

    # ================= La frase =================
    def _armar(self):
        """Los renglones, según si ya hay paquete y extras."""
        n = len(self.extras)
        forma = (bool(self.paquete), n)
        if forma == self._forma:
            return
        self._forma = forma
        self.mas.setText(f"+{n}" if n else "")
        self.mas.setToolTip("Extras")
        self.frase.poner([
            [self.d_evento, " ", self.festejado], [self.d_dia, " ", self.fecha_evento], [self.d_lugar, " ", self.lugar],
            [self.d_paquete, " ", self.cual, *((" ", self.total) if self.paquete else ()), *((" ", self.mas) if n else ())],
            [self.d_pago, " ", self.reserva, " ", self.fecha_pago], [self.d_telefono, " ", self.telefono],
            [self.d_captura, " ", self.zona]])

    def _poner_dibujos(self):
        """Los dibujos dicen lo que ya se sabe: el día en el calendario, el paquete en las barras, lo pagado en el anillo."""
        self.d_evento.poner(del_evento(self.evento))
        self.d_dia.poner(n=None if self.fecha_evento.vacia else self.fecha_evento.dia().day)
        self.d_lugar.poner(hay=bool(self.lugar.text().strip()))
        claves = list(self.cfg["paquetes"])
        self.d_paquete.poner(i=claves.index(self.paquete) if self.paquete in claves else -1)
        total = self.total.value()
        self.d_pago.poner(saltar=False, f=min(1.0, self.reserva.value() / total) if total else 0.0)
        self.d_telefono.poner(bien=len(digitos_telefono(self.telefono.text())) >= 10)

    def _poner_foto(self, ruta=""):
        self.recibir_foto(self.d_captura, ruta)

    def _mostrar_renglones(self, animar=True):
        """Hasta el primer dato que falta, y los renglones que ya tienen algo o que se abrieron tocándolos."""
        falta = self._faltantes()
        con_dato = [h for h, si in ((self.festejado, self.festejado.text()), (self.fecha_evento, not self.fecha_evento.vacia),
                                    (self.lugar, self.lugar.text()), (self.cual, self.paquete),
                                    (self.telefono, self.telefono.text()), (self.zona, self.zona.ruta)) if si]
        fila = self.frase.renglon_de
        self._abiertos.update(con_dato)          # si después se borra lo escrito, el renglón no se esconde
        n = fila(falta[0][0]) + 1 if falta else len(self.frase.lineas)
        sueltos = {i for i in map(fila, self._abiertos) if i >= n}
        if (n, sueltos) != (self.frase.hasta, self.frase.sueltos):
            self.frase.mostrar(n, sueltos, animar)

    def abrir_renglon(self, i):
        self._abiertos.update(x for x in self.frase.lineas[i] if isinstance(x, QWidget))
        self._mostrar_renglones()

    def _tocar_renglon(self, i):
        self.abrir_renglon(i)
        h = next((x for x in self.frase.lineas[i] if isinstance(x, QWidget) and x.focusPolicy() != Qt.NoFocus), None)
        if h is self.zona:
            self.zona.buscar()
        elif h is not None:
            h.setFocus(Qt.TabFocusReason)

    def poner_evento(self, nombre):
        self.evento = nombre
        self._forma = None
        self._armar()
        self._poner_dibujos()
        self.poner_color(estilo.color_evento(nombre))

    def _cambiar_evento(self):
        """Boda ↔ XV años: el color nuevo se abre en círculo desde la palabra tocada."""
        eventos = list(self.cfg["eventos"])
        nuevo = eventos[(eventos.index(self.evento) + 1) % len(eventos)] if self.evento in eventos else eventos[0]

        def hacer():
            self.poner_evento(nuevo)
            self.vista.barrer()
            self._cambio()
            self.titulo_cambiado.emit()
        telon = getattr(self.window(), "telon", None)
        if telon is None or not self.isVisible() or telon.ocupado():
            return hacer()
        centro = self.d_evento.mapTo(self.window(), self.d_evento.rect().center())
        antes = self.grab()
        hacer()
        self.d_evento.t = 0.0                 # el dibujo nuevo salta cuando el color ya llegó
        telon.destapar(antes, self.grab(), QPointF(centro), self.d_evento.saltar)

    def que_celebra(self):
        return del_evento(self.evento)

    def _quienes(self):
        return [self.barras.gesto] if self.estado == "paquetes" else super()._quienes()

    def titulo(self):
        return "" if self.fecha_evento.vacia else cuando(self.fecha_evento.dia())

    def nombre_borrador(self):
        """Quién se estaba llenando, si se dejó a medias."""
        return self.festejado.text().strip() if self.estado != "listo" and not self.ultimo else ""

    def ayuda_de(self, h):
        if h is None or not hasattr(self, "zona"):
            return ""
        return {self.festejado: "[Enter]", self.fecha_evento: "4 marzo", self.lugar: "[Enter]",
                self.total: "[↑] [↓]", self.reserva: "[↑] [↓]", self.telefono: "[Enter]",
                self.zona: f"[{CTRL.rstrip('+')}] [V]"}.get(h, "")

    # ================= Paquete y extras =================
    def acomodar(self):
        super().acomodar()
        b = self.barras
        b.k = self.k
        b.setGeometry(round(self.x0), 48, round(self.ancho_texto), self.height() - 48)
        self.b_extra.move(round(self._fin_texto() - self.b_extra.width()), round(48 + max(0, (b.y0 - self.b_extra.height()) / 2)))
        b.libre = self.b_extra.width() + 20 * self.k

    def _todos_secundarios(self):
        return [self.b_agenda, self.b_wa, self.b_abrir, self.b_corregir] if hasattr(self, "b_corregir") else []

    def _secundarios(self):
        return [self.b_wa if self.enviado else self.b_agenda, self.b_abrir, self.b_corregir] if self.estado == "listo" else []

    def abrir_paquetes(self):
        if self.estado != "frase":
            return
        self.viendo = False
        self.estado = "paquetes"
        self.barras.actual = self.paquete
        self._nota_extras()
        fundir(self.frase, False, 130)
        self.barras.mover(True)
        self.b_extra.show()
        self.b_extra.asomar(240)             # (cuando las barras ya subieron)
        self.b_extra.raise_()
        self._visibles()

    def cerrar_paquetes(self):
        self._t_cerrar.stop()
        if self.estado != "paquetes":
            return
        self.estado = "frase"
        self.b_extra.hide()

        def volver():
            fundir(self.frase, not (self.angosta and self.viendo), 170)
            self._visibles()
            if self.paquete:
                falta = self._faltantes()
                (falta[0][0] if falta else self.boton).setFocus(Qt.TabFocusReason)
        self.barras.mover(False, volver)

    def quedarse(self):
        """Eligiendo con las flechas: no se cierra sola."""
        self._t_cerrar.stop()

    def _tocar_paquete(self, clave):
        self.elegir_paquete(clave)
        self.barras.brincar()
        self._t_cerrar.start()

    def elegir_paquete(self, clave, desde_usuario=True):
        self.paquete = clave
        self.barras.actual = clave
        self.barras.update()
        self.cual.setText(NOMBRES_PAQUETE.get(clave, clave.title()) if clave else "")
        self.total.setValue(int(self.cfg["paquetes"][clave]["precio"] + self._total_extras()) if clave else 0)
        self._armar()
        if desde_usuario:
            self.vista.barrer()
            self._cambio()

    def _catalogo_extras(self):
        return {e["clave"]: e for e in self.cfg.get("extras", [])}

    def _items_extras(self):
        ex = self._catalogo_extras()
        return [motor.item_extra(ex[c], o) for c, o in self.extras if c in ex]

    def _total_extras(self):
        ex = self._catalogo_extras()
        return sum(motor.precio_extra(ex[c], o) for c, o in self.extras if c in ex)

    def _servicios(self):
        """Lo que dice el comprobante: el paquete (con sus cambios de la página Paquetes) y los extras."""
        clave = self.paquete or next(iter(self.cfg["paquetes"]))
        return motor.con_extras(self.cfg["paquetes"][clave].get("incluye", []), self._items_extras())

    def _nota_extras(self):
        ex = self._catalogo_extras()
        self.barras.extras = [(ex[c]["titulo"], ex[c]["icono"]) for c, _ in self.extras if c in ex]
        self.barras.update()

    def _menu_extras(self):
        """El catálogo de extras; arriba, los que ya tiene (tocarlos los quita)."""
        self._t_cerrar.stop()
        ex, ventana = self._catalogo_extras(), self.window()
        w = self.b_extra if self.b_extra.isVisible() else self.mas
        items = [dict(titulo=e["titulo"], icono=e["icono"], dato=e["clave"], opciones=[(t, q(precio)) for t, precio in e["opciones"]],
                      nota="\n".join(f"{t}: {q(precio)}" for t, precio in e["opciones"])) for e in self.cfg.get("extras", [])]
        puestos = [(ex[c]["titulo"], ex[c]["icono"]) if c in ex else (c, "chispa") for c, _ in self.extras]
        Elegir(ventana, QRectF(QPointF(w.mapTo(ventana, QPoint(0, 0))), QSizeF(w.size())), items, self._agregar_extra,
               puestos, self._quitar_extra).abrir()

    def _agregar_extra(self, clave, opcion):
        if len(self._servicios()) >= MAX_SERVICIOS:
            aviso(self, "warning", f"Caben {MAX_SERVICIOS} servicios")
            return
        antes = self._total_extras()
        self.extras.append((clave, opcion))
        self._poner_extras(antes)

    def _quitar_extra(self, i):
        antes = self._total_extras()
        if 0 <= i < len(self.extras):
            del self.extras[i]
        self._poner_extras(antes)

    def _poner_extras(self, antes=None):
        """antes: lo que sumaban los extras; así un total puesto a mano solo cambia en la diferencia."""
        self._forma = None
        self._nota_extras()
        total = self.total.value()
        self.elegir_paquete(self.paquete)
        if antes is not None and self.paquete:
            self.total.setValue(max(0, total + int(self._total_extras() - antes)))

    def cambiar_reserva(self):
        """Cambió «Reserva» en Ajustes: se usa ya, si aquí no se había tocado."""
        if self.reserva.value() == self._reserva_puesta and self.estado != "listo":
            self._poner_reserva()

    def _poner_reserva(self):
        self._reserva_puesta = int(self.cfg.get("reserva_por_defecto", 600))
        self.reserva.setValue(self._reserva_puesta)

    def actualizar_precios(self):
        """Cambió la página Paquetes."""
        if self.paquete and not self.ultimo:
            self.elegir_paquete(self.paquete)
        self.barras.update()

    # ================= Datos =================
    def _faltantes(self):
        """[(espacio, qué falta)], en el orden de la frase."""
        f = [(h, n) for h, n, ok in (
            (self.festejado, "el nombre", self.festejado.text().strip()),
            (self.fecha_evento, "el día", not self.fecha_evento.vacia),
            (self.lugar, "el lugar", self.lugar.text().strip()),
            (self.cual, "el paquete", self.paquete),
            (self.telefono, "el teléfono", len(digitos_telefono(self.telefono.text())) >= 10),
            (self.zona, "la captura", self.zona.ruta)) if not ok]
        return f

    def _reserva_mal(self):
        return bool(self.paquete) and (self.reserva.value() > self.total.value() or self.reserva.value() <= 0)

    def _poner_boton(self):
        n = len(self._faltantes())
        if n:
            self.boton.poner(f"Faltan {n} datos" if n > 1 else "Falta 1 dato", listo=False, pasos=(6 - n, 6))
        elif self._reserva_mal():
            self.boton.poner("Reserva", listo=False, dibujo="aviso")
        else:
            self.boton.poner("Corregir" if self.cliente_id else "Generar", listo=True, dibujo="destello")

    def _cambio(self, *_):
        self.vida.callar()
        self._armar()
        self._poner_dibujos()
        self._mostrar_renglones()
        if self.estado != "listo" and not self.generando:
            self._poner_boton()
            self._visibles()
        self.titulo_cambiado.emit()
        self.vista.cambio()

    def _datos(self, para_vista=False):
        total, monto = self.total.value(), self.reserva.value()
        clave = self.paquete or next(iter(self.cfg["paquetes"]))
        if not self.paquete:                      # todavía sin elegir: la vista usa el primero
            total = int(self.cfg["paquetes"][clave]["precio"])
        tel = self.telefono.text()
        return dict(
            evento=self.evento, paquete=clave, festejado=self.festejado.text().strip(), lugar=self.lugar.text().strip(),
            fecha_evento=self.fecha_evento.dia(), fecha_comprobante=self.fecha_pago.dia(),
            contacto=formatear_telefono(tel) if len(digitos_telefono(tel)) >= 10 else tel.strip(),
            total=total, monto=monto, saldo=max(total - monto, 0), servicios=self._servicios(),
            concepto="RESERVA CON" if monto < total else "PAGO FINAL", captura=self.zona.ruta)

    def quieto(self, segundos):
        """Nadie cambió nada en los últimos segundos y no se está dibujando ni generando."""
        return self.vista.quieta(segundos) and not self.generando

    def limpiar(self):
        self._t_cerrar.stop()
        self._ya_no_aguarda()
        self.ultimo = self.cliente_id = self._mitad_ultimo = None
        self.extras = []
        self.paquete = None
        self.festejado.clear()
        self.lugar.clear()
        self.telefono.clear()
        self.fecha_evento.vaciar()
        self.fecha_pago.vaciar()
        self.zona.limpiar()
        self._poner_foto()
        self._poner_reserva()
        self.elegir_paquete(None, desde_usuario=False)
        self.estado = "frase"
        self.viendo = False
        self._abiertos.clear()
        self.frase.mostrar(1, animar=False)
        for w in (self.frase, self.listo, self.barras):          # un cambio a medio camino ya no debe esconder nada
            for nombre in ("_ani_fundir", "_ani"):
                ani = getattr(w, nombre, None)
                if ani is not None:
                    ani.stop()
        self.barras.t, self.barras.cayendo = 0.0, 1.0
        self.listo.hide()
        self.barras.hide()
        self.b_extra.hide()
        if self.frase.graphicsEffect():
            self.frase.graphicsEffect().setEnabled(False)
        self.frase.show()
        self.poner_evento(next(iter(self.cfg["eventos"])))
        self._cambio()

    def al_abrir(self):
        """La página ya se ve: a escribir."""
        if self.vista.pix is None:
            self.vista.dibujar()
        if self.estado == "frase":
            self.entrar()
            f = self._faltantes()
            (f[0][0] if f and f[0][0] is not self.cual else self.festejado).setFocus()

    def preparar_soltar(self):
        """Una captura viene en camino: la frase a la vista."""
        if self.estado == "paquetes":
            self.cerrar_paquetes()
        if self.angosta and self.viendo:
            self.ver_comprobante(False)

    def pegar(self):
        if self.estado == "listo":
            return
        self.preparar_soltar()
        self.zona.pegar()

    # ================= Generar =================
    def _tocar_boton(self):
        if self.estado != "listo":
            self.generar()
        elif not self.enviado:
            self.whatsapp()
        elif not self._mandando:
            self.volver.emit()

    def generar(self):
        if self.estado == "listo" or self.generando:
            return
        self.cerrar_paquetes()
        faltan = self._faltantes()
        if faltan or self._reserva_mal():
            h = faltan[0][0] if faltan else self.reserva
            if self.angosta and self.viendo:
                self.ver_comprobante(False)
            if h is self.cual:
                return self.abrir_paquetes()
            for otro, _ in faltan:
                otro.marcar_error(True)
                QTimer.singleShot(1100, lambda o=otro: o.marcar_error(False))
            if h is not self.zona:
                h.setFocus()
            else:
                self.poner_ayuda(f"[{CTRL.rstrip('+')}] [V]")
            if not faltan:
                aviso(self, "warning", f"La reserva: hasta {q(self.total.value())}")
            return
        self.datos = self._datos()
        self.trabajando(True)
        # el hilo deja también la imagen del tamaño en pantalla y la mitad para copiar (ver Trabajo)
        self.trabajo = Trabajo(self.datos, self.cfg, tam_pantalla=self.vista.tam_pantalla())
        self.trabajo.listo.connect(self._listo)
        self.trabajo.fallo.connect(self._fallo)
        self.trabajo.start()

    def _listo(self, ruta):
        self.trabajando(False)
        d = self.datos
        concepto = motor.CONCEPTOS.get(d["concepto"], d["concepto"]).title()
        try:
            if self.cliente_id is not None:
                registro.corregir_reserva(self.cliente_id, d["festejado"], d["contacto"], d["evento"], d["paquete"],
                                          d["lugar"], d["fecha_evento"], d["total"], d["fecha_comprobante"],
                                          d["monto"], concepto, ruta, servicios=d.get("servicios"))
            else:                        # (si falla el pago, el cliente ya tiene número: al repetir se corrige, no se duplica)
                self.cliente_id = registro.nuevo_cliente(d["festejado"], d["contacto"], d["evento"], d["paquete"],
                                                         d["lugar"], d["fecha_evento"], d["total"],
                                                         servicios=d.get("servicios"))
                registro.agregar_pago(self.cliente_id, d["fecha_comprobante"], d["monto"], concepto, ruta)
        except Exception as e:
            return self.no_se_guardo(ruta, e)
        self.registrado.emit()
        error_respaldo = respaldo.guardar(self.cfg, ruta)
        if error_respaldo:
            QTimer.singleShot(1500, lambda: aviso(self, "warning", "Respaldo", error_respaldo, 9000))
        self.ultimo = ruta
        hilo = self.trabajo             # lo ya dibujado en el hilo: la ventana no vuelve a leer el JPG
        imagen, mitad, pantalla = hilo.imagen, hilo.mitad, hilo.pantalla
        hilo.imagen = hilo.mitad = hilo.pantalla = None
        self._mitad_ultimo = mitad
        self.vista.mostrar(imagen if imagen is not None else ruta, pantalla, hilo.tam_pantalla)
        copiar_imagen(ruta, mitad)
        self.listo.poner(d["saldo"], d["monto"] / max(1, d["total"]), self.hoja(pantalla), espera=True)
        self.enviado = False
        self.boton.poner("Enviar", listo=True, dibujo="whatsapp")
        self.poner_estado("listo")
        self.boton.setFocus()
        self.titulo_cambiado.emit()
        abrir_carpeta_si_toca(self.cfg, ruta)

    def _fallo(self, msg):
        self.trabajando(False)
        self._poner_boton()
        aviso(self, "error", "No se pudo generar", msg, 10000)

    def corregir(self):
        """De «Listo.» a la frase: al volver a generar se corrige el mismo cliente, sin duplicarlo."""
        self.poner_estado("frase")
        self._poner_boton()
        self._visibles()
        self.titulo_cambiado.emit()
        self.despues(200, self.festejado.setFocus)

    def whatsapp(self):
        if not self.ultimo:
            return
        d = self.datos
        texto = enviar.mensaje(d["evento"], d["festejado"], d["fecha_evento"], d["lugar"],
                               motor.CONCEPTOS.get(d["concepto"], d["concepto"]), d["monto"], d["saldo"])
        self._enviar(d["contacto"], texto, self.ultimo, self._mitad_ultimo, self._salio)

    def _salio(self):
        """El chat ya se abrió: lo que sigue es la agenda (y «Enviar» queda al lado, por si hace falta otra vez)."""
        if self.estado == "listo":
            self.enviado = True
            self.boton.poner("Agenda", dibujo="agenda")
            self._visibles()

