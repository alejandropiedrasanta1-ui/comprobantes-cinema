"""Comprobantes Cinema Productions — punto de entrada.

  python generador.py                       abre el programa
  python generador.py --autoprueba INFORME  genera un comprobante de cada paquete sin ventana
                                            (sirve para verificar una instalación)
  python generador.py --prueba-vivo CARPETA
                                            prueba la vista en vivo escribiendo como un usuario
                                            y mide cuánto tarda cada cambio en verse
  python generador.py --mudar INFORME [ANTERIOR]
                                            pasa los datos de una instalación anterior a esta carpeta
"""
import sys
import traceback
from datetime import date
from pathlib import Path

import motor
import rutas


def _autoprueba(reporte):
    lineas = []
    try:
        cfg = motor.cargar_config()
        cfg["carpeta_salida"] = str(Path(reporte).parent / "autoprueba")
        for clave in cfg["paquetes"]:
            r = motor.generar(dict(evento="Boda", paquete=clave, festejado="Prueba", lugar="Guatemala",
                                   fecha_evento=date.today(), fecha_comprobante=date.today(),
                                   contacto="+502 0000 0000", total=cfg["paquetes"][clave]["precio"],
                                   monto=600, captura=str(rutas.recurso("recursos/icono.png"))), cfg)
            lineas.append(f"OK {clave} {r}")
    except Exception:
        lineas.append("ERROR " + traceback.format_exc())
    Path(reporte).write_text("\n".join(lineas), encoding="utf-8")
    return 0 if lineas and all(l.startswith("OK") for l in lineas) else 1


def _verificar():
    """Arma la ventana completa sin mostrarla (sirve en la Mac de GitHub Actions)."""
    import os
    if sys.platform != "darwin":
        # En Mac no: la ventana sin bordes usa la vista nativa de Cocoa y se cae en modo offscreen
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    import app
    qa = QApplication(sys.argv)
    ventana = app.Ventana(motor.cargar_config())
    for pagina in (ventana.paquetes, ventana.ajustes):     # se arman al verse: aquí, completas, para probarlas
        while pagina.armar_un_paso():
            pass
    print("OK interfaz:", [ventana.stackedWidget.widget(i).objectName() for i in range(ventana.stackedWidget.count())])
    ventana.close()
    qa.quit()
    return 0


