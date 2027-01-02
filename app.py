"""Ventana principal: la agenda, el día que se abre desde ella, Paquetes y Ajustes (menú en la barra de título)."""
import sys
import threading
import traceback

from PySide6.QtCore import QCoreApplication, QEvent, QLibraryInfo, QLocale, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QLineEdit

# Fluent-Widgets carga numpy (≈0,1 s) solo para su efecto «acrílico», que este programa no usa y el instalador
# ni incluye (ver empaquetar/*.spec). Mientras se carga se le dice que numpy no está, y hace lo mismo que en el
# instalador; después numpy vuelve a estar disponible para quien lo pida.
_SIN_NUMPY = "numpy" not in sys.modules and "qfluentwidgets" not in sys.modules
if _SIN_NUMPY:
    sys.modules["numpy"] = None
# Y darkdetect (el tema «como el sistema») pregunta la versión de Windows con platform.release() y version(), que
# consultan WMI, el registro y el nombre del equipo (≈40 ms o más) solo para saber si es Windows 10 de 2016 o
# posterior. Mientras se carga se le contesta con lo que Python ya sabe, sin esas consultas.
_PLATFORM = None
if sys.platform == "win32" and "darkdetect" not in sys.modules:
    import platform
    _win = sys.getwindowsversion()
    _win = tuple(getattr(_win, "platform_version", None) or _win[:3])     # (mayor, menor, compilación) reales
    _PLATFORM = platform.release, platform.version
    platform.release = lambda: "11" if _win[2] >= 22000 else str(_win[0])
    platform.version = lambda: "{}.{}.{}".format(*_win)
try:
    from qfluentwidgets import FluentTranslator, MSFluentWindow, setFontFamilies, setThemeColor
finally:
    if _PLATFORM:
        platform.release, platform.version = _PLATFORM
    if _SIN_NUMPY:
        del sys.modules["numpy"]

import arrastre
import dibujo
import estilo
import motor
import puente_reservas
import reservas
import respaldo
import rutas
from paneles import cerrar_paneles
from piezas import Aviso, BotonVentana, Menu, Telon
from vuelo import Hoja, Mas, Renglones
from ui_agenda import AgendaInterface, actores
from ui_ajustes import AjustesInterface, aplicar_tema
from ui_cliente import ClienteInterface
from ui_nuevo import NuevoInterface
from ui_paquetes import PaquetesInterface

COLOR_MARCA = estilo.ACENTO
ES_MAC = sys.platform == "darwin"
IDEAL = (1500, 940)      # tamaño cómodo en monitores grandes
MINIMO = (760, 540)      # cabe en pantallas chicas: todo se achica y se reacomoda
MARGEN_MAC = 84          # ancho de los botones rojo/amarillo/verde de macOS


