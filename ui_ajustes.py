"""Pantalla «Ajustes»: un tablero de cuadros de color, como los días de la agenda. Cada ajuste es un dibujo que se mueve y
enseña cómo está, con una o dos palabras; la explicación sale al señalarlo."""
import math
import sqlite3
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QFileDialog, QWidget
from qfluentwidgets import SmoothScrollArea, Theme, isDarkTheme, setTheme

import estilo
import globos
import motor
import registro
import reservas
import respaldo
import rutas
from controles import Deslizador, Interruptor, Opciones, Trio
from dibujos import dibujar
from frase import HuecoMonto
from piezas import Boton
from vuelo import Bloque
from ui_agenda import escala
from ui_comun import CTRL, abrir, aviso, en_otro_hilo
from ui_paquetes import Titular
from vida import Vida, gesto

AUTOMATICO = "Automático (como el sistema)"
TEMAS = {"Oscuro": Theme.DARK, "Claro": Theme.LIGHT, AUTOMATICO: Theme.AUTO}
TAMANOS = [("normal", "Normal", "2480 × 3508: nítido en WhatsApp y al imprimir. Pesa cerca de 1 MB"),
           ("maximo", "Máximo", "4960 × 7016: el doble de resolución. Pesa unos 2,5 MB")]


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


def _corto(carpeta):
    """El nombre de una carpeta sin toda su ruta (la ruta sale al señalarla)."""
    c = Path(carpeta)
    return c.name or str(c)


def _mismo_disco(a, b):
    return bool(Path(a).drive) and Path(a).drive.lower() == Path(b).drive.lower()


