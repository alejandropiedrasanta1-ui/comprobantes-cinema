"""Lo que comparten las pantallas: teléfonos, WhatsApp, copiar, avisos, el hilo que genera y la rejilla."""
import re
import subprocess
import sys
import threading
import traceback

from pathlib import Path

from PySide6.QtCore import QMimeData, QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QImageReader
from PySide6.QtWidgets import QApplication

import motor
import respaldo

# Atajos de teclado como se escriben en cada sistema (en Mac la tecla es ⌘)
CTRL = "⌘" if sys.platform == "darwin" else "Ctrl+"
EXT_IMAGEN = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
NOMBRES_PAQUETE = {"ESENCIAL": "Esencial", "INTERMEDIO": "Intermedio", "COMPLETO": "Completo",
                   "PREMIUM": "Premium"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def q(valor):
    return motor.quetzales(valor)


def formatear_telefono(texto):
    """+502 1234 5678 a partir de lo que se escriba (8 dígitos o 502 + 8 dígitos)."""
    d = re.sub(r"\D", "", texto)
    if len(d) == 8:
        d = "502" + d
    if len(d) == 11 and d.startswith("502"):
        return f"+502 {d[3:7]} {d[7:]}"
    return texto.strip()


def telefono_corto(texto):
    """«5555 0000» para un número de Guatemala (así se dice); cualquier otro, tal cual."""
    d = digitos_telefono(texto)
    return f"{d[3:7]} {d[7:]}" if len(d) == 11 and d.startswith("502") else texto.strip()


def digitos_telefono(texto):
    d = re.sub(r"\D", "", texto)
    return "502" + d if len(d) == 8 else d


def abrir(ruta):
    if ruta and Path(ruta).exists():
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))


def mostrar_en_carpeta(ruta):
    """Abre la carpeta del archivo con el archivo ya marcado (Explorador en Windows, Finder en Mac)."""
    ruta = Path(ruta) if ruta else None
    if not ruta or not ruta.exists():
        return
    try:
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{ruta}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(ruta)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta.parent)))
    except OSError:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta.parent)))


def abrir_carpeta_si_toca(cfg, ruta, espera_ms=900):
    """Tras generar: abre la carpeta del comprobante (Ajustes › «Abrir la carpeta al terminar»). Espera un
    poco para que primero se vea el «¡Comprobante listo!»."""
    if cfg.get("abrir_carpeta", True):
        QTimer.singleShot(espera_ms, lambda: mostrar_en_carpeta(ruta))


