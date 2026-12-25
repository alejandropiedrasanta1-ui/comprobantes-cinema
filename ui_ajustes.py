"""Pantalla «Ajustes»: menú de secciones a la izquierda y tarjetas agrupadas a la derecha
(comprobantes, vista previa, apariencia, datos y copias)."""
import sqlite3
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (CaptionLabel, ComboBox, FluentIcon as FIF, PushButton, Slider, SmoothScrollArea,
                            StrongBodyLabel, SwitchButton, Theme, setTheme)

import estilo
import motor
import registro
import reservas
import respaldo
import rutas
from estilo import Icono, Separador, Tarjeta
from ui_agenda import escala
from ui_comun import CTRL, Monto, abrir, aviso
from ui_paquetes import Titular

TEMAS = {"Oscuro": Theme.DARK, "Claro": Theme.LIGHT, "Automático (como el sistema)": Theme.AUTO}
TAMANOS = [("normal", "Normal · 2480 × 3508 (recomendado)"), ("maximo", "Máximo · 4960 × 7016")]
SECCIONES = [("comprobantes", "Comprobantes", "recibo"), ("vista", "Movimiento", "chispa"),
             ("apariencia", "Apariencia", "ajustes"), ("reservas", "Cinema Reservas", "calendario"),
             ("datos", "Datos", "carpeta")]


class _HiloResync(QThread):
    listo = Signal(dict)
    fallo = Signal(str)

    def run(self):
        try:
            self.listo.emit(reservas.resincronizar() or {})
        except Exception as e:
            self.fallo.emit(str(e))


def aplicar_tema(nombre):
    setTheme(TEMAS.get(nombre, Theme.DARK))


def _leer_reservas():
    """(conectado, enlazados, total de clientes, última revisión de Reservas) en una sola vuelta y con la
    conexión de lectura de registro (espera poco si Reservas está escribiendo). Lo mismo que
    reservas.conectado(), enlazados() y ultimo_visto(), que abrían cuatro conexiones cada 3 s."""
    con = registro._lector()
    try:
        ajustes = dict(con.execute("SELECT clave, valor FROM sincronizacion"
                                   " WHERE clave IN ('conectado', 'reservas_visto')").fetchall())
    except sqlite3.OperationalError as e:
        if "no such table" not in str(e):
            raise
        ajustes = {}
    cols = {f[1] for f in con.execute("PRAGMA table_info(clientes)").fetchall()}
    total = con.execute("SELECT COUNT(*) FROM clientes").fetchall()[0][0]
    n = con.execute("SELECT COUNT(*) FROM clientes WHERE reserva_id IS NOT NULL"
                    " AND reserva_id NOT IN ('', 'desligado')").fetchall()[0][0] if "reserva_id" in cols else 0
    v = ajustes.get("reservas_visto")
    try:
        visto = datetime.fromisoformat(v) if v else None
    except ValueError:
        visto = None
    return ajustes.get("conectado", "1") == "1", n, total, visto


class _ItemMenu(QWidget):
    """Renglón del menú de secciones: ícono y nombre; el activo con fondo rojo suave y franja."""
    clicked = Signal()

    def __init__(self, texto, icono_nombre, parent=None):
        super().__init__(parent)
        self.texto, self.icono_nombre, self.activo, self._encima = texto, icono_nombre, False, False
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)

    def poner(self, activo):
        self.activo = activo
        self.update()

    def enterEvent(self, e):
        self._encima = True
        self.update()

    def leaveEvent(self, e):
        self._encima = False
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        if self.activo or self._encima:
            p.setPen(Qt.NoPen)
            p.setBrush(estilo.alfa(estilo.ACENTO, 34) if self.activo else estilo.c("sup2"))
            p.drawRoundedRect(r, 9, 9)
        if self.activo:
            p.setBrush(QColor(estilo.ACENTO))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 10, 3, r.height() - 20), 1.5, 1.5)
        color = estilo.c("texto") if self.activo else estilo.c("texto2")
        p.drawPixmap(QPointF(14, r.center().y() - 9), estilo.pixmap_icono(self.icono_nombre, color, 18))
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold if self.activo else QFont.Normal)
        p.setFont(f)
        p.setPen(color)
        p.drawText(QRectF(44, r.top(), r.width() - 70, r.height()), Qt.AlignLeft | Qt.AlignVCenter, self.texto)
        p.setPen(QPen(estilo.c("texto3"), 1.4))
        x, cy = r.right() - 16, r.center().y()
        p.drawPolyline([QPointF(x - 3, cy - 4), QPointF(x + 1, cy), QPointF(x - 3, cy + 4)])
        p.end()


