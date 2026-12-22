"""Captura del pago arrastrada o pegada desde cualquier lugar: el Explorador/Finder, WhatsApp Web, WhatsApp
de escritorio, Chrome, Edge, Firefox o cualquier página.

Las imágenes de WhatsApp Web tienen direcciones «blob:» que solo existen dentro del navegador: no se pueden
descargar. Al arrastrarlas, Chrome y Edge entregan los bytes de la imagen como «archivo virtual»
(FileContents) y Qt no sabe leerlo (lo pide con lindex -1 y el navegador lo guarda en el 0). Por eso en
Windows la ventana recibe los arrastres directamente con OLE (activar()) y lee todos los formatos;
en Mac, y si algo falla, queda el arrastre normal de Qt con imagen_de_mime().

Además la imagen se puede soltar en cualquier parte de la ventana, no solo en el recuadro."""
import base64
import re
import shutil
import struct
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor, QImage

EXT_IMAGEN = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".heic", ".tif", ".tiff")
CARPETA = Path(tempfile.gettempdir()) / "Comprobantes Cinema - capturas"
MAX_BYTES = 40 * 1024 * 1024


# ---------------------------------------------------------------- guardar bytes como archivo
def _extension(datos):
    if datos[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return ".webp"
    if datos[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if datos[:2] == b"BM":
        return ".bmp"
    return None


def _limpiar_viejas():
    """Borra las capturas temporales de hace más de una semana (las de los comprobantes ya están dentro
    de cada JPG)."""
    try:
        limite = time.time() - 7 * 86400
        for d in CARPETA.iterdir():
            if d.is_dir() and d.stat().st_mtime < limite:
                shutil.rmtree(d, ignore_errors=True)
    except OSError:
        pass


def guardar_bytes(datos, nombre=None):
    """Guarda la imagen en una carpeta temporal propia y devuelve su ruta (None si no es una imagen)."""
    if not datos or len(datos) > MAX_BYTES:
        return None
    img = QImage.fromData(datos)
    if img.isNull():
        return None
    ext = _extension(datos)
    if not ext:                                     # formato raro que Qt sí abre: se guarda como PNG
        datos, ext = None, ".png"
    base = Path(nombre or "").stem
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", base).strip()[:60] or "captura del pago"
    _limpiar_viejas()
    carpeta = CARPETA / str(time.time_ns())
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{base}{ext}"
    if datos is None:
        img.save(str(ruta))
    else:
        ruta.write_bytes(datos)
    return str(ruta)


def guardar_qimage(img, nombre="captura del pago"):
    if img is None or img.isNull():
        return None
    _limpiar_viejas()
    carpeta = CARPETA / str(time.time_ns())
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{nombre}.png"
    return str(ruta) if img.save(str(ruta)) else None


def _de_html(html):
    """Imagen incrustada en el HTML del arrastre (<img src="data:image/...;base64,...">)."""
    m = re.search(r'src\s*=\s*["\']data:image/[\w.+-]+;base64,([A-Za-z0-9+/=\s]+)["\']', html or "")
    if m:
        try:
            return guardar_bytes(base64.b64decode(re.sub(r"\s+", "", m.group(1))))
        except (ValueError, OSError):
            return None
    return None


def _url_de_html(html):
    m = re.search(r'<img[^>]+src\s*=\s*["\'](https?://[^"\']+)["\']', html or "", re.I)
    return m.group(1).replace("&amp;", "&") if m else None


def descargar(url):
    """Descarga una imagen de internet (no sirve para las «blob:» de WhatsApp Web, que no salen del
    navegador). Devuelve la ruta o None."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return None
    try:
        import urllib.request      # aquí y no arriba: tarda ~30 ms en cargar y casi nunca hace falta
        pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pedido, timeout=12) as r:
            datos = r.read(MAX_BYTES + 1)
        nombre = Path(url.split("?")[0]).name
        return guardar_bytes(datos, nombre)
    except Exception:
        return None


# ---------------------------------------------------------------- arrastre normal de Qt (Mac y respaldo)
def mime_util(mime):
    """¿El arrastre trae algo que podría ser una imagen?"""
    if mime.hasImage():
        return True
    for u in mime.urls():
        if u.isLocalFile() and u.toLocalFile().lower().endswith(EXT_IMAGEN):
            return True
        if u.scheme() in ("http", "https", "blob"):
            return True
    formatos = mime.formats()
    return mime.hasHtml() or any("FileContents" in f or f.startswith("image/") for f in formatos)


def imagen_de_mime(mime):
    """La imagen de un arrastre o del portapapeles, guardada como archivo. Devuelve (ruta, url_pendiente):
    url_pendiente es una dirección de internet para descargar aparte si no vino la imagen misma."""
    for u in mime.urls():
        ruta = u.toLocalFile()
        if ruta and ruta.lower().endswith(EXT_IMAGEN) and Path(ruta).is_file():
            return ruta, None
    for f in mime.formats():
        if "FileContents" in f or (f.startswith("image/") and f != "image/x-qt-image"):
            ruta = guardar_bytes(bytes(mime.data(f)))
            if ruta:
                return ruta, None
    if mime.hasImage():
        ruta = guardar_qimage(QImage(mime.imageData()))
        if ruta:
            return ruta, None
    if mime.hasHtml():
        ruta = _de_html(mime.html())
        if ruta:
            return ruta, None
    url = _url_de_html(mime.html() if mime.hasHtml() else "")
    if not url:
        url = next((u.toString() for u in mime.urls() if u.scheme() in ("http", "https")), None)
    return None, url


def descargar_y_usar(url, usar, fallo):
    """Descarga en otro hilo (la ventana no se congela) y llama a usar(ruta) o fallo() en la ventana."""
    resultado = {}
    hilo = threading.Thread(target=lambda: resultado.setdefault("ruta", descargar(url)), daemon=True)
    hilo.start()
    reloj = QTimer()

    def revisar():
        if hilo.is_alive():
            return
        reloj.stop()
        reloj.deleteLater()
        ruta = resultado.get("ruta")
        usar(ruta) if ruta else fallo()

    reloj.timeout.connect(revisar)
    reloj.start(100)
    descargar_y_usar._relojes = getattr(descargar_y_usar, "_relojes", set()) | {reloj}


# ---------------------------------------------------------------- Windows: arrastre directo con OLE
if sys.platform == "win32":
    try:
        import pythoncom
        import win32clipboard
        import win32con
        _HAY_OLE = True
    except ImportError:              # sin pywin32: queda el arrastre de Qt
        _HAY_OLE = False
else:
    _HAY_OLE = False

DROPEFFECT_NONE, DROPEFFECT_COPY = 0, 1


def _cf(nombre):
    return win32clipboard.RegisterClipboardFormat(nombre)


def _formatos(datos):
    """Formatos que ofrece el arrastre: {cf: [lindex…]}."""
    hay = {}
    try:
        lista = datos.EnumFormatEtc(pythoncom.DATADIR_GET)
        while True:
            fe = lista.Next(1)
            if not fe:
                break
            cf, _, _, lindex, _ = fe[0]
            hay.setdefault(cf, []).append(lindex)
    except pythoncom.com_error:
        pass
    return hay


def _leer(datos, cf, lindex=-1):
    """Bytes de un formato (memoria global o IStream); None si no se puede."""
    tymed = pythoncom.TYMED_HGLOBAL | pythoncom.TYMED_ISTREAM
    try:
        med = datos.GetData((cf, None, pythoncom.DVASPECT_CONTENT, lindex, tymed))
    except pythoncom.com_error:
        return None
    try:
        if med.tymed == pythoncom.TYMED_ISTREAM:
            partes, total = [], 0
            while total <= MAX_BYTES:
                trozo = med.data.Read(1 << 20)
                if not trozo:
                    break
                partes.append(trozo)
                total += len(trozo)
            return b"".join(partes)
        return bytes(med.data)
    except Exception:
        return None


def _rutas_hdrop(b):
    """Archivos de un CF_HDROP (estructura DROPFILES)."""
    if not b or len(b) < 20:
        return []
    inicio, ancho = struct.unpack_from("<I", b, 0)[0], struct.unpack_from("<I", b, 16)[0]
    texto = b[inicio:].decode("utf-16-le" if ancho else "mbcs", errors="ignore")
    return [r for r in texto.split("\x00") if r]


def _nombre_descriptor(b):
    """Nombre del primer archivo de un FileGroupDescriptorW (el cFileName empieza en el byte 76)."""
    if not b or len(b) < 76 + 2:
        return None
    nombre = b[76:76 + 520].decode("utf-16-le", errors="ignore").split("\x00")[0]
    return nombre or None


def _dib_a_bmp(dib):
    if not dib or len(dib) < 40:
        return None
    tam_cab, bits, compresion, colores = (struct.unpack_from("<I", dib, 0)[0], struct.unpack_from("<H", dib, 14)[0],
                                          struct.unpack_from("<I", dib, 16)[0], struct.unpack_from("<I", dib, 32)[0])
    paleta = colores or ((1 << bits) if bits <= 8 else 0)
    extra = 12 if compresion == 3 and tam_cab == 40 else 0
    desplazamiento = 14 + tam_cab + extra + 4 * paleta
    return b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, desplazamiento) + dib


def extraer(datos):
    """La imagen de un IDataObject de OLE. Devuelve (ruta, url_pendiente)."""
    hay = _formatos(datos)
    # 1) archivos de verdad (Explorador, Firefox, WhatsApp de escritorio)
    if win32con.CF_HDROP in hay:
        for r in _rutas_hdrop(_leer(datos, win32con.CF_HDROP)):
            if r.lower().endswith(EXT_IMAGEN) and Path(r).is_file():
                return r, None
    # 2) archivo virtual: la imagen misma (Chrome, Edge y WhatsApp Web, aunque la dirección sea «blob:»)
    cf_contenido = _cf("FileContents")
    if cf_contenido in hay:
        nombre = _nombre_descriptor(_leer(datos, _cf("FileGroupDescriptorW")))
        for lindex in dict.fromkeys(hay[cf_contenido] + [0, -1]):
            ruta = guardar_bytes(_leer(datos, cf_contenido, lindex), nombre)
            if ruta:
                return ruta, None
    # 3) la imagen como dibujo (PNG o mapa de bits)
    for nombre in ("PNG", "image/png", "JFIF", "image/jpeg"):
        cf = _cf(nombre)
        if cf in hay:
            ruta = guardar_bytes(_leer(datos, cf))
            if ruta:
                return ruta, None
    for cf in (win32con.CF_DIBV5, win32con.CF_DIB):
        if cf in hay:
            ruta = guardar_bytes(_dib_a_bmp(_leer(datos, cf)))
            if ruta:
                return ruta, None
    # 4) HTML con la imagen incrustada, o la dirección para descargarla
    html = ""
    cf_html = _cf("HTML Format")
    if cf_html in hay:
        html = (_leer(datos, cf_html) or b"").decode("utf-8", errors="ignore")
        ruta = _de_html(html)
        if ruta:
            return ruta, None
    url = _url_de_html(html)
    if not url:
        for nombre, cod in (("UniformResourceLocatorW", "utf-16-le"), ("UniformResourceLocator", "mbcs")):
            cf = _cf(nombre)
            if cf in hay:
                texto = (_leer(datos, cf) or b"").decode(cod, errors="ignore").split("\x00")[0].strip()
                if texto.lower().startswith(("http://", "https://")):
                    url = texto
                    break
    return None, url


def _ofrece_imagen(datos):
    hay = _formatos(datos)
    nombres = ("FileContents", "PNG", "image/png", "JFIF", "HTML Format", "UniformResourceLocatorW",
               "UniformResourceLocator")
    return bool({win32con.CF_HDROP, win32con.CF_DIB, win32con.CF_DIBV5} & set(hay)) or \
        any(_cf(n) in hay for n in nombres)


class _Destino:
    """IDropTarget de la ventana principal (Windows). ventana.zona_para_soltar(preparar) dice dónde va la
    imagen según la pantalla abierta (o None si ahí no se espera una captura)."""
    _public_methods_ = ["DragEnter", "DragOver", "DragLeave", "Drop"]
    _com_interfaces_ = [pythoncom.IID_IDropTarget] if _HAY_OLE else []

    def __init__(self, ventana):
        self.ventana = ventana
        self.zona = None
        self.ofrece = False

    def _marcar(self, zona):
        if self.zona is not None and self.zona is not zona:
            self.zona._arrastre(False)
        self.zona = zona
        if zona is not None:
            zona._arrastre(True)

    def DragEnter(self, datos, teclas, punto, efecto):
        try:
            self.ofrece = _ofrece_imagen(datos)
            zona = self.ventana.zona_para_soltar(preparar=True) if self.ofrece else None
            self._marcar(zona)
            return DROPEFFECT_COPY if zona is not None else DROPEFFECT_NONE
        except Exception:
            traceback.print_exc()
            return DROPEFFECT_NONE

    def DragOver(self, teclas, punto, efecto):
        return DROPEFFECT_COPY if (self.ofrece and self.zona is not None) else DROPEFFECT_NONE

    def DragLeave(self):
        self._marcar(None)

    def Drop(self, datos, teclas, punto, efecto):
        zona = self.zona
        self._marcar(None)
        if zona is None:
            return DROPEFFECT_NONE
        try:
            ruta, url = extraer(datos)      # aquí, mientras el arrastre existe; lo demás, después
        except Exception:
            traceback.print_exc()
            ruta, url = None, None
        QTimer.singleShot(0, lambda: entregar(zona, ruta, url))
        return DROPEFFECT_COPY


def entregar(zona, ruta, url):
    """Pone la imagen en el recuadro; si solo vino una dirección de internet, la descarga primero."""
    if ruta:
        zona.usar(ruta)
    elif url:
        descargar_y_usar(url, zona.usar, lambda: zona.sin_imagen(descarga=True))
    else:
        zona.sin_imagen()


_activos = {}


def activar(ventana):
    """Windows: la ventana recibe los arrastres con OLE (lee la imagen de WhatsApp Web). Devuelve True si
    quedó activo; si no, sigue el arrastre normal de Qt."""
    if not _HAY_OLE:
        return False
    try:
        from win32com.server.util import wrap
        hwnd = int(ventana.winId())
        destino = wrap(_Destino(ventana), pythoncom.IID_IDropTarget)
    except Exception:
        traceback.print_exc()
        return False
    try:
        pythoncom.RevokeDragDrop(hwnd)            # el de Qt (no sabe leer los archivos virtuales)
    except pythoncom.com_error:
        pass
    try:
        pythoncom.RegisterDragDrop(hwnd, destino)
        _activos[hwnd] = destino                  # que no se libere
        return True
    except Exception:
        traceback.print_exc()
        ventana.setAcceptDrops(False)             # vuelve a poner el de Qt
        ventana.setAcceptDrops(True)
        return False