def _capturas(carpeta, solo=None):
    """Abre la ventana con datos de ejemplo inventados y guarda una imagen de cada pantalla."""
    import tempfile
    from PySide6.QtCore import QDate, QEventLoop, QLocale, QTimer, QTranslator, QLibraryInfo
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication
    from qfluentwidgets import FluentTranslator, setThemeColor
    import app
    import registro
    import reservas
    from ui_ajustes import aplicar_tema
    reservas.avisar = lambda: None        # (los clientes inventados no le importan a Cinema Reservas)

    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas.BASE_DATOS = Path(tempfile.mkdtemp()) / "ejemplo.db"
    hoy = date.today()
    ejemplos = [("Valeria López", "XV años", "INTERMEDIO", "Salón Los Arcos", 25, 2200, [600, 800]),
                ("Daniel y Sofía", "Boda", "PREMIUM", "Finca El Zapote", 45, 5200, [600, 4600]),
                ("María y José", "Boda", "COMPLETO", "Hotel Casa Santo Domingo", 70, 3500, [600]),
                ("Convención Anual de Farmacias", "Conferencia", "", "Hotel Camino Real", 81, 4000, []),
                ("Ana y Carlos", "Boda", "ESENCIAL", "Antigua Guatemala", 110, 1500, [600]),
                ("Fernanda Alejandra Castellanos", "Quinceañera", "", "Jardines de San Isidro", 140, 3000, [500]),
                ("Lucía y Andrés", "Boda", "COMPLETO", "Finca La Azotea", 171, 3500, [1000]),
                ("Regina Morales", "XV años", "PREMIUM", "Salón Real", 233, 5200, [2600]),
                ("Paola y Ricardo", "Boda", "COMPLETO", "Villa Flor", 402, 3500, [600]),
                ("Karla y Luis", "Boda", "ESENCIAL", "Mixco", -12, 1500, [600]),
                ("Sofía Martínez", "XV años", "COMPLETO", "Zona 10", -40, 3500, [600, 2900])]
    from datetime import timedelta
    for nombre, evento, paquete, lugar, dias, total, pagos in ejemplos:
        cid = registro.nuevo_cliente(nombre, "+502 5555 0000", evento, paquete, lugar, hoy + timedelta(days=dias), total)
        for i, monto in enumerate(pagos):
            registro.agregar_pago(cid, hoy, monto, "Reserva" if i == 0 else "Abono", "")

    qa = QApplication(sys.argv)
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Guatemala))
    trad = [FluentTranslator(QLocale(QLocale.Spanish, QLocale.Spain)), QTranslator()]
    trad[1].load("qtbase_es", QLibraryInfo.path(QLibraryInfo.TranslationsPath))
    for t in trad:
        qa.installTranslator(t)
    cfg = motor.cargar_config()

    def esperar(ms):
        lazo = QEventLoop()
        QTimer.singleShot(ms, lazo.quit)
        lazo.exec()

    app.configurar_letra()
    captura = str(rutas.recurso("recursos/icono.png"))
    # (tema, tamaño): monitor grande, laptop / MacBook Air y la ventana más chica permitida
    tamanos = [("Claro", "", (1500, 940)), ("Claro", "_laptop", (1180, 700)), ("Claro", "_chica", app.MINIMO), ("Claro", "_ancha", (2293, 902)),
               ("Oscuro", "", (1500, 940))]
    for tema, sufijo, tam in tamanos:
        if solo not in (None, (tema + sufijo).lower()):
            continue
        aplicar_tema(tema)
        setThemeColor(QColor(app.COLOR_MARCA))
        v = app.Ventana(cfg, revisar=False)
        v.setMinimumSize(*app.MINIMO)
        v.resize(*tam)
        v.move(60, 60)
        v.show()
        v.raise_()
        v.activateWindow()
        esperar(1500)
        n = v.nuevo

        def foto(nombre):
            archivo = carpeta / f"{nombre}_{tema.lower()}{sufijo}.png"
            v.grab().save(str(archivo))  # la ventana completa, aunque la pantalla sea más chica
            print("captura:", archivo.name)

        def llenar():
            n.festejado.setText("María y José")
            n.fecha_evento.setDate(QDate.currentDate().addDays(70))
            n.lugar.setText("Hotel Casa Santo Domingo")
            n.telefono.setText("5555 0000")
            n.zona.usar(captura)
        foto("1_agenda")
        v._abrir_nuevo()
        esperar(1500)
        foto("2_nuevo_vacio")
        llenar()
        n.abrir_paquetes()
        n.elegir_paquete("COMPLETO")
        esperar(1100)
        foto("3_paquetes_nuevo")
        n.cerrar_paquetes()
        n.extras = [("cabina360", 1)]       # un extra de ejemplo: se ve en la frase y en el total
        n._poner_extras()
        esperar(1500)
        foto("4_nuevo_lleno")
        if sufijo == "_chica":
            n.ver_comprobante(True)
            esperar(700)
            foto("4b_comprobante")
        v.volver()
        esperar(1500)
        for nombre, quien in (("5_debe", "Valeria López"), ("6_pagado", "Daniel y Sofía"),
                              ("7_otro_evento", "Convención Anual de Farmacias")):
            i = next(i for i, x in enumerate(v.agenda.tira.clientes) if x.festejado == quien)
            v.agenda.tira._abrir(i)
            esperar(1700)
            foto(nombre)
            v.volver()
            esperar(1400)
        for nombre, pagina in (("8_paquetes", v.paquetes), ("9_ajustes", v.ajustes)):
            v.switchTo(pagina)
            esperar(1200)
            foto(nombre)
        v.close()
        esperar(400)
    return 0


