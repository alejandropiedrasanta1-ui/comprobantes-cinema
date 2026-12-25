"""Pantalla «Paquetes»: lo que incluye cada paquete y su precio, editables con un clic (✕ quita un servicio,
«Agregar servicio» suma uno: de otro paquete, un extra con su opción o uno nuevo), y el catálogo de extras.
El comprobante dibuja la lista de servicios al generarse, así los cambios se ven en el próximo comprobante."""
import json

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from qfluentwidgets import (Action, BodyLabel, CaptionLabel, ComboBox, FluentIcon as FIF, LineEdit, MessageBoxBase,
                            RoundMenu, SmoothScrollArea, StrongBodyLabel, SubtitleLabel)

import estilo
import motor
import rutas
from dibujos import dibujar, salta
from estilo import Icono, Tarjeta
from frase import HuecoMonto
from lista import MAX_SERVICIOS
from piezas import Boton
from ui_agenda import escala
from ui_comun import NOMBRES_PAQUETE, Rejilla, aviso, q, servicio_legible

NOMBRES_ICONO = {
    "camara": "Cámara y video", "cobertura": "Maquillaje", "album": "Álbum", "enmarcada": "Foto enmarcada",
    "video": "Video", "video_largo": "Claqueta", "dron": "Dron", "video_fotos": "Video con fotos",
    "buzon": "Teléfono", "galeria": "Enlace", "usb": "Memoria USB", "cabina360": "Cabina 360",
    "chispa": "Chispa", "cabina_fotos": "Cabina de fotos", "zancos": "Zancos", "telefono": "Teléfono antiguo",
    "espejo": "Espejo", "backdrop": "Fondo para fotos", "cabezones": "Cabezón",
}


def _iconos_disponibles():
    """Íconos que tiene la plantilla (los que el comprobante puede dibujar)."""
    try:
        archivo = rutas.recurso("PLANTILLAS/COMPROBANTE.json")
        return [k for k in json.loads(open(archivo, encoding="utf-8").read())["iconos"] if k in NOMBRES_ICONO]
    except (OSError, ValueError, KeyError):
        return list(NOMBRES_ICONO)


def _texto(texto, fuente, opacidad=255, wrap=True):
    """Un texto blanco sobre el color de la columna."""
    t = QLabel(texto)
    t.setFont(fuente)
    t.setWordWrap(wrap)
    t.setStyleSheet(f"color:rgba(255,255,255,{opacidad});background:transparent")
    return t


class _Ficha(QAbstractButton):
    """Un servicio: su ícono en una ficha. Al señalarla dice su nombre; tocarla muestra una × y otro toque la quita.
    Con ícono «+» es la de agregar."""
    LADO = 54
    senalada = Signal(str)
    quitar = Signal()

    def __init__(self, titulo="", detalle="", icono_s=None, parent=None):
        super().__init__(parent)
        self.titulo, detalle = servicio_legible(titulo, detalle) if titulo else ("", "")
        self.icono_s = icono_s
        self.v, self.entra, self.armada = 0.0, 1.0, False
        self.setFixedSize(self.LADO, self.LADO)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"Quitar {self.titulo}" if titulo else "Agregar servicio")
        self.setToolTip(detalle or ("" if titulo else "Agregar servicio"))
        if titulo:
            self.clicked.connect(self._tocar)

    def _tocar(self):
        if self.armada:
            return self.quitar.emit()
        self.armada = True
        self.update()

    def entrar(self, retraso):
        """Salta a su lugar, una tras otra."""
        def paso(x):
            self.entra = salta(max(0.0, min(1.0, x - retraso)))
            self.update()
        estilo.animar(self, "_ani_e", 0.0, 1.0 + retraso, round(420 * (1 + retraso)), paso, QEasingCurve.Linear)

    def _paso(self, x):
        self.v = x
        self.update()

    def enterEvent(self, e):
        self.senalada.emit(self.titulo or "Agregar")
        estilo.animar(self, "_ani", self.v, 1.0, 160, self._paso)

    def leaveEvent(self, e):
        self.senalada.emit("")
        self.armada = False
        estilo.animar(self, "_ani", self.v, 0.0, 200, self._paso)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.senalada.emit(self.titulo or "Agregar")

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.armada = False
        self.senalada.emit("")
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QRectF(self.rect()).center()
        k = self.entra * (0.94 + 0.06 * self.v)
        p.translate(c)
        p.scale(max(0.01, k), max(0.01, k))
        p.translate(-c)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        blanco = QColor("white")
        p.setPen(QPen(blanco, 2) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(estilo.MANGO) if self.armada else estilo.alfa(blanco, round(30 + 40 * self.v)))
        p.drawRoundedRect(r, 15, 15)
        if not self.isEnabled():
            p.setOpacity(0.35)
        if self.armada:
            dibujar(p, "x", r.adjusted(14, 14, -14, -14), estilo.TINTA)
        elif self.icono_s is None:
            dibujar(p, "mas", r.adjusted(15, 15, -15, -15), estilo.MANGO, 1.0, self.v)
        else:
            p.drawPixmap(QPointF(c.x() - 14, c.y() - 14), estilo.pixmap_icono(self.icono_s, blanco, 28))
        p.end()


