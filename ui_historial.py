"""Pantalla «Clientes»: historial, saldos pendientes y registro de abonos."""
import calendar
import math
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QGraphicsOpacityEffect, QHBoxLayout, QHeaderView,
                               QLabel, QListWidgetItem, QStyle, QStyledItemDelegate, QTableWidgetItem, QVBoxLayout,
                               QWidget)
from qfluentwidgets import (CaptionLabel, FlowLayout, FluentIcon as FIF,
                            ListItemDelegate, ListWidget, MessageBox, PrimaryPushButton, PushButton,
                            SearchLineEdit, SmoothScrollArea, StrongBodyLabel, SubtitleLabel,
                            TableItemDelegate, TableWidget, TitleLabel, TransparentPushButton, isDarkTheme)

import estilo
import motor
import registro
import respaldo
import rutas
from estilo import Cifra, Icono, Pildora, Separador, Tarjeta
from ui_comun import (CTRL, COLOR_ESTADO, COLOR_PAQUETE, Anillo, Avatar, BarraPago, CampoFecha, Kpi, Monto,
                      NOMBRES_PAQUETE, Rejilla,
                      Trabajo, ZonaCaptura, abrir, abrir_carpeta_si_toca, abrir_whatsapp, aviso, color_avatar,
                      copiar_imagen, faltan,
                      iniciales, q)

COLUMNAS = ["Cliente", "Evento", "Paquete", "Saldo", "Estado"]
COL_FECHA, COL_PAQUETE, COL_SALDO, COL_ESTADO = 1, 2, 3, 4
ANCHOS = {1: 140, 2: 112, 3: 96, 4: 124}
DATOS = Qt.UserRole + 1
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _fecha_corta(d):
    return f"{d.day} {MESES_CORTOS[d.month - 1]} {d.year}"