def _prueba_vivo(carpeta, cli=None):   # (cli: ya no se usa)
    """Prueba la vista en vivo como un usuario: escribe letra por letra, pone la captura, cambia de
    paquete, usa el zoom y agranda la ventana. Mide cuánto tarda en verse cada cambio, guarda
    capturas de pantalla y un informe (vista_en_vivo.txt). Devuelve 0 si todo se vio a tiempo y sin
    errores."""
    import statistics
    import tempfile
    import time
    from PySide6.QtCore import QEventLoop, Qt, QTimer
    from PySide6.QtWidgets import QApplication
    import app

    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas.BASE_DATOS = Path(tempfile.mkdtemp()) / "prueba.db"
    qa = QApplication(sys.argv)
    app.configurar_letra()
    cfg = motor.cargar_config()
    v = app.Ventana(cfg, revisar=False)
    if hasattr(v, "setMicaEffectEnabled"):
        v.setMicaEffectEnabled(False)
    v.resize(1180, 760)
    v.move(40, 40)
    v.show()
    n = v.nuevo
    t0 = time.perf_counter()
    reloj = lambda: time.perf_counter() - t0
    lineas, errores = [], []

    def anotar(texto):
        lineas.append(texto)
        print(texto, flush=True)

    def esperar(ms):
        lazo = QEventLoop()
        QTimer.singleShot(int(ms), lazo.quit)
        lazo.exec()

    # Cada vista que empieza se anota con los datos que lleva; al verse, cuánto tardó.
    pedidas, vistas = [], []
    vista = n.vista
    orig_render, orig_lista, orig_fallo = vista.dibujar, vista._llego, vista._no_salio

    def render():
        antes = vista.n
        orig_render()
        if vista.n != antes:
            pedidas.append((reloj(), n.festejado.text(), n.lugar.text(), n.paquete, n.zona.ruta, vista.zoom))

    def lista(num, imagen):
        # (en Mac la primera vista puede salir antes de empezar a medir: cuenta desde el inicio)
        inicio, *datos = pedidas.pop(0) if pedidas else (0.0, n.festejado.text(), n.lugar.text(), n.paquete,
                                                         n.zona.ruta, vista.zoom)
        vistas.append((reloj(), reloj() - inicio, *datos))
        orig_lista(num, imagen)

    def fallo(num, msg):
        if pedidas:
            pedidas.pop(0)
        errores.append(msg)
        anotar(f"  ERROR en la vista: {msg.splitlines()[0]}")
        orig_fallo(num, msg)

    vista.dibujar, vista._llego, vista._no_salio = render, lista, fallo
    for reloj_vista in (vista.temporizador, vista.tope):
        reloj_vista.timeout.disconnect()
        reloj_vista.timeout.connect(render)
    vista._motor.lista.disconnect()
    vista._motor.lista.connect(lista, Qt.QueuedConnection)
    vista._motor.fallo.disconnect()
    vista._motor.fallo.connect(fallo, Qt.QueuedConnection)
    v._abrir_nuevo()

    def hasta_ver(condicion, limite=60):
        """Espera a que se vea una vista que cumpla la condición; devuelve el momento o None."""
        fin = time.perf_counter() + limite
        while time.perf_counter() < fin:
            for vista in vistas:
                if condicion(vista):
                    return vista[0]
            esperar(15)
        return None

    def foto(nombre):
        v.grab().save(str(carpeta / f"vivo_{nombre}.png"))

    def escribir(campo, texto, pausa_ms):
        campo.setFocus()
        campo.clear()
        esperar(400)
        del vistas[:]
        inicio = reloj()
        for letra in texto:
            campo.end(False)
            campo.insert(letra)
            ultima = reloj()   # la hora de la tecla, no la de después de la pausa
            esperar(pausa_ms)
        visto = hasta_ver(lambda vi: vi[2:6] == (n.festejado.text(), n.lugar.text(), n.paquete, n.zona.ruta))
        durante = sum(1 for vi in vistas if vi[0] <= ultima)
        tiempos = [vi[1] for vi in vistas]
        if visto is None:
            errores.append(f"no se vio «{texto}»")
            anotar(f"  NO SE VIO el texto final «{texto}»")
        else:
            anotar(f"  {len(texto)} letras en {ultima - inicio:.1f} s · vistas mientras escribía: {durante} · "
                   f"texto final visible {1000 * (visto - ultima):.0f} ms después de la última tecla · "
                   f"cada vista: mediana {1000 * statistics.median(tiempos):.0f} ms, máx {1000 * max(tiempos):.0f} ms")

    def paso(nombre, accion, condicion):
        del vistas[:]
        inicio = reloj()
        accion()
        visto = hasta_ver(condicion)
        if visto is None:
            errores.append(f"{nombre}: no se vio")
            anotar(f"{nombre}: NO SE VIO")
        else:
            anotar(f"{nombre}: visible en {1000 * (visto - inicio):.0f} ms")

    anotar(f"Vista en vivo · {sys.platform} · dibujo propio (sin PhotoCraft)")
    visto = reloj() if vista.hay else hasta_ver(lambda vi: True, 120)   # (ya se veía: salió al abrir)
    anotar(f"Primera vista al abrir: {visto:.1f} s" if visto else "Primera vista al abrir: NO SE VIO")
    if not visto:
        errores.append("primera vista")
    esperar(700)          # (la cortina)
    foto("0_inicio")
    anotar("Nombre, escribiendo normal (8 letras/s):")
    escribir(n.festejado, "Marta Alejandra y José Pérez", 125)
    anotar("Lugar, escribiendo rápido (20 letras/s):")
    escribir(n.lugar, "Hotel Casa Santo Domingo, Antigua", 50)
    foto("1_textos")
    imagen = Path(tempfile.gettempdir()) / "prueba_vivo_captura.png"
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 1600), (40, 120, 200))
    ImageDraw.Draw(im).text((60, 700), "CAPTURA DE PRUEBA", fill="white")
    im.save(imagen)
    paso("Poner la captura del pago", lambda: n.zona.usar(str(imagen)), lambda vi: vi[5] == str(imagen))
    foto("2_captura")
    otro = list(cfg["paquetes"])[-1]
    paso(f"Cambiar al paquete {otro}", lambda: n.elegir_paquete(otro), lambda vi: vi[4] == otro)
    anotar("Nombre en el paquete nuevo:")
    escribir(n.festejado, "Daniel y Sofía", 125)
    foto("3_paquete")
    paso("Zoom (vista más grande y nítida)", vista.alternar_zoom, lambda vi: vi[6] > 1)
    foto("4_zoom")
    vista.alternar_zoom()
    esperar(800)
    v.resize(1500, 940)
    esperar(300)
    if vista.pix and max(vista.pix.width(), vista.pix.height()) + 48 < vista._lado():
        paso("Agrandar la ventana (vista más nítida)", lambda: None, lambda vi: True)
    esperar(500)
    foto("5_ventana_grande")
    if vista.pix:
        motor.guardar_jpg(vista.pix, carpeta / "vivo_ultima_vista.jpg", 90)
    anotar(f"Errores: {len(errores)}")
    anotar("RESULTADO: " + ("OK" if not errores else "FALLÓ · " + " · ".join(errores)))
    (carpeta / "vista_en_vivo.txt").write_text("\n".join(lineas), encoding="utf-8")
    while vista.isRunning():
        esperar(50)
    v.close()
    return 0 if not errores else 1


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--verificar":
        sys.exit(_verificar())
    if len(sys.argv) in (3, 5) and sys.argv[1] == "--prueba-vivo":
        sys.exit(_prueba_vivo(sys.argv[2], sys.argv[4] if len(sys.argv) == 5 and sys.argv[3] == "--cli" else None))
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--capturas":     # (4.º: solo claro, claro_laptop, claro_chica, claro_ancha u oscuro)
        sys.exit(_capturas(*sys.argv[2:]))
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--mudar":       # lo usa el instalador (ver mudanza.py)
        import mudanza
        sys.exit(mudanza.principal(*sys.argv[2:]))
    if len(sys.argv) == 3 and sys.argv[1] == "--autoprueba":
        try:
            import pyi_splash
            pyi_splash.close()
        except ImportError:
            pass
        sys.exit(_autoprueba(sys.argv[2]))
    import app
    sys.exit(app.main())
