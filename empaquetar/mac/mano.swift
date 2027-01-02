// La mano que prueba el instalador en la Mac de GitHub: mueve el puntero, hace clic y escribe como una persona (ver prueba_instalador.sh).
//   mano puede                      «si» o «no»: si macOS deja mover el mouse desde aquí
//   mano ventana <dueño> [título]   x y ancho alto de su ventana más grande
//   mano mover|clic|doble x y       mano tecla <código> [cmd] [shift]       mano escribir <texto>
import AppKit

let a = CommandLine.arguments
func espera(_ s: Double) { Thread.sleep(forTimeInterval: s) }

func evento(_ tipo: CGEventType, _ p: CGPoint, _ clics: Int64 = 1) {
    let e = CGEvent(mouseEventSource: nil, mouseType: tipo, mouseCursorPosition: p, mouseButton: .left)
    e?.setIntegerValueField(.mouseEventClickState, value: clics)
    e?.post(tap: .cghidEventTap)
}

// el puntero viaja, no brinca: que en el video se vea a dónde va
func mover(_ p: CGPoint) {
    let desde = CGEvent(source: nil)?.location ?? p
    let n = 42
    for i in 1...n {
        let t = Double(i) / Double(n), u = t * t * (3 - 2 * t)
        evento(.mouseMoved, CGPoint(x: desde.x + (p.x - desde.x) * u, y: desde.y + (p.y - desde.y) * u))
        espera(0.016)
    }
    espera(0.25)
}

func clic(_ p: CGPoint, _ veces: Int) {
    for v in 1...veces {
        evento(.leftMouseDown, p, Int64(v)); espera(0.07)
        evento(.leftMouseUp, p, Int64(v)); espera(0.09)
    }
}

func punto() -> CGPoint { CGPoint(x: Double(a[2]) ?? 0, y: Double(a[3]) ?? 0) }

switch a.count > 1 ? a[1] : "" {
case "puede":
    print(CGPreflightPostEventAccess() ? "si" : "no")
case "ventana":
    let lista = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
    var mejor: CGRect? = nil
    for v in lista {
        let dueno = v[kCGWindowOwnerName as String] as? String ?? "", titulo = v[kCGWindowName as String] as? String ?? ""
        guard dueno == a[2], v[kCGWindowLayer as String] as? Int == 0 else { continue }
        if a.count > 3 && !titulo.isEmpty && !titulo.contains(a[3]) { continue }
        guard let d = v[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: d) else { continue }
        if mejor == nil || r.width * r.height > mejor!.width * mejor!.height { mejor = r }
    }
    guard let r = mejor else { exit(1) }
    print(Int(r.minX), Int(r.minY), Int(r.width), Int(r.height))
case "mover":
    mover(punto())
case "clic":
    mover(punto()); clic(punto(), 1)
case "doble":
    mover(punto()); clic(punto(), 2)
case "tecla":
    var con: CGEventFlags = []
    if a.contains("cmd") { con.insert(.maskCommand) }
    if a.contains("shift") { con.insert(.maskShift) }
    for abajo in [true, false] {
        let e = CGEvent(keyboardEventSource: nil, virtualKey: CGKeyCode(a[2]) ?? 0, keyDown: abajo)
        e?.flags = con
        e?.post(tap: .cghidEventTap)
        espera(0.05)
    }
case "escribir":
    for letra in a[2] {
        let u = Array(String(letra).utf16)
        for abajo in [true, false] {
            let e = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: abajo)
            e?.flags = []
            e?.keyboardSetUnicodeString(stringLength: u.count, unicodeString: u)
            e?.post(tap: .cghidEventTap)
        }
        espera(0.03)
    }
default:
    print("mano puede | ventana | mover | clic | doble | tecla | escribir"); exit(2)
}
