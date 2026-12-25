"""Lo que comparten las pantallas: teléfonos, WhatsApp, copiar, avisos, el hilo que genera y la rejilla."""
import re
import subprocess
import sys
import traceback

from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QMimeData, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImageReader
from PySide6.QtWidgets import QApplication, QGridLayout, QLayout, QWidget
from qfluentwidgets import SpinBox

import motor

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


def abrir_whatsapp(telefono, nombre):
    """Abre el chat de WhatsApp del cliente con un saludo; el comprobante queda copiado para pegar."""
    numero = digitos_telefono(telefono)
    if len(numero) < 10:
        return False
    texto = f"Hola {nombre.strip()}, les compartimos su comprobante de pago. ¡Gracias por confiar en Cinema Productions!"
    QDesktopServices.openUrl(QUrl(f"https://wa.me/{numero}?text={quote(texto)}"))
    return True


def aviso(padre, tipo, titulo, texto="", duracion=4000):
    """Un aviso corto abajo de la ventana (ver piezas.Aviso)."""
    from piezas import Aviso      # (piezas no depende de esto: se importa aquí para que siga así)
    barra = Aviso(padre.window(), tipo, titulo, texto)
    barra.mostrar(duracion)
    return barra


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


class Monto(SpinBox):
    """Campo de quetzales (Q 3,500). Corrige que, con PySide6 6.12, el texto interno del SpinBox
    de Fluent-Widgets queda de 1 px de ancho y el número no se ve."""
    ANCHO_BOTONES = 76

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 1_000_000)
        self.setSingleStep(100)
        self.setPrefix("Q ")
        self.setGroupSeparatorShown(True)

    def _ajustar(self):
        self.lineEdit().setGeometry(0, 0, max(self.width() - self.ANCHO_BOTONES, 20), self.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ajustar()

    def showEvent(self, e):
        super().showEvent(e)
        self._ajustar()

    def changeEvent(self, e):
        super().changeEvent(e)
        self._ajustar()


class Rejilla(QWidget):
    """Coloca widgets en columnas que se reacomodan solas según el ancho disponible:
    en pantallas grandes van lado a lado y en ventanas chicas (MacBook, laptops) pasan a una sola columna."""

    def __init__(self, widgets=(), max_columnas=2, ancho_min=240, espacio=12, parent=None, validas=None,
                 misma_altura=False):
        super().__init__(parent)
        self.max_columnas = max_columnas
        self.misma_altura = misma_altura     # las tarjetas de una fila se estiran al alto de la más alta
        self.validas = sorted(validas) if validas else None   # p. ej. (1, 2, 4): nunca 3 + 1 sueltas
        self.ancho_min = ancho_min
        self.columnas = 0
        self.widgets = []
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setHorizontalSpacing(espacio)
        self.g.setVerticalSpacing(espacio)
        # la rejilla puede quedar más angosta que sus columnas actuales: así se entera de que debe reacomodarse
        self.g.setSizeConstraint(QLayout.SetNoConstraint)
        for w in widgets:   # todas juntas y se acomodan una sola vez (no una vez por cada tarjeta)
            self.widgets.append(w)
            w.setParent(self)
        if self.widgets:
            self._acomodar(forzar=True)

    def agregar(self, w):
        self.widgets.append(w)
        w.setParent(self)
        self._acomodar(forzar=True)

    def _columnas_para(self, ancho):
        esp = self.g.horizontalSpacing()
        n = max(1, min(self.max_columnas, (ancho + esp) // (self.ancho_min + esp)))
        if self.validas:
            n = max([v for v in self.validas if v <= n] or [1])
        return n

    def _acomodar(self, forzar=False):
        cols = self._columnas_para(self.width()) if self.width() > 1 else self.max_columnas
        if cols == self.columnas and not forzar:
            return
        self.columnas = cols
        for w in self.widgets:
            self.g.removeWidget(w)
        for i, w in enumerate(self.widgets):
            if self.misma_altura:
                self.g.addWidget(w, i // cols, i % cols)
            else:
                self.g.addWidget(w, i // cols, i % cols, Qt.AlignTop)
        for c in range(self.max_columnas):
            self.g.setColumnStretch(c, 1 if c < cols else 0)
        self.updateGeometry()

    def minimumSizeHint(self):
        ancho = max((w.minimumSizeHint().width() for w in self.widgets), default=0)
        return QSize(min(ancho, self.ancho_min), self.g.minimumSize().height())

    def sizeHint(self):
        return self.g.sizeHint()   # una sola consulta: medir la rejilla es lo más caro al abrir

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar()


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
