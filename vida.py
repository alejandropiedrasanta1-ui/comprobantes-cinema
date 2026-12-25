"""La vida de una pantalla quieta: cada tanto, uno de sus dibujos hace su gesto (la corona salta, la pelota bota, el
teléfono suena), uno detrás de otro. Se calla mientras se escribe, se arrastra, algo grande se mueve o la ventana no es
la de enfrente; descansa si nadie toca nada por un rato, y no existe con las animaciones apagadas."""
import math
import time

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

import estilo


def gesto(dueno, nombre, al_cambiar, ms=900):
    """De 0 a 1 y de regreso a 0, con un poquito de rebote."""
    def paso(t):
        al_cambiar(max(0.0, math.sin(math.pi * t) * (1 + 0.12 * math.sin(3 * math.pi * t))))
    estilo.animar(dueno, nombre, 0.0, 1.0, ms, paso, QEasingCurve.Linear)


DESCANSA = 75                # segundos sin que nadie toque nada: todo se queda quieto (y no se gasta batería)
_visto = [None, 0.0]         # dónde estaba el mouse y cuándo se movió (o se escribió) por última vez


def despierto():
    """Alguien está usando la computadora."""
    ahora, donde = time.monotonic(), QCursor.pos()
    if donde != _visto[0]:
        _visto[:] = donde, ahora
    return ahora - _visto[1] < DESCANSA


class Resorte:
    """Un número que persigue a su meta como con un resorte. z: cuánto rebota (1: nada; 0.5: bastante)."""
    __slots__ = ("x", "v", "meta", "k", "c")

    def __init__(self, x=0.0, k=210.0, z=0.74):
        self.x, self.v, self.meta, self.k, self.c = float(x), 0.0, float(x), k, 2 * z * math.sqrt(k)

    def paso(self, dt):
        """Avanza dt segundos. True si todavía se mueve."""
        if self.x == self.meta and not self.v:
            return False
        for _ in range(2):
            self.v += (self.k * (self.meta - self.x) - self.c * self.v) * dt / 2
            self.x += self.v * dt / 2
        if abs(self.meta - self.x) < 0.004 * max(1.0, abs(self.meta) * 0.02) and abs(self.v) < 0.05 * max(1.0, abs(self.meta) * 0.02):
            self.ya()
            return False
        return True

    def ya(self, meta=None):
        """Allí de una vez."""
        if meta is not None:
            self.meta = float(meta)
        self.x, self.v = self.meta, 0.0


class Motor(QObject):
    """El reloj de algo que se mueve con resortes: solo corre mientras algo se mueve. paso(dt) avanza y dice si falta;
    quieto() lo deja todo en su sitio (con las animaciones apagadas)."""

    def __init__(self, dueno, paso, quieto):
        super().__init__(dueno)
        self._paso, self._quieto, self._antes = paso, quieto, 0.0
        self._t = QTimer(self)
        self._t.setTimerType(Qt.PreciseTimer)
        self._t.setInterval(16)
        self._t.timeout.connect(self._tic)

    def despertar(self):
        if not estilo.ANIMAR:
            self._t.stop()
            self._quieto()
        elif not self._t.isActive():
            self._antes = time.monotonic() - 0.016
            self._t.start()

    def _tic(self):
        ahora = time.monotonic()
        dt, self._antes = min(0.034, ahora - self._antes), ahora
        if not estilo.ANIMAR:
            self.despertar()
        elif not self._paso(dt):
            self._t.stop()

    def parar(self):
        self._t.stop()


class Vida(QObject):
    """quienes(): los que pueden hacer su gesto ahora ([función sin argumentos]), en el orden en que les toca."""

    def __init__(self, pagina, quienes, cada=2300):
        super().__init__(pagina)
        self.pagina, self.quienes, self._i, self._callado = pagina, quienes, 0, 0.0
        self._t = QTimer(self)
        self._t.setInterval(cada)
        self._t.timeout.connect(self.latir)
        pagina.installEventFilter(self)

    def eventFilter(self, quien, e):
        if e.type() == QEvent.Show:
            self.callar(1.6)
            self._t.start()
        elif e.type() == QEvent.Hide:
            self._t.stop()
        return False

    def callar(self, segundos=2.5):
        """Alguien está escribiendo o eligiendo: que nada distraiga."""
        self._callado = time.monotonic() + segundos
        _visto[1] = time.monotonic()

    def puede(self):
        v = self.pagina.window()
        telon = getattr(v, "telon", None)
        return (estilo.ANIMAR and despierto() and time.monotonic() > self._callado and v.isActiveWindow() and not v.isMinimized()
                and not estilo.falta_turno() and QApplication.mouseButtons() == Qt.NoButton
                and not (telon is not None and telon.ocupado()) and QApplication.activePopupWidget() is None)

    def latir(self, forzar=False):
        if not forzar and not self.puede():
            return
        lista = self.quienes()
        if lista:
            lista[self._i % len(lista)]()
            self._i += 1
