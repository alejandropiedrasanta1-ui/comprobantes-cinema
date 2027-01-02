"""Prueba el programa con datos inventados y responde en pocas líneas (para no volver a escribir las pruebas cada vez).

    python herramientas/probar.py               uso real (crear, corregir, cobrar, borrar, clics apurados) y vista en vivo
    python herramientas/probar.py fluidez       cuadros tarde y peor congelón de cada movimiento, contra la última versión guardada en git
    python herramientas/probar.py fluidez carga     lo mismo con el procesador lleno (como con DaVinci renderizando)
    python herramientas/probar.py movimiento    una sola imagen con la mitad de cada cambio de pantalla (ahí salen los cortes)
    python herramientas/probar.py pantallas     una sola imagen con las pantallas que cambiaron desde la última vez
    python herramientas/probar.py restos        compara lo que de verdad quedó en la pantalla con lo que debería verse, en medio y al final de
                                                cada movimiento: pedazos viejos sin borrar, dibujos partidos (las fotos de las otras pruebas
                                                repintan todo y no los ven). Deja también «estados.png»: paneles, campos y señalados
    python herramientas/probar.py todo          las cinco

Todo va sin ventana a la vista, a 2293 × 912 y 150 % (la pantalla donde se usa), y en una carpeta temporal: no toca clientes, ni
WhatsApp, ni Cinema Reservas. Los detalles quedan en la carpeta que dice al final."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALE = Path(tempfile.gettempdir()) / "comprobantes_pruebas"
TARDE = 25                   # ms entre dos cuadros: más que esto se nota


# ================= Adentro del programa (cada prueba, en su propio proceso) =================
class Prueba:
    """El programa abierto con clientes inventados."""

    def __init__(self, raiz, ancho=2293, alto=912, anima=True, tema="Claro"):
        os.environ["COMPROBANTES_CARPETA"] = tempfile.mkdtemp(prefix="comprobantes_")
        sys.path.insert(0, str(raiz))
        os.chdir(raiz)
        from datetime import date, timedelta
        import rutas
        rutas.BASE_DATOS = Path(tempfile.mkdtemp(prefix="comprobantes_")) / "prueba.db"
        import motor
        import registro
        import reservas
        reservas._post, reservas.avisar, reservas.decir_ubicacion = (lambda *a, **k: {}), (lambda: None), (lambda: False)
        from PySide6.QtCore import QEvent, QEventLoop, QLocale, Qt, QTimer, qInstallMessageHandler
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
        import app
        import enviar
        import estilo
        from ui_ajustes import aplicar_tema
        self.QEventLoop, self.QTimer, self.estilo, self.rutas, self.registro = QEventLoop, QTimer, estilo, rutas, registro
        self.errores, self.mandados, self.cuadros, self.huecos, self.bien = [], [], [], [], 0
        enviar.mandar, enviar.abrir_chat = (lambda *a, **k: self.mandados.append(a[:2])), (lambda *a, **k: None)
        sys.excepthook = lambda t, e, tb: (self.errores.append(repr(e)), sys.__excepthook__(t, e, tb))
        qInstallMessageHandler(lambda t, c, m: self.errores.append(m) if "QPainter" in m else None)
        hoy = date.today()
        for vuelta in range(2):
            for nombre, evento, paquete, lugar, dias, total, pagos in (
                    ("Valeria López", "XV años", "INTERMEDIO", "Salón Los Arcos", 25, 2200, [600, 800]),
                    ("Daniel y Sofía", "Boda", "PREMIUM", "Finca El Zapote", 45, 5200, [600, 4600]),
                    ("María Fernanda de los Ángeles Castellanos y Juan Carlos Hernández", "Boda", "COMPLETO", "Antigua", 0, 125000, [600]),
                    ("Convención Anual de Farmacias", "Conferencia", "", "Hotel Camino Real", 81, 4000, []),
                    ("Ana y Carlos", "Boda", "ESENCIAL", "Mixco", 110, 1500, [600]), ("Regina", "XV años", "PREMIUM", "Zona 10", 402, 5200, [2600]),
                    ("Karla y Luis", "Boda", "ESENCIAL", "Mixco", -12, 1500, [600])):
                c = registro.nuevo_cliente(nombre, "+502 5555 0000", evento, paquete, lugar, hoy + timedelta(days=dias + 4 * vuelta), total)
                for i, monto in enumerate(pagos):
                    registro.agregar_pago(c, hoy, monto, "Abono" if i else "Reserva", "")
        original = app.Ventana.event

        def event(ventana, e):
            if e.type() != QEvent.UpdateRequest:
                return original(ventana, e)
            t = time.perf_counter()
            r = original(ventana, e)
            self.cuadros.append(t)
            return r
        app.Ventana.event = event
        if hasattr(app, "_la_ventana_primero"):
            app._la_ventana_primero()
        sys.setswitchinterval(0.001)
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        self.qa = QApplication([])
        QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Guatemala))
        app.configurar_letra()
        self.cfg = motor.cargar_config()
        aparte = Path(tempfile.mkdtemp(prefix="comprobantes_"))       # (nombres fijos: salen escritos en Ajustes)
        self.cfg.update(carpeta_salida=str(aparte / "COMPROBANTES"), abrir_carpeta=False, animaciones=anima, carpeta_respaldo=str(aparte / "COPIAS"))
        aplicar_tema(tema)
        v = self.v = app.Ventana(self.cfg)
        v.setMinimumSize(*app.MINIMO)
        v.resize(ancho, alto)
        v.show()
        v.isActiveWindow = lambda: True
        self.imagen, self._pulso = str(rutas.recurso("recursos/icono.png")), time.perf_counter()
        self._t = QTimer()
        self._t.setTimerType(Qt.PreciseTimer)
        self._t.timeout.connect(self._late)
        self._t.start(3)

    def _late(self):
        t = time.perf_counter()
        self.huecos.append(t - self._pulso)
        self._pulso = t

    def esperar(self, ms):
        lazo = self.QEventLoop()
        self.QTimer.singleShot(int(ms), lazo.quit)
        lazo.exec()

    def hasta(self, listo, ms=9000):
        fin = time.perf_counter() + ms / 1000
        while not listo() and time.perf_counter() < fin:
            self.esperar(15)
        return bool(listo())

    def ok(self, que, si):
        self.bien += bool(si)
        if not si:
            self.errores.append("FALLA: " + que)

    def base(self, consulta):
        import sqlite3
        con = sqlite3.connect(self.rutas.BASE_DATOS)
        try:
            return con.execute(consulta).fetchall()
        finally:
            con.close()

    def llenar_nuevo(self, nombre="Nueva Pareja"):
        from PySide6.QtCore import QDate
        n = self.v.nuevo
        n.festejado.setText(nombre)
        n.fecha_evento.setDate(QDate.currentDate().addDays(3))
        n.lugar.setText("Mixco")
        n.telefono.setText("5555 1111")
        n.elegir_paquete("ESENCIAL")
        n.zona.usar(self.imagen)

    def terminar(self, texto):
        print(texto)
        sys.stdout.flush()
        os._exit(bool(self.errores))


def _uso(raiz, anima):
    import random
    p = Prueba(raiz, 1500, 850, anima)
    v, a, t, n, c = p.v, p.v.agenda, p.v.agenda.tira, p.v.nuevo, p.v.cliente
    cuantos = "SELECT COUNT(*) FROM clientes WHERE festejado='Nueva Pareja'"
    p.esperar(2000)
    v._abrir_nuevo()
    p.esperar(700)
    p.llenar_nuevo()
    p.esperar(700)
    n.generar()
    p.ok("genera", p.hasta(lambda: n.estado == "listo"))
    p.ok("guarda un cliente", p.base(cuantos) == [(1,)] and Path(n.ultimo or "?").is_file())
    copias = Path(p.cfg["carpeta_respaldo"])
    p.ok("respalda", p.hasta(lambda: len(list(copias.rglob("*.jpg"))) == 1 and (copias / "DATOS/historial.db").is_file()))
    n.corregir()
    p.esperar(500)
    n.generar()
    p.ok("corrige sin duplicar", p.hasta(lambda: n.estado == "listo") and p.base(cuantos) == [(1,)])
    p.esperar(500)
    n.whatsapp()
    p.ok("envía", p.hasta(lambda: len(p.mandados) == 1))
    p.esperar(600)
    v.volver()
    p.esperar(1700)
    uno = next((x for x in a._todos if x.festejado == "Nueva Pareja"), None)
    p.ok("sale en la agenda", v.actual() is a and uno is not None)
    t._abrir(t.indice(uno.id))
    p.esperar(900)
    c.zona.usar(p.imagen)
    p.esperar(300)
    c.generar()
    p.ok("cobra", p.hasta(lambda: c.estado == "listo"))
    p.esperar(400)
    v.volver()
    p.esperar(2000)
    p.ok("queda pagado", next(x for x in a._todos if x.id == uno.id).saldo == 0)
    t._abrir(t.indice(uno.id))
    p.ok("se ve su JPG", p.hasta(lambda: c.vista.fija and c.vista.pix is not None))
    p.esperar(700)
    c.eliminar()
    p.esperar(800)
    c._borrar()
    p.esperar(1700)
    p.ok("se borra", p.base(cuantos) == [(0,)] and v.actual() is a)
    random.seed(4)
    for _ in range(60):
        r = random.random()
        if r < 0.45:
            v._ir_a(random.choice(("agenda", "paquetes", "ajustes")))
        elif r < 0.6 and v.actual() is a:
            t._abrir(random.randrange(len(t.clientes)))
        elif r < 0.72:
            v.volver()
        elif r < 0.8 and v.actual() is a:
            v._abrir_nuevo()
        elif r < 0.9:
            v.resize(random.randrange(760, 2000), random.randrange(540, 1100))
        elif v.actual() is a:
            a._filtrar(random.choice(("viene", "todos")))
        p.esperar(random.choice((5, 30, 120, 260)))
    p.esperar(1200)
    v.volver()
    p.esperar(900)
    v._ir_a("agenda")
    p.esperar(1200)
    p.ok("responde tras 60 acciones apuradas", not v.telon.ocupado() and v.actual() is a and t.sin_contenido is None)
    p.terminar(f"uso {'con' if anima else 'sin'} animaciones: {p.bien} de 11 bien · errores: {'; '.join(dict.fromkeys(p.errores)) or 'ninguno'}"[:600])


def _pasos(p):
    """[(movimiento, qué hacer, cuánto dura)] los de todos los días."""
    v, t = p.v, p.v.agenda.tira
    return [("deslizar la agenda", lambda: t._deslizar(t._limite()), 1100), ("regresar a hoy", p.v.agenda._volver_a_hoy, 1100),
            ("a Paquetes", lambda: v._ir_a("paquetes"), 1400), ("a Ajustes", lambda: v._ir_a("ajustes"), 1400),
            ("a la Agenda", lambda: v._ir_a("agenda"), 1300), ("abrir un cliente", lambda: t._abrir(t.visibles()[0]), 1400),
            ("volver del cliente", v.volver, 1300), ("abrir «Nuevo»", v._abrir_nuevo, 1500), ("volver de «Nuevo»", v.volver, 1300)]


def _fluidez(raiz):
    p = Prueba(raiz)
    p.qa.setCursorFlashTime(0)                # (el cursor que parpadea, ya con todo quieto, contaba como un cuadro tarde)
    type(p.v.agenda.tira).ver_hoy = lambda tira: tira._late.stop()       # (el punto de «hoy» late a 25 por segundo a propósito)
    p.esperar(4000)
    for vuelta in range(2):
        for nombre, hacer, ms in _pasos(p):
            p.esperar(250)
            p.cuadros.clear()
            p.huecos.clear()
            p._pulso = time.perf_counter()
            hacer()
            p.esperar(ms)
            pasos = [1000 * (b - a) for a, b in zip(p.cuadros, p.cuadros[1:])]
            print(f"@{nombre}|{sum(TARDE < x < 290 for x in pasos)}|{1000 * max(p.huecos, default=0):.0f}", flush=True)
    p.terminar("")


def _movimiento(raiz, carpeta):
    """Con un reloj falso: el 12, 45 y 70 % de cada cambio de pantalla."""
    p = Prueba(raiz)
    p.esperar(3500)
    carpeta, telon, normal = Path(carpeta), p.v.telon, p.estilo.animar
    pasos = _pasos(p)[2:]
    pasos.insert(2, ("tema", lambda: p.v.ajustes.cambiar_tema("Oscuro"), 900))
    pasos.insert(3, ("tema de vuelta", lambda: p.v.ajustes.cambiar_tema("Claro"), 900))
    for k, (nombre, hacer, _) in enumerate(pasos):
        tomado = {}

        def animar(dueno, cual, inicio, fin, ms, al_cambiar, *mas, **otros):
            if dueno is telon and cual == "_ani":
                tomado.update(paso=al_cambiar, fin=mas[1] if len(mas) > 1 else otros.get("al_terminar"))
                return None
            return normal(dueno, cual, inicio, fin, ms, al_cambiar, *mas, **otros)
        p.estilo.animar = animar
        hacer()
        p.estilo.animar = normal
        if not tomado:
            p.errores.append(f"{nombre}: sin transición")
            continue
        for u in (0.12, 0.45, 0.7):
            tomado["paso"](u)
            p.v.grab().save(str(carpeta / f"{k}_{round(u * 100)}.png"))
        tomado["fin"]()
        p.esperar(900)
    p.terminar("; ".join(p.errores))


def _pantallas(raiz, carpeta, ancho, alto, tema):
    """Cada pantalla quieta, con datos difíciles."""
    p = Prueba(raiz, ancho, alto, tema=tema)
    v, a, t, n = p.v, p.v.agenda, p.v.agenda.tira, p.v.nuevo
    v.isActiveWindow = lambda: False                # (sin gestos: la misma foto cada vez)
    k = iter(range(99))

    def foto(nombre, ms):
        p.esperar(ms)
        if v.focusWidget() is not None and v.actual() not in (a,):
            v.focusWidget().clearFocus()            # (ni cursor que parpadea)
            p.esperar(260)
        v.grab().save(str(Path(carpeta) / f"{next(k):02d}_{nombre}_{ancho}_{tema}.png"))
    foto("agenda", 2600)
    t._deslizar(t._limite() * 0.45, animar=False)
    foto("a_medias", 500)
    a.buscar.setText("ana")
    foto("buscar", 1000)
    a.buscar.setText("nadie así")
    foto("sin_nadie", 1000)
    a.buscar.setText("")
    t.setFocus()
    p.esperar(700)
    for i in (0, 1, 3):
        t._abrir(i)
        foto(f"cliente{i}", 1900)
        v.volver()
        p.esperar(1000)
    v._abrir_nuevo()
    foto("nuevo", 1600)
    p.llenar_nuevo("María Fernanda de los Ángeles Castellanos Rodríguez y Juan Carlos Hernández")
    foto("lleno", 1900)
    n.abrir_paquetes()
    foto("barras", 1900)
    n.cerrar_paquetes()
    p.esperar(900)
    n.generar()
    p.hasta(lambda: n.estado == "listo")
    foto("listo", 2600)
    v.volver()
    p.esperar(1800)
    for nombre in ("paquetes", "ajustes"):
        v._ir_a(nombre)
        foto(nombre, 2600)
    p.terminar("; ".join(p.errores))


def _recorrido(p):
    """[(nombre, qué hacer, cuánto dura)]: todo lo que se puede tocar, con el mouse de verdad."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    import ui_comun
    v, a, t, n, c = p.v, p.v.agenda, p.v.agenda.tira, p.v.nuevo, p.v.cliente

    def raton(w, x=None, y=None):
        """El mouse a ese punto de w (o a su centro)."""
        q = QPoint(round(w.width() / 2 if x is None else x), round(w.height() / 2 if y is None else y))
        QCursor.setPos(w.mapToGlobal(q))               # (sin mover el puntero, Qt no avisa que el mouse se fue de donde estaba)
        QTest.mouseMove(v.windowHandle(), w.mapTo(v, q))

    def clic(w, x=None, y=None):
        q = QPoint(round(w.width() / 2 if x is None else x), round(w.height() / 2 if y is None else y))
        QTest.mouseClick(v.windowHandle(), Qt.LeftButton, Qt.NoModifier, w.mapTo(v, q))

    def tecla(k):
        QTest.keyClick(QApplication.focusWidget() or v, k)

    def panel():
        import paneles
        return next((x for x in v.findChildren(paneles.Panel) if x.isVisible()), None)

    def en_panel(i):
        x = panel()
        if x is not None and len(x.zonas) > i:
            q = x.zonas[i][0].center()
            raton(x, q.x(), q.y())
    tablero = lambda: v.paquetes.tablero
    aj = v.ajustes
    en_bloque = lambda i, j: tablero().rect_bloque(tablero().columnas[i], tablero().columnas[i].bloques[j]).center()

    def arrastrar(de, a):
        w = v.windowHandle()
        b = tablero()
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, b.mapTo(v, de.toPoint()))
        for u in range(1, 9):
            QTest.mouseMove(w, b.mapTo(v, (de + (a - de) * (u / 8)).toPoint()))
            p.esperar(20)

    def soltar(a):
        QTest.mouseRelease(v.windowHandle(), Qt.LeftButton, Qt.NoModifier, tablero().mapTo(v, a.toPoint()))
    pasos = [
        ("agenda llega", lambda: None, 2600),
        ("señalar un día", lambda: raton(t, t.rect_de(1).center().x(), t.height() / 2), 1500),
        ("señalar otro día", lambda: raton(t, t.rect_de(0).center().x(), t.height() / 2), 700),
        ("señalar el +", lambda: raton(v, v.width() - 90, v.height() / 2), 700),
        ("señalar la línea", lambda: raton(t, t.width() * 0.4, t.height() - 24), 700),
        ("señalar un filtro", lambda: raton(a.filtros, a.filtros.width() * 0.9), 400),
        ("deslizar", lambda: t._deslizar(t._limite()), 1300),
        ("volver a hoy", a._volver_a_hoy, 1300),
        ("abrir el buscador", lambda: a.enfocar_busqueda(), 700),
        ("buscar", lambda: a.buscar.setText("ana"), 1000),
        ("no hay nadie", lambda: a.buscar.setText("nadie así"), 1000),
        ("quitar la búsqueda", lambda: (a.buscar.setText(""), t.setFocus()), 1000),
        ("filtrar los que deben", lambda: a._filtrar("deben"), 1000),
        ("filtrar todos", lambda: a._filtrar("todos"), 1000),
        ("filtrar lo que viene", lambda: a._filtrar("viene"), 1000),
        ("con las flechas", lambda: (tecla(Qt.Key_Right), tecla(Qt.Key_Right)), 700),
        ("a Paquetes", lambda: v._ir_a("paquetes"), 2400),
        ("señalar un servicio", lambda: raton(tablero(), en_bloque(2, 0).x(), en_bloque(2, 0).y()), 500),
        ("señalar un extra", lambda: raton(tablero(), tablero().extras[1].r.center().x(), tablero().extras[1].r.center().y()), 1500),
        ("abrir otro paquete", lambda: tablero().abrir(tablero().columnas[0].clave), 1200),
        ("armar un servicio", lambda: clic(tablero(), en_bloque(0, 1).x(), en_bloque(0, 1).y()), 600),
        ("quitar un servicio", lambda: clic(tablero(), en_bloque(0, 1).x(), en_bloque(0, 1).y()), 1000),
        ("editar un precio", lambda: tablero().editar(tablero().columnas[1].clave), 900),
        ("otro precio", lambda: (tablero().editor.setValue(4300)), 900),
        ("soltar el precio", lambda: tecla(Qt.Key_Return), 900),
        ("arrastrar un servicio", lambda: arrastrar(en_bloque(2, 1), tablero().rect_columna(tablero().columnas[0]).center()), 400),
        ("soltarlo en otro", lambda: soltar(tablero().rect_columna(tablero().columnas[0]).center()), 1200),
        ("elegir un servicio", lambda: v.paquetes.elegir_servicio(tablero().columnas[0].clave, tablero().rect_bloque(tablero().columnas[0], tablero().columnas[0].mas)), 900),
        ("señalar en el panel", lambda: en_panel(2), 400),
        ("cerrar el panel", lambda: panel() and panel().cerrar(), 600),
        ("sumar un extra", lambda: tablero()._tocar(("extra", tablero().extras[0])), 900),
        ("cerrar el panel de extras", lambda: panel() and panel().cerrar(), 600),
        ("guardar paquetes", lambda: v.paquetes.guardar(), 1400),
        ("un aviso", lambda: ui_comun.aviso(v.paquetes, "success", "Guardado"), 1100),
        ("un aviso con detalle", lambda: ui_comun.aviso(v.paquetes, "error", "No se guardó", "El disco está lleno.\nLibera espacio y vuelve a tocar Guardar."), 1100),
        ("a Ajustes", lambda: v._ir_a("ajustes"), 2400),
        ("señalar Reserva", lambda: raton(aj.c_reserva), 900),
        ("escribir la reserva", lambda: (aj.reserva.setFocus(), aj.reserva.setValue(750)), 700),
        ("señalar Carpeta", lambda: raton(aj.c_carpeta), 1200),
        ("mover la calidad", lambda: (aj.calidad.setFocus(), aj.calidad.poner(60, True)), 900),
        ("calidad máxima", lambda: clic(aj.tamano, aj.tamano.width() * 0.8), 700),
        ("encender Abrir", lambda: clic(aj.c_abrir.controles[0]), 1000),
        ("señalar Copias", lambda: raton(aj.c_copias), 900),
        ("tema oscuro", lambda: aj.cambiar_tema("Oscuro"), 1300),
        ("tema claro", lambda: aj.cambiar_tema("Claro"), 1300),
        ("a la Agenda", lambda: v._ir_a("agenda"), 1700),
        ("abrir Nuevo", v._abrir_nuevo, 1900),
        ("escribir el nombre", lambda: n.festejado.setText("Ana y Luis"), 700),
        ("al día", lambda: tecla(Qt.Key_Return), 900),
        ("abrir el calendario", n._calendario, 900),
        ("señalar en el calendario", lambda: en_panel(12), 400),
        ("cerrar el calendario", lambda: panel() and panel().cerrar(), 700),
        ("poner el día", lambda: n.fecha_evento.setText("4 marzo"), 500),
        ("al lugar", lambda: tecla(Qt.Key_Return), 900),
        ("escribir el lugar", lambda: n.lugar.setText("Antigua Guatemala"), 500),
        ("al paquete", lambda: tecla(Qt.Key_Return), 1500),
        ("señalar un paquete", lambda: raton(n.barras, n.barras.width() * 0.6, n.barras.height() * 0.8), 600),
        ("elegirlo", lambda: n.elegir_paquete("COMPLETO"), 500),
        ("extras", n._menu_extras, 900),
        ("cerrar los extras", lambda: panel() and panel().cerrar(), 600),
        ("volver a la frase", n.cerrar_paquetes, 1300),
        ("el teléfono", lambda: (n.telefono.setFocus(), n.telefono.setText("5555 1111")), 900),
        ("traer una captura", lambda: n.traen_captura(True), 700),
        ("soltarla", lambda: (n.traen_captura(False), n.zona.usar(p.imagen)), 1500),
        ("señalar el botón", lambda: raton(n.boton), 600),
        ("generar", n.generar, 3200),
        ("señalar un botón suave", lambda: raton(n.b_corregir), 600),
        ("corregir", n.corregir, 1300),
        ("generar otra vez", n.generar, 3200),
        ("volver a la agenda", v.volver, 2200),
        ("abrir un cliente", lambda: t._abrir(t.visibles()[0]), 2000),
        ("señalar un pago", lambda: raton(v, v.width() * 0.25, v.height() * 0.86), 600),
        ("la captura del pago", lambda: c.zona.usar(p.imagen), 1300),
        ("preguntar si borra", lambda: c._confirmar(True), 900),
        ("mejor no", lambda: c._confirmar(False), 900),
        ("cobrar", c.generar, 3200),
        ("volver del cliente", v.volver, 2200),
        ("abrir a otro", lambda: t._abrir(t.visibles()[-1]), 1900),
        ("volver de ese", v.volver, 2000),
        ("achicar la ventana", lambda: v.resize(round(v.width() * 0.8), round(v.height() * 0.9)), 900),
        ("abrir Nuevo, chica", v._abrir_nuevo, 1700),
        ("volver de Nuevo", v.volver, 1900)]
    return pasos


