# Mapa del código — Comprobantes · Cinema Productions

Se actualiza solo en cada commit. `archivo` (líneas) — para qué sirve · Clase:línea.
Funciones y métodos: `python herramientas/mapa_codigo.py ARCHIVO [CLASE]` o `--busca NOMBRE`; después, Read solo de ese tramo.

## (raíz)
- `.gitattributes` (11)
- `.gitignore` (19)
- `ABRIR GENERADOR.bat` (3)
- `app.py` (551) — Ventana principal · Ventana:59
- `arrastre.py` (408) — Captura del pago arrastrada o pegada desde cualquier lugar · _Destino:323
- `config_default.json` (84) — claves: carpeta_salida, plantilla_base, reserva_por_defecto, paquete_destacado, calidad_jpg, tamano_comprobante, carpeta_respaldo, abrir_carpeta, paquetes, extras, eventos
- `controles.py` (330) — Los controles de Ajustes, pintados · Interruptor:22 Deslizador:77 Opciones:161 Trio:237
- `crear_plantillas.py` (577) — Crea la plantilla única del comprobante (PLANTILLAS/COMPROBANTE.psd) a partir del diseño base
- `dibujo.py` (380) — Dibuja el comprobante dentro del programa (sin PhotoCraft), igual en Windows y en Mac · Texto:128
- `dibujos.py` (1030) — Los dibujos de la interfaz · Dibujo:804 Medidor:889
- `enviar.py` (398) — Enviar un comprobante por WhatsApp Web, en Google Chrome · _Vista:111 Pegar:226 _Envio:326
- `estilo.py` (283) — Sistema de diseño «Cita» (diciembre de 2026) · _Animacion:126
- `frase.py` (851) — La frase · Hueco:88 HuecoMonto:218 HuecoFecha:271 HuecoOpcion:371 HuecoCaptura:460 Frase:512
- `generador.py` (354) — Comprobantes Cinema Productions — punto de entrada
- `globos.py` (135) — Los globos de ayuda · Globo:36 _Oido:96
- `lista.py` (184) — La lista de servicios del comprobante
- `motor.py` (302) — Motor del generador
- `mudanza.py` (333) — Mudanza · _Mudanza:77
- `pagina.py` (793) — La página de un día abierto · _Listo:29 _Visor:202 _Pista:270 PaginaFrase:316
- `paneles.py` (670) — Los paneles que se abren sobre una pantalla · Panel:39 Calendario:208 Elegir:368
- `photocraft.py` (760) — PhotoCraft · SesionPhotoCraft:454
- `piezas.py` (1046) — Piezas de «Cita» · Boton:44 Fiesta:361 Telon:454 BotonVentana:736 Menu:796 Aviso:934
- `puente_reservas.py` (202) — Puente con Cinema Reservas · Vigilante:178
- `README.md` (56) — Comprobantes · Cinema Productions
- `registro.py` (262) — Historial de clientes y pagos (base de datos SQLite local) · Cliente:47
- `requirements.txt` (9) — # Librerias del programa (versiones probadas en diciembre de 2026, con Python 3.14)
- `reservas.py` (178) — Conexión con Cinema Reservas (el programa de reservas del estudio)
- `respaldo.py` (101) — Respaldo automático
- `rutas.py` (76) — Ubicaciones del programa
- `ui_agenda.py` (1711) — La agenda · _Buscar:47 _Filtros:127 _Nuevo:214 Tira:329 AgendaInterface:1273
- `ui_ajustes.py` (794) — Pantalla «Ajustes» · _HiloResync:36 _Cuadro:85 AjustesInterface:295
- `ui_cliente.py` (624) — El día de un cliente · _Pagos:27 ClienteInterface:142
- `ui_comun.py` (201) — Lo que comparten las pantallas · _Mensajero:113 Trabajo:158
- `ui_nuevo.py` (785) — «Nuevo comprobante» · _Barras:27 NuevoInterface:268
- `ui_paquetes.py` (1263) — Pantalla «Paquetes» · Titular:46 _Bloque:79 _Columna:93 _Extra:104 _Fantasma:115 _Precio:125 _Tablero:150 PaquetesInterface:1044
- `vida.py` (128) — La vida de una pantalla quieta · Resorte:33 Motor:59 Vida:91
- `vista.py` (704) — La vista del comprobante · _Lienzo:47 _HiloVista:310 Vista:377
- `vuelo.py` (373) — Lo que vuela de una pantalla a otra · Palabra:25 Suelta:64 Junto:85 Barra:109 Figura:119 Marca:133 Renglones:143 Hoja:169 Mas:205 Bloque:265 Foto:314

