"""Enviar un comprobante por WhatsApp Web, en Google Chrome: abre el chat del cliente con el mensaje ya escrito y pega la
imagen. El último toque —mandarlo— siempre lo da la persona.

  mensaje(...)      lo que dice, según sea reserva, abono, pago final o un recordatorio
  abrir_chat(...)   Chrome (o el navegador de siempre) directo en el chat de ese número
  Pegar             (Windows) espera a que el chat esté abierto y pega el comprobante
  mandar(...)       todo lo anterior junto; un envío a la vez

Pegar solo hace algo si la ventana de enfrente es WhatsApp y el cursor está en el cuadro donde ya está escrito este
mensaje: así la imagen nunca cae en otro chat ni en otra parte. Si no llega a verlo, no toca nada y la imagen queda copiada."""
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QCoreApplication, QObject, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from ui_comun import MESES, copiar_imagen, digitos_telefono, q

ESPERA = 90                  # segundos: WhatsApp Web puede tardar en cargar (o pedir «Usar aquí»)


# ================= El mensaje =================
def _saludo(hora):
    return "Buenos días" if 5 <= hora < 12 else "Buenas tardes" if 12 <= hora < 19 else "Buenas noches"


def _de_que(evento, nombre):
    """«la boda de Andrea y Luis», «los XV años de Regina»: a quien se le escribe puede ser la mamá, así que no se le saluda
    por ese nombre."""
    e, nombre = (evento or "").lower(), nombre.strip()
    que = "los XV años" if "xv" in e or "quince" in e else "la boda" if "boda" in e else "el evento"
    return f"{que} de {nombre}" if nombre else que


def mensaje(evento, nombre, fecha, lugar="", concepto="", monto=0, saldo=0, ahora=None):
    """concepto: «Reserva», «Abono», «Pago Final»… o "" si no va ningún comprobante (recuerda lo que falta)."""
    evento_de = _de_que(evento, nombre)
    cuando = f"el {fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"
    donde = f" en {lugar.strip()}" if (lugar or "").strip() else ""
    hola = f"{_saludo((ahora or datetime.now()).hour)}, le saluda *Cinema Productions*."
    gracias = "Quedo a sus órdenes para cualquier consulta. ¡Gracias por su confianza!"
    if not concepto:
        return "\n\n".join((hola, f"Le recuerdo que queda un saldo pendiente de *{q(saldo)}* para {evento_de}, {cuando}{donde}.", gracias))
    c = concepto.lower()
    que = "su reserva" if "reserva" in c else "su pago final" if "final" in c or saldo <= 0 else "su abono"
    cuentas = [f"• Recibido: *{q(monto)}*"]
    cuentas.append(f"• Saldo pendiente: *{q(saldo)}*" if saldo > 0 else "• Su evento queda pagado por completo ✅")
    partes = [hola, f"Le comparto el comprobante de {que} para {evento_de}, {cuando}{donde}.", "\n".join(cuentas)]
    if que == "su reserva":
        partes.append("Con esto, su fecha queda apartada.")
    return "\n\n".join((*partes, gracias))


# ================= El chat =================
def numero(telefono):
    """El número como lo pide WhatsApp (con el código del país), o "" si no sirve. Si hay varios, el primero que sirva."""
    for uno in re.split(r"[/,;|]|\s[yo]\s", telefono or ""):
        d = digitos_telefono(re.sub(r"\D", "", uno).removeprefix("00"))
        if 10 <= len(d) <= 15:
            return d
    return ""