class _Fichas(QWidget):
    """Las fichas de un paquete, en filas."""
    SEP = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fichas = []

    def poner(self, fichas, animar):
        for f in self.fichas:
            if f not in fichas:
                f.hide()
                f.deleteLater()
        self.fichas = fichas
        for i, f in enumerate(fichas):
            f.setParent(self)
            f.show()
            if animar:
                f.entrar(min(1.2, i * 0.09))
        self._colocar()

    def _colocar(self):
        paso = _Ficha.LADO + self.SEP
        cols = max(1, (self.width() + self.SEP) // paso)
        for i, f in enumerate(self.fichas):
            f.move(i % cols * paso, i // cols * paso)
        alto = max(1, -(-len(self.fichas) // cols)) * paso - self.SEP
        if alto != self.height():
            self.setFixedHeight(alto)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._colocar()


class _Columna(QWidget):
    """Un paquete, en una columna del verde de las bodas (como los días de la agenda)."""

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(estilo.BODA))
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        p.end()


class _OtroServicio(MessageBoxBase):
    """Un servicio nuevo: título, detalle y su ícono."""

    def __init__(self, parent):
        super().__init__(parent)
        self.viewLayout.addWidget(SubtitleLabel("Otro servicio"))
        self.titulo = LineEdit()
        self.titulo.setPlaceholderText("Título (p. ej. Sesión de fotos previa)")
        self.detalle = LineEdit()
        self.detalle.setPlaceholderText("Detalle, opcional (p. ej. 1 hora en exteriores)")
        self.icono = ComboBox()
        for k in _iconos_disponibles():
            self.icono.addItem(NOMBRES_ICONO[k], estilo.icono(k), userData=k)
        for etiqueta, w in (("Título", self.titulo), ("Detalle", self.detalle), ("Ícono", self.icono)):
            self.viewLayout.addWidget(CaptionLabel(etiqueta))
            self.viewLayout.addWidget(w)
        self.yesButton.setText("Agregar")
        self.cancelButton.setText("Cancelar")
        self.widget.setMinimumWidth(380)
        self.titulo.setFocus()

    def validate(self):
        return bool(self.titulo.text().strip())

    def item(self):
        detalle = self.detalle.text().strip()
        if detalle and not detalle.startswith("("):
            detalle = f"({detalle})"
        return [self.titulo.text().strip(), detalle, self.icono.currentData() or "camara"]


class Titular(QWidget):
    """El título grande de una pantalla, con la letra de Cita."""

    def __init__(self, texto, parent=None):
        super().__init__(parent)
        self.texto, self.px = texto, 80
        self.escalar(80)

    def escalar(self, px):
        self.px = px
        self.setFixedHeight(round(px * 1.12))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(estilo.letra(self.px, 600, -0.028))
        p.setPen(estilo.c("texto"))
        p.drawText(QPointF(-self.px * 0.04, self.px * 0.86), self.texto)
        p.end()


class _Sello(QLabel):
    def __init__(self, texto):
        super().__init__(texto)
        self.setFont(estilo.chica(11, 600))
        self.setStyleSheet(f"color:{estilo.TINTA};background:{estilo.MANGO};border-radius:11px;padding:3px 8px")


class _Precio(HuecoMonto):
    """El precio del paquete, grande; se toca y se escribe."""

    def __init__(self):
        super().__init__()
        self.aire = 0.05
        self.escalar(46)
        self.setFixedHeight(56)
        self.setMinimumWidth(60)
        self.setToolTip("Toca el precio para cambiarlo")
        self.cambio_ancho.connect(self._ancho)

    def _ancho(self):
        self.setMaximumWidth(self.medida() + 4)

    def setValue(self, v):
        super().setValue(v)
        self._ancho()


class PaquetesInterface(QWidget):
    precios_cambiados = Signal()      # precios o servicios guardados: «Nuevo comprobante» se actualiza

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setObjectName("paquetes")
        self.cfg = cfg
        self.defecto = motor.config_por_defecto()["paquetes"]
        # copia editable de cada paquete (se guarda con «Guardar cambios»)
        self.editado = {k: {"precio": int(p["precio"]), "incluye": [list(i) for i in p.get("incluye", [])]}
                        for k, p in cfg["paquetes"].items()}
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        # la cabecera queda fija arriba: «Guardar cambios» siempre a la vista aunque se desplace la lista
        cabecera = self.cabecera = QWidget()
        cab = self.lay_cab = QHBoxLayout(cabecera)
        raiz.addWidget(cabecera)
        scroll = SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        cont = QWidget()
        cont.setStyleSheet("background:transparent")
        scroll.setWidget(cont)
        raiz.addWidget(scroll, 1)
        v = self.v = QVBoxLayout(cont)
        v.setSpacing(18)

        self.titulo = Titular("Paquetes")
        cab.addWidget(self.titulo, 1)
        self.b_guardar = Boton("Guardar", px=19, sobre_color=False, dibujo="hecho")
        self.b_guardar.clicked.connect(self.guardar)
        cab.addWidget(self.b_guardar, 0, Qt.AlignVCenter)

        self.precios, self.listas, self.titulos_lista, self.restablecer, self.agregar = {}, {}, {}, {}, {}
        self.filas = {}
        # Las tarjetas se arman de a poco con el programa quieto (lo pide la ventana, ver
        # app.Ventana._armar_paginas) o, lo que falte, al entrar a la página: así el programa abre antes y no se
        # traba (armarla de una vez eran ≈0,3 s con la ventana quieta)
        self.armada = False
        self._pasos = None              # el armado en curso (ver armar_un_paso)
        self._armando = False

    def showEvent(self, e):
        self._armar()
        super().showEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), estilo.c("fondo"))
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        k = escala(self)
        m = max(26, round(64 * k * min(1.4, max(1.0, self.width() / self.height() / 1.7778))))
        self.titulo.escalar(max(40, 118 * k))
        self.lay_cab.setContentsMargins(m, 48 + round(16 * k), m, round(22 * k))
        self.v.setContentsMargins(m, 4, m, 32)

    def _armar(self):
        """Arma lo que falte de la página, de una vez."""
        while self.armar_un_paso():
            pass

    def armar_un_paso(self):
        """Arma un pedazo corto de la página (una tarjeta, o los servicios de un paquete). True si falta más."""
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
            return False
        finally:
            self._armando = False

    def _armar_por_pasos(self):
        cfg, v = self.cfg, self.v
        tarjetas = []
        for clave in cfg["paquetes"]:
            tarjetas.append(self._tarjeta(clave))
            yield
        self.rejilla = Rejilla(tarjetas, max_columnas=4, ancho_min=236, espacio=16, validas=(1, 2, 4),
                               misma_altura=True)
        v.addWidget(self.rejilla)
        yield

        # Catálogo de extras
        extras = []
        for e in cfg.get("extras", []):
            extras.append(self._tarjeta_extra(e))
            yield
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(Icono("chispa", 20))
        titulo = SubtitleLabel("Extras")
        titulo.setToolTip("Se suman a cualquier paquete con «Agregar servicio», o a un solo cliente con «Agregar extra»")
        fila.addWidget(titulo)
        fila.addStretch(1)
        v.addLayout(fila)
        v.addWidget(Rejilla(extras, max_columnas=4, ancho_min=200, espacio=12, validas=(1, 2, 4), misma_altura=True))

        v.addStretch(1)
        for clave in cfg["paquetes"]:
            yield
            self._poner_servicios(clave)
        self._contar_cambios()

    # ---- Tarjetas ----
    def _tarjeta(self, clave):
        card = _Columna()
        card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # las 4 columnas, del mismo ancho
        c = QVBoxLayout(card)
        c.setContentsMargins(22, 20, 18, 20)
        c.setSpacing(8)
        fila = QHBoxLayout()
        fila.addStrut(26)               # el alto de «Más vendido»: así las 4 columnas quedan alineadas
        fila.addWidget(_texto(NOMBRES_PAQUETE.get(clave, clave.title()), estilo.letra(24), wrap=False), 1)
        if clave == self.cfg.get("paquete_destacado", "COMPLETO"):
            fila.addWidget(_Sello("Más vendido"), 0, Qt.AlignVCenter)
        c.addLayout(fila)
        precio = _Precio()
        precio.setValue(self.editado[clave]["precio"])
        precio.valueChanged.connect(lambda v, k=clave: self._precio(k, v))
        self.precios[clave] = precio
        c.addWidget(precio)
        c.addSpacing(8)
        cab = QHBoxLayout()
        cab.addStrut(30)
        self.titulos_lista[clave] = _texto("", estilo.chica(14, 600), wrap=False)
        cab.addWidget(self.titulos_lista[clave], 1)
        r = Boton("Como al principio", "suave", 13, dibujo="deshacer")
        r.clicked.connect(lambda _=False, k=clave: self._restablecer(k))
        self.restablecer[clave] = r
        cab.addWidget(r)
        c.addLayout(cab)
        self.listas[clave] = _Fichas()
        c.addWidget(self.listas[clave])
        c.addStretch(1)
        return card

    def _nombrar(self, clave, nombre):
        """El nombre del servicio señalado, arriba de las fichas."""
        self.titulos_lista[clave].setText(nombre)

    def _tarjeta_extra(self, extra):
        card = Tarjeta(nivel=2, radio=12)
        c = QVBoxLayout(card)
        c.setContentsMargins(16, 14, 16, 14)
        c.setSpacing(6)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(Icono(extra["icono"], 18, caja=34))
        t = StrongBodyLabel(extra["titulo"])
        t.setWordWrap(True)
        fila.addWidget(t, 1)
        c.addLayout(fila)
        precios = [p for _, p in extra["opciones"]]
        p = BodyLabel(q(min(precios)) + (f" a {q(max(precios))}" if max(precios) != min(precios) else "") if precios else "")
        p.setFont(estilo.chica(13, 600))
        c.addWidget(p)
        card.setToolTip("\n".join(f"{texto}: {q(precio)}" for texto, precio in extra["opciones"]))
        c.addStretch(1)
        return card

    def _poner_servicios(self, clave):
        incluye = self.editado[clave]["incluye"]
        fichas = []
        for i, (titulo, detalle, icono) in enumerate(incluye):
            f = _Ficha(titulo, detalle, icono)
            f.quitar.connect(lambda k=clave, i=i: self._quitar(k, i))
            fichas.append(f)
        mas = self.agregar[clave] = _Ficha()
        mas.clicked.connect(lambda _=False, k=clave, w=mas: self._menu_agregar(k, w))
        if len(incluye) >= MAX_SERVICIOS:
            mas.setEnabled(False)
            mas.setToolTip(f"Caben {MAX_SERVICIOS}")
        fichas.append(mas)
        for f in fichas:
            f.senalada.connect(lambda n, k=clave: self._nombrar(k, n))
        self.listas[clave].poner(fichas, animar=self.isVisible())
        self._nombrar(clave, "")
        d = self.defecto.get(clave, {})
        self.restablecer[clave].setVisible(incluye != d.get("incluye") or self.editado[clave]["precio"] != d.get("precio"))
        self.rejilla.updateGeometry()
        self._contar_cambios()

    # ---- Agregar y quitar ----
    def _catalogo(self, clave):
        """Servicios de los otros paquetes (y de los originales) que este paquete todavía no tiene."""
        tiene = {tuple(i[:2]) for i in self.editado[clave]["incluye"]}
        vistos, lista = set(tiene), []
        fuentes = [p.get("incluye", []) for p in self.defecto.values()] + \
                  [p["incluye"] for p in self.editado.values()]
        extras = {(e["titulo"], motor.item_extra(e, i)[1]) for e in self.cfg.get("extras", [])
                  for i in range(len(e["opciones"]))}
        for incluye in fuentes:
            for item in incluye:
                k = tuple(item[:2])
                if k not in vistos and k not in extras:
                    vistos.add(k)
                    lista.append(list(item))
        return lista

    def _menu_agregar(self, clave, boton):
        menu = RoundMenu(parent=self)
        for item in self._catalogo(clave):
            titulo, detalle = servicio_legible(item[0], item[1])
            a = Action(estilo.icono(item[2]), f"{titulo}" + (f": {detalle.lower()}" if detalle else ""), self)
            a.triggered.connect(lambda _=False, k=clave, it=item: self._agregar(k, it))
            menu.addAction(a)
        if self.cfg.get("extras"):
            menu.addSeparator()
            for extra in self.cfg["extras"]:
                sub = RoundMenu(extra["titulo"], self)
                sub.setIcon(estilo.icono(extra["icono"]))
                for i, (texto, precio) in enumerate(extra["opciones"]):
                    a = Action(f"{texto}, +{q(precio)}", self)
                    a.triggered.connect(lambda _=False, k=clave, e=extra, o=i: self._agregar(
                        k, motor.item_extra(e, o), motor.precio_extra(e, o)))
                    sub.addAction(a)
                menu.addMenu(sub)
        menu.addSeparator()
        otro = Action(FIF.EDIT, "Otro servicio…", self)
        otro.triggered.connect(lambda _=False, k=clave: self._otro(k))
        menu.addAction(otro)
        menu.exec(boton.mapToGlobal(QPoint(0, boton.height() + 4)))

    def _otro(self, clave):
        dlg = _OtroServicio(self.window())
        if dlg.exec():
            self._agregar(clave, dlg.item())

    def _agregar(self, clave, item, precio=0):
        incluye = self.editado[clave]["incluye"]
        if len(incluye) >= MAX_SERVICIOS:
            return
        incluye[:] = motor.con_extras(incluye, [item])    # antes de «Memoria USB y link» (la entrega va al final)
        if precio:
            self.precios[clave].setValue(int(self.precios[clave].value() + precio))
            aviso(self, "info", f"{NOMBRES_PAQUETE.get(clave, clave)}: +{q(precio)}")
        self._poner_servicios(clave)

    def _quitar(self, clave, i):
        incluye = self.editado[clave]["incluye"]
        if not 0 <= i < len(incluye):
            return
        item = incluye.pop(i)
        precio = motor.precio_item(self.cfg, item)      # si era un extra, su precio se descuenta
        if precio:
            self.precios[clave].setValue(int(max(self.precios[clave].value() - precio, 0)))
        self._poner_servicios(clave)

    def _restablecer(self, clave):
        d = self.defecto.get(clave, {})
        self.editado[clave]["incluye"] = [list(i) for i in d.get("incluye", [])]
        self.precios[clave].setValue(int(d.get("precio", self.precios[clave].value())))
        self._poner_servicios(clave)

    def _precio(self, clave, valor):
        self.editado[clave]["precio"] = int(valor)
        self._contar_cambios()
        d = self.defecto.get(clave, {})
        self.restablecer[clave].setVisible(self.editado[clave]["incluye"] != d.get("incluye")
                                           or int(valor) != d.get("precio"))

    # ---- Guardar ----
    def _contar_cambios(self, *_):
        if not hasattr(self, "b_guardar"):
            return
        n = sum(self.editado[k]["precio"] != int(p["precio"]) or self.editado[k]["incluye"] != p.get("incluye", [])
                for k, p in self.cfg["paquetes"].items())
        self.b_guardar.poner(listo=bool(n))
        self.b_guardar.setVisible(bool(n))

    def guardar(self):
        nuevos = {}
        for clave, e in self.editado.items():
            nuevos[clave] = {"precio": e["precio"]}
            if e["incluye"] != self.defecto.get(clave, {}).get("incluye"):   # solo si cambió: así una lista
                nuevos[clave]["incluye"] = e["incluye"]                     # nueva del programa sí llega
            self.cfg["paquetes"][clave]["precio"] = e["precio"]
            self.cfg["paquetes"][clave]["incluye"] = [list(i) for i in e["incluye"]]
        motor.guardar_preferencia("paquetes", nuevos)
        import puente_reservas
        puente_reservas.publicar_paquetes(self.cfg)   # Cinema Reservas usa los mismos paquetes
        self._contar_cambios()
        self.precios_cambiados.emit()
        aviso(self, "success", "Guardado")