## empaquetar
- `comprobantes.spec` (58) — Receta de PyInstaller para Windows (carpeta con .exe) y Mac (.app)
- `CREAR APP MAC.command` (42) — Crea en COMPROBANTE/INSTALADOR el instalador de Mac (ventana nativa, como CineSlide)
- `CREAR INSTALADOR WINDOWS.bat` (31) — Crea en COMPROBANTE\INSTALADOR
- `crear_instalador_mac.sh` (79) — Arma el instalador de Mac (mismo método que CineCaptions/CineSlide) a partir de la app ya compilada con PyInstaller
- `LEEME.txt` (74) — COMPROBANTES CINEMA PRODUCTIONS - Cómo crear e instalar el programa
- `portable.spec` (50) — Versión PORTABLE

## herramientas
- `compilar.py` (79) — Hace el instalador de Windows de principio a fin y responde en pocas líneas (≈3 minutos)
- `exportar_diseno.py` (110) — Exporta el diseño de PLANTILLAS/COMPROBANTE.psd para dibujar los comprobantes sin PhotoCraft
- `mapa_codigo.py` (196) — Ubica el código sin leer archivos completos (ahorra tokens)
- `probar.py` (681) — Prueba el programa con datos inventados y responde en pocas líneas (para no volver a escribir las pruebas cada vez) · Prueba:28

## recursos
- `icono.svg` (33) — Ícono «Claqueta y recibo» — Comprobantes · Cinema Productions

## RESPALDO
- `GUARDAR RESPALDO.bat` (4)
- `LEEME.txt` (40) — RESPALDO DE COMPROBANTES CINEMA PRODUCTIONS
- `respaldo.ps1` (82) — Respaldo de Comprobantes Cinema Productions (solo ASCII
- `RESTAURAR (despues de formatear).bat` (4)

## .github/workflows
- `mac.yml` (89) — Regla

## empaquetar/mac
- `crear_fondo_dmg.py` (106) — Dibuja el fondo de la ventana del .dmg de Mac, con el diseño del programa y casi sin texto
- `dmg_ajustes.py` (37) — Ajustes de dmgbuild para el .dmg de Mac (como el de CineSlide)
- `instalador_mac.swift` (851) — Contents/MacOS/instalar de «Instalar Comprobantes.app» (la app del .dmg)
- `mano.swift` (81) — La mano que prueba el instalador en la Mac de GitHub
- `prueba_instalador.sh` (86) — Prueba el instalador de Mac como lo haría una persona y lo graba

## empaquetar/windows
- `construir_instalador.ps1` (96) — con Windows, le mete sus letras e imágenes y le pega al final el programa comprimido en .zip
- `instalador_windows.cs` (1943) — Instalador de Windows de Comprobantes Cinema Productions

## RESPALDO/DATOS
- `config.json` (4) — claves: carpeta_salida, carpeta_respaldo

## Carpetas sin código (no abrir)
- `PLANTILLAS/` — la plantilla única COMPROBANTE.psd (la lista de servicios la dibuja lista.py en cada comprobante), sus medidas COMPROBANTE.json y la VISTA PREVIA.jpg; se rehacen con crear_plantillas.py
- `recursos/` — icono.svg/.png/.ico/.icns y fuentes/ del diseño (van en los instaladores)
- `DISEÑOS ORIGINALES/` — PSD originales y COTIZACIONES del estudio (fuera de git; NO leer)
- `COMPROBANTES GENERADOS/` — JPG generados (fuera de git; NO leer)
