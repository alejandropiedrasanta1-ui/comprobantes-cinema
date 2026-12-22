"""Ventana principal: barra lateral con ícono y nombre de cada pantalla (logo arriba, Ajustes abajo)."""
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QRectF, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import QApplication, QLineEdit

# Fluent-Widgets carga numpy (≈0,1 s) solo para su efecto «acrílico», que este programa no usa y el instalador
# ni incluye (ver empaquetar/*.spec). Mientras se carga se le dice que numpy no está, y hace lo mismo que en el
# instalador; después numpy vuelve a estar disponible para quien lo pida.
_SIN_NUMPY = "numpy" not in sys.modules and "qfluentwidgets" not in sys.modules
if _SIN_NUMPY:
    sys.modules["numpy"] = None
from qfluentwidgets import (FluentIcon as FIF, FluentTranslator, MSFluentWindow,
                            NavigationItemPosition, NavigationWidget, setFontFamilies, setThemeColor)
if _SIN_NUMPY:
    del sys.modules["numpy"]

import arrastre
import dibujo
import estilo
import motor
import puente_reservas
import respaldo
import rutas
from ui_ajustes import AjustesInterface, aplicar_tema
from ui_historial import HistorialInterface
from ui_nuevo import NuevoInterface
from ui_paquetes import PaquetesInterface

COLOR_MARCA = "#e0262b"
ES_MAC = sys.platform == "darwin"
IDEAL = (1380, 900)      # tamaño cómodo en monitores grandes
MINIMO = (760, 540)      # cabe en pantallas chicas: todo se reacomoda (ver Rejilla y los modos compactos)
MARGEN_MAC = 84          # ancho de los botones rojo/amarillo/verde de macOS