def _restos(raiz, carpeta, ancho, alto, tema):
    """Después de cada pedazo repintado, lo que hay en la ventana tiene que ser igual a repintarla entera."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QImage
    p = Prueba(raiz, ancho, alto, tema=tema)
    import numpy as np
    v, carpeta, peores = p.v, Path(carpeta), {}

    def numeros(i):
        i = i.convertToFormat(QImage.Format_RGB32)
        return np.frombuffer(i.constBits(), np.uint8).reshape(i.height(), i.bytesPerLine())[:, :i.width() * 4].reshape(i.height(), i.width(), 4)[:, :, :3].astype(np.int16)

    def comparar(nombre, final):
        p.qa.sendEvent(v, QEvent(QEvent.UpdateRequest))          # lo que falte por pintar, ya (solo sus pedazos)
        hay = numeros(v.backingStore().paintDevice())            # (grabWindow se equivoca de tamaño con la pantalla al 125 o 150 %)
        debe = numeros(v.grab().toImage())
        if hay.shape != debe.shape:
            p.errores.append(f"{nombre}: no se pudo comparar {hay.shape} con {debe.shape}")
            return
        mal = np.abs(hay - debe).max(axis=2) > 22
        mal[:, 1:-1] &= mal[:, 2:] & mal[:, :-2]                 # (el cursor de escribir es una rayita que sale de otro color)
        mal[:, 1:-1] &= mal[:, 2:] | mal[:, :-2]
        cuantos = int(mal.sum())
        if cuantos > 25 and (cuantos > peores.get(nombre, (0,))[0] or final):
            ys, xs = np.nonzero(mal)
            x0, x1, y0, y1 = max(0, xs.min() - 60), xs.max() + 60, max(0, ys.min() - 40), ys.max() + 40
            peores[nombre] = (cuantos, final, (int(x0), int(y0), int(x1), int(y1)))
            from PIL import Image
            a, b = (Image.fromarray(x[y0:y1, x0:x1, ::-1].astype(np.uint8)) for x in (hay, debe))
            h = Image.new("RGB", (a.width, a.height * 2 + 6), "yellow")
            h.paste(a, (0, 0))
            h.paste(b, (0, a.height + 6))
            h.save(carpeta / f"{orden:02d}_{ancho}_{re_nombre(nombre)}.png")

    def re_nombre(x):
        return "".join(c if c.isalnum() else "_" for c in x)
    for orden, (nombre, hacer, ms) in enumerate(_recorrido(p)):
        try:
            hacer()
        except Exception as error:
            p.errores.append(f"{nombre}: {error!r}")
        fin = time.perf_counter() + ms / 1000
        while time.perf_counter() < fin:
            p.esperar(38)
            comparar(nombre, False)
        p.esperar(120)
        comparar(nombre, True)
        v.backingStore().paintDevice().save(str(carpeta / f"estado_{orden:02d}_{ancho}_{re_nombre(nombre)}.png"))
    for nombre, (cuantos, final, caja) in peores.items():
        print(f"@{'QUEDA ' if final else 'de paso'} {ancho} {nombre}: {cuantos} puntos en {caja}")
    p.terminar("; ".join(dict.fromkeys(p.errores)))


# ================= Afuera: lanzarlas y resumir =================
def _lanzar(que, *datos, raiz=RAIZ, escala="1.5", salida=None):
    entorno = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=escala, PYTHONIOENCODING="utf-8")
    entorno.pop("COMPROBANTES_CARPETA", None)
    salida = salida or SALE / f"{que}_{'_'.join(Path(str(d)).name for d in datos)}.txt"
    archivo = open(salida, "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, __file__, "--dentro", que, str(raiz), *map(str, datos)], stdout=archivo,
                            stderr=subprocess.STDOUT, env=entorno), salida


def _esperar(procesos, segundos=100):
    fin = time.time() + segundos
    for p, _ in procesos:
        try:
            p.wait(max(1, fin - time.time()))
        except subprocess.TimeoutExpired:
            p.kill()
    return [([x for x in Path(s).read_text(encoding="utf-8", errors="replace").splitlines() if x.strip() and "Tips:" not in x], p.returncode)
            for p, s in procesos]


def _hoja(archivos, salida, ancho=640, columnas=3):
    """Varias capturas en una sola imagen (verla cuesta lo que una)."""
    from PIL import Image
    fotos = [Image.open(a).convert("RGB") for a in archivos]
    fotos = [f.resize((ancho, round(f.height * ancho / f.width)), Image.LANCZOS) for f in fotos]
    filas = [fotos[i:i + columnas] for i in range(0, len(fotos), columnas)]
    hoja = Image.new("RGB", (columnas * (ancho + 8), sum(max(f.height for f in fila) + 8 for fila in filas)), (255, 0, 255))
    y = 0
    for fila in filas:
        for j, f in enumerate(fila):
            hoja.paste(f, (j * (ancho + 8), y))
        y += max(f.height for f in fila) + 8
    hoja.save(salida)
    return salida


def _vaciar(carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    for f in carpeta.glob("*.png"):
        f.unlink()
    return carpeta


def uso():
    vivo = subprocess.Popen([sys.executable, str(RAIZ / "generador.py"), "--prueba-vivo", str(SALE / "vivo")], stderr=subprocess.STDOUT,
                            stdout=open(SALE / "vivo.txt", "w", encoding="utf-8"), cwd=RAIZ,
                            env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1.5", PYTHONIOENCODING="utf-8",
                                     COMPROBANTES_CARPETA=tempfile.mkdtemp(prefix="comprobantes_")))
    mal = 0
    for lineas, codigo in _esperar([_lanzar("uso", 1), _lanzar("uso", 0, escala="1"), (vivo, SALE / "vivo.txt")]):
        print(lineas[-1] if lineas else "sin respuesta", "" if codigo == 0 else f"(salida {codigo})")
        mal += codigo != 0
    return mal


def fluidez(carga=False):
    antes = SALE / "git"
    subprocess.run(["git", "-c", "safe.directory=*", "worktree", "prune"], cwd=RAIZ, capture_output=True)
    antes.mkdir(exist_ok=True)
    tar = subprocess.run(["git", "-c", "safe.directory=*", "archive", "HEAD"], cwd=RAIZ, capture_output=True, check=True).stdout
    import io
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(antes, filter="data")
    ocupados = [subprocess.Popen([sys.executable, "-c", "import time\nf=time.time()+48\nwhile time.time()<f: pass"])
                for _ in range(os.cpu_count() or 8)] if carga else []
    # una detrás de otra: a la vez se estorbarían
    datos = []
    for raiz in (antes, RAIZ) if not carga else (RAIZ,):
        (lineas, codigo), = _esperar([_lanzar("fluidez", raiz=raiz, salida=SALE / f"fluidez_{raiz.name}.txt")], 60)
        if codigo:
            print(f"{raiz.name}: falló (salida {codigo}):", " ".join(lineas[-2:])[:300])
        medidas = {}
        for x in lineas:
            if x.startswith("@"):
                nombre, tarde, traba = x[1:].split("|")
                medidas.setdefault(nombre, []).append((int(tarde), int(traba)))
        datos.append(medidas)
    for p in ocupados:
        p.kill()
    # (la mejor de dos vueltas: un problema de verdad sale en las dos; lo demás es otro programa que estorbó)
    print(f"cuadros tarde / peor congelón en ms{' (procesador lleno)' if carga else ' · último commit → ahora'} · bien: 0 y menos de 100")
    for nombre in datos[-1]:
        print(f"  {nombre:20}", " → ".join(f"{min(t for t, _ in m[nombre]):3} / {min(c for _, c in m[nombre]):4}" for m in datos if nombre in m))
    return int(not datos[-1])


def movimiento():
    carpeta = _vaciar(SALE / "movimiento")
    (lineas, codigo), = _esperar([_lanzar("movimiento", carpeta)])
    fotos = sorted(carpeta.glob("*.png"))
    if fotos:
        print("mira:", _hoja(fotos, SALE / "movimiento.png", 440))
    if codigo:
        print("falló:", " ".join(lineas[-3:])[:400])
    return codigo


def pantallas():
    """Solo las que cambiaron desde la última vez que se corrió."""
    from PIL import Image, ImageChops
    antes, ahora = _vaciar(SALE / "pantallas_nuevas"), SALE / "pantallas"
    ahora.mkdir(exist_ok=True)
    casos = [((antes, 2293, 912, "Claro"), "1.5"), ((antes, 1146, 912, "Oscuro"), "1.5"), ((antes, 760, 540, "Claro"), "1")]
    procesos = [_lanzar("pantallas", *d, escala=e, salida=SALE / f"pantallas_{d[1]}.txt") for d, e in casos]
    mal = 0
    for lineas, codigo in _esperar(procesos):
        mal += codigo != 0
        if codigo:
            print("falló:", " ".join(lineas[-3:])[:400])
    cambiaron, nuevas = [], sorted(antes.glob("*.png"))
    for f in nuevas:
        vieja = ahora / f.name
        if vieja.exists():
            a, b = Image.open(vieja).convert("RGB"), Image.open(f).convert("RGB")
            dif = ImageChops.difference(a, b).convert("L").point(lambda x: 255 if x > 40 else 0) if a.size == b.size else None
            if dif is not None and dif.histogram()[255] < 1500:
                continue
        cambiaron.append(f)
    print(f"{len(nuevas)} pantallas, {len(cambiaron)} cambiaron" + (f" ({', '.join(f.stem for f in cambiaron[:6])}) · mira: {_hoja(cambiaron, SALE / 'pantallas.png')}" if cambiaron else ""))
    for f in nuevas:
        f.replace(ahora / f.name)
    return mal


def restos():
    carpeta = _vaciar(SALE / "restos")
    casos = [((carpeta, 2293, 912, "Claro"), "1.5"), ((carpeta, 1180, 760, "Oscuro"), "1.25"), ((carpeta, 860, 600, "Claro"), "1")]
    procesos = [_lanzar("restos", *d, escala=e, salida=SALE / f"restos_{d[1]}.txt") for d, e in casos]
    mal, cuantos = 0, 0
    for lineas, codigo in _esperar(procesos, 420):
        halla = [x[1:] for x in lineas if x.startswith("@")]
        cuantos += len(halla)
        mal += bool(codigo or halla)
        print("\n".join(halla))
        if codigo:
            print("errores:", " ".join(x for x in lineas[-4:] if not x.startswith("@"))[:500])
    print(f"restos: {cuantos} (arriba, lo que quedó en pantalla; abajo, lo que debía verse)")
    fotos = sorted(x for x in carpeta.glob("*.png") if not x.name.startswith("estado"))
    if fotos:
        print("mira:", _hoja(fotos, SALE / "restos.png", 560))
    print("estados:", _hoja(sorted(carpeta.glob("estado*_2293_*.png")), SALE / "estados.png", 760))
    return mal


def main():
    if sys.argv[1:2] == ["--dentro"]:
        que, raiz, *datos = sys.argv[2:]
        if que == "uso":
            _uso(raiz, datos[0] == "1")
        elif que == "fluidez":
            _fluidez(raiz)
        elif que == "movimiento":
            _movimiento(raiz, datos[0])
        elif que == "restos":
            _restos(raiz, datos[0], int(datos[1]), int(datos[2]), datos[3])
        else:
            _pantallas(raiz, datos[0], int(datos[1]), int(datos[2]), datos[3])
    sys.stdout.reconfigure(encoding="utf-8")
    SALE.mkdir(exist_ok=True)
    que = sys.argv[1] if len(sys.argv) > 1 else "uso"
    if que not in ("uso", "fluidez", "movimiento", "pantallas", "restos", "todo"):
        return print(__doc__)
    mal = 0
    if que in ("uso", "todo"):
        mal += uso()
    if que in ("fluidez", "todo"):
        mal += fluidez("carga" in sys.argv)
    if que in ("movimiento", "todo"):
        mal += movimiento()
    if que in ("pantallas", "todo"):
        mal += pantallas()
    if que in ("restos", "todo"):
        mal += restos()
    print("detalles:", SALE)
    return mal


if __name__ == "__main__":
    sys.exit(main())