class DelegadoClientes(TableItemDelegate):
    """Pinta cada celda: avatar + nombre + tipo de evento, fecha + días que faltan, paquete con su color,
    saldo (rojo si debe) y la píldora de estado. La fila elegida lleva una franja roja a la izquierda."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)          # fondo de fila (pasar el mouse / elegida)
        dato = index.data(DATOS)
        if dato is None:
            return
        r = QRectF(option.rect)
        cy = r.center().y()
        p = painter
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        col = index.column()
        f = QFont(option.font)
        if col == 0:
            nombre, evento = dato
            if option.state & QStyle.State_Selected:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(estilo.ROJO))
                p.drawRoundedRect(QRectF(r.left() + 2, r.top() + 12, 3, r.height() - 24), 1.5, 1.5)
            d = 34
            caja = QRectF(r.left() + 16, cy - d / 2, d, d)
            p.setPen(Qt.NoPen)
            p.setBrush(color_avatar(nombre))
            p.drawEllipse(caja)
            f.setPixelSize(12)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(caja, int(Qt.AlignCenter), iniciales(nombre))
            x = caja.right() + 12
            f.setPixelSize(14)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(estilo.c("texto"))
            p.drawText(QRectF(x, cy - 19, r.right() - x - 8, 20), int(Qt.AlignLeft | Qt.AlignVCenter),
                       p.fontMetrics().elidedText(nombre, Qt.ElideRight, int(r.right() - x - 8)))
            f.setPixelSize(12)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.setPen(estilo.c("texto3"))
            p.drawText(QRectF(x, cy + 1, r.right() - x - 8, 18), int(Qt.AlignLeft | Qt.AlignVCenter), evento)
        elif col == COL_FECHA:
            fecha = dato
            p.drawPixmap(QPointF(r.left() + 12, cy - 17), estilo.pixmap_icono("calendario", estilo.c("texto3"), 14))
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(estilo.c("texto"))
            p.drawText(QRectF(r.left() + 32, cy - 20, r.width() - 36, 20), int(Qt.AlignLeft | Qt.AlignVCenter),
                       _fecha_corta(fecha))
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(estilo.c("texto3"))
            p.drawText(QRectF(r.left() + 32, cy, r.width() - 36, 18), int(Qt.AlignLeft | Qt.AlignVCenter),
                       faltan(fecha))
        elif col == COL_PAQUETE:
            clave = dato
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLOR_PAQUETE.get(clave, "#888")))
            p.drawEllipse(QRectF(r.left() + 12, cy - 3.5, 7, 7))
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(estilo.c("texto"))
            p.drawText(QRectF(r.left() + 26, r.top(), r.width() - 30, r.height()), int(Qt.AlignLeft | Qt.AlignVCenter),
                       NOMBRES_PAQUETE.get(clave, clave.title()))
        elif col == COL_SALDO:
            saldo = dato
            p.setFont(estilo.fuente_numeros(14, QFont.Bold if saldo > 0 else QFont.Normal, option.font))
            p.setPen(QColor(estilo.ROJO_CLARO if isDarkTheme() else estilo.ROJO) if saldo > 0 else estilo.c("texto3"))
            p.drawText(QRectF(r.left() + 8, r.top(), r.width() - 20, r.height()), int(Qt.AlignRight | Qt.AlignVCenter),
                       q(saldo))
        elif col == COL_ESTADO:
            estado = dato
            color = QColor(COLOR_ESTADO.get(estado, "#999999"))
            f.setPixelSize(12)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            ancho = p.fontMetrics().horizontalAdvance(estado) + 34
            caja = QRectF(r.left() + 12, cy - 12, ancho, 24)
            p.setPen(QPen(estilo.alfa(color, 70), 1))
            p.setBrush(estilo.alfa(color, 34))
            p.drawRoundedRect(caja, 12, 12)
            punto = QPointF(caja.left() + 13, cy)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(punto, 3.2, 3.2)
            p.setPen(estilo.tinta(color))                     # en el tema claro, más oscuro para que se lea
            p.drawText(caja.adjusted(22, 0, -8, 0), int(Qt.AlignLeft | Qt.AlignVCenter), estado)
        p.restore()


class DelegadoPagos(ListItemDelegate):
    """Historial de pagos como línea de tiempo: punto, fecha · concepto y el monto a la derecha."""

    def sizeHint(self, option, index):
        return QSize(0, 50)       # ancho 0 = el de la lista (uno fijo dejaba una barra horizontal al achicarla)

    def paint(self, p, option, index):
        fecha, concepto, monto, primero, ultimo = index.data(DATOS)
        r = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        elegido = bool(option.state & QStyle.State_Selected)
        if elegido or option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.c("sup3") if elegido else estilo.c("sup2"))     # neutro: el rojo parecía un error
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 8, 8)
        x = r.left() + 16
        p.setPen(QPen(estilo.c("borde2"), 1.4))
        if not primero:
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.center().y() - 7))
        if not ultimo:
            p.drawLine(QPointF(x, r.center().y() + 7), QPointF(x, r.bottom()))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(estilo.VERDE))
        p.drawEllipse(QPointF(x, r.center().y()), 5, 5)
        f = QFont(option.font)
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(estilo.c("texto"))
        p.drawText(QRectF(x + 16, r.top() + 6, r.width() - 120, 20), int(Qt.AlignLeft | Qt.AlignVCenter), concepto)
        f.setPixelSize(12)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        p.setPen(estilo.c("texto3"))
        p.drawText(QRectF(x + 16, r.top() + 25, r.width() - 120, 18), int(Qt.AlignLeft | Qt.AlignVCenter),
                   _fecha_corta(fecha))
        p.setFont(estilo.fuente_numeros(14, QFont.Bold, option.font))
        p.setPen(estilo.c("texto"))
        p.drawText(QRectF(r.left(), r.top(), r.width() - 14, r.height()), int(Qt.AlignRight | Qt.AlignVCenter),
                   q(monto))
        p.restore()


class ChipFiltro(QWidget):
    """Filtro en píldora con su conteo («Reservado 5»). El activo va en rojo suave."""
    clicked = Signal()

    def __init__(self, texto, parent=None):
        super().__init__(parent)
        self.texto, self.n, self.activo = texto, 0, False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(32)
        self._medir()

    def _fuente(self):
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold)
        return f

    def _medir(self):
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(self._fuente())
        self.setFixedWidth(fm.horizontalAdvance(self.texto) + fm.horizontalAdvance(str(self.n)) + 36)

    def poner(self, n=None, activo=None):
        if n is not None:
            self.n = n
        if activo is not None:
            self.activo = activo
        self._medir()
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.activo:
            p.setPen(QPen(estilo.alfa(estilo.ROJO, 150), 1))
            p.setBrush(estilo.alfa(estilo.ROJO, 40))
        else:
            p.setPen(QPen(estilo.c("borde"), 1))
            p.setBrush(estilo.c("sup"))
        p.drawRoundedRect(r, 10, 10)
        p.setFont(self._fuente())
        fm = p.fontMetrics()
        p.setPen(estilo.c("texto") if self.activo else estilo.c("texto2"))
        p.drawText(QRectF(13, 0, self.width(), self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.texto)
        p.setPen(QColor(estilo.ROJO_CLARO if isDarkTheme() else estilo.ROJO) if self.activo else estilo.c("texto3"))
        p.drawText(QRectF(13 + fm.horizontalAdvance(self.texto) + 8, 0, 40, self.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, str(self.n))
        p.end()


class _Ilustracion(QWidget):
    """«Aún no hay clientes»: la ilustración de Higgsfield (PNG con transparencia, versión oscura o clara)
    flotando suavemente, con su sombra que respira y tres brillos que titilan. Todo nítido: se dibuja en código."""

    def __init__(self, ancho, parent=None):
        super().__init__(parent)
        self.ancho = ancho
        self._pm = {}
        self._fase = 0.0
        alto = int(ancho * 720 / 680)
        self.setFixedSize(ancho + 60, alto + 40)
        self._reloj = QVariantAnimation(self)
        self._reloj.setStartValue(0.0)
        self._reloj.setEndValue(1.0)
        self._reloj.setDuration(4200)
        self._reloj.setLoopCount(-1)
        self._reloj.valueChanged.connect(self._tic)

    def _tic(self, v):
        self._fase = v
        self.update()

    def _pixmap(self):
        clave = ("oscuro" if isDarkTheme() else "claro", self.devicePixelRatioF())
        if clave not in self._pm:
            archivo = "recursos/ilustracion_vacio.png" if clave[0] == "oscuro" else "recursos/ilustracion_vacio_claro.png"
            pm = QPixmap(str(rutas.recurso(archivo)))
            if pm.isNull():
                pm = QPixmap(str(rutas.recurso("recursos/ilustracion_vacio.png")))
            pm = pm.scaledToWidth(int(self.ancho * clave[1]), Qt.SmoothTransformation)
            pm.setDevicePixelRatio(clave[1])
            self._pm[clave] = pm
        return self._pm[clave]

    def showEvent(self, e):
        super().showEvent(e)
        if estilo.ANIMAR:
            self._reloj.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._reloj.stop()

    @staticmethod
    def _estrella(p, centro, r, color):
        camino = QPainterPath(QPointF(centro.x(), centro.y() - r))
        for dx, dy in ((0.22, -0.22), (1, 0), (0.22, 0.22), (0, 1), (-0.22, 0.22), (-1, 0), (-0.22, -0.22), (0, -1)):
            camino.lineTo(centro.x() + dx * r, centro.y() + dy * r)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(camino)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        pm = self._pixmap()
        tam = pm.deviceIndependentSize()
        ola = math.sin(2 * math.pi * self._fase)
        x = (self.width() - tam.width()) / 2
        y = 18 - 6 * ola                                         # flota 6 px arriba y abajo
        # sombra que se achica cuando la ilustración sube
        cx, base = self.width() / 2, 18 + tam.height() - 4
        k = 0.85 + 0.15 * (1 + ola) / 2
        sombra = estilo.alfa(QColor(0, 0, 0), int((60 if isDarkTheme() else 26) * k))
        p.setPen(Qt.NoPen)
        p.setBrush(sombra)
        p.drawEllipse(QPointF(cx, base + 10), tam.width() * 0.32 * k, 7 * k)
        p.drawPixmap(QPointF(x, y), pm)
        # brillos que titilan desfasados
        color = QColor(255, 255, 255) if isDarkTheme() else estilo.c("texto3")
        for (fx, fy, r, desfase) in ((-0.02, 0.5, 7, 0.0), (0.66, -0.04, 6, 0.33), (1.0, 0.68, 8, 0.66)):
            brillo = math.sin(math.pi * ((self._fase * 2 + desfase) % 1.0)) ** 2
            col = QColor(color)
            col.setAlpha(int(40 + 200 * brillo))
            self._estrella(p, QPointF(x + tam.width() * fx, y + tam.height() * fy), r * (0.6 + 0.4 * brillo), col)
        p.end()


class _MiniComprobante(QWidget):
    """Miniatura del comprobante del pago elegido (clic: abrirlo). Se decodifica ya reducido (rápido)."""
    clicked = Signal()
    ALTO = 210

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.ALTO)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Clic para abrir el comprobante")
        self.ruta = None
        self.pm = None

    def poner(self, ruta):
        existe = bool(ruta) and Path(ruta).is_file()
        if not existe:
            self.ruta, self.pm = None, None
            self.hide()
            return
        if ruta != self.ruta:
            dpr = self.devicePixelRatioF() or 1.0
            lector = QImageReader(str(ruta))
            tam = lector.size()
            alto = int((self.ALTO - 8) * dpr)
            if tam.isValid() and tam.height() > alto:
                lector.setScaledSize(tam.scaled(10_000, alto, Qt.KeepAspectRatio))
            img = lector.read()
            self.pm = QPixmap.fromImage(img) if not img.isNull() else None
            if self.pm:
                self.pm.setDevicePixelRatio(dpr)
            self.ruta = ruta
        self.setVisible(self.pm is not None)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        if not self.pm:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        dpr = self.pm.devicePixelRatio()
        w, h = self.pm.width() / dpr, self.pm.height() / dpr
        caja = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        camino = QPainterPath()
        camino.addRoundedRect(caja, 8, 8)
        p.save()
        p.setClipPath(camino)
        p.drawPixmap(caja, self.pm, QRectF(self.pm.rect()))
        p.restore()
        p.setPen(QPen(estilo.c("borde2"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(caja.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.end()


class HistorialInterface(QWidget):
    pedir_nuevo = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setObjectName("historial")
        self.cfg = cfg
        self.clientes = []              # los que muestra la tabla (con búsqueda y filtro)
        self._todos = []                # todos los clientes de la última lectura de la base
        self.actual = None
        self.trabajo = None
        self.filtro = "Todos"
        self.compacto = False
        self.viendo_detalle = False     # ventanas angostas: lista o detalle
        self._firma = None              # registro.firma() de la última lectura
        self._clave_datos = None        # (firma, día) de la última lectura: si no cambió, no se relee
        self._firma_archivo = None      # fecha/tamaño del archivo en la última revisión (ver _vigilar)
        self._sucio = True              # otra pantalla guardó algo: releer al volver a esta
        self._clave_tabla = None        # lo que muestra la tabla: si no cambia, no se rehace
        self._vueltas = 0

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        izq = self.izq = QWidget()
        v = self.v_izq = QVBoxLayout(izq)
        v.setContentsMargins(32, 24, 20, 20)
        v.setSpacing(14)
        cab = QHBoxLayout()
        tit = QVBoxLayout()
        tit.setSpacing(2)
        tit.addWidget(TitleLabel("Clientes y pagos"))
        sub = CaptionLabel("Saldos pendientes, abonos y comprobantes de cada cliente")
        sub.setWordWrap(True)
        tit.addWidget(sub)
        cab.addLayout(tit, 1)
        self.b_nuevo = PrimaryPushButton(FIF.ADD, "Nuevo comprobante")
        self.b_nuevo.setFixedHeight(38)
        estilo.boton_principal(self.b_nuevo, FIF.ADD)
        self.b_nuevo.clicked.connect(lambda: self.pedir_nuevo.emit())
        cab.addWidget(self.b_nuevo, 0, Qt.AlignVCenter)
        v.addLayout(cab)

        self.k_cobrar = Kpi("Por cobrar", estilo.ROJO, "recibo", "linea")
        self.k_mes = Kpi("Eventos este mes", None, "calendario", "puntos")
        self.k_comp = Kpi("Comprobantes", estilo.VERDE, "carpeta", "barras")
        self.k_cobrar.setToolTip("Saldo pendiente de todos los clientes · gráfico: por mes del evento")
        self.k_mes.setToolTip("Eventos de este mes · cada punto es un día (rojo = hay evento)")
        self.k_comp.setToolTip("Comprobantes generados · barras: los últimos 8 meses")
        v.addWidget(Rejilla([self.k_cobrar, self.k_mes, self.k_comp], max_columnas=3, ancho_min=150))

        self.buscar = SearchLineEdit()
        self.buscar.setPlaceholderText(f"Buscar por nombre, teléfono, paquete o lugar…   {CTRL}F")
        self._t_buscar = QTimer(self)      # la búsqueda filtra en memoria, 200 ms después de la última tecla
        self._t_buscar.setSingleShot(True)
        self._t_buscar.setInterval(200)
        self._t_buscar.timeout.connect(self._aplicar_filtros)
        self.buscar.textChanged.connect(lambda *_: self._t_buscar.start())
        self.chips = {}
        fila_chips = QWidget()
        hc = QHBoxLayout(fila_chips)
        hc.setContentsMargins(0, 0, 0, 0)
        hc.setSpacing(8)
        for nombre in ("Todos", "Reservado", "Abonado", "Pagado"):
            chip = ChipFiltro(nombre)
            chip.clicked.connect(lambda n=nombre: self._filtrar(n))
            self.chips[nombre] = chip
            hc.addWidget(chip)
        hc.addStretch(1)
        self.fila_b = QBoxLayout(QBoxLayout.LeftToRight)       # en ventanas angostas, los filtros bajan
        self.fila_b.setSpacing(12)
        self.fila_b.addWidget(self.buscar, 1)
        self.fila_b.addWidget(fila_chips)
        v.addLayout(self.fila_b)

        self.marco_tabla = Tarjeta()
        mt = QVBoxLayout(self.marco_tabla)
        mt.setContentsMargins(6, 6, 6, 6)
        self.tabla = TableWidget()
        self.tabla.setBorderVisible(False)
        self.tabla.setWordWrap(False)
        self.tabla.setShowGrid(False)
        self.tabla.setColumnCount(len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.horizontalHeaderItem(COL_SALDO).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)  # como los montos
        self.tabla.setItemDelegate(DelegadoClientes(self.tabla))
        self.tabla.verticalHeader().hide()
        self.tabla.verticalHeader().setDefaultSectionSize(64)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.tabla.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(QHeaderView.Fixed)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, ancho in ANCHOS.items():
            self.tabla.setColumnWidth(col, ancho)
        h.setMinimumSectionSize(60)
        self.tabla.itemSelectionChanged.connect(self._seleccion)
        mt.addWidget(self.tabla)
        # hay clientes, pero ninguno coincide con la búsqueda o el filtro: se dice (antes quedaba la tabla en blanco)
        self.sin_resultados = QWidget()
        sr = QVBoxLayout(self.sin_resultados)
        sr.setSpacing(8)
        sr.addStretch(1)
        sr.addWidget(Icono("personas", 24, fondo="#8A8A93", caja=56), 0, Qt.AlignHCenter)
        self.l_sin_1 = StrongBodyLabel("")
        self.l_sin_1.setAlignment(Qt.AlignCenter)
        sr.addWidget(self.l_sin_1)
        self.l_sin_2 = CaptionLabel("")
        self.l_sin_2.setAlignment(Qt.AlignCenter)
        self.l_sin_2.setWordWrap(True)
        sr.addWidget(self.l_sin_2)
        sr.addSpacing(4)
        b_todos = PushButton("Ver todos los clientes")
        b_todos.clicked.connect(self._quitar_filtros)
        sr.addWidget(b_todos, 0, Qt.AlignHCenter)
        sr.addStretch(2)
        mt.addWidget(self.sin_resultados, 1)
        self.sin_resultados.hide()
        v.addWidget(self.marco_tabla, 1)

        self.vacio = QWidget()
        ve = QVBoxLayout(self.vacio)
        ve.setSpacing(10)
        ve.addStretch(1)
        ve.addWidget(_Ilustracion(250), 0, Qt.AlignHCenter)
        ve.addWidget(SubtitleLabel("Aquí aparecerán tus clientes"), 0, Qt.AlignHCenter)
        ve.addWidget(CaptionLabel("Cada comprobante que generes queda guardado con su saldo y sus abonos."),
                     0, Qt.AlignHCenter)
        ve.addSpacing(4)
        b_primero = PrimaryPushButton(FIF.ADD, "Crear el primer comprobante")
        estilo.boton_principal(b_primero, FIF.ADD)
        b_primero.clicked.connect(lambda: self.pedir_nuevo.emit())
        ve.addWidget(b_primero, 0, Qt.AlignHCenter)
        ve.addStretch(2)
        v.addWidget(self.vacio, 1)
        # oculto hasta la primera lectura (al entrar a la pantalla): con la tabla y el estado vacío a la vez, la
        # página pedía casi el doble de alto mínimo y la ventana crecía sola
        self.vacio.hide()
        raiz.addWidget(izq, 1)

        # ---------- Panel de detalle ----------
        self.panel = Tarjeta(radio=16)
        self.panel.setFixedWidth(372)
        marco = self.marco = QVBoxLayout()
        marco.setContentsMargins(0, 20, 20, 20)
        marco.addWidget(self.panel)
        scroll = SmoothScrollArea(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        cont = QWidget()
        cont.setStyleSheet("background:transparent")
        scroll.setWidget(cont)
        self.efecto_detalle = QGraphicsOpacityEffect(cont)    # fundido al cambiar de cliente
        self.efecto_detalle.setOpacity(1.0)
        self.efecto_detalle.setEnabled(False)
        cont.setGraphicsEffect(self.efecto_detalle)
        pv = QVBoxLayout(self.panel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.addWidget(scroll)
        p = self.p_panel = QVBoxLayout(cont)
        p.setContentsMargins(20, 22, 20, 18)
        p.setSpacing(10)
        self.b_volver = TransparentPushButton(FIF.LEFT_ARROW, "Clientes")      # solo en ventanas angostas
        self.b_volver.clicked.connect(lambda: self._ver_detalle(False))
        self.b_volver.hide()
        p.addWidget(self.b_volver, 0, Qt.AlignLeft)
        cabd = QHBoxLayout()
        cabd.setSpacing(14)
        self.d_avatar = Avatar("?", 54)
        cabd.addWidget(self.d_avatar, 0, Qt.AlignTop)
        tv = QVBoxLayout()
        tv.setSpacing(4)
        self.d_nombre = SubtitleLabel("Selecciona un cliente")
        self.d_nombre.setWordWrap(True)
        tv.addWidget(self.d_nombre)
        self.d_chips = QWidget()
        self.flow = FlowLayout(self.d_chips, needAni=False)
        self.flow.setContentsMargins(0, 0, 0, 0)
        self.flow.setHorizontalSpacing(6)
        self.flow.setVerticalSpacing(6)
        tv.addWidget(self.d_chips)
        cabd.addLayout(tv, 1)
        p.addLayout(cabd)
        self.d_info = CaptionLabel("")
        self.d_info.setWordWrap(True)
        p.addWidget(self.d_info)
        p.addSpacing(4)
        self.d_progreso = CaptionLabel("")
        p.addWidget(self.d_progreso)
        self.d_barra = BarraPago()
        p.addWidget(self.d_barra)
        self.caja_saldo = Tarjeta(nivel=2, radio=12)
        cs = QVBoxLayout(self.caja_saldo)
        cs.setContentsMargins(16, 12, 16, 12)
        cs.setSpacing(0)
        cs.addWidget(CaptionLabel("Saldo pendiente"))
        self.d_saldo = Cifra("—", 26, estilo.ROJO)
        cs.addWidget(self.d_saldo)
        p.addWidget(self.caja_saldo)

        # sin cliente elegido: un estado vacío amable (sin títulos ni botones apagados flotando)
        self.d_vacio = QWidget()
        dv = QVBoxLayout(self.d_vacio)
        dv.setContentsMargins(0, 40, 0, 0)
        dv.setSpacing(10)
        dv.addWidget(Icono("personas", 28, fondo="#8A8A93", caja=64), 0, Qt.AlignHCenter)
        aviso_vacio = CaptionLabel("Elige un cliente de la lista para ver sus pagos, enviarle su comprobante "
                                   "o registrar un abono.")
        aviso_vacio.setWordWrap(True)
        aviso_vacio.setAlignment(Qt.AlignCenter)
        dv.addWidget(aviso_vacio)
        p.addWidget(self.d_vacio)
        p.addSpacing(6)
        self.t_historial = StrongBodyLabel("Historial de pagos")
        p.addWidget(self.t_historial)
        self.lista = ListWidget()
        self.lista.setItemDelegate(DelegadoPagos(self.lista))
        self.lista.setFixedHeight(56)                  # se ajusta a la cantidad de pagos (hasta 3 a la vista)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.itemDoubleClicked.connect(lambda it: abrir(it.data(Qt.UserRole)))
        p.addWidget(self.lista)
        self.mini = _MiniComprobante()
        self.mini.clicked.connect(self._abrir_pago)
        self.mini.hide()
        self.lista.currentRowChanged.connect(lambda _: self.mini.poner(self._pago_actual()))
        p.addWidget(self.mini)
        self.b_ver = PushButton(FIF.VIEW, "Ver")
        self.b_ver.setToolTip("Abrir el comprobante elegido")
        self.b_ver.clicked.connect(self._abrir_pago)
        self.b_copiar = PushButton(FIF.COPY, "Copiar")
        self.b_copiar.clicked.connect(self._copiar_pago)
        self.b_wa = PushButton(FIF.CHAT.icon(color=QColor(estilo.VERDE)), "WhatsApp")
        self.b_wa.clicked.connect(self._whatsapp)
        self.fila_botones = Rejilla([self.b_ver, self.b_copiar, self.b_wa], max_columnas=3, ancho_min=90, espacio=8)
        p.addWidget(self.fila_botones)
        self.sep_abono = Separador()
        p.addWidget(self.sep_abono)

        self.t_abono = StrongBodyLabel("Registrar abono")
        p.addWidget(self.t_abono)
        self.caja_abono = QWidget()
        a = QVBoxLayout(self.caja_abono)
        a.setContentsMargins(0, 0, 0, 0)
        a.setSpacing(8)
        self.monto = Monto()
        self.fecha = CampoFecha()
        self.fecha.setDate(QDate.currentDate())
        a.addWidget(Rejilla([self.monto, self.fecha], max_columnas=2, ancho_min=120, espacio=8))
        self.zona = ZonaCaptura(92)
        a.addWidget(self.zona)
        fila_z = QHBoxLayout()
        b_pegar = TransparentPushButton(FIF.PASTE, f"Pegar captura ({CTRL}V)")
        b_pegar.clicked.connect(self.zona.pegar)
        self.ring = Anillo()
        self.ring.setFixedSize(22, 22)
        self.ring.hide()
        fila_z.addWidget(b_pegar)
        fila_z.addStretch(1)
        fila_z.addWidget(self.ring)
        a.addLayout(fila_z)
        self.b_abono = PrimaryPushButton(FIF.ACCEPT, "Registrar abono")
        self.b_abono.setToolTip(f"Genera el comprobante del abono ({CTRL}Enter)")
        self.b_abono.setFixedHeight(40)
        estilo.boton_principal(self.b_abono, FIF.ACCEPT)
        self.b_abono.clicked.connect(self.generar_abono)
        a.addWidget(self.b_abono)
        p.addWidget(self.caja_abono)
        self.pagado_ok = Pildora("Este cliente ya pagó todo", estilo.VERDE, alto=30, tam_letra=13)
        p.addWidget(self.pagado_ok)
        p.addStretch(1)
        self.b_borrar = TransparentPushButton(FIF.DELETE.icon(color=QColor(estilo.ROJO_CLARO)), "Eliminar cliente")
        self.b_borrar.clicked.connect(self.eliminar)
        p.addWidget(self.b_borrar, 0, Qt.AlignHCenter)
        raiz.addLayout(marco)

        self._detalle(None)      # (la base se lee al entrar a la pantalla, no al abrir el programa)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar()

    def _acomodar(self):
        """Ventanas anchas: lista y detalle lado a lado. Angostas (< 900 px): uno u otro, a todo el ancho;
        al elegir un cliente se ve su detalle y «← Clientes» vuelve a la lista."""
        ancho = self.width()
        self.compacto = ancho < 900
        if self.compacto:
            self.panel.setMinimumWidth(0)
            self.panel.setMaximumWidth(16777215)
            self.marco.setContentsMargins(14, 12, 14, 12)
            self.izq.setVisible(not self.viendo_detalle)
            self.panel.setVisible(self.viendo_detalle)
            libre = ancho
        else:
            self.panel.setFixedWidth(372 if ancho >= 1100 else 320)   # se angosta en laptops y MacBook
            self.marco.setContentsMargins(0, 20, 20, 20)
            self.izq.setVisible(True)
            self.panel.setVisible(True)
            libre = ancho - self.panel.width()
        self.b_volver.setVisible(self.compacto)
        self.v_izq.setContentsMargins(*((18, 16, 14, 14) if self.compacto else (32, 24, 20, 20)))
        self.p_panel.setContentsMargins(*((14, 10, 14, 14) if self.compacto else (20, 22, 20, 18)))
        self.b_nuevo.setText("Nuevo" if libre < 600 else "Nuevo comprobante")
        self.fila_b.setDirection(QBoxLayout.TopToBottom if libre < 760 else QBoxLayout.LeftToRight)
        QTimer.singleShot(0, self._columnas)

    def _ver_detalle(self, si):
        self.viendo_detalle = si
        self._acomodar()

    def _columnas(self):
        # Si la tabla queda angosta se ocultan columnas (el detalle las sigue mostrando),
        # para que el nombre del cliente, el saldo y el estado siempre se lean.
        ancho = self.tabla.viewport().width()
        self.tabla.setColumnHidden(COL_PAQUETE, ancho < 600)
        self.tabla.setColumnHidden(COL_FECHA, ancho < 480)

    # ---------- datos ----------
    def showEvent(self, e):
        super().showEvent(e)
        if self._clave_datos is None:
            self.refrescar()            # la primera vez, antes de pintarse (sin tabla vacía de un instante)
        else:                           # las demás, después de pintarse: si nada cambió, ni se relee
            QTimer.singleShot(0, self._al_volver)
        QTimer.singleShot(0, self._columnas)
        if not hasattr(self, "_t_vigia"):
            # Cinema Reservas puede agregar o cambiar clientes mientras esta pantalla está abierta
            self._t_vigia = QTimer(self)
            self._t_vigia.timeout.connect(self._vigilar)
        self._t_vigia.start(3000)

    def hideEvent(self, e):
        super().hideEvent(e)
        if hasattr(self, "_t_vigia"):
            self._t_vigia.stop()
        registro.soltar()               # mientras no se ve, historial.db no queda abierto

    def _al_volver(self):
        if self.isVisible():
            self.refrescar(forzar=self._sucio)

    def datos_cambiados(self):
        """Otra pantalla guardó un cliente o un pago: se relee ya si esta pantalla se ve; si no, al volver a ella
        (antes se releía aunque estuviera oculta)."""
        self._sucio = True
        if self.isVisible():
            self.refrescar()

    def _vigilar(self):
        """Cada 3 s mientras se ve: ¿cambió el historial (p. ej. Cinema Reservas agregó un cliente)? Primero la
        fecha del archivo (instantáneo, sin abrir la base); solo si cambió —o cada 30 s, por si acaso— se
        consulta la firma, que espera como mucho registro.ESPERA_LECTURA: si Reservas tiene la base ocupada,
        «sin cambios por ahora» y se vuelve a mirar en la próxima vuelta."""
        self._vueltas += 1
        fa = registro.firma_archivo()
        if fa == self._firma_archivo and self._vueltas % 10 and not self._sucio:
            return
        try:
            f = registro.firma()
        except Exception:
            return
        if f == self._firma and not self._sucio:    # (sucio: una lectura anterior no se pudo hacer)
            self._firma_archivo = fa
            return
        ocupado = (getattr(self.zona, "ruta", None) or self.buscar.hasFocus() or self.monto.hasFocus()
                   or self.fecha.hasFocus())
        if ocupado:                     # no borrar un abono a medio hacer: se refresca después
            return
        self.refrescar()

    def _series(self, todos, por_mes):
        """Datos de los mini gráficos: saldo por mes del evento (6 meses), días con evento este mes y
        comprobantes de los últimos 8 meses (por_mes: {"AAAA-MM": n}, de registro.tablero)."""
        hoy = date.today()

        def mes_mas(n):
            m = hoy.month - 1 + n
            return hoy.year + m // 12, m % 12 + 1
        meses = [mes_mas(i) for i in range(6)]
        cobrar = [sum(c.saldo for c in todos if (c.fecha_evento.year, c.fecha_evento.month) == m) for m in meses]
        dias = calendar.monthrange(hoy.year, hoy.month)[1]
        con_evento = {c.fecha_evento.day for c in todos
                      if c.fecha_evento.year == hoy.year and c.fecha_evento.month == hoy.month}
        puntos = [1 if d in con_evento else (2 if d == hoy.day else 0) for d in range(1, dias + 1)]
        atras = [mes_mas(i) for i in range(-7, 1)]
        return cobrar, puntos, [por_mes.get(f"{a:04d}-{m:02d}", 0) for a, m in atras]

    def refrescar(self, *_, forzar=True):
        """Lee el historial (una sola vuelta a la base: registro.tablero) y rehace lo que cambió.
        forzar=False: si la firma no cambió desde la última lectura, no hace nada."""
        fa = registro.firma_archivo()
        try:
            firma = registro.firma()
        except Exception:               # base ocupada (Cinema Reservas escribiendo): se reintenta después
            self._sucio = self._sucio or forzar
            return
        clave = (firma, date.today())
        if not forzar and clave == self._clave_datos:
            self._firma_archivo = fa
            return
        try:
            todos, n_pagos, por_mes = registro.tablero()
        except Exception:
            self._sucio = True
            return
        self._sucio = False
        self._firma, self._clave_datos, self._firma_archivo = firma, clave, fa
        self._todos = todos
        hoy = clave[1]
        cobrar, puntos, comprobantes = self._series(todos, por_mes)
        self.k_cobrar.poner_numero(int(sum(c.saldo for c in todos)), q, cobrar)   # las cifras cuentan al cambiar
        self.k_mes.poner_numero(sum(1 for c in todos if (c.fecha_evento.year, c.fecha_evento.month)
                                    == (hoy.year, hoy.month)), str, puntos)
        self.k_comp.poner_numero(int(n_pagos), str, comprobantes)
        self._aplicar_filtros(datos_nuevos=True)

    def _aplicar_filtros(self, datos_nuevos=False):
        """Búsqueda y filtro sobre los clientes ya leídos (en memoria: escribir en el buscador no toca la base).
        La tabla se rehace solo si cambió lo que muestra; datos_nuevos: se acaba de releer la base."""
        buscados = registro.buscar(self._todos, self.buscar.text())
        for nombre, chip in self.chips.items():
            chip.poner(n=len(buscados) if nombre == "Todos" else sum(c.estado == nombre for c in buscados),
                       activo=nombre == self.filtro)
        seleccion = self.actual.id if self.actual else None
        self.clientes = [c for c in buscados if self.filtro == "Todos" or c.estado == self.filtro]
        clave = tuple((c.id, c.festejado, c.telefono, c.evento, c.fecha_evento, c.paquete, c.saldo, c.estado)
                      for c in self.clientes)
        self.tabla.blockSignals(True)
        if clave != self._clave_tabla:
            self._clave_tabla = clave
            self.tabla.setRowCount(len(self.clientes))
            for f, c in enumerate(self.clientes):
                for col in range(len(COLUMNAS)):
                    self.tabla.setItem(f, col, QTableWidgetItem(""))
                self.tabla.item(f, 0).setData(DATOS, (c.festejado, c.evento))
                self.tabla.item(f, 0).setToolTip(f"{c.festejado} · {c.telefono}")
                self.tabla.item(f, COL_FECHA).setData(DATOS, c.fecha_evento)
                self.tabla.item(f, COL_PAQUETE).setData(DATOS, c.paquete)
                self.tabla.item(f, COL_SALDO).setData(DATOS, c.saldo)
                self.tabla.item(f, COL_ESTADO).setData(DATOS, c.estado)
                self.tabla.setRowHeight(f, 64)
        fila_sel = next((f for f, c in enumerate(self.clientes) if c.id == seleccion), -1)
        if fila_sel >= 0:
            if [i.row() for i in self.tabla.selectionModel().selectedRows()] != [fila_sel]:
                self.tabla.selectRow(fila_sel)
        else:                                        # sin cliente elegido, ninguna fila marcada (p. ej. al filtrar)
            self.tabla.clearSelection()
            self.tabla.setCurrentCell(-1, -1)
        self.tabla.blockSignals(False)
        vacio = not self._todos
        self.vacio.setVisible(vacio)
        self.marco_tabla.setVisible(not vacio)
        nada = not vacio and not self.clientes
        if nada:
            texto = self.buscar.text().strip()
            corto = texto if len(texto) <= 28 else texto[:27] + "…"
            if texto and self.filtro != "Todos":
                self.l_sin_1.setText(f"Sin resultados para «{corto}» en «{self.filtro}»")
            elif texto:
                self.l_sin_1.setText(f"Sin resultados para «{corto}»")
            else:
                self.l_sin_1.setText(f"Ningún cliente en «{self.filtro}»")
            otros = len(buscados) if self.filtro != "Todos" else 0
            if otros:
                self.l_sin_2.setText(("Hay 1 cliente en otro estado." if otros == 1
                                      else f"Hay {otros} clientes en otros estados.") if not texto else
                                     ("1 cliente coincide en otro estado." if otros == 1
                                      else f"{otros} clientes coinciden en otros estados."))
            else:
                self.l_sin_2.setText("Prueba con otro nombre, o busca por teléfono, paquete o lugar.")
        if nada:                                     # nunca los dos a la vez: la página pediría el doble de alto
            self.tabla.hide()
            self.sin_resultados.show()
        else:
            self.sin_resultados.hide()
            self.tabla.show()
        if fila_sel < 0:
            self._detalle(None)
        elif datos_nuevos:                           # el elegido sigue en la lista: sus datos recién leídos
            self._detalle(self.clientes[fila_sel])

    def _filtrar(self, nombre):
        self.filtro = nombre
        self._aplicar_filtros()

    def _quitar_filtros(self):
        """«Ver todos los clientes»: sin búsqueda y sin filtro de estado."""
        self.filtro = "Todos"
        self.buscar.clear()
        self._t_buscar.stop()                        # ya se aplica aquí mismo, sin esperar al retraso del buscador
        self._aplicar_filtros()
        self.tabla.setFocus()

    def _seleccion(self):
        filas = self.tabla.selectionModel().selectedRows()
        self._detalle(self.clientes[filas[0].row()] if filas else None)
        if filas and self.compacto:                  # ventana angosta: se pasa al detalle
            self._ver_detalle(True)

    def _fundir_detalle(self):
        """El panel de detalle aparece con un fundido corto (sin efecto mientras está quieto: no gasta)."""
        self.efecto_detalle.setEnabled(True)
        estilo.animar(self, "_ani_detalle", 0.25, 1.0, 260, self.efecto_detalle.setOpacity, QEasingCurve.OutCubic,
                      lambda: self.efecto_detalle.setEnabled(False))

    def _detalle(self, c):
        anterior = self.actual.id if self.actual else None
        self.actual = c
        hay = c is not None
        if (c.id if hay else None) != anterior and self.isVisible():
            self._fundir_detalle()
        for w in (self.d_avatar, self.d_barra, self.d_progreso, self.caja_saldo, self.d_chips, self.d_info,
                  self.t_historial, self.lista, self.fila_botones, self.sep_abono, self.b_borrar):
            w.setVisible(hay)
        self.d_vacio.setVisible(not hay)
        self.flow.takeAllWidgets()
        if not hay:
            self.d_nombre.setText("Selecciona un cliente")
            self.lista.clear()
            self.mini.poner(None)
            self.caja_abono.setVisible(False)
            self.t_abono.setVisible(False)
            self.pagado_ok.setVisible(False)
            return
        self.d_nombre.setText(c.festejado)
        self.d_avatar.poner(c.festejado)
        for texto, color in ((c.evento, None), (NOMBRES_PAQUETE.get(c.paquete, c.paquete), COLOR_PAQUETE.get(c.paquete)),
                             (c.fecha_evento.strftime("%d/%m/%Y"), None), (faltan(c.fecha_evento), None)):
            self.flow.addWidget(Pildora(texto, color, tam_letra=11, alto=22))
        self.d_info.setText(" · ".join(x for x in (c.lugar, c.telefono) if x))
        porcentaje = int(100 * c.pagado / c.total) if c.total else 0
        self.d_progreso.setText(f"{q(c.pagado)} de {q(c.total)} pagado ({porcentaje}%)")
        self.d_barra.poner(c.pagado, c.total)
        self.d_saldo.poner_numero(int(c.saldo), q)
        self.d_saldo.poner_color(estilo.ROJO if c.saldo > 0 else estilo.VERDE)
        self._poner_pagos(c)
        debe = c.saldo > 0
        self.caja_abono.setVisible(debe)
        self.t_abono.setVisible(debe)
        self.pagado_ok.setVisible(not debe)
        if debe:
            self.monto.setValue(int(c.saldo))
            self.fecha.setDate(QDate.currentDate())
            self.zona.limpiar()

    def _poner_pagos(self, c):
        self.lista.clear()
        try:
            pagos = registro.pagos(c.id)
        except Exception:     # base ocupada un instante (Cinema Reservas guardando): se vuelve a intentar
            pagos = []
            QTimer.singleShot(500, lambda: self.actual is c and self._poner_pagos(c))
        for i, (_, fecha, monto, concepto, comprobante) in enumerate(pagos):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, comprobante)
            it.setData(DATOS, (date.fromisoformat(fecha), concepto, monto, i == 0, i == len(pagos) - 1))
            it.setToolTip("Doble clic para abrir el comprobante" if comprobante
                          else "Pago registrado en Cinema Reservas (sin imagen de comprobante)")
            self.lista.addItem(it)
        if self.lista.count():
            self.lista.setCurrentRow(self.lista.count() - 1)
        self.mini.poner(self._pago_actual())
        self.lista.setFixedHeight(min(3, max(1, self.lista.count())) * 50 + 6)   # el alto justo (hasta 3 a la vista)

    def _pago_actual(self):
        it = self.lista.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _abrir_pago(self):
        ruta = self._pago_actual()
        if ruta and Path(ruta).exists():
            abrir(ruta)
        elif not ruta:
            aviso(self, "info", "Sin imagen", "Este pago se registró en Cinema Reservas: no tiene comprobante generado.")
        else:
            aviso(self, "warning", "No encontrado", "Ese comprobante se movió o se borró de la carpeta.")

    def _copiar_pago(self):
        ruta = self._pago_actual()
        if ruta and Path(ruta).exists():
            copiar_imagen(ruta)
            aviso(self, "success", "Copiado", f"Pégalo en WhatsApp con {CTRL}V.")

    def _whatsapp(self):
        c = self.actual
        ruta = self._pago_actual()
        if not c:
            return
        if ruta and Path(ruta).exists():
            copiar_imagen(ruta)
        if abrir_whatsapp(c.telefono, c.festejado):
            aviso(self, "success", "WhatsApp", f"Se abrió el chat del cliente. Pega el comprobante con {CTRL}V.", 6000)
        else:
            aviso(self, "warning", "Teléfono", "Este cliente no tiene un teléfono válido.")

    # ---------- acciones ----------
    def generar_abono(self):
        c = self.actual
        if not c:
            return
        monto = self.monto.value()
        if monto <= 0:
            aviso(self, "warning", "Monto", "Escribe el monto del abono.")
            return
        if monto > c.saldo:
            aviso(self, "warning", "Monto", f"El abono es mayor que el saldo pendiente ({q(c.saldo)}).")
            return
        if not self.zona.ruta:
            self.zona.marcar_error(True)
            aviso(self, "warning", "Falta la captura", "Sube o pega la captura del abono.")
            return
        saldo = c.saldo - monto
        self.datos = dict(evento=c.evento, paquete=c.paquete, festejado=c.festejado, lugar=c.lugar,
                          fecha_evento=c.fecha_evento, fecha_comprobante=self.fecha.getDate().toPython(),
                          contacto=c.telefono, total=c.total, monto=monto, saldo=saldo,
                          concepto="PAGO FINAL" if saldo <= 0 else "ABONO", captura=self.zona.ruta)
        if c.servicios:   # los mismos servicios (y extras) de su primer comprobante
            self.datos["servicios"] = c.servicios
        self.b_abono.setEnabled(False)
        self.b_abono.setText("Generando…")
        self.ring.show()
        self.trabajo = Trabajo(self.datos, self.cfg)
        self.trabajo.listo.connect(self._listo)
        self.trabajo.fallo.connect(self._fallo)
        self.trabajo.start()

    def _fin(self):
        self.b_abono.setEnabled(True)
        self.b_abono.setText("Registrar abono")
        self.ring.hide()

    def _listo(self, ruta):
        self._fin()
        d = self.datos
        registro.agregar_pago(self.actual.id, d["fecha_comprobante"], d["monto"],
                              motor.CONCEPTOS[d["concepto"]].title(), ruta)
        error_respaldo = respaldo.guardar(self.cfg, ruta)
        if error_respaldo:
            QTimer.singleShot(1500, lambda: aviso(self, "warning", "Respaldo", error_respaldo, 9000))
        hilo = self.trabajo             # la mitad para copiar ya viene hecha del hilo (sin volver a leer el JPG)
        mitad = hilo.mitad if hilo else None
        if hilo:
            hilo.imagen = hilo.mitad = None
        copiar_imagen(ruta, mitad)
        self.refrescar()
        aviso(self, "success", "Abono registrado",
              f"Saldo: {q(d['saldo'])}. Comprobante copiado: pégalo en WhatsApp con {CTRL}V.", 7000,
              ruta_abrir=ruta)
        abrir_carpeta_si_toca(self.cfg, ruta)

    def _fallo(self, msg):
        self._fin()
        aviso(self, "error", "Error", msg, 10000)

    def eliminar(self):
        c = self.actual
        if not c:
            return
        caja = MessageBox("Eliminar cliente",
                          f"¿Eliminar a «{c.festejado}» y sus pagos del historial?\n"
                          "Los comprobantes (JPG) ya generados no se borran.", self.window())
        caja.yesButton.setText("Eliminar")
        caja.cancelButton.setText("Cancelar")
        if caja.exec():
            registro.eliminar_cliente(c.id)
            respaldo.guardar(self.cfg)
            self.actual = None
            self.refrescar()