def mitad_para_copiar(img):
    """La imagen que se copia: a la mitad si es el comprobante grande (ver copiar_imagen). Se prepara en el hilo
    que lo dibuja: así la ventana no tiene que volver a leer el JPG."""
    if img is None or img.isNull() or img.height() <= 3600:
        return img
    return img.scaled(img.width() // 2, img.height() // 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def copiar_imagen(ruta, imagen=None):
    """Copia el comprobante: como imagen (WhatsApp Web/Escritorio) y como archivo. La imagen va a la mitad
    (2480×3508, igual de nítida en un chat, que la reduce de todas formas): la de tamaño completo
    (4960×7016) congelaba la ventana casi un segundo. El archivo copiado es el completo.
    imagen: la mitad ya preparada (mitad_para_copiar); si no se da, se lee del JPG."""
    if imagen is None or imagen.isNull():
        lector = QImageReader(str(ruta))
        tam = lector.size()
        if tam.isValid() and tam.height() > 3600:
            lector.setScaledSize(tam / 2)   # el JPG se decodifica directo a la mitad (rápido)
        imagen = lector.read()
    datos = QMimeData()
    datos.setImageData(imagen)
    datos.setUrls([QUrl.fromLocalFile(str(ruta))])
    QApplication.clipboard().setMimeData(datos)


def aviso(padre, tipo, titulo, texto="", duracion=4000):
    """Un aviso corto abajo de la ventana (ver piezas.Aviso)."""
    from piezas import Aviso      # (piezas no depende de esto: se importa aquí para que siga así)
    barra = Aviso(padre.window(), tipo, titulo, texto)
    barra.mostrar(duracion)
    return barra


class _Mensajero(QObject):
    """Lleva a la ventana lo que terminó en otro hilo."""
    listo = Signal(object)

    @Slot(object)
    def hacer(self, f):
        f()


_mensajero = None


def en_otro_hilo(hacer, despues=None):
    """hacer() en un hilo aparte, para que la ventana no se trabe, y luego despues(lo que devolvió) otra vez en la ventana. Si se
    cierra el programa, primero se termina."""
    global _mensajero
    if _mensajero is None:
        _mensajero = _Mensajero()
        _mensajero.listo.connect(_mensajero.hacer, Qt.QueuedConnection)

    def correr():
        try:
            r = hacer()
        except Exception:
            traceback.print_exc()
            r = None
        if despues is not None:
            try:
                _mensajero.listo.emit(lambda: despues(r))
            except RuntimeError:         # la ventana ya no existe
                pass
    threading.Thread(target=correr).start()


def respaldar(pagina, cfg, ruta=None):
    """La copia de seguridad (del comprobante, si se da, y del historial) sin frenar la ventana: en una memoria USB o una carpeta
    de la nube tarda, y era justo al decir «Listo.»."""
    donde = {"carpeta_respaldo": cfg.get("carpeta_respaldo")}

    def avisar(error):
        if error:
            QTimer.singleShot(1500, pagina, lambda: aviso(pagina, "warning", "Respaldo", error, 9000))
    en_otro_hilo(lambda: respaldo.guardar(donde, ruta), avisar)


class Trabajo(QThread):
    """Dibuja el comprobante (o la vista previa) sin congelar la ventana. Al terminar deja listo, en este
    hilo: imagen (el comprobante dibujado), mitad (la que se copia) y pantalla (del tamaño tam_pantalla, en
    píxeles reales): la ventana ya no vuelve a leer el JPG (la trababa casi un segundo justo al decir «¡Listo!»)."""
    listo = Signal(str)
    fallo = Signal(str)

    def __init__(self, datos, cfg, destino=None, calidad=None, vista=False, lado=None, tam_pantalla=None):
        super().__init__()
        self.datos, self.cfg, self.destino, self.calidad, self.vista = datos, cfg, destino, calidad, vista
        self.lado = lado
        self.tam_pantalla = tam_pantalla
        self.imagen = self.mitad = self.pantalla = None

    def run(self):
        try:
            if self.vista:  # vista en vivo: en memoria, del tamaño de la pantalla
                self.imagen = motor.generar_vista(self.datos, self.cfg, self.lado)
                ruta = Path(self.destino).with_suffix(".jpg")   # se escribe solo si se abre afuera (ver ui_nuevo)
            else:
                ruta, self.imagen = motor.generar_imagen(self.datos, self.cfg, self.destino, self.calidad)
                self.mitad = mitad_para_copiar(self.imagen)
                if self.tam_pantalla:
                    self.pantalla = self.imagen.scaled(*self.tam_pantalla, Qt.KeepAspectRatio,
                                                       Qt.SmoothTransformation)
            self.listo.emit(str(ruta))
        except Exception as e:  # se muestra al usuario
            traceback.print_exc()
            self.fallo.emit(str(e))


def servicio_legible(titulo, detalle=""):
    """Texto de un servicio para la pantalla (el de la plantilla PSD no cambia):
    «Cobertura en» + «(Maquillaje - ceremonia - fiesta)» → «Cobertura», «Maquillaje, ceremonia y fiesta»."""
    titulo = titulo.strip()
    if titulo.lower().endswith(" en"):
        titulo = titulo[:-3]
    detalle = (detalle or "").strip().strip("()").strip()
    partes = [x.strip() for x in detalle.split(" - ") if x.strip()]
    if len(partes) > 1:
        detalle = ", ".join(partes[:-1]) + " y " + partes[-1]
    if detalle:
        detalle = detalle[0].upper() + detalle[1:]
    return titulo, detalle