class Ventana(MSFluentWindow):
    """La agenda y, encima, el día que se abra. El menú va en la barra de título; las pantallas llegan hasta arriba."""

    def __init__(self, cfg, revisar=True):   # (revisar: ya no hace falta, se deja por compatibilidad)
        super().__init__()
        self.cfg = cfg
        estilo.cargar_letras()
        dibujo.preparar()   # letras y diseño del comprobante (una vez, ≈0,1 s): en el hilo principal
        estilo.ANIMAR = bool(cfg.get("animaciones", True))
        setThemeColor(QColor(COLOR_MARCA))
        self.setWindowTitle("Comprobantes · Cinema Productions")
        self.setWindowIcon(QIcon(str(rutas.recurso("recursos/icono.png"))))
        self.setMicaEffectEnabled(False)
        self.setCustomBackgroundColor(QColor(estilo._CLARO["fondo"]), QColor(estilo._OSCURO["fondo"]))

        # La ventana de Fluent sin su barra lateral: cada pantalla ocupa todo, también debajo de la barra de título
        self.navigationInterface.hide()
        self.hBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.stackedWidget.setProperty("isTransparent", True)
        self.stackedWidget.setStyle(QApplication.style())
        self.stackedWidget.setAnimationEnabled(False)       # el movimiento lo pone la cortina (piezas.Telon)
        self.titleBar.iconLabel.hide()
        self.titleBar.titleLabel.hide()
        if not ES_MAC:                       # los botones de la ventana, con el trazo del programa (los de antes quedan detrás: hacen lo suyo)
            for suyo, cual, nombre in (("minBtn", "min", "Minimizar"), ("maxBtn", "max", "Agrandar"), ("closeBtn", "x", "Cerrar")):
                viejo, nuevo = getattr(self.titleBar, suyo), BotonVentana(cual, nombre, self.titleBar)
                nuevo.clicked.connect(viejo.clicked)
                self.titleBar.buttonLayout.replaceWidget(viejo, nuevo)
                viejo.hide()
                setattr(self.titleBar, suyo, nuevo)
        self.menu = Menu(self.titleBar)
        self.menu.move(MARGEN_MAC if ES_MAC else 18, 0)
        self.menu.elegido.connect(self._ir_a)
        self.menu.volver.connect(self.volver)

        # Cada pantalla nace ya dentro de la pila de páginas (creada en la ventana y movida después, Qt volvía a
        # calcular los estilos de todo lo que lleva adentro)
        pila = self.stackedWidget.view
        self.agenda = AgendaInterface(cfg, pila)
        self.nuevo = NuevoInterface(cfg, pila)
        self.cliente = ClienteInterface(cfg, pila)
        self.paquetes = PaquetesInterface(cfg, pila)
        self.ajustes = AjustesInterface(cfg, pila)
        for pagina in (self.agenda, self.nuevo, self.cliente, self.paquetes, self.ajustes):
            self.stackedWidget.addWidget(pagina)
        self.telon, self._luego = Telon(self), None          # _luego: la pestaña que se tocó a medio cambio

        self.agenda.abrir_nuevo.connect(self._abrir_nuevo)
        self.agenda.abrir_cliente.connect(self._abrir_cliente)
        for pagina in (self.nuevo, self.cliente):
            pagina.volver.connect(self.volver)
            pagina.registrado.connect(self.agenda.datos_cambiados)     # (oculta: relee al volver a ella)
            pagina.titulo_cambiado.connect(self._poner_menu)
        self.paquetes.precios_cambiados.connect(self.nuevo.actualizar_precios)
        self.ajustes.reserva_cambiada.connect(self.nuevo.cambiar_reserva)
        QShortcut(QKeySequence.Paste, self, activated=self._pegar)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._nuevo)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._buscar)
        for tecla in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(tecla), self, activated=self._generar)

        self.setAcceptDrops(True)      # la captura se puede soltar en cualquier parte de la ventana
        self._poner_menu()
        self.ajustar_a_pantalla()
        QTimer.singleShot(1500, self._armar_paginas)     # «Paquetes» y «Ajustes», cuando el programa esté quieto
        # Cinema Reservas: le pasa los paquetes y arma solo los comprobantes de sus reservas (con la foto del pago)
        self._puente = puente_reservas.Vigilante(cfg, self._puente_hecho)
        self._puente_nuevos = 0
        self._t_puente = QTimer(self)
        self._t_puente.setInterval(5000)
        self._t_puente.timeout.connect(self._revisar_puente)
        QTimer.singleShot(3000, self._iniciar_puente)

    # ---------- de una pantalla a otra ----------
    def actual(self):
        return self.stackedWidget.currentWidget()

    def switchTo(self, pagina):
        self.stackedWidget.setCurrentWidget(pagina, popOut=False)
        self._poner_menu()
        self._acomodar_avisos()

    def _acomodar_avisos(self):
        for a in self.findChildren(Aviso):
            a.acomodar()

    def _poner_menu(self, p=None):
        """El menú y los botones de la ventana, según el color de la pantalla (o de la que está por llegar)."""
        p = p or self.actual()
        dia = p in (self.nuevo, self.cliente)
        self.menu.poner(None if dia else p.objectName(), p.titulo() if dia else None, dia)
        color = QColor("white") if dia else estilo.c("texto")
        if getattr(self, "_color_botones", None) != color.name():
            self._color_botones = color.name()
            for b in (self.titleBar.minBtn, self.titleBar.maxBtn, self.titleBar.closeBtn):
                b.setNormalColor(color)
                if b is not self.titleBar.closeBtn:
                    b.setHoverColor(color)
                    b.setPressedColor(color)
                    b.setHoverBackgroundColor(estilo.alfa(color, 34))
                    b.setPressedBackgroundColor(estilo.alfa(color, 60))

    def _ir_a(self, clave):
        """Entre las pantallas principales: los bloques de una se transforman en los de la otra."""
        paginas = {"agenda": self.agenda, "paquetes": self.paquetes, "ajustes": self.ajustes}
        orden, de, a = list(paginas.values()), self.actual(), paginas[clave]
        if self.telon.ocupado():
            if self.telon.lado:               # se tocó otra a medio camino: allá se va al llegar
                self._luego = clave
            return
        self._luego = None
        if a is de:
            return
        cerrar_paneles(self)
        if de not in orden or not self.isVisible():
            return self.switchTo(a)
        if not estilo.ANIMAR:
            return self.switchTo(a)
        antes, bloques, o = de.grab(), de.bloques(), self._origen()
        if hasattr(a, "preparar"):
            a.preparar(bool(bloques))     # llega sin sus dibujos…
        self.switchTo(a)
        self._asentar()

        def llegar():
            a.entrar()                    # …que saltan uno tras otro
            if self._luego:
                QTimer.singleShot(0, self, lambda: self._luego and self._ir_a(self._luego))
        nuevos = a.bloques()
        for b in (*bloques, *nuevos):
            b.r.translate(o)
        self.telon.transformar(antes, a.grab(), 1 if orden.index(a) > orden.index(de) else -1, (bloques, nuevos), llegar)

    @staticmethod
    def _asentar():
        """Termina de acomodar la pantalla que llega antes de tomarle la foto (al cambiar de columnas pide otra vuelta)."""
        for _ in range(5):
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)

    def _origen(self):
        """Dónde empieza la página dentro de la ventana."""
        return QPointF(self.actual().mapTo(self, QPoint(0, 0)))

    def _abrir_nuevo(self, centro=None):
        """La columna mango crece hasta ser la página, y su «+» se vuelve el dibujo del evento (desde otra pantalla, con el
        teclado: en círculo)."""
        if self.telon.ocupado() or self.actual() is self.nuevo or getattr(self.actual(), "generando", False):
            return
        cerrar_paneles(self)
        if self.nuevo.ultimo:             # el anterior ya se generó: uno nuevo
            self.nuevo.limpiar()
        de, n, o, col = self.actual(), self.nuevo, self._origen(), self.agenda.nuevo
        fondo = de.grab()
        n.resize(de.size())
        n.acomodar()                      # (escondida no se acomoda sola)
        if not n.nombre_borrador():
            n.vista.vaciar(en_blanco=not n.angosta)
        self._poner_menu(n)
        vuelan = self._hoja(n)

        boda = de is self.agenda and n.estado == "frase" and n.d_evento.nombre == "boda" and estilo.ANIMAR

        def abrir():
            self.switchTo(self.nuevo)
            self.nuevo.al_abrir(n.d_evento if boda else None)
        if de is not self.agenda:
            return self.telon.circulo(fondo, n.color, QPointF(self.rect().center()), abrir, vuelan)
        r = col.lugar().translated(QPointF(col.pos()) + o)
        d = n.d_evento
        hasta = QPointF(n.frase.pos()) + QPointF(d.pos()) + d.cuadro().center() if n.estado == "frase" else n.r_texto.topLeft()
        if boda:
            vuelan = [Renglones([(x.translated(o), f, [(pm, y + o) for pm, y in ds]) for x, f, ds in n.frase.faltan()]), *vuelan]
        self.telon.abrir(fondo, n.color, r, 30 * col.k, lambda p: col.contenido(p, r, mas=False),
                         [*vuelan, Mas(*col.mas(r), hasta + o, d.cuadro().width() if boda else None)], abrir, estilo.MANGO)

    @staticmethod
    def _hoja(pagina, guardar=None, desde=0.12):
        """[la hoja de esa página, lista para volar] (o nada, si en esa ventana no se ve)."""
        pm, lugar = pagina.vista.foto()
        return [] if pm is None or pagina.angosta and not pagina.viendo else [Hoja(pm, lugar, guardar, desde)]

    def _abrir_cliente(self, c, rect):
        """El día tocado crece hasta ser su página, y su nombre, su barra y su dibujo vuelan a su sitio."""
        if self.telon.ocupado():
            return
        tira, pagina, r = self.agenda.tira, self.cliente, QRectF(rect).translated(self._origen())
        pagina.resize(self.agenda.size())
        pagina.acomodar()
        pagina.vista.vaciar(en_blanco=not pagina.angosta)
        pagina.poner(c)
        de, a = tira.partes(c, r), pagina.partes()
        vuelan = actores(c.evento, de, a) if de.dibujo is not None else []
        hoja = self._hoja(pagina, desde=0.42)
        tira.sin_contenido = c.id
        fondo = self.agenda.grab()
        self._poner_menu(pagina)

        def abrir():
            self.switchTo(pagina)
            pagina.al_abrir(volando=bool(vuelan) and estilo.ANIMAR)
            tira.sin_contenido = None
        self.telon.abrir(fondo, estilo.color_evento(c.evento), r, 30 * tira.k, de.fecha if vuelan else de.todo,
                         vuelan[:1] + hoja + vuelan[1:], abrir)        # (el dibujo del fondo, la hoja encima, y lo demás)

    def volver(self):
        """La página se encoge hasta ser su día en la agenda."""
        p = self.actual()
        if self.telon.ocupado() or p not in (self.nuevo, self.cliente) or p.generando:
            return
        cerrar_paneles(self)
        hecho = p is self.nuevo and bool(p.ultimo)
        if p is self.nuevo:
            quien = p.cliente_id if hecho else None
        else:
            quien = p.cliente.id if p.cliente else p.borrado.id if p.borrado else None
        self.agenda.poner_borrador("" if hecho or p is self.cliente and not self.nuevo.nombre_borrador()
                                   else self.nuevo.nombre_borrador())
        # la foto de la página tapa todo mientras debajo se prepara la agenda
        o, foto, color, tira = self._origen(), p.grab(), p.color, self.agenda.tira
        de = p.partes() if p is self.cliente and p.cliente and p.estado == "frase" and p.frase.isVisible() else None
        self.telon.cubrir(foto)
        try:
            self._encoger(p, foto, color, o, de, quien, hecho, p is self.cliente and p.borrado is not None)
        except Exception:
            tira.sin_contenido, self.agenda.espera = None, False
            self.telon.quitar()
            raise

    def _encoger(self, p, foto, color, o, de, quien, hecho, borrado):
        """(volver) p: la página; foto: cómo se veía; de: dónde estaba lo que vuela; quien: el id de su día; borrado: ese
        cliente ya no existe (la página regresa a su día, y ahí el día se encoge y los demás se juntan)."""
        tira = self.agenda.tira
        self.agenda.espera = borrado and estilo.ANIMAR          # todavía no se relee: el día sigue ahí para recibirla
        self.switchTo(self.agenda)
        r = self.agenda.preparar_vuelta(None if borrado and not estilo.ANIMAR else quien)      # (sin animar, ya no hay a dónde volver)
        vuelan, entra, color_final = [], None, None
        if r is not None:
            r = QRectF(r).translated(o)
            c = next(x for x in tira.clientes if x.id == quien)
            a = tira.partes(c, r)
            if p.estado == "listo":          # recién hecho: la hoja se mete en su día, y la barra se llena
                vuelan = self._hoja(p, a.barra[0])
                p.vista.hide()
                self.telon.encima = p.grab() if vuelan else foto
                p.vista.setVisible(not p.angosta or p.viendo)
            elif de is not None and a.dibujo is not None:
                vuelan = actores(c.evento, de, a)
            entra = a.fecha if vuelan and de is not None else a.todo
        elif p is self.nuevo:
            r = QRectF(self.agenda.nuevo.geometry()).adjusted(0, tira.AIRE, 0, 0).translated(o)
            color_final = estilo.MANGO               # a medias: se guarda en la columna de la derecha
            entra = lambda p, r=r: self.agenda.nuevo.contenido(p, r)
        if vuelan and de is not None:
            self.telon.encima = self._sin(p, color)
        tira.sin_contenido = quien
        fondo = self.agenda.grab()

        def llegar():
            tira.sin_contenido, self.agenda.espera = None, False
            self.agenda.terminar_vuelta(quien)
            if borrado:
                self.agenda.refrescar()
            if not self.agenda.buscar.hasFocus():        # (se volvió con Ctrl+F: ya se está buscando)
                tira.setFocus()
            if hecho:
                self.nuevo.limpiar()
        self.telon.cerrar(fondo, color, r, 30 * self.agenda.k, entra, vuelan, llegar, color_final)

    @staticmethod
    def _sin(pagina, color):
        """La foto de la página sin lo que va a volar (el fondo es liso: se tapa con su color)."""
        pagina.sin_marca = True
        sin = pagina.grab()
        pagina.sin_marca = False
        f = pagina.frase
        p = QPainter(sin)
        p.fillRect(QRectF(f.x() - 4, f.y() - 4, f.width() + 8, pagina.medidor.geometry().bottom() + 8), QColor(color))
        p.end()
        return sin

    def _iniciar_puente(self):
        threading.Thread(target=motor.calentar, daemon=True).start()
        threading.Thread(target=puente_reservas.publicar_paquetes, args=(self.cfg,), daemon=True).start()
        self._revisar_puente()
        self._t_puente.start()

    def _puente_hecho(self, n):          # (en el hilo del puente: solo anota)
        self._puente_nuevos += n

    def _revisar_puente(self):
        if self._puente_nuevos:
            self._puente_nuevos = 0
            self.agenda.datos_cambiados()
        self._puente.revisar()

    def _armar_paginas(self):
        """Arma las pantallas «Paquetes» y «Ajustes» de a poco (un pedazo corto cada vez) mientras nadie escribe, genera ni
        mira una animación (antes: toda de una vez 400 ms después de abrir, justo cuando uno empieza a escribir:
        ≈0,3 s con la ventana trabada). Lo que no se alcance se termina al entrar a ella."""
        falta = next((p for p in (self.paquetes, self.ajustes) if not p.armada), None)
        if falta is None or not self.isVisible():
            return
        if not self.nuevo.quieto(1.5) or self.telon.ocupado():
            QTimer.singleShot(1000, self._armar_paginas)
        else:
            falta.armar_un_paso()
            QTimer.singleShot(30, self._armar_paginas)

    def closeEvent(self, e):
        for pagina in (self.nuevo, self.cliente):      # a medio generar: primero queda guardado
            pagina.terminar()
        self.nuevo.vista.parar()        # terminan los hilos de la vista en vivo
        self.cliente.vista.parar()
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
        if hasattr(self, "telon") and self.telon.isVisible():
            self.telon.setGeometry(self.rect())
        self._acomodar_avisos()

    def systemTitleBarRect(self, size):
        """(Mac) Los botones rojo, amarillo y verde van a la izquierda, a la altura del menú (la librería los pone a la derecha)."""
        return QRect(8, 8, 75, size.height())

    def showEvent(self, e):
        super().showEvent(e)
        if self.focusWidget() is None or self.focusWidget() is self.agenda.buscar:
            self.agenda.tira.setFocus()      # (si no, en Mac el cursor nace en el buscador y la lupa se abre sola)
        if ES_MAC:   # a veces macOS los esconde al mostrar la ventana: se vuelven a poner
            QTimer.singleShot(150, lambda: self.setSystemTitleBarButtonVisible(True))

    # ---------- soltar la captura en cualquier parte de la ventana ----------
    def zona_para_soltar(self, preparar=False):
        """Dónde va una captura soltada en la ventana: la de la frase que esté abierta (o None)."""
        p = self.actual()
        if p in (self.nuevo, self.cliente) and p.estado != "listo" and not self.telon.ocupado() and \
                (p is self.nuevo or (p.cliente and p.cliente.saldo > 0)):
            if preparar:
                p.preparar_soltar()
            return p.zona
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

    # ---------- atajos ----------
    def _nuevo(self):
        if getattr(self.actual(), "generando", False):
            return
        cerrar_paneles(self)
        if self.actual() is self.nuevo:
            self.nuevo.limpiar()
            self.nuevo.al_abrir()
        else:
            self._abrir_nuevo()

    def _buscar(self):
        if self.actual() in (self.nuevo, self.cliente):
            if self.actual().generando:
                return
            self.volver()
        cerrar_paneles(self)
        self.switchTo(self.agenda)
        self.agenda.enfocar_busqueda()

    def _generar(self):
        cerrar_paneles(self)
        if self.actual() in (self.nuevo, self.cliente) and not self.telon.ocupado():
            self.actual().generar()

    def _pegar(self):
        """Ctrl+V: una imagen copiada es la captura (aunque se esté escribiendo); un texto va donde se escribe."""
        foco, mime = QApplication.focusWidget(), QApplication.clipboard().mimeData()
        p = self.actual()
        if isinstance(foco, QLineEdit) and (p not in (self.nuevo, self.cliente) or
                                            (mime.hasText() and mime.text().strip() and not mime.hasImage())):
            foco.paste()
        elif p in (self.nuevo, self.cliente):
            p.pegar()


