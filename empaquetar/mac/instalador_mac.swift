// =============================================================================================================================
// Contents/MacOS/instalar de «Instalar Comprobantes.app» (la app del .dmg): la ventana del instalador, NATIVA (AppKit + SwiftUI).
// Mismo método que el de CineCaptions (v5.92, a su vez de CineSlide): un doble clic → se elige la carpeta → instala → se cierra →
// abre Comprobantes y queda en el Dock. Simple, sin contraseña.
// - Si Comprobantes Cinema ya está instalado con esta versión o una más nueva, solo lo abre.
// - Si no: el mismo diseño que el instalador de Windows, casi sin texto. Primero «¿Dónde?»: ya viene puesta Aplicaciones (o donde
//   está la versión anterior) y se puede cambiar. Después una mancha mango cruza la ventana (es el progreso), el número gigante
//   cambia de color al tocarla y el programa, los días, los comprobantes y las copias llueven en una carpeta.
//   Pasos: 1) Comprobantes en esa carpeta, 2) la app en el Dock. Al terminar, «Listo.»,
//   sale el comprobante de la carpeta, todo se guarda y el ícono salta sobre ella hasta que el programa ya abrió; entonces se
//   cierra y expulsa el disco. Si falla: el motivo y «Cerrar».
// - No descarga nada: el programa completo va en el disco (letras, diseños y lo que necesita para dibujar los comprobantes).
// - El programa viaja OCULTO en el disco, junto a esta app («.Comprobantes Cinema.app») y no dentro: así esta app pesa poco y
//   macOS no revisa cientos de MB antes de mostrar la ventana (aparece al instante). Si macOS la abre «trasladada»
//   (App Translocation: una copia aparte, sin lo que tiene al lado), se busca en el disco montado (/Volumes/Comprobantes…).
// - ⌘Q se puede siempre: copia a «….app.nuevo» y recién al final cambia el nombre (nunca queda nada a medias).
// - Si la versión anterior estaba en otra carpeta, esa copia se va a la Papelera (los datos no están ahí: no se tocan).
//   instalar --demo | --demo-error      simula una instalación (para ver el diseño y sacar capturas)
//   instalar --carpeta <ruta>           empieza con esa carpeta elegida;  --instalar: y a los 3 segundos sigue solo (para probarlo)
// Lo compila empaquetar/crear_instalador_mac.sh en una Mac (swiftc, solo arm64: Apple Silicon); Windows no puede.
// =============================================================================================================================
import AppKit
import CoreText
import SwiftUI

// ---------------------------------------------------------------------------------------------------------------- colores
extension Color {
    init(hex: UInt32, a: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xff) / 255, green: Double((hex >> 8) & 0xff) / 255,
                  blue: Double(hex & 0xff) / 255, opacity: a)
    }
}

let BODA = Color(hex: 0x0B7A63), XV = Color(hex: 0xC81F66), OTRO = Color(hex: 0x34479E)
let MANGO = Color(hex: 0xFFC93D), TINTA = Color(hex: 0x1B2140), MENTA = Color(hex: 0xA6DDCF)

let NOMBRE = "Comprobantes Cinema"
let APP = NOMBRE + ".app"
let OCULTA = "." + APP
let ID_APP = "com.cinemaproductions.comprobantes"
let BINARIO = "Contents/MacOS/" + NOMBRE
let PASOS = ["Comprobantes en su carpeta", "App en el Dock"]
let NPASOS = 2
// porcentaje al empezar y al terminar cada paso (0 = preparar) y segundos típicos: dentro de un paso la barra avanza sola hacia
// su final sin llegar, así nunca se ve detenida; mientras copia, sigue los MB copiados
let TRAMOS: [(Double, Double)] = [(0, 3), (3, 90), (90, 98)]
let DURACION: [Double] = [0.5, 7, 0.8]

let HOME = NSHomeDirectory()

func numeroVersion(_ v: String) -> Int {
    let p = v.split(separator: ".").map { Int($0) ?? 0 }
    return (p.count > 0 ? p[0] : 0) * 1_000_000 + (p.count > 1 ? p[1] : 0) * 1_000 + (p.count > 2 ? p[2] : 0)
}

func versionDe(_ app: String) -> String? {
    guard let d = NSDictionary(contentsOfFile: app + "/Contents/Info.plist") else { return nil }   // (sin caché)
    return d["CFBundleShortVersionString"] as? String
}

func esApp(_ ruta: String) -> Bool { FileManager.default.isExecutableFile(atPath: ruta + "/" + BINARIO) }

// la instalada MÁS NUEVA, en la carpeta que sea: la que se eligió la última vez, las de siempre y las que conoce macOS (la del
// disco no cuenta: se llama distinto, con un punto)
func appInstalada() -> String? {
    var rutas: [String] = ["/Applications/" + APP, HOME + "/Applications/" + APP]
    if let c = UserDefaults.standard.string(forKey: "carpeta") { rutas.append(c + "/" + APP) }
    for u in NSWorkspace.shared.urlsForApplications(withBundleIdentifier: ID_APP) { rutas.append(u.path) }
    var mejor: (ruta: String, v: Int)? = nil
    for ruta in rutas where (ruta as NSString).lastPathComponent == APP && !ruta.contains("/.Trash") && esApp(ruta) {
        let v = numeroVersion(versionDe(ruta) ?? "0")
        if mejor == nil || v > mejor!.v { mejor = (ruta, v) }
    }
    return mejor?.ruta
}

// ¿se puede instalar ahí? (que deje escribir y, si ya está el programa, cambiarlo)
func seDeja(_ carpeta: String) -> Bool {
    let fm = FileManager.default
    var esCarpeta: ObjCBool = false
    guard fm.fileExists(atPath: carpeta, isDirectory: &esCarpeta), esCarpeta.boolValue, fm.isWritableFile(atPath: carpeta) else { return false }
    let puesta = carpeta + "/" + APP
    return !fm.fileExists(atPath: puesta) || fm.isWritableFile(atPath: puesta)
}