class _Cuadro(QWidget):
    """Un ajuste: su color, su nombre, su dibujo y cómo está (valor y, chiquito, nota). Adentro van sus controles, que
    acomodar(cuadro, w, h, k) pone en su sitio. Si se puede tocar entero, avisa con «clicked»."""
    clicked = Signal()

    def __init__(self, titulo, color, dibujo=None, ayuda="", acomodar=None, tocable=False, vive=False, **datos):
        super().__init__()
        self.titulo, self.color, self.dibujo, self.datos = titulo, color, dibujo, datos
        self.valor = self.nota = self._salia = ""
        self._cambia = 1.0                      # la palabra nueva entrando: 0 abajo, 1 en su sitio
        self.sello = False                      # la nota va sobre mango: algo que conviene mirar
        self.acomodar, self.tocable, self.vive = acomodar, tocable, vive
        self.k, self.t, self.v, self._luz = 1.0, 1.0, 0.0, 0.0      # (_luz: se aclara al señalarlo)
        self.donde = QRectF()                   # el dibujo
        self.base = 0.0                         # la línea donde se escribe el valor
        self.ancho = 0.0                        # hasta dónde puede llegar
        self._abajo, self._reloj = False, None
        globos.ayuda(self, ayuda)
        self.setAccessibleName(titulo)
        if tocable:
            self.setCursor(Qt.PointingHandCursor)

    def poner(self, valor=None, nota=None, sello=None, **datos):
        antes = (self.valor, self.nota, self.sello, dict(self.datos))
        if valor is not None and valor != self.valor and self.valor and self.isVisible():     # la palabra nueva empuja a la anterior
            self._salia = self.valor

            def paso(t):
                self._cambia = t
                self.update()
            estilo.animar(self, "_ani_valor", 0.0, 1.0, 380, paso, QEasingCurve.OutCubic)
        self.valor = self.valor if valor is None else valor
        self.nota = self.nota if nota is None else nota
        self.sello = self.sello if sello is None else sello
        self.datos.update(datos)
        if antes != (self.valor, self.nota, self.sello, self.datos):
            self.update()

    def mover(self, dato, fin, ms=560):
        """Lleva un dato del dibujo hasta otro valor (abrirse, juntarse…)."""
        def paso(x):
            self.datos[dato] = x
            self._mover_dibujo()
        estilo.animar(self, "_ani_" + dato, self.datos.get(dato, 0.0), float(fin), ms if self.isVisible() else 0, paso)

    def saltar(self, espera=0, ms=620):
        def paso(x):
            self.t = max(0.0, x)
            self._mover_dibujo()
        estilo.animar(self, "_ani_t", -espera / ms, 1.0, ms + espera, paso, QEasingCurve.Linear)

    def dar_vida(self, si, ms=0):
        """El dibujo se mueve (la pelota bota, el punto viaja) mientras se señala, o un rato (ms)."""
        if self._reloj is not None:
            self._reloj.stop()
            self._reloj.deleteLater()
            self._reloj = None
        if not (si and self.vive and estilo.ANIMAR and self.isVisible()):
            return
        reloj = self._reloj = QTimer(self)
        reloj.setTimerType(Qt.PreciseTimer)

        def paso():
            self.datos["fase"] = (self.datos.get("fase", 0.0) + 16 / 1900) % 1.0
            self.update(self.donde.adjusted(-30, -30, 30, 30).toAlignedRect())
        reloj.timeout.connect(paso)
        reloj.start(16)
        if ms:
            QTimer.singleShot(ms, reloj, lambda: self._reloj is reloj and not self.underMouse() and self.dar_vida(False))

    def _mover_dibujo(self):
        """Solo se vuelve a pintar donde está el dibujo (la hoja de «Carpeta» cae desde más arriba)."""
        m = self.donde.width() * 0.16
        self.update(self.donde.adjusted(-m, -3.2 * m, m, m).toAlignedRect())

    def _paso_v(self, x):
        self.v = x
        self._mover_dibujo()

    def _senalar(self, si, ms):
        """Se aclara y su dibujo se mueve. Cada cosa con su animación: el gesto usa la del dibujo y, si llegaba mientras se iba el
        mouse, el cuadro se quedaba aclarado."""
        def luz(x):
            self._luz = x
            self.update()
        estilo.animar(self, "_ani_v", self.v, si, ms, self._paso_v)
        estilo.animar(self, "_ani_luz", self._luz, si, ms, luz)

    def gesto(self):
        """Su dibujo se mueve un momento (y si está vivo, da una vuelta)."""
        if self.underMouse():
            return
        for w in self.controles:
            if hasattr(w, "gesto"):
                w.gesto()
        gesto(self, "_ani_v", self._paso_v, 1100)
        if self.datos.get("on", 1.0) > 0.5:
            self.dar_vida(True, 1900)

    def enterEvent(self, e):
        self._senalar(1.0, 260)
        self.dar_vida(True)

    def leaveEvent(self, e):
        self._senalar(0.0, 300)
        self.dar_vida(False)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.dar_vida(False)

    def mousePressEvent(self, e):
        self._abajo = self.tocable and e.button() == Qt.LeftButton
        self.setFocus()
        self.update()

    def mouseReleaseEvent(self, e):
        toca = self._abajo and self.rect().contains(e.position().toPoint())
        self._abajo = False
        self.update()
        if toca:
            self.clicked.emit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        k = self.k = self.comun or self.medida(w, h)
        lado = 148 * k
        self.donde = QRectF(w - 30 * k - lado, h - 26 * k - lado, lado, lado)
        self.base, self.ancho = h - 34 * k, w - 60 * k
        if self.acomodar is not None:
            self.acomodar(self, w, h, k)

    comun = 0.0                                 # el tamaño de letras y botones, el mismo en todos los cuadros

    @staticmethod
    def medida(w, h):
        return min(1.45, max(0.56, min(w / 480, h / 330)))

    def fondo(self):
        """(el azul noche se perdería en el fondo oscuro)"""
        return estilo.c("sup3") if self.color == estilo.TINTA and isDarkTheme() else QColor(self.color)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k, blanco, color = self.k, QColor("white"), self.fondo()
        r = QRectF(self.rect())
        if self._abajo:
            r.adjust(3, 3, -3, -3)
        p.setPen(Qt.NoPen)
        p.setBrush(estilo.mezclar(color, "white", 0.05 * self._luz if self.tocable else 0))
        p.drawRoundedRect(r, 28 * k, 28 * k)
        if self.dibujo:
            dibujar(p, self.dibujo, self.donde, blanco, self.t, self.v, **self.datos)
        if self._cambia < 1:
            self._escrito(p)
        else:                                # lo escrito no cambia mientras su dibujo se mueve: se guarda ya dibujado
            dpr = self.devicePixelRatioF()
            clave = (self.titulo, self.valor, self.nota, self.sello, self.width(), self.height(), self.ancho, dpr)
            if self._letras_clave != clave:
                pm = QPixmap(math.ceil(self.width() * dpr), math.ceil(self.height() * dpr))
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.transparent)
                q = QPainter(pm)
                q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
                self._escrito(q)
                q.end()
                self._letras, self._letras_clave = pm, clave
            estilo.calcar(p, 0, 0, self._letras)
        p.end()

    _letras = _letras_clave = None

    def _escrito(self, p):
        """Su nombre y, abajo, cómo está."""
        k, blanco = self.k, QColor("white")
        x = 30 * k
        p.setPen(blanco)
        p.setFont(estilo.letra(estilo.que_quepa(self.titulo, 34 * k, self.width() - 60 * k, 500), 500))
        p.drawText(QPointF(x, 58 * k), self.titulo)
        if self.valor:
            px = estilo.que_quepa(self.valor, 46 * k, self.ancho, 600, minimo=26 * k)
            f = estilo.letra(px, 600)
            p.setFont(f)
            if self._cambia < 1:
                p.save()
                p.setClipRect(QRectF(0, self.base - px, self.width(), px * 1.32))
                p.drawText(QPointF(x, self.base - px * 1.3 * self._cambia), QFontMetricsF(f).elidedText(self._salia, Qt.ElideMiddle, self.ancho))
                p.drawText(QPointF(x, self.base + px * 1.3 * (1 - self._cambia)), QFontMetricsF(f).elidedText(self.valor, Qt.ElideMiddle, self.ancho))
                p.restore()
            else:
                p.drawText(QPointF(x, self.base), QFontMetricsF(f).elidedText(self.valor, Qt.ElideMiddle, self.ancho))
            if self.nota:
                f = estilo.chica(max(11, 18 * k), 600 if self.sello else 500)
                m = QFontMetricsF(f)
                y = self.base - max(px, 26 * k) - 6 * k
                p.setFont(f)
                if self.sello:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(estilo.MANGO))
                    caja = QRectF(x, y - m.ascent() - 3 * k, m.horizontalAdvance(self.nota) + 22 * k, m.height() + 6 * k)
                    p.drawRoundedRect(caja, caja.height() / 2, caja.height() / 2)
                    p.setPen(QColor(estilo.TINTA))
                    p.drawText(QPointF(x + 11 * k, y), self.nota)
                else:
                    p.setPen(estilo.alfa(blanco, 215))
                    p.drawText(QPointF(x, y), self.nota)