class _Tema(QWidget):
    """Miniatura del tema (ventana en oscuro, en claro o mitad y mitad) con su círculo de selección."""
    clicked = Signal()

    def __init__(self, nombre, etiqueta, parent=None):
        super().__init__(parent)
        self.nombre, self.etiqueta, self.activo = nombre, etiqueta, False
        self.setFixedSize(132, 112)
        self.setCursor(Qt.PointingHandCursor)

    def poner(self, activo):
        self.activo = activo
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()

    def _ventana(self, p, r, oscuro):
        fondo, barra, linea = (("#17171C", "#26262D", "#3A3A42") if oscuro else ("#FFFFFF", "#EFEFF3", "#D4D4DA"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawRect(r)
        p.setBrush(QColor(barra))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), 12))
        for i, col in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(r.left() + 8 + i * 7, r.top() + 6), 2.2, 2.2)
        p.setBrush(QColor(estilo.ACENTO))
        p.drawRoundedRect(QRectF(r.left() + 8, r.top() + 20, 30, 8), 3, 3)
        p.setBrush(QColor(linea))
        for i, ancho in enumerate((0.7, 0.5, 0.62)):
            p.drawRoundedRect(QRectF(r.left() + 8, r.top() + 34 + i * 9, r.width() * ancho, 5), 2, 2)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        caja = QRectF(2, 2, self.width() - 4, 74)
        p.save()
        from PySide6.QtGui import QPainterPath
        camino = QPainterPath()
        camino.addRoundedRect(caja, 10, 10)
        p.setClipPath(camino)
        if self.nombre == "Oscuro":
            self._ventana(p, caja, True)
        elif self.nombre == "Claro":
            self._ventana(p, caja, False)
        else:
            self._ventana(p, caja, True)
            p.setClipRect(QRectF(caja.center().x(), caja.top(), caja.width() / 2, caja.height()))
            p.setClipPath(camino, Qt.IntersectClip)
            self._ventana(p, caja, False)
        p.restore()
        p.setPen(QPen(QColor(estilo.ACENTO), 2) if self.activo else QPen(estilo.c("borde2"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(caja, 10, 10)
        cy = 96
        circ = QRectF(self.width() / 2 - 38, cy - 7, 14, 14)
        if self.activo:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(estilo.ACENTO))
            p.drawEllipse(circ)
            p.setPen(QPen(QColor("white"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(circ.left() + 3.8, cy), QPointF(circ.left() + 6.2, cy + 2.6),
                            QPointF(circ.right() - 3.5, cy - 2.8)])
        else:
            p.setPen(QPen(estilo.c("borde2"), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(circ)
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold if self.activo else QFont.Normal)
        p.setFont(f)
        p.setPen(estilo.c("texto") if self.activo else estilo.c("texto2"))
        p.drawText(QRectF(circ.right() + 8, cy - 10, 80, 20), Qt.AlignLeft | Qt.AlignVCenter, self.etiqueta)
        p.end()


def _fila(icono_nombre, titulo, ayuda="", *controles):
    """Renglón de ajuste: ícono en cuadrito, título y los controles a la derecha. La ayuda sale al señalarlo."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 4, 0, 4)
    h.setSpacing(14)
    h.addWidget(Icono(icono_nombre, 18, fondo="#8A8A93", caja=36), 0, Qt.AlignTop)
    v = QVBoxLayout()
    v.setSpacing(1)
    t = StrongBodyLabel(titulo)
    f = t.font()
    f.setPixelSize(14)
    t.setFont(f)
    v.addWidget(t)
    ayuda_l = CaptionLabel(ayuda)
    ayuda_l.setWordWrap(True)
    v.addWidget(ayuda_l)
    h.addLayout(v, 1)   # primero dentro de la fila: si se muestra sin padre, aparece como ventanita suelta
    ayuda_l.setHidden(True)
    w.setToolTip(ayuda)
    for c in controles:
        h.addWidget(c, 0, Qt.AlignVCenter)
    w.ayuda = ayuda_l
    return w


def _fila_dato(*args):
    """Un renglón que dice algo de esta computadora (una carpeta, un estado): eso sí queda a la vista."""
    w = _fila(*args)
    w.ayuda.setHidden(False)
    w.setToolTip("")
    return w


class AjustesInterface(QWidget):
    reserva_cambiada = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setObjectName("ajustes")
        self.cfg = cfg
        # Se arma de a poco con el programa quieto (lo pide app.Ventana._armar_paginas) o, lo que falte, al entrar:
        # así el programa abre antes (como «Paquetes»)
        self.armada = False
        self._pasos = None              # el armado en curso (ver armar_un_paso)
        self._armando = False

    def armar_un_paso(self):
        """Arma un pedazo corto de la página (un grupo de ajustes). True si falta más."""
        if self.armada or self._armando:
            return False
        if self._pasos is None:
            self._pasos = self._armar_por_pasos()
        self._armando = True
        try:
            next(self._pasos)
            return True
        except StopIteration:
            self.armada, self._pasos = True, None
            self._ajustar_ancho()
            return False
        finally:
            self._armando = False

    def _armar_por_pasos(self):
        cfg = self.cfg
        raiz = QHBoxLayout(self)
        self.lay_raiz = raiz
        raiz.setSpacing(18)

        # ---------- menú de secciones ----------
        menu = QWidget()
        menu.setFixedWidth(330)
        vm = QVBoxLayout(menu)
        vm.setContentsMargins(0, 0, 0, 0)
        vm.setSpacing(2)
        self.titulo = Titular("Ajustes")
        vm.addWidget(self.titulo)
        vm.addSpacing(18)
        self.items = {}
        for clave, texto, icono_nombre in SECCIONES:
            it = _ItemMenu(texto, icono_nombre)
            it.clicked.connect(lambda c=clave: self.ir_a(c))
            self.items[clave] = it
            vm.addWidget(it)
        vm.addStretch(1)
        self.menu = menu
        raiz.addWidget(menu)

        # ---------- contenido ----------
        self.scroll = SmoothScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        cont = QWidget()
        cont.setStyleSheet("background:transparent")
        self.scroll.setWidget(cont)
        raiz.addWidget(self.scroll, 1)
        v = QVBoxLayout(cont)
        v.setContentsMargins(0, 4, 28, 28)
        v.setSpacing(12)
        self.titulo_angosto = Titular("Ajustes")         # cuando el menú de secciones no cabe
        self.titulo_angosto.escalar(48)
        self.titulo_angosto.hide()
        v.addWidget(self.titulo_angosto)
        self.grupos = {}
        yield

        # Comprobantes
        self.l_carpeta = None
        b_abrir = PushButton(FIF.FOLDER, "Abrir")
        b_abrir.clicked.connect(self._abrir_carpeta)
        b_cambiar = PushButton("Cambiar…")
        b_cambiar.clicked.connect(self.cambiar_carpeta)
        f_carpeta = _fila_dato("carpeta", "Comprobantes", cfg["carpeta_salida"], b_abrir, b_cambiar)
        self.l_carpeta = f_carpeta.ayuda
        self.reserva = Monto()
        self.reserva.setValue(int(cfg.get("reserva_por_defecto", 600)))
        self.reserva.setFixedWidth(170)
        self.reserva.editingFinished.connect(self.guardar_reserva)
        self.calidad = Slider(Qt.Horizontal)
        self.calidad.setRange(60, motor.CALIDAD_MAX)
        self.calidad.setValue(min(int(cfg.get("calidad_jpg", motor.CALIDAD_POR_DEFECTO)), motor.CALIDAD_MAX))
        self.calidad.setFixedWidth(170)
        self.l_calidad = StrongBodyLabel(str(self.calidad.value()))
        self.l_calidad.setFixedWidth(30)
        self.calidad.valueChanged.connect(lambda n: self.l_calidad.setText(str(n)))
        self.calidad.sliderReleased.connect(self.guardar_calidad)
        self.abrir_carpeta = SwitchButton()
        self.abrir_carpeta.setOnText("")
        self.abrir_carpeta.setOffText("")
        self.abrir_carpeta.setChecked(bool(cfg.get("abrir_carpeta", True)))
        self.abrir_carpeta.checkedChanged.connect(self.cambiar_abrir_carpeta)
        self.tamano = ComboBox()
        for clave, texto in TAMANOS:
            self.tamano.addItem(texto, userData=clave)
        actual = cfg.get("tamano_comprobante", "normal")
        self.tamano.setCurrentIndex(next((i for i, (c, _) in enumerate(TAMANOS) if c == actual), 0))
        self.tamano.setFixedWidth(310)
        self.tamano.currentIndexChanged.connect(self.cambiar_tamano)
        self._grupo(v, "comprobantes", "Comprobantes", [
            f_carpeta,
            _fila("carpeta", "Abrir al terminar",
                  "Al generar un comprobante se abre su carpeta con el archivo marcado", self.abrir_carpeta),
            _fila("recibo", "Reserva", "Monto que se sugiere al crear un comprobante", self.reserva),
            _fila("galeria", "Tamaño",
                  "Normal: nítido en WhatsApp y al imprimir (A4 a 300 ppp), pesa cerca de 1 MB y se envía rápido. "
                  "Máximo: el doble de resolución, unos 2,5 MB", self.tamano),
            _fila("diamante", "Calidad", "Más alto = más nítido y más pesado (85 recomendado)",
                  self.calidad, self.l_calidad)])
        yield

        # Vista previa
        self.animaciones = SwitchButton()
        self.animaciones.setOnText("")          # sin «Sí/No»: tienen anchos distintos y desalineaban
        self.animaciones.setOffText("")
        self.animaciones.setChecked(bool(cfg.get("animaciones", True)))
        self.animaciones.checkedChanged.connect(self.cambiar_animaciones)
        self._grupo(v, "vista", "Movimiento", [   # (la vista previa en vivo está siempre encendida)
            _fila("chispa", "Animaciones",
                  "Los días que se abren y se cierran, y los montos que cuentan (apágalas si prefieres todo quieto)",
                  self.animaciones)])

        # Apariencia
        temas = QWidget()
        ht = QHBoxLayout(temas)
        ht.setContentsMargins(50, 4, 0, 4)
        ht.setSpacing(16)
        self.temas = {}
        for nombre, etiqueta in (("Claro", "Claro"), ("Oscuro", "Oscuro"), ("Automático (como el sistema)", "Sistema")):
            t = _Tema(nombre if nombre != "Automático (como el sistema)" else "Sistema", etiqueta)
            t.clicked.connect(lambda n=nombre: self.cambiar_tema(n))
            self.temas[nombre] = t
            ht.addWidget(t)
        ht.addStretch(1)
        self._grupo(v, "apariencia", "Apariencia", [
            _fila("ajustes", "Tema", "Elige cómo se ve la ventana"), temas], separar=False)
        self._marcar_tema(cfg.get("tema", "Claro"))
        yield

        # Cinema Reservas (sincronización con el programa de reservas)
        self.sw_reservas = SwitchButton()
        self.sw_reservas.setOnText("")
        self.sw_reservas.setOffText("")
        self.sw_reservas.setChecked(reservas.conectado_rapido())
        self.sw_reservas.checkedChanged.connect(self.cambiar_reservas)
        self.b_abrir_reservas = PushButton(FIF.LINK, "Abrir")
        self.b_abrir_reservas.clicked.connect(self._abrir_reservas)
        self.b_resync = PushButton(FIF.SYNC, "Pasar")
        self.b_resync.clicked.connect(self.resincronizar_reservas)
        f_estado = _fila_dato("personas", "Estado", "Revisando…", self.b_abrir_reservas)
        self.l_reservas = f_estado.ayuda
        self._grupo(v, "reservas", "Cinema Reservas", [
            _fila("calendario", "Conectar",
                  "Cada comprobante que generes se agrega solo a Cinema Reservas (con su imagen), y cada reserva "
                  "nueva de Cinema Reservas aparece aquí en la Agenda", self.sw_reservas),
            f_estado,
            _fila("recibo", "Pasar todo otra vez",
                  "Vuelve a pasar todos los clientes, pagos e imágenes en los dos sentidos (lo borrado en un solo "
                  "programa se vuelve a crear)", self.b_resync)])
        self._t_reservas = QTimer(self)
        self._t_reservas.timeout.connect(self._estado_reservas)
        self._hilo_resync = None
        self._datos_reservas = None     # (conectado, enlazados, total, visto) de la última lectura
        self._firma_reservas = None     # fecha/tamaño de historial.db en esa lectura
        self._vueltas = 0
        yield

        # Datos
        b_datos = PushButton(FIF.FOLDER, "Abrir")
        b_datos.clicked.connect(lambda: abrir(rutas.BASE_DATOS.parent))
        b_exportar = PushButton(FIF.SAVE, "Exportar…")
        b_exportar.clicked.connect(self.exportar_copia)
        self.b_respaldo_abrir = PushButton(FIF.FOLDER, "Abrir")
        self.b_respaldo_abrir.clicked.connect(lambda: abrir(respaldo.carpeta(self.cfg)))
        self.b_respaldo = PushButton("Elegir…")
        self.b_respaldo.clicked.connect(self.elegir_respaldo)
        self.b_respaldo_quitar = PushButton("Desactivar")
        self.b_respaldo_quitar.clicked.connect(self.quitar_respaldo)
        self.f_respaldo = _fila("carpeta", "Copias", "", self.b_respaldo_abrir, self.b_respaldo,
                                self.b_respaldo_quitar)
        self._poner_respaldo()
        self._grupo(v, "datos", "Datos", [
            self.f_respaldo,
            _fila_dato("personas", "Historial", str(rutas.BASE_DATOS), b_datos),
            _fila("carpeta", "Guardar una copia",
                  "Guarda una copia del historial (clientes y pagos) donde quieras", b_exportar)])

        donde = f"\n{rutas.CARPETA_APP}" if rutas.JUNTO or rutas.PORTABLE else ""
        pie = CaptionLabel(f"Comprobantes {rutas.VERSION}{donde}")
        pie.setToolTip(f"{CTRL}N nuevo · {CTRL}Enter generar · {CTRL}V pegar la captura · {CTRL}F buscar")
        pie.setAlignment(Qt.AlignCenter)
        v.addSpacing(6)
        v.addWidget(pie)
        v.addStretch(1)

        self.scroll.verticalScrollBar().valueChanged.connect(self._seguir_scroll)
        self.items["comprobantes"].poner(True)

    # ---------- armado ----------
    def _grupo(self, v, clave, titulo, filas, separar=True):
        t = StrongBodyLabel(titulo)
        f = t.font()
        f.setPixelSize(15)
        t.setFont(f)
        v.addSpacing(6)
        v.addWidget(t)
        card = Tarjeta()
        c = QVBoxLayout(card)
        c.setContentsMargins(18, 12, 18, 12)
        c.setSpacing(8)
        for i, fila in enumerate(filas):
            if i and separar:
                c.addWidget(Separador())
            c.addWidget(fila)
        v.addWidget(card)
        self.grupos[clave] = t

    def ir_a(self, clave):
        destino = self.grupos[clave].y() - 6
        self.scroll.verticalScrollBar().setValue(max(destino, 0))
        for c, it in self.items.items():
            it.poner(c == clave)

    def _seguir_scroll(self, valor):
        barra = self.scroll.verticalScrollBar()
        actual = next(iter(self.grupos))
        for clave, w in self.grupos.items():
            if w.y() - 40 <= valor:
                actual = clave
        if valor >= barra.maximum() - 4:
            actual = list(self.grupos)[-1]
        for c, it in self.items.items():
            it.poner(c == actual)

    def _ajustar_ancho(self):
        self.menu.setVisible(self.width() >= 960)
        self.titulo_angosto.setVisible(self.width() < 960)
        k = escala(self)
        m = max(26, round(64 * k * min(1.4, max(1.0, self.width() / self.height() / 1.7778))))
        self.titulo.escalar(min(78, max(48, 96 * k)))
        self.lay_raiz.setContentsMargins(m, 48 + round(16 * k), 0, 0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), estilo.c("fondo"))
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.armada:
            self._ajustar_ancho()

    def showEvent(self, e):
        while self.armar_un_paso():     # lo que falte de la página, de una vez
            pass
        super().showEvent(e)
        # el tema marcado es el que se ve (si no hay preferencia guardada, el activo)
        from qfluentwidgets import isDarkTheme
        tema = self.cfg.get("tema") or ("Oscuro" if isDarkTheme() else "Claro")
        self._marcar_tema(tema)
        QTimer.singleShot(0, lambda: self.isVisible() and self._estado_reservas())   # después de pintarse
        self._t_reservas.start(3000)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.armada:
            self._t_reservas.stop()
        registro.soltar()               # mientras no se ve, historial.db no queda abierto

    # ---------- Cinema Reservas ----------
    def _estado_reservas(self, forzar=False):
        """El estado de la conexión (cada 3 s mientras se ve). La base se lee solo si cambió el archivo (o cada
        30 s, por si acaso); si no, se reusa lo leído y solo se actualiza el «revisó hace N s». Si Cinema
        Reservas tiene la base ocupada, se deja el estado como estaba hasta la próxima vuelta."""
        self._vueltas += 1
        fa = registro.firma_archivo()
        if forzar or self._datos_reservas is None or fa != self._firma_reservas or self._vueltas % 10 == 0:
            try:
                self._datos_reservas = _leer_reservas()
                self._firma_reservas = fa
            except sqlite3.OperationalError as e:
                if self._datos_reservas is None or "locked" not in str(e):
                    self.l_reservas.setText(f"No se pudo leer el historial: {e}")
                return
            except Exception as e:
                self.l_reservas.setText(f"No se pudo leer el historial: {e}")
                return
        si, n, total, visto = self._datos_reservas
        self.sw_reservas.blockSignals(True)
        self.sw_reservas.setChecked(si)
        self.sw_reservas.blockSignals(False)
        abierto = visto is not None and (datetime.now() - visto).total_seconds() < reservas.VIVO_SEG
        programa = reservas.ruta_programa()
        if not si:
            txt = "Desconectado: los comprobantes no se pasan a Cinema Reservas"
        elif abierto:
            seg = max(int((datetime.now() - visto).total_seconds()), 0)
            cuando = f"revisó hace {seg} s" if seg < 90 else f"revisó a las {visto:%H:%M}"
            txt = f"● Cinema Reservas abierto y conectado · {n} de {total} clientes enlazados · {cuando}"
        elif visto:
            txt = (f"Cinema Reservas está cerrado (última vez {visto:%d/%m %H:%M}). Al abrirlo se pasa todo lo "
                   f"pendiente · {n} de {total} clientes enlazados")
        elif programa:
            txt = "Abre Cinema Reservas una vez para enlazar los clientes"
        else:
            txt = "Cinema Reservas no está instalado en este equipo"
        if self.l_reservas.text() != txt:
            self.l_reservas.setText(txt)
        self.b_abrir_reservas.setVisible(not abierto and programa is not None)
        self.b_resync.setEnabled(si and self._hilo_resync is None)

    def cambiar_reservas(self, si):
        try:
            reservas.poner_conectado(si)
        except Exception as e:
            aviso(self, "error", "Cinema Reservas", f"No se pudo guardar: {e}", 6000)
            return
        aviso(self, "success" if si else "info", "Conectado" if si else "Desconectado")
        self._estado_reservas(forzar=True)

    def _abrir_reservas(self):
        if reservas.abrir_programa():
            aviso(self, "info", "Abriendo Cinema Reservas")
        else:
            aviso(self, "warning", "No está instalado aquí")

    def resincronizar_reservas(self):
        if not reservas.reservas_abierto():
            aviso(self, "warning", "Abre Cinema Reservas primero")
            return
        self.b_resync.setEnabled(False)
        self.l_reservas.setText("Resincronizando todo…")
        self._hilo_resync = _HiloResync(self)
        self._hilo_resync.listo.connect(self._resync_listo)
        self._hilo_resync.fallo.connect(self._resync_fallo)
        self._hilo_resync.finished.connect(self._resync_fin)
        self._hilo_resync.start()

    def _resync_listo(self, r):
        aviso(self, "success", f"Listo: {r.get('hechos', 0)} cambios")

    def _resync_fallo(self, e):
        aviso(self, "error", "No se pudo pasar", str(e), 8000)

    def _resync_fin(self):
        self._hilo_resync = None
        self._estado_reservas(forzar=True)

    # ---------- acciones ----------
    def _abrir_carpeta(self):
        carpeta = Path(self.cfg["carpeta_salida"])
        carpeta.mkdir(parents=True, exist_ok=True)
        abrir(carpeta)

    def cambiar_carpeta(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta para los comprobantes",
                                                   self.cfg["carpeta_salida"])
        if carpeta:
            self.cfg["carpeta_salida"] = carpeta
            motor.guardar_preferencia("carpeta_salida", carpeta)
            self.l_carpeta.setText(carpeta)

    def guardar_reserva(self):
        self.cfg["reserva_por_defecto"] = self.reserva.value()
        motor.guardar_preferencia("reserva_por_defecto", self.reserva.value())
        self.reserva_cambiada.emit()

    def guardar_calidad(self):
        self.cfg["calidad_jpg"] = self.calidad.value()
        motor.guardar_preferencia("calidad_jpg", self.calidad.value())

    def cambiar_tamano(self, i):
        clave = TAMANOS[i][0]
        self.cfg["tamano_comprobante"] = clave
        motor.guardar_preferencia("tamano_comprobante", clave)

    # ---- respaldo automático ----
    def _poner_respaldo(self):
        c = respaldo.carpeta(self.cfg)
        if c:
            self.f_respaldo.ayuda.setText(str(c))
            self.f_respaldo.setToolTip("Está en el mismo disco que el programa. En otro, quedas a salvo si este falla"
                                       if rutas.COPIAS and c == rutas.COPIAS else "")
        else:
            self.f_respaldo.ayuda.setText("Desactivado")
        self.f_respaldo.ayuda.setHidden(False)     # la fila nace sin ayuda (oculta): sin esto nunca se veía
        self.b_respaldo_abrir.setVisible(bool(c))
        self.b_respaldo_quitar.setVisible(bool(c))
        self.b_respaldo.setText("Cambiar…" if c else "Elegir…")

    def elegir_respaldo(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta para el respaldo automático",
                                                   self.cfg.get("carpeta_respaldo") or str(Path.home()))
        if not carpeta:
            return
        self.cfg["carpeta_respaldo"] = carpeta
        motor.guardar_preferencia("carpeta_respaldo", carpeta)
        self._poner_respaldo()
        n, error = respaldo.todo(self.cfg, self.cfg["carpeta_salida"])     # lo que ya existe, de una vez
        if error:
            aviso(self, "error", "Respaldo", error, 9000)
        else:
            aviso(self, "success", f"{n} comprobantes copiados")

    def quitar_respaldo(self):
        self.cfg["carpeta_respaldo"] = ""
        motor.guardar_preferencia("carpeta_respaldo", "")
        self._poner_respaldo()
        aviso(self, "info", "Copias apagadas")

    def cambiar_abrir_carpeta(self, si):
        self.cfg["abrir_carpeta"] = si
        motor.guardar_preferencia("abrir_carpeta", si)

    def cambiar_animaciones(self, si):
        estilo.ANIMAR = si
        self.cfg["animaciones"] = si
        motor.guardar_preferencia("animaciones", si)

    def _marcar_tema(self, nombre):
        for n, t in self.temas.items():
            t.poner(n == nombre)

    def cambiar_tema(self, nombre):
        self.cfg["tema"] = nombre
        motor.guardar_preferencia("tema", nombre)
        aplicar_tema(nombre)
        self._marcar_tema(nombre)
        QTimer.singleShot(0, lambda: self.window().update())

    def exportar_copia(self):
        sugerido = str((rutas.COPIAS or Path.home()) / f"Clientes Cinema Productions {date.today():%Y-%m-%d}.db")
        destino, _ = QFileDialog.getSaveFileName(self, "Guardar copia del historial", sugerido,
                                                 "Base de datos (*.db)")
        if not destino:
            return
        try:
            respaldo.copiar_base(destino)
            aviso(self, "success", "Copia guardada")
        except (OSError, sqlite3.Error) as e:
            aviso(self, "error", "No se pudo guardar la copia", str(e), 8000)