func nombreDe(_ carpeta: String) -> String { FileManager.default.displayName(atPath: carpeta) }

// Deja el programa en el Dock, una sola vez y apuntando a donde quedó (si estaba de otra carpeta, se cambia en su mismo lugar)
func ponerEnDock(_ app: String) -> Bool {
    let dominio = "com.apple.dock" as CFString, clave = "persistent-apps" as CFString
    CFPreferencesAppSynchronize(dominio)
    let guardado = CFPreferencesCopyAppValue(clave, dominio)
    guard var puestas = (guardado == nil ? [] : guardado as? [[String: Any]]) else { return false }      // (no se entiende: no se toca)
    func ruta(_ x: [String: Any]) -> String {
        let ficha = x["tile-data"] as? [String: Any]
        let archivo = ficha?["file-data"] as? [String: Any]
        let texto = archivo?["_CFURLString"] as? String ?? ""
        return texto.hasPrefix("file:") ? (URL(string: texto)?.path ?? texto) : texto
    }
    let nuestras: [Int] = puestas.indices.filter { (ruta(puestas[$0]) as NSString).lastPathComponent == APP }
    if nuestras.count == 1 && ruta(puestas[nuestras[0]]) == app { return true }
    let donde: Int = nuestras.first ?? puestas.count
    for i in nuestras.reversed() { puestas.remove(at: i) }
    let archivo: [String: Any] = ["_CFURLString": app, "_CFURLStringType": 0]
    let nueva: [String: Any] = ["tile-data": ["file-data": archivo], "tile-type": "file-tile"]
    puestas.insert(nueva, at: min(donde, puestas.count))
    CFPreferencesSetAppValue(clave, puestas as CFArray, dominio)
    let bien = CFPreferencesAppSynchronize(dominio)
    ejecutar("/usr/bin/killall", ["Dock"])
    return bien
}

@discardableResult
func ejecutar(_ programa: String, _ argumentos: [String]) -> (Int32, String) {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: programa)
    p.arguments = argumentos
    let tubo = Pipe()
    p.standardOutput = tubo
    p.standardError = tubo
    p.standardInput = FileHandle.nullDevice
    do { try p.run() } catch { return (-1, error.localizedDescription) }
    let datos = tubo.fileHandleForReading.readDataToEndOfFile()
    p.waitUntilExit()
    return (p.terminationStatus, String(decoding: datos, as: UTF8.self))
}

func megas(_ ruta: String) -> Double {
    let (st, salida) = ejecutar("/usr/bin/du", ["-sk", ruta])
    guard st == 0, let kb = Double(salida.split(whereSeparator: { $0 == "\t" || $0 == " " }).first ?? "") else { return 0 }
    return kb / 1024
}

func abrir(_ app: String) {
    NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: app), configuration: NSWorkspace.OpenConfiguration()) { _, _ in }
}

// el programa que trae el disco: oculto junto a esta app; para pruebas, dentro de ella; si macOS la trasladó, en el disco montado
func buscarPaquete(_ version: String) -> String? {
    let alLado = (Bundle.main.bundlePath as NSString).deletingLastPathComponent + "/" + OCULTA
    if esApp(alLado) { return alLado }
    let dentro = (Bundle.main.resourcePath ?? "") + "/" + APP
    if esApp(dentro) { return dentro }
    var otra: String? = nil
    // (solo los discos «Comprobantes …»: mirar dentro de otros —externos, de red— podía pedir permiso o colgarse)
    for v in (try? FileManager.default.contentsOfDirectory(atPath: "/Volumes")) ?? [] where v.hasPrefix("Comprobantes") {
        let r = "/Volumes/" + v + "/" + OCULTA
        guard esApp(r) else { continue }
        if versionDe(r) == version { return r }
        if otra == nil { otra = r }
    }
    return otra
}

// ---------------------------------------------------------------------------------------------------------------- avance
final class Avance: ObservableObject {
    @Published var paso = 0
    @Published var aviso = ""
    @Published var estado = "elegir"               // elegir | instalando | listo | error
    @Published var carpeta = ""                    // dónde se va a instalar
    @Published var problema = ""                   // por qué ahí no se puede
    var tCarpeta = Date()                          // cuándo se eligió (la carpeta da un brinco)
    var tInstala = Date()                          // cuándo empezó a instalar
    @Published var mensaje = ""
    @Published var valor: Double = 0
    @Published var mbHecho: Double = 0
    @Published var mbTotal: Double = 0
    @Published var abre: Date? = nil               // cuándo se pidió abrir el programa (al terminar)
    var tPaso = Date()
    var tEstado = Date()                           // cuándo terminó (o falló): de ahí sale su animación

    func empezar() {
        tInstala = Date()
        tPaso = tInstala
        estado = "instalando"
    }

    func evento(_ tipo: String, _ texto: String = "") {
        guard estado == "instalando" else { return }
        switch tipo {
        case "PASO":
            if let n = Int(texto), n > paso { paso = n; tPaso = Date(); aviso = "" }
        case "AVISO":
            aviso = texto
        case "FALLO":
            tEstado = Date(); estado = "error"; mensaje = texto.isEmpty ? "Algo salió mal." : texto
        case "FIN":
            terminando = true                      // «Listo.» entra cuando la mancha llega al otro lado
        default:
            break
        }
    }

    var terminando = false