class AjustesInterface(QWidget):
    reserva_cambiada = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setObjectName("ajustes")
        self.cfg = cfg
        # Se arma de a poco con el programa quieto (lo pide app.Ventana._armar_paginas) o, lo que falte, al entrar:
        # así el programa abre antes (como «Paquetes»)
        self.armada = False
        self._pasos = None              # el armado en curso (ver armar_un_paso)
        self._armando = False
        self.vida = Vida(self, lambda: [c.gesto for c in getattr(self, "cuadros", [])], 1900)

    def armar_un_paso(self):
        """Arma un pedazo corto de la página (unos cuadros). True si falta más."""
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
            self._acomodar()
            return False
        finally:
            self._armando = False

    # ---------- los cuadros ----------
    def _armar_por_pasos(self):
        cfg = self.cfg
        self.titulo = Titular("Ajustes", self)
        self.scroll = SmoothScrollArea(self)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        self.tablero = QWidget()
        self.tablero.setStyleSheet("background:transparent")
        self.scroll.setWidget(self.tablero)
        self.b_version = Boton(rutas.VERSION, "suave", 15, sobre_color=False, parent=self)
        globos.ayuda(self.b_version, f"{rutas.CARPETA_APP}\n\n{CTRL}N nuevo · {CTRL}Enter generar · {CTRL}V pegar la captura"
                                  f" · {CTRL}F buscar")
        self.b_version.clicked.connect(lambda: abrir(rutas.BASE_DATOS.parent))
        yield

        # la reserva que se sugiere
        self.reserva = HuecoMonto()
        self.reserva.aire = 0.05
        self.reserva.poner_color(estilo.BODA)
        self.reserva.setValue(int(cfg.get("reserva_por_defecto", 600)))
        self.reserva.editingFinished.connect(self.guardar_reserva)
        self.reserva.avanzar.connect(lambda: self.c_reserva.setFocus())
        self.reserva.cambio_ancho.connect(lambda: self._medir_reserva())
        self.c_reserva = self._cuadro("Reserva", estilo.BODA, "pago", "Lo que se sugiere al crear un comprobante",
                                      self._con_reserva, [self.reserva], tocable=True, f=0.28)
        self.c_reserva.clicked.connect(lambda: (self.reserva.setFocus(), self.reserva.seleccionar()))

        # dónde se guardan
        self.b_cambiar = self._boton("Cambiar", "lapiz", self.cambiar_carpeta)
        self.c_carpeta = self._cuadro("Carpeta", estilo.XV, "guardar", "", self._con_botones, [self.b_cambiar], tocable=True)
        self.c_carpeta.clicked.connect(self._abrir_carpeta)
        self._poner_carpeta()
        yield

        # qué tan nítidos
        self.calidad = Deslizador("Calidad", 60, motor.CALIDAD_MAX, int(cfg.get("calidad_jpg", motor.CALIDAD_POR_DEFECTO)))
        self.calidad.cambia.connect(self._ver_calidad)
        self.calidad.soltado.connect(self.guardar_calidad)
        self.tamano = Opciones("Tamaño", TAMANOS, cfg.get("tamano_comprobante", "normal"), estilo.OTRO)
        self.tamano.elegida.connect(self.cambiar_tamano)
        self.c_calidad = self._cuadro("Calidad", estilo.OTRO, "nitida", "Más alta: más nítido y más pesado (85 recomendado)",
                                      self._con_calidad, [self.calidad, self.tamano])
        self._ver_calidad(self.calidad.value())

        # abrir la carpeta al terminar
        si = bool(cfg.get("abrir_carpeta", True))
        self.abrir_carpeta = Interruptor("Abrir al terminar", si)
        self.abrir_carpeta.toggled.connect(self.cambiar_abrir_carpeta)
        self.c_abrir = self._cuadro("Abrir al terminar", estilo.BODA, "terminar",
                                    "Al generar un comprobante se abre su carpeta, con el archivo marcado",
                                    self._con_interruptor, [self.abrir_carpeta], tocable=True, on=float(si))
        self.c_abrir.clicked.connect(self.abrir_carpeta.toggle)
        yield

        # el tema
        self.temas = Trio("Tema", [("Claro", "sol", "Claro"), ("Oscuro", "luna", "Oscuro"),
                                   (AUTOMATICO, "mitad", "Como el sistema")], cfg.get("tema", "Claro"), dibujar)
        self.temas.elegido.connect(self.cambiar_tema)
        self.c_tema = self._cuadro("Tema", estilo.TINTA, None, "", self._con_tema, [self.temas])

        # las animaciones
        si = bool(cfg.get("animaciones", True))
        self.animaciones = Interruptor("Movimiento", si)
        self.animaciones.toggled.connect(self.cambiar_animaciones)
        self.c_mover = self._cuadro("Movimiento", estilo.OTRO, "pelota", "Apágalo si prefieres todo quieto",
                                    self._con_interruptor, [self.animaciones], tocable=True, vive=True, on=float(si), fase=0.62)
        self.c_mover.clicked.connect(self.animaciones.toggle)
        yield

        # Cinema Reservas
        si = reservas.conectado_rapido()
        self.sw_reservas = Interruptor("Conectar con Cinema Reservas", si)
        globos.ayuda(self.sw_reservas, "Cada comprobante pasa solo a Cinema Reservas, y cada reserva nueva aparece en la Agenda")
        self.sw_reservas.toggled.connect(self.cambiar_reservas)
        self.b_abrir_reservas = self._boton("Abrir Cinema Reservas", "ojo", self._abrir_reservas)
        self.b_resync = self._boton("Pasar todo otra vez", "pasar", self.resincronizar_reservas)
        self.c_reservas = self._cuadro("Cinema Reservas", estilo.BODA, "enlace", "", self._con_reservas,
                                       [self.sw_reservas, self.b_abrir_reservas, self.b_resync], vive=True, on=float(si), fase=0.25)
        self._t_reservas = QTimer(self)
        self._t_reservas.timeout.connect(self._estado_reservas)
        self._hilo_resync = None
        self._datos_reservas = None     # (conectado, enlazados, total, visto) de la última lectura
        self._firma_reservas = None     # fecha/tamaño de historial.db en esa lectura
        self._vueltas = 0
        yield

        # las copias
        self.b_respaldo = self._boton("Elegir carpeta", "lapiz", self.elegir_respaldo)
        self.b_exportar = self._boton("Guardar una copia aparte", "copiar", self.exportar_copia)
        self.b_respaldo_quitar = self._boton("Apagar las copias", "x", self.quitar_respaldo)
        self.c_copias = self._cuadro("Copias", estilo.XV, "copias", "", self._con_botones,
                                     [self.b_respaldo, self.b_exportar, self.b_respaldo_quitar], tocable=True, on=1.0)
        self.c_copias.clicked.connect(lambda: abrir(respaldo.carpeta(self.cfg)) if respaldo.carpeta(self.cfg)
                                      else self.elegir_respaldo())
        self._poner_respaldo()

    def _cuadro(self, titulo, color, dibujo, ayuda, acomodar, controles, **mas):
        c = _Cuadro(titulo, color, dibujo, ayuda, acomodar, **mas)
        c.setParent(self.tablero)
        c.controles = controles
        for w in controles:
            w.setParent(c)
            w.show()
        c.show()
        return c

    @staticmethod
    def _boton(nombre, dibujo, hacer):
        b = Boton(nombre, "suave", 22, dibujo=dibujo)
        b.clicked.connect(hacer)
        return b

    # ---------- dónde va cada cosa ----------
    @staticmethod
    def _con_botones(c, w, h, k):
        """El valor abajo y sus botones redondos arriba a la derecha."""
        c.ancho = c.donde.left() - 48 * k
        x = w - 24 * k
        for b in reversed([b for b in c.controles if not b.isHidden()]):
            b.escalar(max(14, round(25 * k)))
            x -= b.width()
            b.move(round(x), round(46 * k - b.height() / 2))             # a la altura del nombre
            x -= 8 * k

    @staticmethod
    def _con_interruptor(c, w, h, k):
        s = c.controles[0]
        s.escalar(k)
        lado = min(190 * k, h - 100 * k)
        c.donde = QRectF((w - lado) / 2, h - lado - 14 * k, lado, lado)
        if QFontMetricsF(estilo.letra(34 * k, 500)).horizontalAdvance(c.titulo) + 60 * k + s.width() + 20 * k > w:
            s.move(round(30 * k), round(h - s.height() - 30 * k))        # el nombre es largo: el interruptor, abajo
            c.donde.moveRight(w - 22 * k)
        else:
            s.move(round(w - 28 * k - s.width()), round(46 * k - s.height() / 2))

    @staticmethod
    def _con_reservas(c, w, h, k):
        s, *botones = c.controles
        s.escalar(k)
        s.move(round(w - 28 * k - s.width()), round(46 * k - s.height() / 2))
        c.donde = QRectF(w - 214 * k, h - 196 * k, 184 * k, 184 * k)
        c.ancho = c.donde.left() - 44 * k
        x = 30 * k
        for b in [b for b in botones if not b.isHidden()]:
            b.escalar(max(14, round(25 * k)))
            b.move(round(x), round(84 * k))
            x += b.width() + 8 * k

    def _con_reserva(self, c, w, h, k):
        self._medir_reserva()

    def _medir_reserva(self):
        c = getattr(self, "c_reserva", None)
        if c is None:
            return
        k, r = c.k, self.reserva
        r.escalar(max(26, round(92 * k)))
        alto = math.ceil(QFontMetricsF(estilo.letra(r.px)).height() * 1.02)
        r.setGeometry(round(26 * k), round(c.height() - alto - 18 * k), min(r.medida(), round(c.width() - 44 * k)), alto)
        lado = min(148 * k, c.height() - alto - 40 * k)
        c.donde = QRectF(c.width() - 28 * k - lado, 26 * k, lado, lado)
        c.update()

    def _con_calidad(self, c, w, h, k):
        self.calidad.setGeometry(round(30 * k), round(h - 74 * k), round(w - 60 * k), round(46 * k))
        self.tamano.escalar(max(11, round(19 * k)))
        self.tamano.move(round(30 * k), round(h - 82 * k - self.tamano.height() - 14 * k))
        lado = min(168 * k, h - 100 * k)
        c.donde = QRectF(w - 28 * k - lado, 16 * k, lado, lado)

    def _con_tema(self, c, w, h, k):
        alto = min(h - 100 * k, (w - 60 * k) / 3.6, 170 * k)
        self.temas.setGeometry(round(30 * k), round(h - alto - 34 * k), round(alto * 3.6) + 2, round(alto))

    def _acomodar(self):
        """Dos filas en la ventana ancha; de dos en dos (y se desliza) en la angosta."""
        w, h = self.width(), self.height()
        k = escala(self)
        m = max(26, round(64 * k * min(1.4, max(1.0, w / h / 1.7778))))
        px = max(40, 118 * k)
        arriba = 48 + round(16 * k)
        self.titulo.escalar(px)
        self.titulo.setGeometry(m, arriba, round(w * 0.6), self.titulo.height())
        self.b_version.escalar(max(12, round(20 * k)))
        self.b_version.move(w - m - self.b_version.width(), round(arriba + self.titulo.height() * 0.5 - self.b_version.height() / 2 + 6 * k))
        y = estilo.cuadrar(self, arriba + self.titulo.height() + 22 * k)
        self.scroll.setGeometry(0, y, w, h - y)
        ancho, alto, sep = w - 2 * m, h - y - round(40 * k), max(10, round(20 * k))
        filas = [[(self.c_reserva, 1.0), (self.c_carpeta, 1.2), (self.c_calidad, 1.2), (self.c_abrir, 1.0)],
                 [(self.c_tema, 1.2), (self.c_mover, 0.9), (self.c_reservas, 1.25), (self.c_copias, 1.05)]]
        if w < 1100:
            filas = [f[i:i + 2] for f in filas for i in (0, 2)]
        alto_fila = max((alto - sep * (len(filas) - 1)) / len(filas), 205 if w < 1100 else 220)
        comun = _Cuadro.medida((ancho - sep * (len(filas[0]) - 1)) / len(filas[0]), alto_fila)
        for i, fila in enumerate(filas):
            x, libre, suma = m, ancho - sep * (len(fila) - 1), sum(f for _, f in fila)
            for c, f in fila:
                c.comun = comun
                x0, x1, y0, y1 = (estilo.cuadrar(self, z) for z in (x, x + libre * f / suma, i * (alto_fila + sep), i * (alto_fila + sep) + alto_fila))
                c.setGeometry(x0, y0, x1 - x0, y1 - y0)
                x += libre * f / suma + sep
        self.cuadros = [c for fila in filas for c, _ in fila]
        self.tablero.resize(w, round(len(filas) * alto_fila + (len(filas) - 1) * sep + 40 * k))

    # ---------- entrar y salir ----------
    def bloques(self):
        """Los cuadros que se ven (ver ui_agenda.AgendaInterface.bloques)."""
        vista, salen = QRectF(self.scroll.geometry()), []
        for c in self.cuadros:
            r = QRectF(c.rect()).translated(QPointF(c.mapTo(self, QPoint(0, 0)))).intersected(vista)
            if r.height() > 12:
                salen.append(Bloque(r, c.fondo(), min(28 * c.k, r.height() / 2)))
        return salen

    def preparar(self, con_bloques=False):
        """Antes de llegar: sin sus dibujos, que saltan uno tras otro al entrar."""
        while self.armar_un_paso():     # lo que falte de la página, de una vez
            pass
        for c in self.cuadros:
            c.t = 0.0

    def entrar(self):
        for i, c in enumerate(self.cuadros):
            c.saltar(i * 45)
        if self.animaciones.isChecked():
            self.c_mover.dar_vida(True, 2400)

    def paintEvent(self, e):
        p = QPainter(self)
        estilo.llenar(p, e.rect(), estilo.c("fondo"))
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.armada:
            self._acomodar()

    def showEvent(self, e):
        while self.armar_un_paso():     # lo que falte de la página, de una vez
            pass
        super().showEvent(e)
        # el tema marcado es el que se ve (si no hay preferencia guardada, el activo)
        self.temas.poner(self.cfg.get("tema") or ("Oscuro" if isDarkTheme() else "Claro"), animar=False)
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
                    self._decir_reservas("Ocupado", "", f"No se pudo leer el historial: {e}")
                return
            except Exception as e:
                self._decir_reservas("Ocupado", "", f"No se pudo leer el historial: {e}")
                return
        si, n, total, visto = self._datos_reservas
        self.sw_reservas.poner(si)
        abierto = visto is not None and (datetime.now() - visto).total_seconds() < reservas.VIVO_SEG
        programa = reservas.ruta_programa()
        nota = f"{n} de {total} enlazados" if si and n else ""
        if not si:
            valor, txt = "Separados", "Los comprobantes no se pasan a Cinema Reservas"
        elif abierto:
            valor, txt = "Unidos", f"Cinema Reservas está abierto (revisó a las {visto:%H:%M})"
        elif visto:
            valor, txt = "En espera", f"Al abrir Cinema Reservas se pasa lo pendiente (última vez {visto:%d/%m %H:%M})"
        elif programa:
            valor, txt = "Por unir", "Abre Cinema Reservas una vez para enlazar los clientes"
        else:
            valor, txt = "No está aquí", "Cinema Reservas no está instalado en este equipo"
        if self._hilo_resync is None:
            self._decir_reservas(valor, nota, txt)
        if si != (self.c_reservas.datos["on"] > 0.5):
            self.c_reservas.mover("on", si)
        if self.b_abrir_reservas.isHidden() != (abierto or programa is None):
            self.b_abrir_reservas.setVisible(not abierto and programa is not None)
            self.b_abrir_reservas.asomar()
            self._con_reservas(self.c_reservas, self.c_reservas.width(), self.c_reservas.height(), self.c_reservas.k)
        self.b_resync.setEnabled(si and self._hilo_resync is None)

    def _decir_reservas(self, valor, nota="", ayuda=""):
        self.c_reservas.poner(valor=valor, nota=nota)
        globos.ayuda(self.c_reservas, ayuda)

    def cambiar_reservas(self, si):
        try:
            reservas.poner_conectado(si)
        except Exception as e:
            aviso(self, "error", "Cinema Reservas", f"No se pudo guardar: {e}", 6000)
            return
        self._estado_reservas(forzar=True)

    def _abrir_reservas(self):
        if reservas.abrir_programa():
            self.b_abrir_reservas.palomear()
        else:
            aviso(self, "warning", "No está instalado aquí")

    def resincronizar_reservas(self):
        if not reservas.reservas_abierto():
            aviso(self, "warning", "Abre Cinema Reservas primero")
            return
        self.b_resync.setEnabled(False)
        self._decir_reservas("Pasando…", "", "Se vuelven a pasar los clientes, los pagos y las imágenes, en los dos sentidos")
        self._hilo_resync = _HiloResync(self)
        self.c_reservas.dar_vida(True)
        self.b_resync.esperar(True)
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
        self.b_resync.esperar(False)
        self.c_reservas.dar_vida(self.c_reservas.underMouse())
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
            self._poner_carpeta()
            self.c_carpeta.saltar()

    def _poner_carpeta(self):
        self.c_carpeta.poner(valor=_corto(self.cfg["carpeta_salida"]))
        globos.ayuda(self.c_carpeta, self.cfg["carpeta_salida"])

    def guardar_reserva(self):
        if not self.reserva.value():                  # se dejó vacía: la que había
            self.reserva.setValue(int(self.cfg.get("reserva_por_defecto", 600)))
        if self.reserva.value() == int(self.cfg.get("reserva_por_defecto", 600)):
            return
        self.c_reserva.saltar()
        self.cfg["reserva_por_defecto"] = self.reserva.value()
        motor.guardar_preferencia("reserva_por_defecto", self.reserva.value())
        self.reserva_cambiada.emit()

    def _ver_calidad(self, n):
        """La foto del cuadro: con más calidad, cuadritos más chicos."""
        self.c_calidad.datos["n"] = 4 + (n - 60) / (motor.CALIDAD_MAX - 60) * 24
        self.c_calidad.poner(valor="")
        globos.ayuda(self.calidad, str(n))
        self.c_calidad.titulo = f"Calidad {n}"
        self.c_calidad.update()

    def guardar_calidad(self):
        self.cfg["calidad_jpg"] = self.calidad.value()
        motor.guardar_preferencia("calidad_jpg", self.calidad.value())

    def cambiar_tamano(self, clave):
        self.c_calidad.saltar()
        self.cfg["tamano_comprobante"] = clave
        motor.guardar_preferencia("tamano_comprobante", clave)

    # ---- respaldo automático ----
    def _poner_respaldo(self):
        c = respaldo.carpeta(self.cfg)
        junto = bool(c) and _mismo_disco(c, rutas.BASE_DATOS)
        self.c_copias.poner(valor=_corto(c) if c else "Apagadas", nota="Mismo disco" if junto else "", sello=junto)
        self.c_copias.mover("on", 1.0 if c else 0.0)
        globos.ayuda(self.c_copias, (f"{c}\n\n" if c else "") + (
            "Están en el mismo disco que el programa. En otro, quedas a salvo si este falla" if junto else
            "Cada comprobante y tus clientes se copian solos" if c else "Elige dónde guardar una copia de todo"))
        if c and self.b_respaldo_quitar.isHidden():
            self.b_respaldo_quitar.asomar(80)
        self.b_respaldo_quitar.setVisible(bool(c))
        self.b_respaldo.poner("Cambiar carpeta" if c else "Elegir carpeta")
        self._con_botones(self.c_copias, self.c_copias.width(), self.c_copias.height(), self.c_copias.k)

    def elegir_respaldo(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta para el respaldo automático",
                                                   self.cfg.get("carpeta_respaldo") or str(Path.home()))
        if not carpeta:
            return
        self.cfg["carpeta_respaldo"] = carpeta
        motor.guardar_preferencia("carpeta_respaldo", carpeta)
        self._poner_respaldo()

        def listo(r):
            n, error = r or (0, "No se pudo copiar")
            self.b_respaldo.esperar(False)
            if error:
                aviso(self, "error", "Respaldo", error, 9000)
            else:
                self.b_respaldo.palomear()
                if n:
                    aviso(self, "success", f"{n} comprobantes copiados")
        self.b_respaldo.esperar(True)
        donde, salida = {"carpeta_respaldo": carpeta}, self.cfg["carpeta_salida"]
        en_otro_hilo(lambda: respaldo.todo(donde, salida), listo)      # lo que ya existe, de una vez

    def quitar_respaldo(self):
        self.cfg["carpeta_respaldo"] = ""
        motor.guardar_preferencia("carpeta_respaldo", "")
        self._poner_respaldo()

    def cambiar_abrir_carpeta(self, si):
        self.c_abrir.mover("on", si)
        self.cfg["abrir_carpeta"] = si
        motor.guardar_preferencia("abrir_carpeta", si)

    def cambiar_animaciones(self, si):
        estilo.ANIMAR = True             # (que se vea cómo se detiene o arranca)
        self.c_mover.mover("on", si)
        self.c_mover.dar_vida(si, 2400)
        estilo.ANIMAR = si
        self.cfg["animaciones"] = si
        motor.guardar_preferencia("animaciones", si)

    def cambiar_tema(self, nombre):
        if nombre == self.temas.actual and nombre == self.cfg.get("tema"):
            return
        self.cfg["tema"] = nombre
        motor.guardar_preferencia("tema", nombre)
        ventana = self.window()
        telon = getattr(ventana, "telon", None)
        antes = self.grab() if telon is not None and self.isVisible() and not telon.ocupado() else None
        aplicar_tema(nombre)
        self.temas.poner(nombre, animar=False)
        if antes is not None:            # el tema nuevo se abre en círculo desde donde se tocó
            ventana._poner_menu()
            telon.destapar(antes, self.grab(), QPointF(ventana.mapFromGlobal(QCursor.pos())))
        QTimer.singleShot(0, ventana.update)

    def exportar_copia(self):
        sugerido = str((rutas.COPIAS or Path.home()) / f"Clientes Cinema Productions {date.today():%Y-%m-%d}.db")
        destino, _ = QFileDialog.getSaveFileName(self, "Guardar copia del historial", sugerido,
                                                 "Base de datos (*.db)")
        if not destino:
            return
        try:
            respaldo.copiar_base(destino)
            self.b_exportar.palomear()
        except (OSError, sqlite3.Error) as e:
            aviso(self, "error", "No se pudo guardar la copia", str(e), 8000)