LETRAS_WINDOWS = ["Poppins", "Segoe UI"]


def configurar_letra():
    estilo.cargar_letras()
    if ES_MAC:
        setFontFamilies(["Poppins", ".AppleSystemUIFont", "Helvetica Neue"])
    elif sys.platform == "win32":
        # Poppins (va dentro del programa) y Segoe UI de respaldo. Fluent-Widgets pide además «Microsoft YaHei» y «PingFang SC» (letras chinas) como
        # reemplazo, y con eso Qt revisa TODAS las fuentes instaladas al medir la primera letra: ~0,4 s de
        # arranque. Sin ellas esa revisión solo ocurre si aparece un signo que Segoe UI no trae (un emoji, ✓, ✕);
        # por eso los textos de la interfaz no usan esos signos (van dibujados): → ← … · × ● ▲ ▼ sí los trae.
        setFontFamilies(LETRAS_WINDOWS)


def _al_abrir(cfg):
    """En un hilo, para que un disco externo o de red lento no trabe la ventana: Cinema Reservas sabe dónde está el
    historial y el respaldo queda al día (si hay una carpeta elegida)."""
    try:
        reservas.decir_ubicacion()
    except Exception:
        traceback.print_exc()
    if rutas.JUNTO:
        respaldo.todo(cfg, cfg["carpeta_salida"])
    else:
        respaldo.guardar(cfg)