    func objetivo() -> Double {
        if terminando || estado == "listo" { return 100 }
        let i = min(max(paso, 0), NPASOS)
        let (a, b) = TRAMOS[i]
        if i == 1 && mbTotal > 0 {                              // copiando: sigue los MB de verdad
            return a + (b - a) * min(0.99, mbHecho / mbTotal)
        }
        let k = Date().timeIntervalSince(tPaso)
        return a + (b - a) * min(1, 0.9 * (1 - exp(-k / DURACION[i])))
    }

    func avanzar(_ dt: Double) {
        let obj = objetivo()
        guard estado == "instalando" else { return }
        // sin saltos: nunca más de 55 puntos por segundo
        valor = min(100, valor + min(55 * dt, (obj - valor) * min(1, dt * 5) + (terminando ? 14 * dt : 0)))
        if terminando && valor > 99.6 { valor = 100; tEstado = Date(); estado = "listo" }
    }
}

// ---------------------------------------------------------------------------------------------------------------- letras
// Clash Display para lo grande y Poppins para lo chico: van en Contents/Resources (no hace falta instalarlas)
struct Letras {
    let grande: CTFontDescriptor?
    let chica: CTFontDescriptor?

    init(_ recursos: String) {
        // peso: en una letra variable la primera es la más fina; hay que pedir el grosor (eje «wght»)
        func leer(_ archivo: String, _ peso: CGFloat? = nil) -> CTFontDescriptor? {
            let url = URL(fileURLWithPath: recursos + "/" + archivo) as CFURL
            guard let lista = CTFontManagerCreateFontDescriptorsFromURL(url) as? [CTFontDescriptor] else { return nil }
            guard let d = lista.first else { return nil }
            guard let p = peso else { return d }
            return CTFontDescriptorCreateCopyWithVariation(d, NSNumber(value: 0x77676874) as CFNumber, p)
        }
        grande = leer("ClashDisplay-Variable.ttf", 700)
        chica = leer("Poppins-SemiBold.ttf")
    }

    func clash(_ px: CGFloat) -> Font {
        guard let d = grande else { return .system(size: px, weight: .heavy) }
        return Font(CTFontCreateWithFontDescriptor(d, px, nil))
    }

    func poppins(_ px: CGFloat) -> Font {
        guard let d = chica else { return .system(size: px, weight: .semibold) }
        return Font(CTFontCreateWithFontDescriptor(d, px, nil))
    }
}

// ---------------------------------------------------------------------------------------------------------------- movimiento
func lim(_ x: Double) -> Double { min(1, max(0, x)) }
func frena(_ x: Double) -> Double { 1 - pow(1 - lim(x), 4) }
func vaiven(_ x: Double) -> Double { let t = lim(x); return t < 0.5 ? 8 * t * t * t * t : 1 - pow(-2 * t + 2, 4) / 2 }
func mezcla(_ a: Double, _ b: Double, _ u: Double) -> Double { a + (b - a) * u }

// ---------------------------------------------------------------------------------------------------------------- vista
let ANCHO: CGFloat = 820, ALTO: CGFloat = 486
let CX: Double = 636, CY: Double = 446, CK: Double = 0.92         // la carpeta: centro de su base y tamaño

// algo que llega subiendo un poco, cuando le toca
struct Llega<Contenido: View>: View {
    let espera: Double
    let contenido: Contenido
    @State var ya = false

    init(_ espera: Double, @ViewBuilder _ contenido: () -> Contenido) {
        self.espera = espera
        self.contenido = contenido()
    }

    var body: some View {
        contenido.opacity(ya ? 1 : 0).offset(y: ya ? 0 : 16)
            .onAppear { withAnimation(.easeOut(duration: 0.45).delay(espera)) { ya = true } }
    }
}

struct VistaInstalador: View {
    @ObservedObject var av: Avance
    let version: String
    let icono: NSImage?
    let recibo: NSImage?
    let letras: Letras
    let inicio = Date()
    let actualiza: Bool
    let cambiar: () -> Void
    let instalar: () -> Void
    let cerrar: () -> Void

