#!/bin/bash
# Prueba el instalador de Mac como lo haría una persona y lo graba: abre el .dmg, doble clic, elige otra carpeta, «Instalar», y
# comprueba que quedó AHÍ, en el Dock, abierto, y que el instalador se cerró y expulsó el disco. (La corre .github/workflows/mac.yml)
#   Uso: prueba_instalador.sh <instalador.dmg> <carpeta de capturas>
# Deja instalador.mov (o cuadros/ si esa Mac no deja grabar video) y capturas de cada paso. Termina en error si algo no quedó.
set -uo pipefail
DMG="$1"; CAP="$2"; AQUI="$(cd "$(dirname "$0")" && pwd)"
APP="Comprobantes Cinema.app"; CARPETA="$HOME/Programas Cinema"; MAL=0
mkdir -p "$CAP" "$CARPETA"
MANO="$(mktemp -d)/mano"
swiftc -swift-version 5 -O "$AQUI/mano.swift" -o "$MANO"
bien() { if eval "$2"; then echo "OK: $1"; else echo "FALLA: $1"; MAL=1; fi; }
foto() { screencapture -x -C "$CAP/$1.png" || true; }
hasta() { for _ in $(seq 1 "$1"); do eval "$2" && return 0; sleep 0.5; done; return 1; }       # medios segundos
instalando() { pgrep -f "Instalar Comprobantes.app/Contents/MacOS/instalar" >/dev/null; }
abierto() { pgrep -f "$APP/Contents/MacOS" >/dev/null; }
disco() { ls -d /Volumes/Comprobantes* 2>/dev/null | head -1; }
echo "macOS $(sw_vers -productVersion) · deja mover el mouse: $("$MANO" puede)"

# ---- grabar
screencapture -v -C -V 110 "$CAP/instalador.mov" </dev/null >/dev/null 2>&1 & GRABA=$!
sleep 3
if ! kill -0 $GRABA 2>/dev/null; then
  echo "AVISO: esta Mac no deja grabar video; van cuadros sueltos"
  mkdir -p "$CAP/cuadros"
  ( i=0; while :; do screencapture -x -C -t jpg "$CAP/cuadros/$(printf %05d $i)_$(python3 -c 'import time;print(int(time.time()*1000))').jpg"; i=$((i+1)); done ) & GRABA=$!
fi

# ---- 1) doble clic en el .dmg: su ventana
open "$DMG"
hasta 180 '[ -n "$(disco)" ]'; MNT="$(disco)"; echo "montado en: $MNT"
bien "el programa va oculto junto al instalador" '[ -x "$MNT/.$APP/Contents/MacOS/Comprobantes Cinema" ]'
sleep 4; foto 1_disco
# ---- 2) doble clic en «Instalar Comprobantes»
if V=$("$MANO" ventana Finder Comprobantes); then
  read -r X Y _ _ <<<"$V"; echo "ventana del disco: $V"
  "$MANO" doble $((X + 330)) $((Y + 228))
fi
if ! hasta 24 instalando; then echo "AVISO: el doble clic no lo abrió; se abre por su nombre"; open "$MNT/Instalar Comprobantes.app"; hasta 40 instalando; fi
sleep 4; foto 2_donde
# ---- 3) elegir otra carpeta
V=$("$MANO" ventana "Instalar Comprobantes" || true); echo "ventana del instalador: $V"
if [ -n "$V" ]; then
  read -r X Y _ _ <<<"$V"
  "$MANO" clic $((X + 376)) $((Y + 310)); sleep 2.5; foto 3_elegir_carpeta
  "$MANO" tecla 5 cmd shift; sleep 1.5                 # ⇧⌘G: ir a la carpeta
  "$MANO" escribir "$CARPETA"; sleep 1.5; "$MANO" tecla 36; sleep 1.5
  foto 4_carpeta_elegida; "$MANO" tecla 36; sleep 2.5; foto 5_lista_para_instalar
  # ---- 4) Instalar
  "$MANO" clic $((X + 137)) $((Y + 415)); sleep 2.5; foto 6_instalando
fi
if ! hasta 120 '[ -d "$CARPETA/$APP" ]' ; then
  echo "AVISO: con el mouse no siguió; se repite con la carpeta puesta (--carpeta --instalar)"; MANOS=no; foto 6b_donde_se_quedo
  pkill -f "MacOS/instalar"; sleep 1
  open "$MNT/Instalar Comprobantes.app" --args --carpeta "$CARPETA" --instalar
fi
hasta 240 '! instalando'; sleep 4; foto 7_instalado_y_abierto
# ---- 5) cómo quedó
bien "quedó en la carpeta elegida" '[ -x "$CARPETA/$APP/Contents/MacOS/Comprobantes Cinema" ]'
bien "no dejó otra copia en Aplicaciones" '[ ! -e "/Applications/$APP" ]'
bien "el programa se abrió" abierto
bien "el instalador se cerró" '! instalando'
en_dock() { defaults read com.apple.dock persistent-apps | grep -c "_CFURLString\".*Comprobantes"; }
bien "está en el Dock, una sola vez" '[ "$(en_dock)" = 1 ]'
bien "el Dock apunta a la carpeta elegida" 'defaults read com.apple.dock persistent-apps | grep -q "Programas\(%20\| \)Cinema"'
hasta 30 '[ -z "$(disco)" ]'; bien "el disco se expulsó" '[ -z "$(disco)" ]'
# el Dock, con el puntero encima
ALTO=$(python3 -c "import subprocess,re;print(re.search(r'(\d+) x (\d+)',subprocess.run(['system_profiler','SPDisplaysDataType'],capture_output=True,text=True).stdout).group(2))" 2>/dev/null || echo 1080)
"$MANO" mover 960 $((ALTO - 30)) || true; sleep 2; foto 8_dock
pkill -f "$APP/Contents/MacOS"; sleep 3; foto 9_dock_con_el_programa_cerrado
pkill -INT screencapture; sleep 3; kill $GRABA 2>/dev/null
# ---- 6) otra vez, ya instalado: solo lo abre
hdiutil attach "$DMG" -nobrowse >/dev/null; MNT="$(disco)"
open -W "$MNT/Instalar Comprobantes.app"; sleep 4
bien "ya instalado: solo lo abre" abierto
pkill -f "$APP/Contents/MacOS"; hdiutil detach "$MNT" -force >/dev/null 2>&1
# ---- 7) una versión vieja en esa carpeta: se actualiza ahí mismo
plutil -replace CFBundleShortVersionString -string 1.0.0 "$CARPETA/$APP/Contents/Info.plist"
hdiutil attach "$DMG" -nobrowse >/dev/null; MNT="$(disco)"
open -W "$MNT/Instalar Comprobantes.app" --args --instalar; sleep 3
bien "se actualiza en su misma carpeta" '[ "$(plutil -extract CFBundleShortVersionString raw "$CARPETA/$APP/Contents/Info.plist")" != 1.0.0 ]'
bien "sigue una sola vez en el Dock" '[ "$(en_dock)" = 1 ]'
pkill -f "$APP/Contents/MacOS"; hdiutil detach "$MNT" -force >/dev/null 2>&1
[ "${MANOS:-si}" = si ] && echo "OK: todo con el mouse, como una persona"
ls -lh "$CAP" | head -40
exit $MAL