def _sin_permiso():
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, f"No se puede escribir en la carpeta del programa:\n{rutas.CARPETA_APP}\n\n"
                                     "Ahí se guardan los clientes y los comprobantes. Revisa que el disco esté "
                                     "conectado o abre otra vez el instalador y elige otra carpeta.",
                                     "Comprobantes Cinema Productions", 0x30)
    return 1


def _la_ventana_primero():
    """(Windows) Con DaVinci renderizando, el procesador va lleno y la ventana esperaba su turno detrás de decenas de hilos (13
    cuadros por segundo, medido). El programa pasa un paso adelante, y dentro de él, la ventana: usa muy poco y nadie más lo nota.
    El programa completo, no solo la ventana: si no, ella termina esperando a un hilo suyo que se quedó atrás (hasta 1,8 s)."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = k.GetCurrentThread.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes, k.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_uint), (ctypes.c_void_p, ctypes.c_int)
        k.SetPriorityClass(k.GetCurrentProcess(), 0x8000)            # ABOVE_NORMAL_PRIORITY_CLASS
        k.SetThreadPriority(k.GetCurrentThread(), 1)                 # THREAD_PRIORITY_ABOVE_NORMAL


def main():
    if rutas.SIN_PERMISO:
        return _sin_permiso()
    _la_ventana_primero()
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
    aplicar_tema(cfg.get("tema", "Claro"))
    setThemeColor(QColor(COLOR_MARCA))
    ventana = Ventana(cfg)
    ventana.show()
    arrastre.activar(ventana)      # Windows: arrastrar desde WhatsApp Web (ver arrastre.py)
    threading.Thread(target=_al_abrir, args=(cfg,), daemon=True).start()
    try:  # cierra la pantalla de carga de la versión portable
        import pyi_splash
        pyi_splash.close()
    except ImportError:
        pass
    return app.exec()