    // (los botones van fuera de lo que se dibuja 60 veces por segundo: así un clic nunca se pierde)
    var body: some View {
        ZStack(alignment: .bottomLeading) {
            TimelineView(.animation(minimumInterval: 1.0 / 60.0)) { reloj in
                let t = reloj.date.timeIntervalSince(av.estado == "elegir" ? inicio : av.tInstala)
                let te = reloj.date.timeIntervalSince(av.tEstado)
                let tc = reloj.date.timeIntervalSince(av.tCarpeta)
                let ta: Double = av.abre == nil ? -1.0 : max(0.0, reloj.date.timeIntervalSince(av.abre!))
                Canvas(opaque: false, rendersAsynchronously: false) { ctx, _ in
                    if av.estado == "elegir" {
                        eligiendo(&ctx, t, tc)
                    } else if av.estado == "listo" {
                        listo(&ctx, te, ta)
                    } else if av.estado == "error" {
                        fallo(&ctx, te)
                    } else {
                        instalando(&ctx, t)
                    }
                }
                .accessibilityElement()
                .accessibilityLabel(decir)
            }
            if av.estado == "elegir" { controles }
            if av.estado == "error" { Llega(0.6) { textoError } }
        }
        .frame(width: ANCHO, height: ALTO)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    var decir: String {
        switch av.estado {
        case "elegir": return "¿Dónde se instala Comprobantes?"
        case "listo": return "Comprobantes está instalado"
        case "error": return av.mensaje
        default: return "Instalando Comprobantes, \(Int(av.valor)) por ciento"
        }
    }

    // la carpeta elegida (se toca para cambiarla) y el botón
    var controles: some View {
        ZStack(alignment: .topLeading) {
            Color.clear
            Button(action: cerrar) {
                Image(systemName: "xmark").font(.system(size: 12, weight: .bold)).foregroundColor(.white)
                    .frame(width: 30, height: 30).background(Circle().fill(Color.white.opacity(0.14))).contentShape(Circle())
            }
            .buttonStyle(.plain).keyboardShortcut(.cancelAction).accessibilityLabel("Cerrar")
            .padding(.leading, 20).padding(.top, 20)
            Llega(0.45) {
                VStack(alignment: .leading, spacing: 0) {
                    Button(action: cambiar) { ficha }
                        .buttonStyle(.plain).keyboardShortcut("o", modifiers: .command).accessibilityLabel("Cambiar la carpeta: " + nombreDe(av.carpeta))
                    Text(av.problema).font(letras.poppins(13)).foregroundColor(MANGO).lineLimit(1)
                        .frame(width: 380, height: 38, alignment: .leading)
                    Button(action: instalar) {
                        Text(actualiza ? "Actualizar" : "Instalar").font(letras.clash(25)).foregroundColor(TINTA)
                            .padding(.horizontal, 42).frame(height: 62).background(Capsule().fill(MANGO)).contentShape(Capsule())
                    }
                    .buttonStyle(.plain).keyboardShortcut(.defaultAction)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
            .padding(.leading, 42).padding(.bottom, 40)
        }
    }

    var ficha: some View {
        HStack(spacing: 14) {
            Image(systemName: "folder.fill").font(.system(size: 22, weight: .semibold)).foregroundColor(MANGO)
            VStack(alignment: .leading, spacing: 1) {
                Text(nombreDe(av.carpeta)).font(letras.poppins(18)).foregroundColor(.white).lineLimit(1)
                Text(av.carpeta).font(letras.poppins(11.5)).foregroundColor(Color.white.opacity(0.68)).lineLimit(1).truncationMode(.middle)
            }
            Spacer(minLength: 8)
            Text("Cambiar").font(letras.poppins(13)).foregroundColor(MANGO)
        }
        .padding(.horizontal, 20).frame(width: 384, height: 72)
        .background(RoundedRectangle(cornerRadius: 20, style: .continuous).fill(Color.white.opacity(0.13)))
        .contentShape(Rectangle())
    }

    var textoError: some View {
        VStack(alignment: .leading, spacing: 22) {
            Text(av.mensaje).font(letras.poppins(16)).foregroundColor(.white).lineLimit(4)
                .fixedSize(horizontal: false, vertical: true).frame(width: 370, alignment: .leading)
            Button(action: cerrar) {
                Text("Cerrar").font(letras.clash(20)).foregroundColor(TINTA).padding(.horizontal, 30).frame(height: 50)
                    .background(Capsule().fill(MANGO))
            }.buttonStyle(.plain)
        }.padding(.leading, 42).padding(.bottom, 36)
    }

    // ---- ayudas de dibujo
    func caja(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ r: Double) -> Path {
        Path(roundedRect: CGRect(x: x, y: y, width: w, height: h), cornerRadius: r, style: .continuous)
    }

    func texto(_ c: inout GraphicsContext, _ s: String, _ f: Font, _ color: Color, _ x: Double, _ base: Double) {
        let r = c.resolve(Text(s).font(f).foregroundColor(color))
        let m = r.measure(in: CGSize(width: 4000, height: 4000))
        c.draw(r, at: CGPoint(x: x, y: base - r.firstBaseline(in: m)), anchor: .topLeading)
    }

    // un texto que sube desde su propio renglón
    func sube(_ c: inout GraphicsContext, _ s: String, _ f: Font, _ px: Double, _ color: Color, _ x: Double, _ base: Double, _ a: Double) {
        guard a > 0 else { return }
        c.drawLayer { k in
            if a < 1 { k.clip(to: Path(CGRect(x: x - px, y: base - px, width: 3000, height: px * 1.3))) }
            texto(&k, s, f, color, x, base + (1 - a) * px * 1.3)
        }
    }

    // trapecio con esquinas redondas y el centro de la base en (0, 0)
    func hoja(_ abajo: Double, _ arriba: Double, _ alto: Double, _ rad: Double) -> Path {
        let a = abajo / 2, b = arriba / 2, d = (b - a) * rad / alto
        var p = Path()
        p.move(to: CGPoint(x: -a + rad, y: 0))
        p.addQuadCurve(to: CGPoint(x: -a - d, y: -rad), control: CGPoint(x: -a, y: 0))
        p.addLine(to: CGPoint(x: -b + d, y: -alto + rad))
        p.addQuadCurve(to: CGPoint(x: -b + rad, y: -alto), control: CGPoint(x: -b, y: -alto))
        p.addLine(to: CGPoint(x: b - rad, y: -alto))
        p.addQuadCurve(to: CGPoint(x: b - d, y: -alto + rad), control: CGPoint(x: b, y: -alto))
        p.addLine(to: CGPoint(x: a + d, y: -rad))
        p.addQuadCurve(to: CGPoint(x: a - rad, y: 0), control: CGPoint(x: a, y: 0))
        p.closeSubpath()
        return p
    }

    // 0 el programa · 1 un día de la agenda · 2 un comprobante · 3 las copias · 4 a 7 piezas
    func cosa(_ c: inout GraphicsContext, _ tipo: Int, _ x: Double, _ y: Double, _ giro: Double, _ k: Double, _ n: Int) {
        c.drawLayer { g in
            g.translateBy(x: x, y: y)
            g.rotate(by: .degrees(giro))
            g.scaleBy(x: k, y: k)
            let color = n % 2 == 0 ? XV : OTRO
            switch tipo {
            case 0:
                if let i = icono { g.draw(Image(nsImage: i), in: CGRect(x: -56, y: -56, width: 112, height: 112)) }
            case 1:
                g.fill(caja(-42, -56, 84, 112, 16), with: .color(color))
                let d = g.resolve(Text("\(1 + (n * 11 + 17) % 28)").font(letras.clash(44)).foregroundColor(.white))
                g.draw(d, at: CGPoint(x: 0, y: -14), anchor: .center)
                g.fill(caja(-28, 32, 56, 8, 4), with: .color(.white.opacity(0.3)))
                g.fill(caja(-28, 32, 18 + Double((n * 13) % 38), 8, 4), with: .color(MANGO))
            case 2:
                g.fill(caja(-46, -64, 92, 128, 6), with: .color(.white))
                if let r = recibo { g.draw(Image(nsImage: r), in: CGRect(x: -43, y: -61, width: 86, height: 122)) }
            case 3:
                g.fill(caja(-28, -63, 80, 108, 9), with: .color(MANGO))
                g.fill(caja(-40, -54, 80, 108, 9), with: .color(.white))
                for j in 0..<4 {
                    g.fill(caja(-27, -37 + Double(j) * 19, j == 0 ? 34 : 54, j == 0 ? 10 : 7, 3.5), with: .color(TINTA.opacity(j == 0 ? 0.85 : 0.16)))
                }
            case 4: g.fill(caja(-24, -24, 48, 48, 13), with: .color(color))
            case 5: g.fill(Path(ellipseIn: CGRect(x: -23, y: -23, width: 46, height: 46)), with: .color(.white))
            case 6: g.fill(caja(-30, -13, 60, 26, 13), with: .color(TINTA))
            default:
                g.rotate(by: .degrees(90))
                g.fill(hoja(56, 14, 46, 6), with: .color(color))
            }
        }
    }

    func carpeta(_ c: inout GraphicsContext, _ dx: Double, _ abre: Double, _ aplasta: Double, _ dentro: (inout GraphicsContext) -> Void) {
        c.fill(Path(ellipseIn: CGRect(x: CX + dx - 158 * CK, y: CY - 7, width: 316 * CK, height: 24 * CK)), with: .color(TINTA.opacity(0.13)))
        c.drawLayer { g in
            g.translateBy(x: CX + dx, y: CY)
            g.scaleBy(x: CK * (1 + aplasta * 0.7), y: CK * (1 - aplasta))
            g.fill(caja(-150, -224, 124, 80, 20), with: .color(MENTA))
            g.fill(caja(-150, -198, 300, 198, 22), with: .color(MENTA))
            dentro(&g)
            g.fill(hoja(300, 300 + 34 * abre, 168 - 40 * abre, 24), with: .color(.white))
            if let i = icono { g.draw(Image(nsImage: i), in: CGRect(x: -36, y: -120 + 26 * abre, width: 72, height: 72 - 9 * abre)) }
        }
    }

    // lo que asoma de la carpeta: cada cosa cae a su tiempo y se queda ahí
    func abanico(_ c: inout GraphicsContext, _ s: Double) {
        let sitios: [(Double, Double, Double)] = [(-92, -190, -14), (-31, -214, -5), (38, -216, 6), (98, -190, 15)]
        for (i, l) in sitios.enumerated() {
            let u: Double = lim((s - 0.25 - Double(i) * 0.22) / 0.44)
            guard u > 0 else { continue }
            let d: Double = max(0.0, s - 0.69 - Double(i) * 0.22)
            let bota: Double = 16.0 * exp(-7.0 * d) * sin(22.0 * d)
            let giro: Double = mezcla(l.2 * 4.0 + 20.0, l.2, frena(u))
            cosa(&c, i, l.0, mezcla(-620, l.1, u * u) - bota, giro, 1, i + 1)
        }
    }

    // ---- ¿dónde?: lo que trae el programa cae en la carpeta y se queda asomado; al elegir otra, da un brinco
    func eligiendo(_ c: inout GraphicsContext, _ t: Double, _ cambio: Double) {
        c.fill(Path(CGRect(x: 0, y: 0, width: ANCHO, height: ALTO)), with: .color(BODA))
        let abre: Double = frena((t - 0.2) / 0.5)
        let brinco: Double = 0.07 * exp(-7.0 * cambio) * sin(20.0 * cambio)
        let respira: Double = t > 2.0 ? 0.006 * sin((t - 2.0) * 2.2) : 0.0
        carpeta(&c, 0, abre, brinco + respira) { g in abanico(&g, t - 0.3) }
        sube(&c, "¿Dónde?", letras.clash(88), 88, .white, 38, 160, frena((t - 0.15) / 0.6))
    }

    // ---- instalando
    func instalando(_ c: inout GraphicsContext, _ t: Double) {
        c.fill(Path(CGRect(x: 0, y: 0, width: ANCHO, height: ALTO)), with: .color(BODA))
        let lleno = max(12, av.valor / 100 * Double(ANCHO)) * vaiven(t / 0.6)
        let mancha = Path(CGRect(x: 0, y: 0, width: lleno, height: Double(ALTO)))
        let n = "\(Int(av.valor))", f = letras.clash(214), entra = frena((t - 0.2) / 0.6)
        sube(&c, n, f, 214, .white, 28, 316, entra)
        c.fill(mancha, with: .color(MANGO))
        c.drawLayer { k in
            k.clip(to: mancha)
            sube(&k, n, f, 214, TINTA, 28, 316, entra)
        }
        // la lluvia: una pieza cada 0,19 s; la carpeta se aplasta un poco cada vez que le cae algo
        let cada = 0.19, dura = 0.62, desde = 0.35
        let ultima: Double = (t - desde - dura) / cada
        let hace: Double = (ultima - floor(ultima)) * cada
        let golpe: Double = ultima < 0 || av.valor >= 97 ? 0 : 0.04 * exp(-9.0 * hace) * cos(22.0 * hace)
        carpeta(&c, 0, 1, golpe) { g in
            if av.valor < 97 {
                let a = max(0, Int(ceil((t - desde - dura) / cada))), b = Int(floor((t - desde) / cada))
                if b >= a {
                    for j in a...b {
                        let u: Double = lim((t - desde - Double(j) * cada) / dura)
                        let x: Double = (Double((j * 73) % 150) - 75.0) * (1.0 - 0.35 * u)
                        let giro: Double = (Double((j * 47) % 60) - 30.0) * (1.0 - u) * 3.0
                        var tipo = 4 + j % 4
                        if j % 5 == 1 { tipo = 1 } else if j % 5 == 3 { tipo = 2 }
                        cosa(&g, tipo, x, mezcla(-600, -150, u * u), giro, 0.86, j)
                    }
                }
            }
            abanico(&g, 9)                                   // (lo que ya había caído al elegir la carpeta)
        }
    }

    // ---- listo
    // w: desde que se pidió abrir el programa (-1: todavía no). Todo se guarda, la carpeta se cierra y el ícono salta sobre ella
    func listo(_ c: inout GraphicsContext, _ s: Double, _ w: Double) {
        c.fill(Path(CGRect(x: 0, y: 0, width: ANCHO, height: ALTO)), with: .color(MANGO))
        let g: Double = 1.0 - exp(-5.0 * s) * cos(8.5 * s)
        let dura: Double = 0.62
        let hunde: Double = w < 0 ? 0.0 : 420.0 * vaiven(w / 0.36)
        let cierra: Double = w < 0 ? 0.0 : frena((w - 0.16) / 0.3)
        let vueltas: Double = w < 0.4 ? 0.0 : (w - 0.4) / dura
        let f: Double = vueltas - floor(vueltas)
        let cayo: Double = vueltas < 1.0 ? w - 0.46 : f * dura
        var salta: Double = 0.08 * exp(-7.0 * s) * sin(20.0 * s)
        if w >= 0.46 { salta = 0.05 * exp(-9.0 * cayo) * cos(22.0 * cayo) }
        carpeta(&c, 0, 1.0 - cierra, salta) { k in
            if w >= 0.4 {
                let primero: Bool = vueltas < 0.5                         // (el primer salto es desde adentro)
                let piso: Double = primero ? -110.0 : -236.0
                let alto: Double = primero ? 246.0 : 120.0
                let lado: Double = Int(vueltas) % 2 == 0 ? 14.0 : -14.0
                let y: Double = piso - alto * 4.0 * f * (1.0 - f)
                let giro: Double = lado * sin(Double.pi * f)
                cosa(&k, 0, 0, y, giro, 0.92, 0)
            }
            guard hunde < 420.0 else { return }
            k.drawLayer { m in
                m.clip(to: Path(CGRect(x: -900, y: -900, width: 1800, height: 890)))      // (que no salga por debajo)
                m.translateBy(x: 0, y: hunde)
                abanico(&m, 9)
                guard let r = recibo else { return }
                let an = 236.0, al = an * Double(r.size.height / max(1, r.size.width))
                m.drawLayer { h in
                    h.translateBy(x: 4, y: mezcla(-90, -250, g))
                    h.rotate(by: .degrees(4.5 * g))
                    h.addFilter(.shadow(color: TINTA.opacity(0.28), radius: 12, x: 0, y: 6))
                    h.draw(Image(nsImage: r), in: CGRect(x: -an / 2, y: -al / 2, width: an, height: al))
                }
            }
        }
        for i in 0..<26 {                                   // y saltan las piezas
            let v: Double = 300.0 + Double((i * i * 61 + i * 173) % 620)
            let grados: Double = Double((i * i * 29 + i * 71) % 130) - 155.0
            let a: Double = grados * Double.pi / 180.0
            let x: Double = CX + cos(a) * v * s
            let y: Double = CY - 200.0 + sin(a) * v * s + 560.0 * s * s
            let signo: Double = i % 2 == 0 ? 260.0 : -260.0
            let giro: Double = signo * s + Double(i) * 31.0
            let tam: Double = 0.36 + Double(i % 3) * 0.09
            if y < Double(ALTO) + 40.0 { cosa(&c, 4 + i % 4, x, y, giro, tam, i) }
        }
        sube(&c, "Listo.", letras.clash(132), 132, TINTA, 34, 284, frena((s - 0.1) / 0.6))
    }

    // ---- no se pudo: la mancha se devuelve, lo de adentro sale volando y la carpeta se cierra diciendo que no
    func fallo(_ c: inout GraphicsContext, _ s: Double) {
        c.fill(Path(CGRect(x: 0, y: 0, width: ANCHO, height: ALTO)), with: .color(BODA))
        c.fill(Path(CGRect(x: 0, y: 0, width: av.valor / 100 * Double(ANCHO) * (1 - vaiven(s / 0.5)), height: Double(ALTO))), with: .color(MANGO))
        let desde: Double = max(0.0, s - 0.35)
        let no: Double = 14.0 * exp(-4.0 * desde) * sin(30.0 * desde)
        carpeta(&c, no, 1 - frena((s - 0.15) / 0.45), 0) { g in
            guard s < 0.9 else { return }
            let xs: [Double] = [-92, -31, 38, 98]
            for (i, x) in xs.enumerated() {
                let giro: Double = i < 2 ? -190.0 * s : 190.0 * s
                cosa(&g, i, x * (1.0 + 1.3 * s), -205.0 - 860.0 * s, giro, 1, i + 1)
            }
        }
        sube(&c, "No se", letras.clash(84), 84, .white, 36, 128, frena((s - 0.3) / 0.6))
        sube(&c, "pudo.", letras.clash(84), 84, .white, 36, 208, frena((s - 0.38) / 0.6))
    }
}

// ---------------------------------------------------------------------------------------------------------------- app
final class VentanaSinMarco: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

final class Instalador: NSObject, NSApplicationDelegate {
    let av = Avance()
    var ventana: NSWindow?
    var reloj: Timer?
    var antes = Date()
    var terminado = false
    var programa: NSRunningApplication?   // el que se abrió al terminar
    var pedido = false                    // macOS ya contestó si lo abrió
    var saliendo = false
    var copiando = ""                 // «….app.nuevo» mientras se copia (se borra si se cierra a medias)
    var demo: [(Double, String, String)] = []
    var tDemo = Date()
    let args = CommandLine.arguments
    var esDemo: Bool { args.contains("--demo") || args.contains("--demo-error") }
    var previa: String?               // la que ya estaba instalada, más vieja
    var instalada: String?            // la que se acaba de instalar
    let nacio = Date()
    lazy var recursos = Bundle.main.resourcePath ?? "."
    lazy var version = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? "?"

    func applicationDidFinishLaunching(_ n: Notification) {
        // ya instalado (igual o más nuevo): solo se abre el programa (y se expulsa el disco, que ya no hace falta)
        previa = esDemo ? nil : appInstalada()
        if let app = previa, numeroVersion(versionDe(app) ?? "0") >= numeroVersion(version) {
            abrir(app)
            expulsarDisco()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { NSApp.terminate(nil) }
            return
        }
        av.carpeta = carpetaPropuesta()
        let icono = NSImage(contentsOfFile: recursos + "/icono.png") ?? NSApp.applicationIconImage
        let vista = VistaInstalador(av: av, version: version, icono: icono, recibo: NSImage(contentsOfFile: recursos + "/comprobante.jpg"),
                                    letras: Letras(recursos), actualiza: previa != nil, cambiar: { [weak self] in self?.cambiar() },
                                    instalar: { [weak self] in self?.instalar() }, cerrar: { NSApp.terminate(nil) })
        let w = VentanaSinMarco(contentRect: NSRect(x: 0, y: 0, width: ANCHO, height: ALTO), styleMask: [.borderless],
                                backing: .buffered, defer: false)
        w.isOpaque = false
        w.backgroundColor = .clear
        w.hasShadow = true
        w.isMovableByWindowBackground = true
        w.title = "Instalar Comprobantes"
        w.contentView = NSHostingView(rootView: vista)
        w.center()
        w.makeKeyAndOrderFront(nil)
        ventana = w
        NSApp.activate(ignoringOtherApps: true)
        antes = Date()
        reloj = Timer.scheduledTimer(withTimeInterval: 1.0 / 60.0, repeats: true) { [weak self] _ in self?.tic() }
    }

    // ⌘Q siempre: la copia a medias (….app.nuevo) se borra y la instalada sigue como estaba
    func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply { .terminateNow }

    func applicationWillTerminate(_ n: Notification) {
        if !copiando.isEmpty { try? FileManager.default.removeItem(atPath: copiando) }
    }

    func enviar(_ tipo: String, _ texto: String = "") {
        DispatchQueue.main.async { self.av.evento(tipo, texto) }
    }

    // ---- dónde
    // la que viene puesta: donde ya está; si no, Aplicaciones; si no deja escribir ahí, la de este usuario (nunca pide contraseña)
    func carpetaPropuesta() -> String {
        if let i = args.firstIndex(of: "--carpeta"), i + 1 < args.count, seDeja(args[i + 1]) { return args[i + 1] }
        if let p = previa {
            let c = (p as NSString).deletingLastPathComponent
            if seDeja(c) { return c }
        }
        if seDeja("/Applications") || esDemo { return "/Applications" }
        let suya = HOME + "/Applications"
        try? FileManager.default.createDirectory(atPath: suya, withIntermediateDirectories: true)
        return suya
    }

    func cambiar() {
        guard av.estado == "elegir" else { return }
        let p = NSOpenPanel()
        p.canChooseDirectories = true
        p.canChooseFiles = false
        p.allowsMultipleSelection = false
        p.canCreateDirectories = true
        p.prompt = "Elegir"
        p.message = "¿En qué carpeta se instala Comprobantes?"
        p.directoryURL = URL(fileURLWithPath: av.carpeta)
        guard p.runModal() == .OK, let u = p.url else { return }
        ventana?.makeKeyAndOrderFront(nil)
        if seDeja(u.path) {
            av.carpeta = u.path
            av.problema = ""
        } else {
            av.problema = "«" + nombreDe(u.path) + "» no deja guardar. Elige otra."
        }
        av.tCarpeta = Date()
    }

    func instalar() {
        guard av.estado == "elegir" else { return }
        guard seDeja(av.carpeta) else {
            av.problema = "«" + nombreDe(av.carpeta) + "» no deja guardar. Elige otra."
            av.tCarpeta = Date()
            return
        }
        av.empezar()
        empezar(av.carpeta)
    }

    // ---- la instalación de verdad (en segundo plano: la ventana sigue animada)
    func empezar(_ carpeta: String) {
        DispatchQueue.global(qos: .userInitiated).async { [self] in
            let fm = FileManager.default
            Thread.sleep(forTimeInterval: 0.3)
            enviar("PASO", "1")
            guard let paquete = buscarPaquete(version) else {
                enviar("FALLO", "No encontré el programa en el disco. Vuelve a abrir el .dmg descargado."); return
            }
            ejecutar("/usr/bin/pkill", ["-f", APP + "/Contents/MacOS/"])        // si estaba abierto (actualización)
            let destino = carpeta + "/" + APP
            let nuevo = destino + ".nuevo"
            try? fm.removeItem(atPath: nuevo)
            let total = megas(paquete)
            DispatchQueue.main.async { self.av.mbTotal = total }
            copiando = nuevo
            var copiado = false
            DispatchQueue.global(qos: .utility).async { [self] in            // los MB copiados, para el anillo
                while !copiado {
                    let hecho = megas(nuevo)
                    DispatchQueue.main.async { self.av.mbHecho = hecho }
                    Thread.sleep(forTimeInterval: 0.35)
                }
            }
            let (st, salida) = ejecutar("/usr/bin/ditto", ["--noqtn", paquete, nuevo])
            copiado = true
            guard st == 0, esApp(nuevo) else {
                try? fm.removeItem(atPath: nuevo); copiando = ""
                enviar("FALLO", "No se pudo copiar a «" + nombreDe(carpeta) + "»: " + salida.trimmingCharacters(in: .whitespacesAndNewlines))
                return
            }
            DispatchQueue.main.async { self.av.mbHecho = total }
            if fm.fileExists(atPath: destino) {
                do { try fm.removeItem(atPath: destino) } catch {
                    try? fm.removeItem(atPath: nuevo); copiando = ""
                    enviar("FALLO", "No se pudo reemplazar la versión anterior: ciérrala y vuelve a intentar."); return
                }
            }
            do { try fm.moveItem(atPath: nuevo, toPath: destino) } catch {
                copiando = ""
                enviar("FALLO", "No se pudo terminar de copiar: " + error.localizedDescription); return
            }
            copiando = ""
            ejecutar("/usr/bin/xattr", ["-dr", "com.apple.quarantine", destino])
            instalada = destino
            UserDefaults.standard.set(carpeta, forKey: "carpeta")        // (para encontrarla al actualizar)
            // la versión anterior, si estaba en otra carpeta: a la Papelera (solo el programa)
            if let p = previa, p != destino { try? fm.trashItem(at: URL(fileURLWithPath: p), resultingItemURL: nil) }
            // 2) el Dock
            enviar("PASO", "2")
            if !ponerEnDock(destino) { enviar("AVISO", "No se pudo fijar en el Dock: arrástralo tú") }
            Thread.sleep(forTimeInterval: 0.3)
            enviar("FIN", version)
        }
    }

    func tic() {
        let ahora = Date()
        let dt = min(0.1, max(0, ahora.timeIntervalSince(antes)))
        antes = ahora
        if av.estado == "elegir" && ahora.timeIntervalSince(nacio) > 3 {          // (pruebas: sigue solo)
            if esDemo { av.empezar(); empezarDemo() } else if args.contains("--instalar") { instalar() }
        }
        if esDemo { alimentarDemo() }
        av.avanzar(dt)
        if av.estado == "listo" && !terminado && !esDemo {
            terminado = true
            // un momento para ver «Listo.» y se abre Comprobantes; el instalador se cierra y el disco se expulsa
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.abrirPrograma() }
        }
        if esDemo && av.estado == "listo" && av.abre == nil && ahora.timeIntervalSince(av.tEstado) > 2.2 { av.abre = ahora }
        if terminado && !saliendo, let desde = av.abre {          // se queda, con el ícono saltando, hasta que el programa ya abrió
            let k = ahora.timeIntervalSince(desde)
            let abrio = programa?.isFinishedLaunching ?? false, murio = programa?.isTerminated ?? false
            if (k > 1.1 && pedido && (programa == nil || abrio || murio)) || k > 25 { salir() }
        }
    }

    func abrirPrograma() {
        guard let app = instalada ?? appInstalada() else { salir(); return }
        av.abre = Date()
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: app), configuration: NSWorkspace.OpenConfiguration()) { corre, _ in
            DispatchQueue.main.async { self.programa = corre; self.pedido = true }
        }
    }