class _Marca(NavigationWidget):
    """Logo de la app arriba de la barra lateral, con un brillo rojo suave."""

    def __init__(self, parent=None):
        super().__init__(isSelectable=False, parent=parent)
        self.pm = QPixmap(str(rutas.recurso("recursos/icono.png")))
        self.setFixedSize(64, 62)
        self.setToolTip("Comprobantes · Cinema Productions")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        lado = 38
        r = QRectF((self.width() - lado) / 2, (self.height() - lado) / 2, lado, lado)
        p.setPen(Qt.NoPen)
        for i, a in enumerate((26, 14, 7)):
            p.setBrush(estilo.alfa(estilo.ROJO, a))
            g = 3 + 4 * i
            p.drawRoundedRect(r.adjusted(-g, -g, g, g), 12 + g, 12 + g)
        dpr = self.devicePixelRatioF()
        pm = self.pm.scaled(int(lado * dpr), int(lado * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        p.drawPixmap(r.topLeft(), pm)
        p.end()


class Ventana(MSFluentWindow):
    def __init__(self, cfg, revisar=True):   # (revisar: ya no hace falta, se deja por compatibilidad)
        super().__init__()
        self.cfg = cfg
        dibujo.preparar()   # letras y diseño del comprobante (una vez, ≈0,1 s): en el hilo principal
        estilo.ANIMAR = bool(cfg.get("animaciones", True))
        setThemeColor(QColor(COLOR_MARCA))      # rojo de la marca siempre (también en pruebas y capturas)
        self.setWindowTitle("Comprobantes · Cinema Productions")
        self.setWindowIcon(QIcon(str(rutas.recurso("recursos/icono.png"))))
        # Fondo grafito parejo (sin Mica: en Windows 11 teñía la ventana con el fondo de pantalla)
        self.setMicaEffectEnabled(False)
        self.setCustomBackgroundColor(QColor("#F5F5F7"), QColor("#0F0F12"))
        self.navigationInterface.setSelectedColor(QColor(estilo.ROJO), QColor(estilo.ROJO_CLARO))
        # Sin la animación de Fluent al cambiar de pantalla: movía la página entera 300 ms repintándola en cada
        # cuadro (y justo entonces cada pantalla lee la base): el cambio ahora es inmediato.
        self.stackedWidget.setAnimationEnabled(False)

        # Cada pantalla nace ya dentro de la pila de páginas: creada en la ventana y movida después, Qt volvía a
        # calcular los estilos de todo lo que lleva adentro (≈40 ms de arranque)
        pila = self.stackedWidget.view
        self.nuevo = NuevoInterface(cfg, pila)
        self.historial = HistorialInterface(cfg, pila)
        self.paquetes = PaquetesInterface(cfg, pila)
        self.ajustes = AjustesInterface(cfg, pila)
        self.navigationInterface.addWidget("marca", _Marca(), lambda: self.switchTo(self.nuevo))
        self.addSubInterface(self.nuevo, FIF.ADD, "Nuevo")
        self.addSubInterface(self.historial, FIF.PEOPLE, "Clientes")
        self.addSubInterface(self.paquetes, FIF.SHOPPING_CART, "Paquetes")
        self.addSubInterface(self.ajustes, FIF.SETTING, "Ajustes", position=NavigationItemPosition.BOTTOM)

        self.nuevo.registrado.connect(self.historial.datos_cambiados)   # (oculta: relee al volver a ella)
        self.historial.pedir_nuevo.connect(lambda: self.switchTo(self.nuevo))
        self.paquetes.precios_cambiados.connect(self.nuevo.actualizar_precios)
        QShortcut(QKeySequence.Paste, self, activated=self._pegar)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._nuevo)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._buscar)
        for tecla in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(tecla), self, activated=self._generar)

        self.setAcceptDrops(True)      # la captura se puede soltar en cualquier parte de la ventana
        self.ajustar_a_pantalla()
        QTimer.singleShot(0, lambda: self.nuevo._render_vista())   # la primera vista, apenas se ve la ventana
        QTimer.singleShot(1500, self._armar_paquetes)              # «Paquetes», cuando el programa esté quieto
        # Cinema Reservas: le pasa los paquetes y arma solo los comprobantes de sus reservas (con la foto del pago)
        self._puente = puente_reservas.Vigilante(cfg, self._puente_hecho)
        self._puente_nuevos = 0
        self._t_puente = QTimer(self)
        self._t_puente.setInterval(5000)
        self._t_puente.timeout.connect(self._revisar_puente)
        QTimer.singleShot(3000, self._iniciar_puente)

    def _iniciar_puente(self):
        import threading
        threading.Thread(target=puente_reservas.publicar_paquetes, args=(self.cfg,), daemon=True).start()
        self._revisar_puente()
        self._t_puente.start()

    def _puente_hecho(self, n):          # (en el hilo del puente: solo anota)
        self._puente_nuevos += n

    def _revisar_puente(self):
        if self._puente_nuevos:
            self._puente_nuevos = 0
            self.historial.datos_cambiados()
        self._puente.revisar()

    def _armar_paquetes(self):
        """Arma la pantalla «Paquetes» de a poco (un pedazo corto cada vez) mientras nadie escribe, genera ni
        mira una animación (antes: toda de una vez 400 ms después de abrir, justo cuando uno empieza a escribir:
        ≈0,3 s con la ventana trabada). Lo que no se alcance se termina al entrar a ella."""
        if self.paquetes.armada or not self.isVisible():
            return
        if not self.nuevo.quieto(1.5):
            QTimer.singleShot(1000, self._armar_paquetes)
        elif self.paquetes.armar_un_paso():
            QTimer.singleShot(30, self._armar_paquetes)

    def closeEvent(self, e):
        self.nuevo.cerrar()             # termina el hilo de la vista en vivo
        super().closeEvent(e)

    def ajustar_a_pantalla(self):
        """Tamaño según la pantalla (sin la barra de menú ni el Dock / la barra de tareas): cabe completa en una
        MacBook, una laptop o un monitor grande, y queda centrada."""
        zona = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        self.setMinimumSize(min(MINIMO[0], zona.width()), min(MINIMO[1], zona.height()))
        ancho = max(self.minimumWidth(), min(IDEAL[0], int(zona.width() * 0.94)))
        alto = max(self.minimumHeight(), min(IDEAL[1], int(zona.height() * 0.94)))
        self.resize(ancho, alto)
        self.move(zona.x() + (zona.width() - ancho) // 2, zona.y() + (zona.height() - alto) // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if ES_MAC:   # el título va después de los botones de macOS, no encima
            self.titleBar.move(MARGEN_MAC, 0)
            self.titleBar.resize(self.width() - MARGEN_MAC, self.titleBar.height())

    def showEvent(self, e):
        super().showEvent(e)
        if ES_MAC:   # a veces macOS los esconde al mostrar la ventana: se vuelven a poner
            QTimer.singleShot(150, lambda: self.setSystemTitleBarButtonVisible(True))

    # ---------- soltar la captura en cualquier parte de la ventana ----------
    def zona_para_soltar(self, preparar=False):
        """El recuadro donde va una captura soltada en la ventana: el de «Nuevo», o el del abono si en
        «Clientes» hay un cliente con saldo. preparar: lo deja a la vista (abre «Pago y captura»)."""
        actual = self.stackedWidget.currentWidget()
        if actual is self.nuevo:
            if preparar:
                self.nuevo.preparar_soltar()
            return self.nuevo.zona
        h = self.historial
        if actual is h and h.actual and h.actual.saldo > 0:
            if preparar and h.compacto:
                h._ver_detalle(True)
            return h.zona
        return None

    # Arrastre normal de Qt (Mac). En Windows lo recibe arrastre.activar() con OLE.
    def dragEnterEvent(self, e):
        zona = self.zona_para_soltar(preparar=True) if arrastre.mime_util(e.mimeData()) else None
        self._zona_arrastre = zona
        if zona is not None:
            zona._arrastre(True)
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if getattr(self, "_zona_arrastre", None) is not None:
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        if getattr(self, "_zona_arrastre", None) is not None:
            self._zona_arrastre._arrastre(False)
        self._zona_arrastre = None

    def dropEvent(self, e):
        zona, self._zona_arrastre = getattr(self, "_zona_arrastre", None), None
        if zona is None:
            return
        zona._arrastre(False)
        e.acceptProposedAction()
        arrastre.entregar(zona, *arrastre.imagen_de_mime(e.mimeData()))

    def _nuevo(self):
        self.switchTo(self.nuevo)
        self.nuevo.limpiar()

    def _buscar(self):
        self.switchTo(self.historial)
        self.historial.buscar.setFocus()
        self.historial.buscar.selectAll()

    def _generar(self):
        actual = self.stackedWidget.currentWidget()
        if actual is self.historial and self.historial.actual:
            self.historial.generar_abono()
        elif actual is self.nuevo:
            self.nuevo.generar()

    def _pegar(self):
        foco = QApplication.focusWidget()
        if isinstance(foco, QLineEdit):
            foco.paste()
        elif self.stackedWidget.currentWidget() is self.historial and self.historial.actual:
            self.historial.zona.pegar()
        else:
            self.switchTo(self.nuevo)
            self.nuevo.pegar()


LETRAS_WINDOWS = ["Segoe UI"]


def configurar_letra():
    if ES_MAC:
        # en Mac no existe Segoe UI (la de Windows): se usa la letra del sistema, igual que las apps de Apple
        setFontFamilies([".AppleSystemUIFont", "Helvetica Neue", "PingFang SC"])
    elif sys.platform == "win32":
        # Solo Segoe UI. Fluent-Widgets pide además «Microsoft YaHei» y «PingFang SC» (letras chinas) como
        # reemplazo, y con eso Qt revisa TODAS las fuentes instaladas al medir la primera letra: ~0,4 s de
        # arranque. Sin ellas esa revisión solo ocurre si aparece un signo que Segoe UI no trae (un emoji, ✓, ✕);
        # por eso los textos de la interfaz no usan esos signos (ver estilo.Palomita): → ← … · × ● ▲ ▼ sí los trae.
        setFontFamilies(LETRAS_WINDOWS)


def main():
    # El hilo de la ventana recupera Python cada 1 ms (no 5 ms) cuando un hilo de dibujo lo está usando:
    # escribir y mover el mouse siguen fluidos mientras se dibuja la vista o se guarda el comprobante.
    sys.setswitchinterval(0.001)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    # Español: calendario, botones y textos de Fluent-Widgets y de Qt
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Guatemala))
    traductores = [FluentTranslator(QLocale(QLocale.Spanish, QLocale.Spain)), QTranslator()]
    traductores[1].load("qtbase_es", QLibraryInfo.path(QLibraryInfo.TranslationsPath))
    for tr in traductores:
        app.installTranslator(tr)
    configurar_letra()
    cfg = motor.cargar_config()
    aplicar_tema(cfg.get("tema", "Oscuro"))
    setThemeColor(QColor(COLOR_MARCA))
    ventana = Ventana(cfg)
    ventana.show()
    arrastre.activar(ventana)      # Windows: arrastrar desde WhatsApp Web (ver arrastre.py)
    respaldo.guardar(cfg)          # el historial al día en la carpeta de respaldo (si hay una elegida)
    try:  # cierra la pantalla de carga de la versión portable
        import pyi_splash
        pyi_splash.close()
    except ImportError:
        pass
    return app.exec()
