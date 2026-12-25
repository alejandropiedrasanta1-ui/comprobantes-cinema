# Comprobantes · Cinema Productions

Programa de escritorio (Windows y Mac) para crear los comprobantes de pago de Cinema Productions. La
*Agenda* muestra solo los días que tienen evento, con lo que falta cobrar. La interfaz casi no usa texto: cada dato
es un dibujo que se mueve y lo muestra (`dibujos.py`). Un comprobante nuevo aparece renglón por renglón: nombre, día,
lugar, paquete, reserva, teléfono y captura; al generarlo sale el JPG, ya copiado para WhatsApp. Al tocar un
día se cobra el siguiente pago o se ven sus comprobantes.

Los servicios de cada paquete se editan en la página *Paquetes* (✕ quita uno, «Agregar servicio» suma
otro), y los extras (Cabina 360, zancos, espejo mágico…) se suman a un cliente desde *Nuevo comprobante*.
El comprobante lo dibuja el propio programa (`dibujo.py`, sin PhotoCraft): fondo, íconos y medidas de cada
texto vienen de `PLANTILLAS/DISENO`, exportados una vez de la plantilla `PLANTILLAS/COMPROBANTE.psd`.
La lista de servicios se acomoda con las reglas de `lista.py`.

Si se cambia el diseño (solo en una computadora con **PhotoCraft**, que el programa ya no necesita):
`python crear_plantillas.py` rehace el PSD y `python herramientas/exportar_diseno.py` vuelve a exportar
`PLANTILLAS/DISENO`.

- Interfaz: PySide6 (Qt 6) + PySide6-Fluent-Widgets.
- Historial: SQLite local.
- Pantallas: `ui_agenda.py`, `ui_nuevo.py` y `ui_cliente.py` (las dos sobre `pagina.py` y `frase.py`),
  `ui_paquetes.py` y `ui_ajustes.py`; colores y letras en `estilo.py`. El paso de una a otra está en `piezas.py`
  (`Telon`) y lo que vuela entre ellas, en `vuelo.py`; los controles de Ajustes, en `controles.py`;
  el calendario y el catálogo de extras, en `paneles.py`; y los gestos de los dibujos cuando nadie toca nada, en `vida.py`.

## Dónde guarda todo

En Windows, el instalador pregunta el disco o la carpeta y todo queda ahí: programa, `DATOS`, `COMPROBANTES` y
`COPIAS` (`rutas.py`). Si había una versión anterior, `mudanza.py` trae sus datos: copia, compara y solo
entonces quita lo viejo. En Mac siguen en Documentos y en Application Support.

## Fuentes

Las fuentes del diseño (**Lemon Milk**, **GetVoIP Grotesque** y **Myriad Pro**) están en
`recursos/fuentes` y van dentro de los instaladores de Windows y de Mac: el programa las carga solo, no
hace falta instalarlas.

## Compilar

- **Mac**: GitHub Actions (`.github/workflows/mac.yml`) crea el `.dmg` en cada cambio.
  También se puede compilar en una Mac con `empaquetar/CREAR APP MAC.command`.
- **Windows**: `empaquetar/CREAR INSTALADOR WINDOWS.bat` crea el instalador.

## Librerías

`python -m pip install --upgrade -r requirements.txt` instala o actualiza todo lo que usa el programa.

## Probar

```
python generador.py                        # abre el programa
python generador.py --verificar            # arma la interfaz sin mostrarla
python generador.py --autoprueba INFORME   # genera un comprobante de cada paquete
python generador.py --prueba-vivo CARPETA  # escribe como un usuario y mide la vista en vivo
python generador.py --capturas CARPETA     # una imagen de cada pantalla, en cuatro tamaños, con datos inventados
```