def _chrome():
    """Google Chrome, si está instalado."""
    if sys.platform == "win32":
        import winreg
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(raiz, r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
                    ruta = winreg.QueryValueEx(k, None)[0]
                    if Path(ruta).is_file():
                        return ruta
            except OSError:
                pass
    elif sys.platform == "darwin" and Path("/Applications/Google Chrome.app").exists():
        return "/Applications/Google Chrome.app"
    return None


def abrir_chat(num, texto):
    """El chat de ese número en WhatsApp Web, con el texto ya escrito (sin mandarlo)."""
    url = f"https://web.whatsapp.com/send?phone={num}&text={quote(texto)}&type=phone_number&app_absent=1"
    chrome = _chrome()
    try:
        if chrome and sys.platform == "win32":
            subprocess.Popen([chrome, url], close_fds=True)
            return
        if chrome:
            subprocess.Popen(["open", "-a", chrome, url])
            return
    except OSError:
        traceback.print_exc()
    QDesktopServices.openUrl(QUrl(url))


# ================= Pegar la imagen (Windows) =================
def _plano(t):
    """Un texto sin espacios, saltos ni los asteriscos de la negrita, para comparar."""
    return "".join(ch for ch in (t or "") if ch.isalnum()).lower()


class _Vista:
    """Lo que Windows cuenta de la ventana de enfrente (UI Automation, por COM y sin otras librerías): en qué cuadro está el
    cursor y qué tiene escrito. Es lo mismo que usan los lectores de pantalla."""
    EDITABLE = 50004                          # UIA_EditControlTypeId

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct, self.w = ctypes, wintypes
        self.u32, self.ole, self.aut = ctypes.windll.user32, ctypes.windll.ole32, ctypes.windll.oleaut32
        self.u32.GetForegroundWindow.restype = wintypes.HWND
        self.u32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        self.aut.SysStringLen.argtypes = self.aut.SysFreeString.argtypes = (ctypes.c_void_p,)
        self.ole.CoInitializeEx(None, 0)

        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

        def guid(t):
            g = GUID()
            self.ole.CLSIDFromString(ctypes.c_wchar_p(t), ctypes.byref(g))
            return g
        self.uia = ctypes.c_void_p()
        r = self.ole.CoCreateInstance(ctypes.byref(guid("{ff48dba4-60ef-4201-aa87-54103eef594e}")), None, 1,
                                      ctypes.byref(guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")), ctypes.byref(self.uia))
        if r < 0 or not self.uia:
            raise OSError(f"UI Automation: {r & 0xFFFFFFFF:#x}")

    def _llamar(self, objeto, i, tipos, *args):
        """El método número i de un objeto COM. Devuelve su HRESULT."""
        tabla = self.ct.cast(objeto, self.ct.POINTER(self.ct.POINTER(self.ct.c_void_p))).contents
        return self.ct.WINFUNCTYPE(self.ct.c_long, self.ct.c_void_p, *tipos)(tabla[i])(objeto, *args)

    def soltar(self, objeto):
        if objeto:
            self._llamar(objeto, 2, ())

    def cerrar(self):
        self.soltar(self.uia)
        self.uia = None
        self.ole.CoUninitialize()

    def titulo(self):
        b = self.ct.create_unicode_buffer(512)
        self.u32.GetWindowTextW(self.u32.GetForegroundWindow(), b, 512)
        return b.value

    def cursor(self):
        """El elemento donde está el cursor (hay que soltarlo), o None."""
        e = self.ct.c_void_p()
        r = self._llamar(self.uia, 8, (self.ct.POINTER(self.ct.c_void_p),), self.ct.byref(e))
        return e if r >= 0 and e else None

    def es_cuadro(self, e):
        n = self.ct.c_int()
        return self._llamar(e, 21, (self.ct.POINTER(self.ct.c_int),), self.ct.byref(n)) >= 0 and n.value == self.EDITABLE

    def _cadena(self, s):
        t = self.ct.wstring_at(s, self.aut.SysStringLen(s))
        self.aut.SysFreeString(s)
        return t

    def nombre(self, e):
        """Cómo se llama ese cuadro («Añade un comentario»)."""
        s = self.ct.c_void_p()
        return self._cadena(s) if self._llamar(e, 23, (self.ct.POINTER(self.ct.c_void_p),), self.ct.byref(s)) >= 0 and s else ""

    def texto(self, e):
        """Lo escrito en ese cuadro."""
        ct, patron = self.ct, self.ct.c_void_p()
        if self._llamar(e, 16, (ct.c_int, ct.POINTER(ct.c_void_p)), 10014, ct.byref(patron)) < 0 or not patron:
            return ""
        todo, s = ct.c_void_p(), ct.c_void_p()
        try:
            if self._llamar(patron, 7, (ct.POINTER(ct.c_void_p),), ct.byref(todo)) < 0 or not todo:
                return ""
            if self._llamar(todo, 12, (ct.c_int, ct.POINTER(ct.c_void_p)), 4000, ct.byref(s)) < 0 or not s:
                return ""
            return self._cadena(s)
        finally:
            self.soltar(todo)
            self.soltar(patron)

    def mismo(self, a, b):
        n = self.ct.c_int()
        P = self.ct.c_void_p
        return self._llamar(self.uia, 3, (P, P, self.ct.POINTER(self.ct.c_int)), a, b, self.ct.byref(n)) >= 0 and bool(n.value)

    def pegar(self):
        """Ctrl+V en la ventana de enfrente (espera a que nadie tenga una tecla de esas apretada)."""
        for _ in range(40):
            if not any(self.u32.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
                break
            time.sleep(0.05)
        for tecla, sube in ((0x11, 0), (0x56, 0), (0x56, 2), (0x11, 2)):
            self._tecla(tecla, sube)
            time.sleep(0.02)

    def _tecla(self, vk, sube):
        """Una tecla como las del teclado de verdad: con su código físico, que es el que miran los navegadores."""
        ct, w = self.ct, self.w

        class Tecla(ct.Structure):
            _fields_ = [("vk", w.WORD), ("fisica", w.WORD), ("como", w.DWORD), ("cuando", w.DWORD), ("mas", ct.c_size_t)]

        class Que(ct.Union):
            _fields_ = [("tecla", Tecla), ("tamano", ct.c_ubyte * 32)]

        class Entrada(ct.Structure):
            _fields_ = [("tipo", w.DWORD), ("que", Que)]
        e = Entrada(1)
        e.que.tecla = Tecla(vk, self.u32.MapVirtualKeyW(vk, 0), sube, 0, 0)
        self.u32.SendInput(1, ct.byref(e), ct.sizeof(Entrada))


class Pegar(QThread):
    """Espera el chat y pega el comprobante. Antes de cada pegado pide que se copie lo que toca (pide: «imagen» o «texto») y
    espera a que le digan copiado(). termino(cómo): «puesto», «duda» (se pegó, pero no se vio cómo quedó) o «no» (no se llegó
    a ver el chat: no se tocó nada)."""
    pide = Signal(object, str)
    termino = Signal(object, str)

    def __init__(self, texto, espera=ESPERA, parent=None):
        super().__init__(parent)
        self.marca, self.espera, self._sigue, self._copiado = _plano(texto), espera, True, threading.Event()

    def parar(self):
        self._sigue = False

    def copiado(self):
        self._copiado.set()

    def _copiar(self, que):
        self._copiado.clear()
        self.pide.emit(self, que)
        return self._copiado.wait(4) and self._sigue

    def run(self):
        vista = None
        como = "no"
        try:
            vista = _Vista()
            como = self._hacer(vista)
        except Exception:                    # sin esto solo queda pegar a mano
            traceback.print_exc()
        finally:
            if vista is not None:
                vista.cerrar()
        self.termino.emit(self, como)

    def _cuadro(self, vista):
        """(el cuadro con el cursor, lo que tiene escrito) si la ventana de enfrente es WhatsApp; si no, (None, "")."""
        if "whatsapp" not in vista.titulo().lower():
            return None, ""
        e = vista.cursor()
        if e is None or not vista.es_cuadro(e):
            vista.soltar(e)
            return None, ""
        return e, _plano(vista.texto(e))

    def _hacer(self, vista):
        fin, seguidas = time.monotonic() + self.espera, 0
        while self._sigue and time.monotonic() < fin:
            e, t = self._cuadro(vista)
            seguidas = seguidas + 1 if e is not None and self.marca in t else 0
            if seguidas >= 3:                # tres veces seguidas: ya está quieto
                try:
                    return self._poner(vista, e)
                finally:
                    vista.soltar(e)
            vista.soltar(e)
            time.sleep(0.25)
        return "no"

    def _poner(self, vista, chat):
        """Pega la imagen y revisa que se haya abierto con el mensaje debajo."""
        if not self._copiar("imagen"):
            return "no"
        e, t = self._cuadro(vista)           # (justo antes: ¿sigue en ese chat?)
        sigue = e is not None and self.marca in t and vista.mismo(e, chat)
        vista.soltar(e)
        if not sigue:
            return "no"
        vista.pegar()
        fin = time.monotonic() + 12
        while self._sigue and time.monotonic() < fin:
            time.sleep(0.3)
            e, t = self._cuadro(vista)
            try:
                if e is None or vista.mismo(e, chat):
                    continue
                if self.marca in t:          # el mensaje pasó solo a la imagen
                    return "puesto"
                time.sleep(0.4)
                if self.marca in _plano(vista.texto(e)):
                    return "puesto"
                if self._copiar("texto") and self._en_blanco(vista, e):      # la imagen se abrió sin mensaje: se le pega
                    vista.pegar()
                    time.sleep(0.6)
                    return "puesto"
                return "duda"
            finally:
                vista.soltar(e)
        return "duda"

    def _en_blanco(self, vista, cuadro):
        """El cursor sigue en ese cuadro y no tiene nada escrito (vacío, Chrome da como texto el nombre del cuadro)."""
        e, t = self._cuadro(vista)
        try:
            return e is not None and t in ("", _plano(vista.nombre(e))) and vista.mismo(e, cuadro)
        finally:
            vista.soltar(e)


# ================= Todo junto =================
class _Envio(QObject):
    """Un envío a la vez: el nuevo cancela al que siguiera esperando."""

    def __init__(self):
        super().__init__(QCoreApplication.instance())
        self.hilo, self.que, self.vivos = None, None, set()
        QCoreApplication.instance().aboutToQuit.connect(self.terminar)

    def mandar(self, num, texto, ruta, mitad, al_terminar):
        self.parar()
        if ruta:
            copiar_imagen(ruta, mitad)
        abrir_chat(num, texto)
        if not ruta or sys.platform != "win32":
            return
        self.que = (texto, ruta, mitad, al_terminar)
        self.hilo = Pegar(texto)
        self.vivos.add(self.hilo)
        # (a métodos de este objeto, que vive en la ventana: el portapapeles y los avisos solo se tocan desde ahí)
        self.hilo.pide.connect(self._copiar)
        self.hilo.termino.connect(self._fin)
        self.hilo.start()

    def _copiar(self, hilo, que):
        if hilo is not self.hilo:
            return
        texto, ruta, mitad, _ = self.que
        portapapeles = QApplication.clipboard()
        if que == "texto":
            portapapeles.setText(texto)
        else:                                # (mientras tanto pudo copiarse otra cosa)
            d = portapapeles.mimeData() if portapapeles.ownsClipboard() else None
            if d is None or d.urls() != [QUrl.fromLocalFile(str(ruta))]:
                copiar_imagen(ruta, mitad)
        hilo.copiado()

    def _fin(self, hilo, como):
        hilo.wait()
        self.vivos.discard(hilo)
        hilo.deleteLater()
        if hilo is not self.hilo:
            return
        self.hilo = None
        texto, ruta, mitad, al_terminar = self.que
        self.que = None
        portapapeles = QApplication.clipboard()
        mio = portapapeles.ownsClipboard()
        if mio and portapapeles.text() == texto:
            copiar_imagen(ruta, mitad)       # (queda copiado el comprobante, no el texto)
        if al_terminar:
            al_terminar(como, mio)

    def parar(self):
        if self.hilo is not None:
            self.hilo.parar()
            self.hilo = None

    def terminar(self):
        self.parar()
        for hilo in list(self.vivos):
            hilo.wait(3000)


_uno = None


def mandar(num, texto, ruta=None, mitad=None, al_terminar=None):
    """Abre el chat con el mensaje y, si hay comprobante, lo deja puesto (o al menos copiado).
    al_terminar(cómo, sigue copiado): ver Pegar."""
    global _uno
    if _uno is None:
        _uno = _Envio()
    _uno.mandar(num, texto, ruta, mitad, al_terminar)