    func salir() {
        saliendo = true
        expulsarDisco()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { NSApp.terminate(nil) }
    }

    // el disco del que vino, cuando este instalador ya se cerró (un proceso aparte que espera; si sigue ocupado, insiste y
    // al final a la fuerza: con la ventana del disco abierta en el Finder, el primer intento sale «ocupado»)
    func expulsarDisco() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", """
            sleep 2
            for i in 1 2 3 4 5; do
              listo=1
              for v in /Volumes/Comprobantes*; do
                [ -d "$v/Instalar Comprobantes.app" ] || continue
                /usr/bin/hdiutil detach "$v" -quiet || listo=0
              done
              [ $listo = 1 ] && exit 0
              sleep 2
            done
            for v in /Volumes/Comprobantes*; do [ -d "$v/Instalar Comprobantes.app" ] && /usr/bin/hdiutil detach "$v" -force -quiet; done
            exit 0
            """]
        p.standardInput = FileHandle.nullDevice
        p.standardOutput = FileHandle.nullDevice
        p.standardError = FileHandle.nullDevice
        try? p.run()
    }

    // ---- simulación (--demo / --demo-error)
    func empezarDemo() {
        tDemo = Date()
        av.mbTotal = 340
        demo = [(0.3, "PASO", "1")]
        if args.contains("--demo-error") {
            demo.append((2.6, "FALLO", "No se pudo copiar a «Aplicaciones»: no hay espacio en el disco."))
        } else {
            demo += [(3.4, "PASO", "2"), (4.2, "FIN", version)]
        }
    }

    func alimentarDemo() {
        let k = Date().timeIntervalSince(tDemo)
        if av.paso == 1 && av.estado == "instalando" { av.mbHecho = min(av.mbTotal, max(0, (k - 0.3) / 3.0 * av.mbTotal)) }
        while let e = demo.first, e.0 <= k {
            demo.removeFirst()
            av.evento(e.1, e.2)
        }
    }
}

@main
struct Principal {
    static func main() {
        let app = NSApplication.shared
        let delegado = Instalador()
        app.delegate = delegado
        app.setActivationPolicy(.regular)
        app.run()
    }
}
