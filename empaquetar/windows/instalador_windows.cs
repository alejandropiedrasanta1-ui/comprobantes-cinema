// =============================================================================================================================
// Instalador de Windows de Comprobantes Cinema Productions: un .exe propio (C# + WPF sobre el .NET Framework 4 que ya trae
// Windows) con el programa en un .zip pegado al final del archivo. Mismo estilo que el programa («Cita»).
//
// Se explica con movimiento y casi sin texto:
//   1. ¿Dónde?       un tanque por disco, lleno hasta donde está ocupado; el ícono del programa salta al que se señala
//   2. La carpeta    ahí caen el programa, los días de la agenda, los comprobantes y las copias; debajo, su ruta
//   3. Instalando    el botón se vuelve una mancha que cruza la ventana y todo llueve dentro de la carpeta
//   4. Listo.        el comprobante sale de la carpeta y se cuentan los clientes que ya están ahí; al abrirlo, todo se guarda y el
//                    ícono salta sobre la carpeta hasta que el programa ya se ve
// No descarga nada: el programa completo va adentro (letras, diseños, y lo que necesita para dibujar los comprobantes).
//
// TODO queda en la carpeta elegida: el programa, DATOS, COMPROBANTES y COPIAS. Afuera solo van los accesos directos y la entrada
// de «Aplicaciones instaladas». Lo que ya había en otra parte lo trae el propio programa (--mudar, ver mudanza.py).
// Al actualizar solo se cambia el programa (el .exe y _internal): nunca se toca nada más de la carpeta.
//
//   /carpeta=<ruta>                 empieza con esa carpeta elegida (con /silencioso, si falta, la que ya tiene)
//   /silencioso                     sin ventana; con /desinstalar quita el programa sin preguntar
//   /desinstalar                    lo usa «Aplicaciones instaladas» (Desinstalar Comprobantes.exe, en la carpeta del programa)
//   /cuadros=<carpeta> [/demo=nuevo|mudar|actualizar|error]   dibuja una instalación simulada, cuadro por cuadro (30 por segundo)
//   /prueba=<carpeta>               accesos, registro y datos anteriores de mentira, dentro de esa carpeta (para probarlo entero)
// Formato: [este .exe][paquete .zip][Int64 posición del zip][8 bytes "CCPAQ001"].
// Lo compila windows\construir_instalador.ps1 con el csc.exe de .NET Framework (C# 5) junto con version.cs (VersionApp.V).
// =============================================================================================================================
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Microsoft.Win32;

static class Inst
{
    public const string NOMBRE = "Comprobantes Cinema Productions";
    public const string EXE = "Comprobantes Cinema.exe";
    public const string DESINSTALADOR = "Desinstalar Comprobantes.exe";
    public const string FIRMA = "CCPAQ001";
    public static string CLAVE = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\ComprobantesCinemaProductions";
    public const string CLAVE_INNO = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\{4F5098BC-D578-40A3-8BDB-5CCAD9D12264}_is1";
    // lo único que es del programa dentro de su carpeta: al actualizar o desinstalar no se toca nada más
    public static readonly string[] PIEZAS = { "_internal", EXE, DESINSTALADOR };

    public static string LOCAL = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    public static string ROAMING = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
    static string escritorio = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
    static string inicio = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
    public static string Prueba;                       // carpeta de /prueba, o null

    public static string AccesoEscritorio { get { return Path.Combine(escritorio, NOMBRE + ".lnk"); } }
    public static string AccesoInicio { get { return Path.Combine(inicio, NOMBRE + ".lnk"); } }
    public static string CarpetaVieja { get { return Path.Combine(LOCAL, @"Programs\" + NOMBRE); } }      // donde quedaba la versión 2

    public static void ModoPrueba(string raiz)
    {
        Prueba = Path.GetFullPath(raiz);
        LOCAL = Path.Combine(Prueba, "Local");
        ROAMING = Path.Combine(Prueba, "Roaming");
        escritorio = Path.Combine(Prueba, "Escritorio");
        inicio = Path.Combine(Prueba, "Inicio");
        CLAVE += "Prueba";
        foreach (string d in new[] { LOCAL, ROAMING, escritorio, inicio }) Directory.CreateDirectory(d);
    }

    public static long NumeroVersion(string v)
    {
        if (string.IsNullOrEmpty(v)) return -1;
        string[] p = v.Split('.');
        long n = 0;
        for (int i = 0; i < 3; i++)
        {
            int x = 0;
            if (i < p.Length) int.TryParse(p[i], out x);
            n = n * 1000 + x;
        }
        return n;
    }

    static string Dato(string nombre)
    {
        using (RegistryKey k = Registry.CurrentUser.OpenSubKey(CLAVE)) return k == null ? null : k.GetValue(nombre) as string;
    }

    public static string VersionInstalada { get { return Dato("DisplayVersion"); } }

    // La carpeta donde está instalado ahora (null si no lo está)
    public static string CarpetaActual
    {
        get
        {
            string c = Dato("InstallLocation");
            if (string.IsNullOrEmpty(c)) c = CarpetaVieja;
            return File.Exists(Path.Combine(c, EXE)) ? Path.GetFullPath(c).TrimEnd('\\') : null;
        }
    }

    public static bool TieneDatos(string carpeta)
    {
        foreach (string f in new[] { "historial.db", "historial.db.mudando", "config.json" })
            if (File.Exists(Path.Combine(carpeta, f))) return true;
        return false;
    }

    // ¿Hay clientes o ajustes que traer a «destino»?
    public static bool HayQueMudar(string destino)
    {
        string a = CarpetaActual;
        if (a != null && !Igual(a, destino) && TieneDatos(Path.Combine(a, "DATOS"))) return true;
        return TieneDatos(Path.Combine(ROAMING, NOMBRE));
    }

    public static bool Igual(string a, string b)
    {
        return string.Equals(Path.GetFullPath(a).TrimEnd('\\'), Path.GetFullPath(b).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
    }

    public static bool Dentro(string ruta, string carpeta)
    {
        return Path.GetFullPath(ruta).StartsWith(Path.GetFullPath(carpeta).TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase);
    }

    // La carpeta final según la que se eligió: si ya tiene otras cosas, el programa va en una propia ahí dentro
    public static string Destino(string elegida)
    {
        string c = Path.GetFullPath(elegida);
        string nombre = Path.GetFileName(c.TrimEnd('\\'));
        if (nombre.Length == 0) return Path.Combine(c, NOMBRE);
        c = c.TrimEnd('\\');
        if (nombre.Equals(NOMBRE, StringComparison.OrdinalIgnoreCase) || File.Exists(Path.Combine(c, EXE)) ||
            TieneDatos(Path.Combine(c, "DATOS"))) return c;        // (se desinstaló y sus datos siguen ahí)
        try { if (Directory.Exists(c) && Directory.GetFileSystemEntries(c).Length > 0) return Path.Combine(c, NOMBRE); }
        catch { }
        return c;
    }

    // Por qué no se puede instalar ahí (null: sí se puede)
    public static string Impedimento(string destino, long hacenFalta)
    {
        string actual = CarpetaActual;
        if (actual != null && Dentro(destino, actual)) return "Elige una carpeta que no esté dentro de la que ya tiene el programa.";
        if (destino.Length > 120) return "Esa ruta es demasiado larga para Windows. Elige una más corta.";
        string existe = destino;
        while (existe != null && !Directory.Exists(existe)) existe = Path.GetDirectoryName(existe);
        if (existe == null) return "Ese disco no está conectado.";
        try
        {
            string p = Path.Combine(existe, ".prueba-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(p);
            try { File.WriteAllText(Path.Combine(p, "x"), "x"); }
            finally { Directory.Delete(p, true); }
        }
        catch { return "Windows no deja guardar ahí. Elige otra carpeta u otro disco."; }
        try
        {
            long libres = new DriveInfo(Path.GetPathRoot(destino)).AvailableFreeSpace;
            if (libres < hacenFalta) return "No cabe: faltan " + Tamano(hacenFalta - libres) + " en ese disco.";
        }
        catch { }                                      // (una carpeta de red no lo dice)
        return null;
    }

    public static string Tamano(long b)
    {
        double g = b / 1073741824.0;
        if (g >= 1000) return (g / 1024).ToString("0.0", CultureInfo.InvariantCulture) + " TB";
        if (g >= 1) return Math.Floor(g).ToString("0", CultureInfo.InvariantCulture) + " GB";
        return Math.Max(1, Math.Ceiling(b / 1048576.0)).ToString("0", CultureInfo.InvariantCulture) + " MB";
    }

    public static long Peso(string dir)
    {
        long n = 0;
        try { if (Directory.Exists(dir)) foreach (string f in Directory.GetFiles(dir, "*", SearchOption.AllDirectories)) n += new FileInfo(f).Length; }
        catch { }
        return n;
    }

    // Cierra Comprobantes si está abierto desde alguna de esas carpetas
    public static void CerrarPrograma(params string[] carpetas)
    {
        foreach (Process p in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(EXE)))
        {
            try
            {
                string f = p.MainModule.FileName;
                bool nuestro = false;
                foreach (string c in carpetas) if (c != null && Dentro(f, c)) nuestro = true;
                if (!nuestro) continue;
                p.CloseMainWindow();
                if (!p.WaitForExit(4000)) { p.Kill(); p.WaitForExit(5000); }
            }
            catch { }
            finally { p.Dispose(); }
        }
    }

    public static Process Abrir(string que)
    {
        try
        {
            var psi = new ProcessStartInfo(que);
            psi.WorkingDirectory = Directory.Exists(que) ? que : Path.GetDirectoryName(que);
            psi.UseShellExecute = true;
            return Process.Start(psi);
        }
        catch { return null; }
    }

    static void Insistir(Action a)
    {
        for (int i = 0; ; i++)
        {
            try { a(); return; }
            catch (Exception) { if (i == 5) throw; Thread.Sleep(500); }      // un antivirus o el programa cerrándose
        }
    }

    public static void Borrar(string ruta)
    {
        Insistir(delegate
        {
            if (Directory.Exists(ruta)) Directory.Delete(ruta, true);
            else if (File.Exists(ruta)) { File.SetAttributes(ruta, FileAttributes.Normal); File.Delete(ruta); }
        });
    }

    public static void Mover(string de, string a) { Insistir(delegate { Directory.Move(de, a); }); }

    // Quita el programa de una carpeta y deja lo demás; la carpeta solo se borra si quedó vacía
    public static void QuitarPrograma(string carpeta)
    {
        foreach (string p in PIEZAS) { try { Borrar(Path.Combine(carpeta, p)); } catch { } }
        foreach (string p in new[] { "_viejo", "_nuevo" }) { try { Borrar(Path.Combine(carpeta, p)); } catch { } }
        try { if (Directory.Exists(carpeta) && Directory.GetFileSystemEntries(carpeta).Length == 0) Directory.Delete(carpeta); } catch { }
    }
}

// ---------------------------------------------------------------------------------------------------------- el paquete .zip
class Paquete
{
    public string Exe;
    public long Inicio;
    public long Largo;

    public static Paquete Abrir(string exe)
    {
        try
        {
            using (var fs = new FileStream(exe, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                if (fs.Length < 32) return null;
                fs.Seek(-16, SeekOrigin.End);
                var b = new byte[16];
                int leidos = 0;
                while (leidos < 16)
                {
                    int n = fs.Read(b, leidos, 16 - leidos);
                    if (n <= 0) return null;
                    leidos += n;
                }
                if (Encoding.ASCII.GetString(b, 8, 8) != Inst.FIRMA) return null;
                long pos = BitConverter.ToInt64(b, 0);
                if (pos <= 0 || pos >= fs.Length - 16) return null;
                var p = new Paquete();
                p.Exe = exe;
                p.Inicio = pos;
                p.Largo = fs.Length - 16 - pos;
                return p;
            }
        }
        catch { return null; }
    }
}

// Un pedazo de un archivo visto como si fuera un archivo aparte (para leer el .zip sin copiarlo)
class Tramo : Stream
{
    readonly Stream baseS;
    readonly long inicio, largo;
    long pos;

    public Tramo(Stream s, long inicio, long largo) { baseS = s; this.inicio = inicio; this.largo = largo; }
    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return true; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return largo; } }
    public override long Position { get { return pos; } set { pos = value; } }
    public override void Flush() { }
    public override void SetLength(long v) { throw new NotSupportedException(); }
    public override void Write(byte[] b, int o, int c) { throw new NotSupportedException(); }

    public override long Seek(long o, SeekOrigin origen)
    {
        if (origen == SeekOrigin.Begin) pos = o;
        else if (origen == SeekOrigin.Current) pos += o;
        else pos = largo + o;
        return pos;
    }

    public override int Read(byte[] b, int o, int c)
    {
        long resto = largo - pos;
        if (resto <= 0) return 0;
        if (c > resto) c = (int)resto;
        baseS.Seek(inicio + pos, SeekOrigin.Begin);
        int n = baseS.Read(b, o, c);
        pos += n;
        return n;
    }
}

// ---------------------------------------------------------------------------------------------------------- la instalación
class Instalacion
{
    public Action<string, string> Evento;      // PASO / FALLO / FIN / CUENTA / QUEDA / AVISO
    public Action<double> Fraccion;            // avance de lo que se está copiando (0 a 1)
    readonly Paquete paquete;
    readonly string carpeta;

    public Instalacion(Paquete p, string carpeta) { paquete = p; this.carpeta = Path.GetFullPath(carpeta).TrimEnd('\\'); }

    string Exe { get { return Path.Combine(carpeta, Inst.EXE); } }

    void E(string tipo, string texto) { if (Evento != null) Evento(tipo, texto); }

    // Lo que ocupa el programa más lo que se va a traer, con un margen (destino null: todavía no se elige)
    public static long HacenFalta(Paquete p, string destino)
    {
        long n = 200L << 20;
        if (p == null) return n;
        try
        {
            using (var fs = new FileStream(p.Exe, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var tramo = new Tramo(fs, p.Inicio, p.Largo))
            using (var zip = new ZipArchive(tramo, ZipArchiveMode.Read))
                foreach (ZipArchiveEntry e in zip.Entries) n += e.Length;
        }
        catch { }
        string actual = Inst.CarpetaActual;
        if (actual != null && (destino == null || !Inst.Igual(actual, destino)))
            foreach (string d in new[] { "DATOS", "COMPROBANTES", "COPIAS" }) n += Inst.Peso(Path.Combine(actual, d));
        return n + 2 * Inst.Peso(Path.Combine(Inst.ROAMING, Inst.NOMBRE));
    }

    public bool Ejecutar()
    {
        string anterior = Inst.CarpetaActual;
        bool nueva = !File.Exists(Exe);
        try
        {
            if (paquete == null) throw new ApplicationException("Este instalador está incompleto. Descárgalo otra vez.");
            string no = Inst.Impedimento(carpeta, HacenFalta(paquete, carpeta));
            if (no != null) throw new ApplicationException(no);
            E("PASO", "1");
            Inst.CerrarPrograma(carpeta, anterior, Inst.CarpetaVieja);
            Extraer();
            E("PASO", "2");
            Mudar(anterior);
            E("PASO", "3");
            Accesos();
            Registro();
            foreach (string vieja in new[] { anterior, Inst.CarpetaVieja })
                if (vieja != null && !Inst.Igual(vieja, carpeta)) Inst.QuitarPrograma(vieja);
            E("FIN", VersionApp.V);
            return true;
        }
        catch (Exception ex)
        {
            if (nueva)                                       // no se deja nada a medias
            {
                foreach (string d in new[] { @"DATOS\temporal", "DATOS", "COMPROBANTES" })
                    try { Directory.Delete(Path.Combine(carpeta, d)); } catch { }                 // (solo si están vacías)
                Inst.QuitarPrograma(carpeta);
            }
            E("FALLO", Mensaje(ex));
            return false;
        }
        finally { try { Inst.Borrar(Path.Combine(carpeta, "_nuevo")); } catch { } }
    }

    static string Mensaje(Exception ex)
    {
        if (ex is ApplicationException) return ex.Message;
        int hr = Marshal.GetHRForException(ex) & 0xFFFF;
        if (hr == 0x70 || hr == 0x27) return "Se llenó el disco. Libera espacio o elige otro.";
        if (ex is UnauthorizedAccessException || hr == 0x20 || hr == 0x21)
            return "Windows no dejó escribir en la carpeta. Cierra Comprobantes y prueba otra vez.";
        if (hr == 0x15 || hr == 0x03 || hr == 0x37) return "El disco se desconectó. Conéctalo y prueba otra vez.";
        return ex.Message;
    }

    // Se descomprime aparte (_nuevo) y al final se cambia: si se llena el disco o se va la luz, la versión anterior sigue entera
    void Extraer()
    {
        string dir = Path.Combine(carpeta, "_nuevo");
        Inst.Borrar(dir);
        Directory.CreateDirectory(dir);
        string raiz = dir + "\\";
        using (var fs = new FileStream(paquete.Exe, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
        using (var tramo = new Tramo(fs, paquete.Inicio, paquete.Largo))
        using (var zip = new ZipArchive(tramo, ZipArchiveMode.Read))
        {
            long total = 0, hecho = 0;
            foreach (ZipArchiveEntry e in zip.Entries) total += e.Length;
            var buf = new byte[1 << 18];
            foreach (ZipArchiveEntry e in zip.Entries)
            {
                string rel = e.FullName.Replace('/', '\\');
                string destino = Path.GetFullPath(Path.Combine(dir, rel));
                if (!destino.StartsWith(raiz, StringComparison.OrdinalIgnoreCase)) continue;
                if (rel.EndsWith("\\")) { Directory.CreateDirectory(destino); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(destino));
                using (Stream ent = e.Open())
                using (var sal = new FileStream(destino, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16))
                {
                    int n;
                    while ((n = ent.Read(buf, 0, buf.Length)) > 0)
                    {
                        sal.Write(buf, 0, n);
                        hecho += n;
                        if (Fraccion != null && total > 0) Fraccion((double)hecho / total);
                    }
                }
            }
        }
        if (!File.Exists(Path.Combine(dir, Inst.EXE)) || !Directory.Exists(Path.Combine(dir, "_internal")))
            throw new ApplicationException("Este instalador está incompleto. Descárgalo otra vez.");
        CopiarDesinstalador(Path.Combine(dir, Inst.DESINSTALADOR));
        Cambiar(dir);
        Inst.Borrar(dir);
    }

    // La versión anterior se aparta (_viejo) y solo se borra cuando la nueva ya está en su sitio; si algo falla, regresa
    void Cambiar(string nueva)
    {
        string viejo = Path.Combine(carpeta, "_viejo");
        if (Directory.Exists(viejo)) Regresar(viejo);              // se cortó la vez pasada
        Directory.CreateDirectory(viejo);
        try
        {
            foreach (string p in Inst.PIEZAS)
                if (Existe(Path.Combine(carpeta, p))) Inst.Mover(Path.Combine(carpeta, p), Path.Combine(viejo, p));
            foreach (string p in Inst.PIEZAS) Inst.Mover(Path.Combine(nueva, p), Path.Combine(carpeta, p));
        }
        catch { Regresar(viejo); throw; }
        try { Inst.Borrar(viejo); } catch { }
    }

    static bool Existe(string r) { return File.Exists(r) || Directory.Exists(r); }

    void Regresar(string viejo)
    {
        foreach (string p in Inst.PIEZAS)
        {
            string de = Path.Combine(viejo, p), a = Path.Combine(carpeta, p);
            if (!Existe(de)) continue;
            try { Inst.Borrar(a); Inst.Mover(de, a); } catch { }
        }
        try { if (Directory.GetFileSystemEntries(viejo).Length == 0) Directory.Delete(viejo); } catch { }
    }

    // El desinstalador es este mismo .exe sin el paquete
    void CopiarDesinstalador(string destino)
    {
        using (var ent = new FileStream(paquete.Exe, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
        using (var sal = new FileStream(destino, FileMode.Create, FileAccess.Write))
        {
            var buf = new byte[1 << 16];
            long resto = paquete.Inicio;
            while (resto > 0)
            {
                int n = ent.Read(buf, 0, (int)Math.Min(buf.Length, resto));
                if (n <= 0) break;
                sal.Write(buf, 0, n);
                resto -= n;
            }
        }
    }

    // El programa recién copiado trae aquí sus clientes, ajustes, comprobantes y copias (mudanza.py). También sirve de
    // comprobación: si no arranca, no se da por instalado.
    void Mudar(string anterior)
    {
        string informe = Path.Combine(carpeta, "mudanza.txt");
        Inst.Borrar(informe);
        var psi = new ProcessStartInfo(Exe);
        psi.Arguments = "--mudar \"" + informe + "\"" +
                        (anterior != null && !Inst.Igual(anterior, carpeta) ? " \"" + anterior + "\"" : "");
        psi.WorkingDirectory = carpeta;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        if (Inst.Prueba != null)
        {
            psi.EnvironmentVariables["APPDATA"] = Inst.ROAMING;
            psi.EnvironmentVariables["LOCALAPPDATA"] = Inst.LOCAL;
            psi.EnvironmentVariables["USERPROFILE"] = Inst.Prueba;
        }
        using (Process p = Process.Start(psi))
        {
            if (!p.WaitForExit(15 * 60 * 1000)) { try { p.Kill(); } catch { } }
        }
        if (!File.Exists(informe)) throw new ApplicationException("El programa no arrancó en esta computadora. No se cambió nada de lo que tenías.");
        string[] renglones = File.ReadAllLines(informe, Encoding.UTF8);
        Inst.Borrar(informe);
        foreach (string r in renglones)
        {
            string[] c = r.Split('\t');
            if (c[0] == "ERROR") throw new ApplicationException("No se pudieron traer tus datos, y siguen donde estaban. " + (c.Length > 1 ? c[1] : ""));
            if (c[0] == "OK" && c.Length >= 4) E("CUENTA", c[1] + "\t" + c[2] + "\t" + c[3]);
            else if ((c[0] == "QUEDA" || c[0] == "AVISO") && c.Length > 1) E(c[0], c[1]);
        }
    }

    static void CrearAcceso(string lnk, string destino)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(lnk));
        Type tipo = Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell = Activator.CreateInstance(tipo);
        try
        {
            dynamic a = shell.CreateShortcut(lnk);
            a.TargetPath = destino;
            a.WorkingDirectory = Path.GetDirectoryName(destino);
            a.IconLocation = destino + ",0";
            a.Description = "Crea los comprobantes de pago de Cinema Productions";
            a.Save();
            Marshal.FinalReleaseComObject(a);
        }
        finally { Marshal.FinalReleaseComObject(shell); }
    }

    void Accesos()
    {
        try
        {
            CrearAcceso(Inst.AccesoEscritorio, Exe);
            CrearAcceso(Inst.AccesoInicio, Exe);
        }
        catch (Exception) { E("AVISO", "No se pudo crear el acceso directo: abre «" + Inst.EXE + "» desde su carpeta."); }
    }

    void Registro()
    {
        long bytes = Inst.Peso(Path.Combine(carpeta, "_internal")) + new FileInfo(Exe).Length;
        string des = Path.Combine(carpeta, Inst.DESINSTALADOR);
        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Inst.CLAVE))
        {
            k.SetValue("DisplayName", Inst.NOMBRE);
            k.SetValue("DisplayVersion", VersionApp.V);
            k.SetValue("Publisher", "Cinema Productions");
            k.SetValue("DisplayIcon", Exe + ",0");
            k.SetValue("InstallLocation", carpeta);
            k.SetValue("UninstallString", "\"" + des + "\" /desinstalar");
            k.SetValue("QuietUninstallString", "\"" + des + "\" /desinstalar /silencioso");
            k.SetValue("InstallDate", DateTime.Now.ToString("yyyyMMdd"));
            k.SetValue("EstimatedSize", (int)(bytes / 1024), RegistryValueKind.DWord);
            k.SetValue("NoModify", 1, RegistryValueKind.DWord);
            k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
        // el instalador más antiguo (Inno Setup) dejaba su propia entrada: se quita para que no salga dos veces
        if (Inst.Prueba == null) try { Registry.CurrentUser.DeleteSubKeyTree(Inst.CLAVE_INNO, false); } catch { }
    }

    // ---- desinstalar: quita el programa y deja DATOS, COMPROBANTES y COPIAS en su carpeta
    public static int Desinstalar(bool silencioso)
    {
        string yo = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
        string carpeta = Path.GetDirectoryName(yo);
        const string TITULO = "Desinstalar Comprobantes";
        if (!Path.GetFileName(yo).Equals(Inst.DESINSTALADOR, StringComparison.OrdinalIgnoreCase) || !File.Exists(Path.Combine(carpeta, Inst.EXE)))
        {
            carpeta = Inst.CarpetaActual;               // (se abrió el instalador con /desinstalar)
            if (carpeta == null) return 1;
        }
        if (!silencioso && MessageBox.Show(
                "¿Quitar Comprobantes de esta computadora?\n\nTus clientes, comprobantes y copias no se borran: se quedan en\n" + carpeta,
                TITULO, MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return 1;
        try
        {
            Inst.CerrarPrograma(carpeta);
            Inst.Borrar(Inst.AccesoEscritorio);
            Inst.Borrar(Inst.AccesoInicio);
            try { Registry.CurrentUser.DeleteSubKeyTree(Inst.CLAVE, false); } catch { }
            foreach (string p in Inst.PIEZAS)
                if (!Inst.Igual(Path.Combine(carpeta, p), yo)) Inst.Borrar(Path.Combine(carpeta, p));
            foreach (string p in new[] { "_viejo", "_nuevo" }) { try { Inst.Borrar(Path.Combine(carpeta, p)); } catch { } }
            if (Inst.Dentro(yo, carpeta))
            {
                // este .exe está abierto: se borra solo en cuanto termine, y la carpeta si quedó vacía (rd sin /s)
                var psi = new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del /f /q \"" + yo + "\" & rd \"" + carpeta + "\"");
                psi.WorkingDirectory = Path.GetTempPath();
                psi.CreateNoWindow = true;
                psi.UseShellExecute = false;
                Process.Start(psi);
            }
        }
        catch (Exception ex)
        {
            if (!silencioso) MessageBox.Show("No se pudo desinstalar por completo: " + ex.Message, TITULO, MessageBoxButton.OK, MessageBoxImage.Warning);
            return 2;
        }
        if (!silencioso)
            MessageBox.Show("Comprobantes se desinstaló." + (Directory.Exists(Path.Combine(carpeta, "DATOS")) ?
                            "\n\nTus clientes y comprobantes siguen en\n" + carpeta : ""), TITULO, MessageBoxButton.OK, MessageBoxImage.Information);
        return 0;
    }
}

// ---------------------------------------------------------------------------------------------------------- letras
// Clash Display para lo grande y Poppins para lo chico, incluidas en el .exe. Se dibuja letra por letra para poder juntarlas como en
// el programa; lo que no tengan (una carpeta en otro alfabeto) sale en Segoe UI.
class Letra
{
    readonly GlyphTypeface g;
    static readonly GlyphTypeface otra = Sistema();
    readonly double junto;

    public Letra(string recurso, double junto)
    {
        this.junto = junto;
        try { g = new GlyphTypeface(new Uri("pack://application:,,,/" + recurso)); }
        catch { g = otra; }
    }

    static GlyphTypeface Sistema()
    {
        GlyphTypeface t;
        new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal).TryGetGlyphTypeface(out t);
        return t;
    }

    GlyphTypeface Para(string s)
    {
        foreach (char c in s) if (!g.CharacterToGlyphMap.ContainsKey(c)) return otra;
        return g;
    }

    public double Ancho(string s, double px)
    {
        GlyphTypeface f = Para(s);
        double w = 0;
        foreach (char c in s) { ushort i; f.CharacterToGlyphMap.TryGetValue(c, out i); w += (f.AdvanceWidths[i] + junto) * px; }
        return w;
    }

    public GlyphRun Corrida(string s, double px, double x, double baseY)
    {
        if (s.Length == 0) return null;
        GlyphTypeface f = Para(s);
        var ind = new ushort[s.Length];
        var av = new double[s.Length];
        for (int k = 0; k < s.Length; k++)
        {
            ushort i;
            f.CharacterToGlyphMap.TryGetValue(s[k], out i);
            ind[k] = i;
            av[k] = (f.AdvanceWidths[i] + junto) * px;
        }
#pragma warning disable 618
        return new GlyphRun(f, 0, false, px, ind, new Point(x, baseY), av, null, null, null, null, null, null);
#pragma warning restore 618
    }

    public string Recortar(string s, double px, double ancho)
    {
        if (Ancho(s, px) <= ancho) return s;
        // una ruta se corta en medio: importa el disco y la última carpeta
        for (int quita = 1; quita < s.Length - 4; quita++)
        {
            int a = Math.Max(3, (s.Length - quita) / 3);
            string r = s.Substring(0, a) + "…" + s.Substring(a + quita);
            if (Ancho(r, px) <= ancho) return r;
        }
        return s;
    }
}

class Disco
{
    public string Raiz, Nombre;
    public long Libre, Total;
    public string No;                          // por qué no se puede (no cabe)
    public double Nace = -1;                   // cuándo se conectó, si fue con la ventana abierta
}

class Palabra
{
    public string T;
    public bool Dato, Espacio;
    public double X, Y, W;
}

class Zona { public string Id; public Rect R; public Action Al; }

enum Escena { Discos, Carpeta, Instalando, Listo, Error }

// Algo que va cayendo dentro de la carpeta
class Caida { public double T0, X, Giro; public int Tipo, N; }

static class Extra
{
    // Girar, agrandar y poner en su sitio, de una vez
    public static Matrix Girado(this Matrix m, double grados, double k, double x, double y)
    {
        m.Rotate(grados); m.Scale(k, k); m.Translate(x, y);
        return m;
    }
}

// ---------------------------------------------------------------------------------------------------------- lo que se ve
class Lienzo : FrameworkElement
{
    public const double W = 1080, H = 640, M = 56;
    static readonly Color VERDE = C(0x0B7A63), ROSA = C(0xC81F66), INDIGO = C(0x34479E), MANGO = C(0xFFC93D), TINTA = C(0x1B2140), SUAVE = C(0x646C93);
    static readonly Color[] COLORES = { VERDE, ROSA, INDIGO };
    static readonly Color[] TENUES = { C(0xA6DDCF), C(0xFFC4DA), C(0xC7D1F7) };

    readonly Letra clash = new Letra("clash.ttf", -0.026), cifras = new Letra("clash.ttf", 0.004), semi = new Letra("poppins-semibold.ttf", -0.004), media = new Letra("poppins-medium.ttf", 0);
    readonly ImageSource icono = Imagen("icono.png"), recibo = Imagen("comprobante.jpg");

    // ---- lo que sabe
    public List<Disco> Discos = new List<Disco>();
    public string Actual;                      // carpeta donde ya está instalado, o null
    public Func<string, bool> HayQueMudar = delegate { return false; };
    public Func<string, string> Impedimento = delegate { return null; };
    public Func<string, string> ElegirCarpeta = delegate { return null; };
    public Action<string> Instalar = delegate { };
    public Action Cerrar = delegate { }, Minimizar = delegate { };
    public Action<string> Abrir = delegate { };
    public Action<string> Arrancar = delegate { };             // abre el programa y cierra esta ventana cuando ya se ve
    public bool Quieto;                        // Windows tiene las animaciones apagadas

    public Escena Esc = Escena.Discos;
    public string Carpeta;
    string impide;
    double t, te;                              // reloj y momento en que empezó la escena
    int color;                                 // el de la columna elegida
    Rect origen;                               // de dónde sale el telón
    double telon = -1; bool telonCierra;       // momento en que empezó a abrirse o cerrarse (-1: no hay)
    public double Avance;                      // 0 a 100, ya suavizado
    double meta; int paso; double tPaso; double fraccion = -1;
    string mensaje = "", cuenta = "";
    readonly List<string> quedan = new List<string>(), avisos = new List<string>();
    readonly Queue<string[]> cola = new Queue<string[]>();
    double despierto = 3;
    double ix = W - 150, iy = 96, ivx, ivy, cae = -1;          // el ícono: dónde está, a qué velocidad y cuándo se soltó
    int encimaDe = -1;                                         // la columna que se señala
    readonly List<Caida> lluvia = new List<Caida>();
    double ultima, golpe = -9; int caidas;
    double abriendo = -1;                      // cuándo se tocó «Abrir»
    List<Disco> llegan;                        // lo último que se leyó de los discos (desde otro hilo)
    readonly Dictionary<string, Rect> viejas = new Dictionary<string, Rect>();     // dónde estaba cada columna antes de que cambiaran…
    double tCambio = -9;                                                           // …y cuándo fue

    // ---- mouse y teclado
    public readonly List<Zona> Zonas = new List<Zona>();
    readonly Dictionary<string, double> encima = new Dictionary<string, double>();
    Point raton = new Point(-1, -1);
    string foco; bool conTeclado;
    public Point? Flecha;                      // el puntero que se dibuja en la demostración
    public double Pulsado;

    static Color C(uint hex) { return Color.FromRgb((byte)(hex >> 16), (byte)(hex >> 8), (byte)hex); }
    static Brush B(Color c, double alfa = 1) { var b = new SolidColorBrush(Color.FromArgb((byte)(Math.Max(0, Math.Min(1, alfa)) * 255), c.R, c.G, c.B)); b.Freeze(); return b; }
    static double Lim(double x) { return x < 0 ? 0 : (x > 1 ? 1 : x); }
    static double Sal(double x) { x = 1 - Lim(x); return 1 - x * x * x * x; }
    static double Vai(double x) { x = Lim(x); return x < 0.5 ? 8 * x * x * x * x : 1 - Math.Pow(-2 * x + 2, 4) / 2; }
    static double Mez(double a, double b, double u) { return a + (b - a) * u; }
    static Rect Mez(Rect a, Rect b, double u) { return new Rect(Mez(a.X, b.X, u), Mez(a.Y, b.Y, u), Mez(a.Width, b.Width, u), Mez(a.Height, b.Height, u)); }

    static ImageSource Imagen(string nombre)
    {
        try
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(nombre))
            {
                if (s == null) return null;
                var b = new BitmapImage();
                b.BeginInit(); b.CacheOption = BitmapCacheOption.OnLoad; b.StreamSource = s; b.EndInit(); b.Freeze();
                return b;
            }
        }
        catch { return null; }
    }

    // Una imagen ya encogida al tamaño exacto en pantalla: la tarjeta gráfica, al encogerla en vivo, deja puntitos
    readonly Dictionary<string, ImageSource> hechas = new Dictionary<string, ImageSource>();
    ImageSource A(ImageSource img, double ancho)
    {
        var b = img as BitmapSource;
        if (b == null) return img;
        PresentationSource v = PresentationSource.FromVisual(this);
        double dpi = v != null && v.CompositionTarget != null ? v.CompositionTarget.TransformToDevice.M11 : 1.5;
        double k = Math.Round(ancho * dpi * Math.Max(0.1, ActualWidth) / W) / b.PixelWidth;
        if (k >= 1) return img;
        string clave = img.GetHashCode() + ":" + Math.Round(k, 4);
        ImageSource r;
        if (!hechas.TryGetValue(clave, out r))
        {
            var copia = new CachedBitmap(new TransformedBitmap(b, new ScaleTransform(k, k)), BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
            copia.Freeze();
            hechas[clave] = r = copia;
        }
        return r;
    }

    public Lienzo()
    {
        Focusable = true;
        FocusVisualStyle = null;
        RenderOptions.SetBitmapScalingMode(this, BitmapScalingMode.HighQuality);
        Cursor = Cursors.Arrow;
    }

    // ================= Tiempo =================
    public void Encolar(string tipo, string texto) { lock (cola) cola.Enqueue(new[] { tipo, texto }); }
    public void PonerFraccion(double f) { Interlocked.Exchange(ref fraccion, f); }
    public void PonerDiscos(List<Disco> ds) { lock (cola) llegan = ds; }
    void Despertar(double s) { despierto = Math.Max(despierto, t + s); }

    // Devuelve si hay que volver a dibujar
    public bool Mover(double ahora)
    {
        double dt = Math.Min(0.1, Math.Max(0, ahora - t));
        t = ahora;
        lock (cola) while (cola.Count > 0) { string[] e = cola.Dequeue(); Suceso(e[0], e[1]); }
        List<Disco> ds = null;
        if (Esc == Escena.Discos && telon < 0 && cae < 0) lock (cola) { ds = llegan; llegan = null; }
        if (ds != null) CambiarDiscos(ds);
        bool mueve = t < despierto || Esc == Escena.Instalando || telon >= 0 || abriendo >= 0;
        if (Esc == Escena.Instalando)
        {
            double f = 0.92 * (1 - Math.Exp(-(t - tPaso) / (paso == 1 ? 5.0 : 0.8)));
            if (paso == 1 && fraccion >= 0) f = fraccion;
            double[] de = { 0, 1, 80, 92, 97 };
            meta = Math.Max(meta, paso >= 4 ? 100 : Mez(de[paso], de[paso + 1], f));
            // sigue de cerca al avance real, sin saltos: nunca más de 55 puntos por segundo
            Avance += Math.Min(55 * dt, (meta - Avance) * Math.Min(1, dt * 5) + (paso >= 4 ? 14 * dt : 0));
            if (Avance > 99.6 && paso >= 4) { Avance = 100; Entrar(Escena.Listo, 4); }
        }
        if (Esc == Escena.Discos) { MoverIcono(dt); mueve |= encimaDe >= 0 || Math.Abs(ivx) + Math.Abs(ivy) > 1; }
        if (Esc == Escena.Instalando) Llover();
        if (telon >= 0 && t - telon > Dur(telonCierra ? 0.42 : 0.5))
        {
            telon = -1;
            if (!telonCierra) Entrar(Escena.Carpeta, 2.6);
            cae = -1;
        }
        foreach (Zona z in Zonas)
        {
            double v; encima.TryGetValue(z.Id, out v);
            double q = z.R.Contains(raton) || (conTeclado && foco == z.Id) ? 1 : 0;
            if (Math.Abs(v - q) > 0.004) { encima[z.Id] = v + (q - v) * Math.Min(1, dt * 14); mueve = true; }
            else encima[z.Id] = q;
        }
        return mueve;
    }

    double Dur(double s) { return Quieto ? 0.001 : s; }

    // Se conectó o se quitó un disco: los demás se corren y el nuevo sube
    void CambiarDiscos(List<Disco> ds)
    {
        bool iguales = ds.Count == Discos.Count;
        for (int i = 0; iguales && i < ds.Count; i++) iguales = ds[i].Raiz == Discos[i].Raiz;
        if (!iguales)
        {
            viejas.Clear();
            for (int i = 0; i <= Discos.Count; i++) viejas[i < Discos.Count ? Discos[i].Raiz : "otra"] = Col(i);
            tCambio = t; foco = null;
            Despertar(1.6);
        }
        foreach (Disco d in ds)
        {
            Disco era = Discos.Find(x => x.Raiz == d.Raiz);
            d.Nace = era != null ? era.Nace : t;
            if (era != null && era.Libre != d.Libre) Despertar(0.1);
        }
        Discos = ds;
    }

    // El ícono salta a la columna que se señala, como con un resorte; en reposo espera donde ya está instalado (o arriba)
    void MoverIcono(double dt)
    {
        encimaDe = -1;
        int casa = -1;
        for (int i = 0; i <= Discos.Count; i++)
        {
            string id = i == Discos.Count ? "otra" : "disco" + i;
            Zona z = Zonas.Find(q => q.Id == id);
            if (z != null && (conTeclado ? foco == id : z.R.Contains(raton))) encimaDe = i;
            if (i < Discos.Count && Aqui(Discos[i])) casa = i;
        }
        int a = encimaDe >= 0 ? encimaDe : casa;
        double X = a >= 0 ? Col(a).Right - Math.Min(74, Col(a).Width / 2) : W - 150, Y = a >= 0 ? CY - 12 : 96;
        if (cae >= 0) return;
        if (Quieto) { ix = X; iy = Y; return; }
        for (int n = 0; n < 4; n++)                            // en pasos cortos: el resorte no se dispara si un cuadro tarda
        {
            double h = dt / 4;
            ivx += ((X - ix) * 190 - ivx * 19) * h; ix += ivx * h;
            ivy += ((Y - iy) * 190 - ivy * 15) * h; iy += ivy * h;
        }
    }

    void Llover()
    {
        const double DURA = 0.62;
        for (int i = lluvia.Count - 1; i >= 0; i--) if (t - lluvia[i].T0 > DURA) { golpe = t; lluvia.RemoveAt(i); }
        if (Quieto || t - te < 0.75 || Avance > 96 || t - ultima < (paso == 2 ? 0.13 : 0.19)) return;
        ultima = t;
        int k = caidas++;
        lluvia.Add(new Caida { T0 = t, N = k, X = ((k * 73) % 150) - 75, Giro = ((k * 47) % 60) - 30,
                               Tipo = paso == 2 ? (k % 2 == 0 ? 1 : 2) : paso == 3 ? 0 : 4 + k % 4 });
    }

    void Entrar(Escena e, double despiertaS) { Esc = e; te = t; foco = null; Despertar(despiertaS); }

    void Suceso(string tipo, string texto)
    {
        if (tipo == "PASO") { int n = int.Parse(texto); if (n > paso) { paso = n; tPaso = t; } }
        else if (tipo == "FIN") { if (paso < 4) { paso = 4; tPaso = t; } }
        else if (tipo == "CUENTA") cuenta = texto;
        else if (tipo == "QUEDA") quedan.Add(texto);
        else if (tipo == "AVISO") avisos.Add(texto);
        else if (tipo == "FALLO") { mensaje = texto; Entrar(Escena.Error, 2.5); }
    }

    // ================= Lo que se puede hacer =================
    void Tocar(int i, string carpeta, Rect desde)
    {
        if (telon >= 0) return;
        Carpeta = Inst.Destino(carpeta);
        impide = Impedimento(Carpeta);
        color = i % 3;
        origen = desde;
        cae = t;                               // primero el ícono cae dentro del disco; luego el disco se abre
        telon = t + Dur(0.3); telonCierra = false;
        Despertar(1);
    }

    public void Ir(string c)
    {
        Carpeta = Inst.Destino(c);
        impide = Impedimento(Carpeta);
        origen = Col(0);
        Entrar(Escena.Carpeta, 2.6);
    }

    void OtraCarpeta(Rect desde)
    {
        string c = ElegirCarpeta(Carpeta ?? Actual);
        if (c == null) return;
        if (Esc == Escena.Discos) { Tocar(0, c, desde); return; }
        Carpeta = Inst.Destino(c);
        impide = Impedimento(Carpeta);
        Entrar(Escena.Carpeta, 2.6);
    }

    void Volver()
    {
        if (telon >= 0) return;
        if (Esc == Escena.Error) { Avance = meta = 0; paso = 0; fraccion = -1; origen = new Rect(M, 640, W - 2 * M, 1); }
        Entrar(Escena.Discos, 1);
        te = t - 5;                            // las columnas ya están puestas: no vuelven a subir
        telon = t; telonCierra = true; cae = -1;
    }

    Rect boton;                                // el de «Instalar»: de ahí nace la mancha
    void Empezar()
    {
        if (impide != null) return;
        Avance = meta = 0; paso = 0; tPaso = t; fraccion = -1; cuenta = ""; quedan.Clear(); avisos.Clear();
        lluvia.Clear(); caidas = 0; ultima = t;
        Entrar(Escena.Instalando, 1);
        Instalar(Carpeta);
    }

    // ================= Dibujo =================
    DrawingContext dc;
    Rect manto; double mantoR; Color mantoTinta;       // el telón o la mancha de este cuadro, y el color del texto encima

    void Texto(Letra l, string s, double px, double x, double y, Brush b)
    {
        GlyphRun r = l.Corrida(s, px, x, y);
        if (r != null) dc.DrawGlyphRun(b, r);
    }

    // Un texto que sube desde su propio renglón (como los de un telón de cine)
    void Sube(Letra l, string s, double px, double x, double y, Brush b, double a)
    {
        if (a <= 0) return;
        if (a >= 1) { Texto(l, s, px, x, y, b); return; }
        double alto = px * 1.3;
        dc.PushClip(new RectangleGeometry(new Rect(x - px, y - px, l.Ancho(s, px) + 2 * px, alto)));
        Texto(l, s, px, x, y + (1 - a) * alto, b);
        dc.Pop();
    }

    void Rec(Color c, double alfa, Rect r, double radio) { if (r.Width > 0 && r.Height > 0) dc.DrawRoundedRectangle(B(c, alfa), null, r, radio, radio); }

    double Encima(string id) { double v; return encima.TryGetValue(id, out v) ? v : 0; }

    void Zona(string id, Rect r, Action al) { if (telon < 0) Zonas.Add(new Zona { Id = id, R = r, Al = al }); }

    void Foco(string id, Rect r, double radio, Color c)
    {
        if (!conTeclado || foco != id) return;
        r.Inflate(5, 5);
        dc.DrawRoundedRectangle(null, new Pen(B(c), 3), r, radio + 5, radio + 5);
    }

    // Un botón de pastilla. principal: mango con borde blanco; si no, blanco translúcido (o tinta translúcida sobre mango)
    Rect Pastilla(string id, string s, double x, double y, double px, bool principal, Color sobre, Action al, double a = 1, bool activo = true)
    {
        double alto = Math.Round(px * 2.5), an = (principal ? clash : semi).Ancho(s, px) + alto * 1.02;
        var r = new Rect(x, y, an, alto);
        double e = activo ? Encima(id) : 0;
        dc.PushOpacity(a);
        dc.PushTransform(new TranslateTransform(0, (1 - a) * 18));
        if (principal && activo)
        {
            Color fondo = sobre == MANGO ? TINTA : MANGO;
            var g = r; g.Inflate(2.5 * e, 2.5 * e);
            Rec(fondo, 1, g, g.Height / 2);
            Texto(clash, s, px, x + (an - clash.Ancho(s, px)) / 2, y + alto / 2 + px * 0.34, B(sobre == MANGO ? Colors.White : TINTA));
        }
        else
        {
            Rec(sobre == MANGO ? TINTA : Colors.White, (sobre == MANGO ? 0.1 : 0.18) + 0.12 * e, r, alto / 2);
            Letra l = principal ? clash : semi;
            Texto(l, s, px, x + (an - l.Ancho(s, px)) / 2, y + alto / 2 + px * 0.34, B(sobre == MANGO ? TINTA : Colors.White, activo ? 1 : 0.75));
        }
        Foco(id, r, alto / 2, sobre == MANGO ? TINTA : Colors.White);
        dc.Pop(); dc.Pop();
        if (activo && a > 0.5) Zona(id, r, al);
        return r;
    }

    protected override void OnRender(DrawingContext d)
    {
        dc = d;
        Zonas.Clear();
        manto = Rect.Empty;
        dc.PushTransform(new ScaleTransform(ActualWidth / W, ActualHeight / H));
        dc.PushClip(new RectangleGeometry(new Rect(0, 0, W, H)));
        if (Esc == Escena.Discos) PintarDiscos();
        else if (Esc == Escena.Carpeta) PintarCarpeta();
        else if (Esc == Escena.Instalando) PintarInstalando();
        else if (Esc == Escena.Listo) PintarListo();
        else PintarError();
        if (telon >= 0 && t >= telon)
        {
            double u = Vai((t - telon) / Dur(telonCierra ? 0.42 : 0.5));
            if (telonCierra) u = 1 - u;
            manto = Mez(origen, new Rect(0, 0, W, H), u); mantoR = Mez(26, 0, u); mantoTinta = Colors.White;
            Rec(COLORES[color], 1, manto, mantoR);
        }
        Barra();
        if (Flecha != null) PintarFlecha(Flecha.Value);
        dc.Pop(); dc.Pop();
    }

    // Arriba: qué es, y cerrar o minimizar
    void Barra()
    {
        if (icono != null) dc.DrawImage(A(icono, 26), new Rect(M - 2, 21, 26, 26));
        BarraDe(Esc == Escena.Discos || Esc == Escena.Listo ? TINTA : Colors.White);
        if (!manto.IsEmpty)
        {
            dc.PushClip(new RectangleGeometry(manto, mantoR, mantoR));
            Rec(mantoTinta == TINTA ? MANGO : COLORES[color], 1, new Rect(M + 28, 16, 190, 36), 0);
            if (Esc != Escena.Instalando) Rec(COLORES[color], 1, new Rect(W - 96, 12, 90, 44), 0);
            BarraDe(mantoTinta);
            dc.Pop();
        }
        if (Esc == Escena.Instalando) return;                      // a medias no se cierra
        for (int i = 0; i < 2; i++) Zonas.Add(new Zona { Id = i == 0 ? "cerrar" : "minimizar", R = Boton(i), Al = i == 0 ? Cerrar : Minimizar });
    }

    static Rect Boton(int i) { return new Rect(W - 48 - i * 40, 16, 36, 36); }

    void BarraDe(Color c)
    {
        Texto(semi, "Comprobantes " + VersionApp.V, 14.5, M + 33, 39, B(c));
        if (Esc == Escena.Instalando) return;
        var pluma = new Pen(B(c), 1.6) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
        for (int i = 0; i < 2; i++)
        {
            Rect r = Boton(i);
            string id = i == 0 ? "cerrar" : "minimizar";
            Rec(c, 0.12 * Encima(id), r, 18);
            double x = r.X + 18, y = r.Y + 18;
            if (i == 0) { dc.DrawLine(pluma, new Point(x - 5, y - 5), new Point(x + 5, y + 5)); dc.DrawLine(pluma, new Point(x + 5, y - 5), new Point(x - 5, y + 5)); }
            else dc.DrawLine(pluma, new Point(x - 5.5, y + 4), new Point(x + 5.5, y + 4));
            Foco(id, r, 18, c);
        }
    }

    // ---- 1. ¿Dónde?
    const double CY = 214, CA = 378;
    Rect Col(int i)
    {
        const double hueco = 10, mas = 150;
        int n = Discos.Count;
        double an = n == 0 ? 0 : (W - 2 * M - mas - hueco * n) / n;
        var c = new Rect(M + i * (an + hueco), CY, i < n ? an : mas, CA);
        Rect de; double u = Sal((t - tCambio) / Dur(0.5));
        return u < 1 && viejas.TryGetValue(i < n ? Discos[i].Raiz : "otra", out de) ? Mez(de, c, u) : c;
    }

    bool Aqui(Disco d) { return Actual != null && string.Equals(Path.GetPathRoot(Actual), d.Raiz, StringComparison.OrdinalIgnoreCase); }

    void PintarDiscos()
    {
        double s = t - te;
        Rec(Colors.White, 1, new Rect(0, 0, W, H), 0);
        Sube(clash, "¿Dónde?", 92, M - 5, 141, B(TINTA), Sal((s - 0.05) / Dur(0.6)));
        int n = Discos.Count;
        for (int i = 0; i <= n; i++)
        {
            bool otra = i == n;
            double nace = otra ? -1 : Discos[i].Nace;                      // (recién conectado: sube cuando ya le hicieron lugar)
            double a = Sal((nace >= 0 ? t - nace - 0.18 : s - 0.12 - i * 0.07) / Dur(0.75));
            string id = otra ? "otra" : "disco" + i;
            Rect c = Col(i);
            double e = Encima(id);
            Disco disco = otra ? null : Discos[i];
            bool aqui = !otra && Aqui(disco), cabe = otra || disco.No == null || aqui;
            double hunde = telon >= 0 && !telonCierra && c == origen ? 10 * Math.Sin(Math.PI * Lim((t - cae - 0.16) / 0.2)) : 0;
            dc.PushTransform(new TranslateTransform(0, (1 - a) * (H - CY + 20) - 7 * e + hunde));
            var g = new Rect(c.X, c.Y, c.Width, c.Height + 7 * e);
            Rec(otra ? MANGO : cabe ? COLORES[i % 3] : C(0xB9BED6), 1, g, 26);
            if (otra) Mas(c, e);
            else Tanque(disco, g, i, e, Sal((nace >= 0 ? t - nace - 0.5 : s - 0.45 - i * 0.07) / Dur(1.1)));
            Foco(id, c, 26, TINTA);
            dc.Pop();
            Rect rr = c; int ii = i;
            if (cabe && a > 0.9) Zona(id, c, otra ? (Action)(() => OtraCarpeta(rr)) : () => Tocar(ii, aqui ? Actual : disco.Raiz, rr));
        }
        // el ícono, que se suelta dentro del disco elegido
        double u = cae >= 0 ? Lim((t - cae) / Dur(0.26)) : 0, entra = Sal((s - 0.3) / Dur(0.5));
        double vuela = Math.Max(-22, Math.Min(22, ivx * 0.022));
        double flota = Quieto ? 0 : Math.Sin(t * 2.2) * 3;
        dc.PushOpacity(entra * (1 - Lim((u - 0.75) / 0.25)));
        Cosa(0, ix, iy + flota * (1 - u) - 26 * Math.Sin(Math.PI * Lim(u * 1.6)) * (1 - u) + u * u * 210, vuela, 0.96 * entra * (1 - 0.35 * u), 0);
        dc.Pop();
    }

    // Un disco: lleno hasta donde está ocupado, con el nivel moviéndose cuando se señala
    void Tanque(Disco k, Rect r, int i, double e, double sube)
    {
        double x = r.X + 22, w = r.Width - 44;
        dc.PushClip(new RectangleGeometry(r, 26, 26));
        double lleno = k.Total > 0 ? 1 - (double)k.Libre / k.Total : 0;
        double nivel = r.Bottom - r.Height * lleno * sube, ola = (Quieto ? 0 : 2.5 + 6 * e) * (0.4 + 0.6 * sube);
        for (int capa = 0; capa < 2; capa++)
        {
            var g = new StreamGeometry();
            using (StreamGeometryContext q = g.Open())
            {
                q.BeginFigure(new Point(r.X, r.Bottom), true, true);
                for (double px = 0; px <= r.Width + 7; px += 8)
                    q.LineTo(new Point(r.X + px, nivel + capa * 7 + ola * Math.Sin(px / 34 + t * (2.6 + capa) + i * 1.7 + capa * 2)), true, false);
                q.LineTo(new Point(r.Right + 8, r.Bottom), true, false);
            }
            g.Freeze();
            dc.DrawGeometry(B(TINTA, capa == 0 ? 0.14 : 0.18), null, g);
        }
        double pl = Math.Min(172, w * 1.12);
        Texto(clash, k.Raiz.Substring(0, 1), pl, x - pl * 0.05, r.Y + 62 + pl * 0.73, B(Colors.White));
        string libre = Inst.Tamano(k.Libre);
        double p = Math.Min(33, 33 * w / Math.Max(w, clash.Ancho(libre, 33)));
        Texto(clash, libre, p, x - 1, r.Y + CA - 28, B(Colors.White));
        dc.Pop();
    }

    // «Otra carpeta»: el + gira y se vuelve una carpeta
    void Mas(Rect r, double e)
    {
        double L = 62, cx = r.X + r.Width / 2, cy = r.Y + r.Height / 2;
        double v = Vai(e);
        var p = new Pen(B(TINTA, 1 - v), 11) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
        dc.PushTransform(new RotateTransform(90 * v, cx, cy));
        dc.DrawLine(p, new Point(cx - L / 2, cy), new Point(cx + L / 2, cy));
        dc.DrawLine(p, new Point(cx, cy - L / 2), new Point(cx, cy + L / 2));
        dc.Pop();
        if (v > 0.01) { dc.PushOpacity(v); LaCarpeta(cx, cy + 42, 0.3 * (0.7 + 0.3 * v), e, 0, null, TINTA, false); dc.Pop(); }
    }

    // ================= Dibujos =================
    // Trapecio con esquinas redondas, con el centro de la base en (0, 0)
    static Geometry Hoja(double abajo, double arriba, double alto, double rad)
    {
        var g = new StreamGeometry();
        using (StreamGeometryContext q = g.Open())
        {
            double a = abajo / 2, b = arriba / 2;
            q.BeginFigure(new Point(-a + rad, 0), true, true);
            q.QuadraticBezierTo(new Point(-a, 0), new Point(-a - (b - a) * rad / alto, -rad), true, false);
            q.LineTo(new Point(-b + (b - a) * rad / alto, -alto + rad), true, false);
            q.QuadraticBezierTo(new Point(-b, -alto), new Point(-b + rad, -alto), true, false);
            q.LineTo(new Point(b - rad, -alto), true, false);
            q.QuadraticBezierTo(new Point(b, -alto), new Point(b - (b - a) * rad / alto, -alto + rad), true, false);
            q.LineTo(new Point(a + (b - a) * rad / alto, -rad), true, false);
            q.QuadraticBezierTo(new Point(a, 0), new Point(a - rad, 0), true, false);
        }
        g.Freeze();
        return g;
    }

    // La carpeta: (cx, cy) es el centro de su base. «dentro» dibuja lo que queda entre el fondo y la tapa
    void LaCarpeta(double cx, double cy, double k, double abre, double aplasta, Action dentro, Color tapa, bool conIcono)
    {
        Color fondo = tapa == TINTA ? C(0x3B4270) : TENUES[color];
        if (dentro != null) dc.DrawEllipse(B(TINTA, 0.13), null, new Point(cx, cy + 5), 158 * k * (1 + aplasta), 13 * k);
        dc.PushTransform(new MatrixTransform(k * (1 + aplasta * 0.7), 0, 0, k * (1 - aplasta), cx, cy));
        Rec(fondo, 1, new Rect(-150, -224, 124, 80), 20);
        Rec(fondo, 1, new Rect(-150, -198, 300, 198), 22);
        if (dentro != null) dentro();
        dc.DrawGeometry(B(tapa), null, Hoja(300, 300 + 34 * abre, 168 - 40 * abre, 24));
        if (conIcono && icono != null) dc.DrawImage(A(icono, 72 * k), new Rect(-36, -120 + 26 * abre, 72, 72 - 9 * abre));
        dc.Pop();
    }

    // 0 el programa · 1 un día de la agenda · 2 un comprobante · 3 las copias · 4 a 7 piezas del programa
    void Cosa(int tipo, double x, double y, double giro, double k, int n)
    {
        dc.PushTransform(new MatrixTransform(Matrix.Identity.Girado(giro, k, x, y)));
        Color otro = COLORES[(color + 1 + n % 2) % 3];
        if (tipo == 0)
        {
            for (int i = 6; i > 0; i--) Rec(TINTA, 0.02, new Rect(-43 - i * 1.5, -41 - i * 1.5 + 4, 86 + i * 3, 86 + i * 3), 20 + i * 1.5);
            if (icono != null) dc.DrawImage(A(icono, 112 * LK), new Rect(-56, -56, 112, 112));
        }
        else if (tipo == 1)
        {
            string d = (1 + (n * 11 + 6) % 28).ToString();
            Rec(otro, 1, new Rect(-42, -56, 84, 112), 16);
            Texto(clash, d, 46, -clash.Ancho(d, 46) / 2, 0, B(Colors.White));
            Rec(Colors.White, 0.3, new Rect(-28, 32, 56, 8), 4);
            Rec(MANGO, 1, new Rect(-28, 32, 18 + (n * 13) % 38, 8), 4);
        }
        else if (tipo == 2)
        {
            Rec(Colors.White, 1, new Rect(-46, -64, 92, 128), 6);
            if (recibo != null) dc.DrawImage(A(recibo, 86 * LK), new Rect(-43, -61, 86, 122));
        }
        else if (tipo == 3)
        {
            for (int i = 1; i >= 0; i--)
            {
                var h = new Rect(-40 + i * 12, -54 - i * 9, 80, 108);
                Rec(i == 1 ? MANGO : Colors.White, 1, h, 9);
                if (i == 0) for (int j = 0; j < 4; j++) Rec(TINTA, j == 0 ? 0.85 : 0.16, new Rect(h.X + 13, h.Y + 17 + j * 19, j == 0 ? 34 : 54, j == 0 ? 10 : 7), 3.5);
            }
        }
        else if (tipo == 4) Rec(otro, 1, new Rect(-24, -24, 48, 48), 13);
        else if (tipo == 5) dc.DrawEllipse(B(Colors.White), null, new Point(0, 0), 23, 23);
        else if (tipo == 6) Rec(TINTA, 1, new Rect(-30, -13, 60, 26), 13);
        else { dc.PushTransform(new RotateTransform(90)); dc.DrawGeometry(B(otro), null, Hoja(56, 14, 46, 6)); dc.Pop(); }
        dc.Pop();
    }

    // Lo que asoma de la carpeta: cada cosa cae a su tiempo y se queda ahí
    static readonly double[,] ASOMA = { { -92, -190, -14 }, { -31, -214, -5 }, { 38, -216, 6 }, { 98, -190, 15 } };
    void Abanico(double s, double techo)
    {
        for (int i = 0; i < 4; i++)
        {
            double u = Quieto ? 1 : Lim((s - 0.25 - i * 0.24) / 0.44);
            if (u <= 0) continue;
            double y = Mez(techo, ASOMA[i, 1], u * u);                                    // cae cada vez más rápido
            double bota = Quieto ? 0 : 16 * Math.Exp(-7 * Math.Max(0, s - 0.69 - i * 0.24)) * Math.Sin(22 * Math.Max(0, s - 0.69 - i * 0.24));
            Cosa(i, ASOMA[i, 0], y - bota, Mez(ASOMA[i, 2] * 4 + 20, ASOMA[i, 2], Sal(u)), 1, i);
        }
    }

    double Aplasta(double s)
    {
        double a = 0;
        if (Quieto) return 0;
        for (int i = 0; i < 4; i++) { double d = s - 0.69 - i * 0.24; if (d > 0) a += 0.07 * Math.Exp(-9 * d) * Math.Cos(24 * d); }
        return a;
    }

    // ---- 2. La frase
    static void Decir(List<Palabra> ps, string s, bool dato)
    {
        // una ruta también se puede partir después de cada «\»
        foreach (string trozo in (dato ? s.Replace("\\", "\\\u0001") : s).Split(' '))
        {
            bool espacio = true;
            foreach (string p in trozo.Split('\u0001'))
            {
                if (p.Length > 0) ps.Add(new Palabra { T = p, Dato = dato, Espacio = espacio });
                espacio = false;
            }
        }
    }

    double Repartir(List<Palabra> ps, Letra l, double px, double ancho, double inter)
    {
        double esp = px * 0.25, x = 0, y = 0;
        foreach (Palabra p in ps)
        {
            p.W = l.Ancho(p.T, px);
            double s = p.Espacio && x > 0 ? esp : 0;
            if (x > 0 && x + s + p.W > ancho) { x = 0; s = 0; y += px * inter; }
            p.X = x + s; p.Y = y;
            x += s + p.W;
        }
        return y + px * inter;
    }

    // Escribe la frase desde (x, y): lo fijo en el color tenue y los datos en blanco, subrayados. Devuelve dónde quedó la ruta
    Rect Frase(List<Palabra> ps, Letra l, double px, double x, double y, Brush fijo, Brush dato, bool raya, double desde, double inter)
    {
        Rect ruta = Rect.Empty;
        for (int i = 0; i < ps.Count; i++)
        {
            Palabra p = ps[i];
            double a = Sal((t - te - desde - i * 0.035) / Dur(0.6));
            double bY = y + p.Y + px;
            Sube(l, p.T, px, x + p.X, bY, p.Dato ? dato : fijo, a);
            if (!p.Dato) continue;
            ruta.Union(new Rect(x + p.X, bY - px, p.W, px * 1.3));
            if (!raya) continue;
            double x0 = x + p.X - (i > 0 && ps[i - 1].Dato && ps[i - 1].Y == p.Y ? px * 0.25 : 0), x1 = x + p.X + p.W;
            if (x0 < x) x0 = x;
            Rec(Colors.White, 1, new Rect(x0, bY + px * 0.13, (x1 - x0) * Vai((a - 0.72) / 0.28), px * 0.062), 0);
        }
        return ruta;
    }

    // ---- 2. La carpeta
    const double KX = W / 2, KY = 428, KK = 1.24;               // dónde está la carpeta aquí…
    const double LX = 838, LY = 586, LK = 1.2;                  // …y mientras se instala

    void PintarCarpeta()
    {
        double s = t - te;
        Rec(COLORES[color], 1, new Rect(0, 0, W, H), 0);
        double llega = Quieto ? 1 : 1 - Math.Exp(-7 * s) * Math.Cos(9 * s);
        double niega = impide != null && !Quieto ? 13 * Math.Exp(-5 * Math.Max(0, s - 1.6)) * Math.Sin(34 * Math.Max(0, s - 1.6)) : 0;
        LaCarpeta(KX + niega, KY + (1 - llega) * 260, KK, impide != null ? 0 : 1 - 0.35 * Encima("instalar"), Aplasta(s), () => Abanico(s, -480), Colors.White, true);
        double b = Sal((s - 0.7) / Dur(0.5));
        string ruta = clash.Recortar(Carpeta, 27, W - 2 * M);
        double an = clash.Ancho(ruta, 27), x = KX - an / 2;
        Sube(clash, ruta, 27, x, 492, B(Colors.White), b);
        Rec(Colors.White, 0.35 + 0.65 * Encima("ruta"), new Rect(x, 501, an * b, 2), 1);
        if (b > 0.5) Zona("ruta", new Rect(x - 10, 462, an + 20, 46), () => OtraCarpeta(Rect.Empty));
        bool aqui = Actual != null && Inst.Igual(Actual, Carpeta);
        string que = aqui ? "Actualizar" : Actual != null ? "Mudar" : "Instalar";
        double ab = clash.Ancho(que, 27) + 68 * 1.02;
        if (impide != null)
        {
            Texto(semi, impide, 18, KX - semi.Ancho(impide, 18) / 2, 545, B(MANGO, b));
            Redondo("volver", 0, KX - 62, 566, 56, Volver, b);
            Redondo("cambiar", 1, KX + 6, 566, 56, () => OtraCarpeta(Rect.Empty), b);
            return;
        }
        boton = Pastilla("instalar", que, KX - ab / 2, 532, 27, true, COLORES[color], Empezar, b);
        Redondo("volver", 0, boton.X - 68, 538, 56, Volver, b);
        Redondo("cambiar", 1, boton.Right + 12, 538, 56, () => OtraCarpeta(Rect.Empty), b);
    }

    // Un botón redondo con dibujo. 0: volver a los discos · 1: otra carpeta
    void Redondo(string id, int dibujo, double x, double y, double d, Action al, double a, bool sobreMango = false)
    {
        Color c = sobreMango ? TINTA : Colors.White;
        double e = Encima(id);
        dc.PushOpacity(a);
        dc.DrawEllipse(B(c, (sobreMango ? 0.1 : 0.18) + 0.13 * e), null, new Point(x + d / 2, y + d / 2), d / 2 + 2 * e, d / 2 + 2 * e);
        if (dibujo == 0)
        {
            var p = new Pen(B(c), 3.4) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
            double cx = x + d / 2 - 2 - 3 * e, cy = y + d / 2;
            dc.DrawLine(p, new Point(cx + 4, cy - 9), new Point(cx - 5, cy));
            dc.DrawLine(p, new Point(cx - 5, cy), new Point(cx + 4, cy + 9));
        }
        else
        {
            dc.PushTransform(new MatrixTransform(0.092, 0, 0, 0.092, x + d / 2, y + d / 2 + 10));
            Rec(c, 0.55, new Rect(-150, -224, 124, 80), 26);
            Rec(c, 0.55, new Rect(-150, -198, 300, 198), 30);
            dc.DrawGeometry(B(c), null, Hoja(300, 300 + 60 * e, 150 - 34 * e, 30));
            dc.Pop();
        }
        Foco(id, new Rect(x, y, d, d), d / 2, c);
        dc.Pop();
        if (a > 0.5) Zona(id, new Rect(x, y, d, d), al);
    }

    // ---- 3. Instalando: la mancha mango cruza la ventana, el número cambia de color al tocarla y todo llueve en la carpeta
    void PintarInstalando()
    {
        double s = t - te, u = Vai(s / Dur(0.65));
        Rec(COLORES[color], 1, new Rect(0, 0, W, H), 0);
        Rect m = Mez(boton, new Rect(0, 0, Math.Max(Avance / 100 * W, 12), H), u);
        double radio = Mez(boton.Height / 2, 0, u), entra = Sal((s - 0.35) / Dur(0.6));
        string n = ((int)Math.Floor(Avance)).ToString();
        Sube(cifras, n, 282, M - 15, 416, B(Colors.White), entra);
        manto = m; mantoR = radio; mantoTinta = TINTA;
        Rec(MANGO, 1, m, radio);
        dc.PushClip(new RectangleGeometry(m, radio, radio));
        Sube(cifras, n, 282, M - 15, 416, B(TINTA), entra);
        dc.Pop();
        LaCarpeta(Mez(KX, LX, u), Mez(KY, LY, u), Mez(KK, LK, u), 1, Rebote(), () => { Llueve(); Abanico(9, 0); }, Colors.White, true);
    }

    double Rebote() { double d = t - golpe; return Quieto || d < 0 ? 0 : 0.045 * Math.Exp(-9 * d) * Math.Cos(22 * d); }

    void Llueve()
    {
        foreach (Caida c in lluvia)
        {
            double u = Lim((t - c.T0) / 0.62);
            Cosa(c.Tipo, c.X * (1 - 0.35 * u), Mez(-LY / LK - 90, -150, u * u), c.Giro * (1 - u) * 3, c.Tipo < 4 ? 0.86 : 1, c.N);
        }
    }

    // ---- 4. Listo.
    void PintarListo()
    {
        const double PAUSA = 0.45;                                  // el 100 se queda un momento a la vista
        double s = t - te - PAUSA, asi = Math.Max(0, s);
        Rec(MANGO, 1, new Rect(0, 0, W, H), 0);
        double g = Quieto ? 1 : 1 - Math.Exp(-5 * asi) * Math.Cos(8.5 * asi);
        double salta = Quieto ? 0 : 0.09 * Math.Exp(-7 * asi) * Math.Sin(20 * asi);
        // «Abrir»: todo se guarda en la carpeta, se cierra, y el ícono salta sobre ella mientras el programa aparece
        const double SALTO = 0.62;
        double w = abriendo < 0 ? -1 : t - abriendo, hunde = w < 0 ? 0 : 420 * Vai(w / Dur(0.36)), cierra = w < 0 ? 0 : Sal((w - 0.16) / Dur(0.3));
        double f = w < 0.4 ? -1 : Quieto ? 0.5 : (w - 0.4) % SALTO / SALTO, cayo = w < 0.4 + SALTO ? w - 0.46 : f * SALTO;
        if (w >= 0.46 && !Quieto) salta = 0.05 * Math.Exp(-9 * cayo) * Math.Cos(22 * cayo);
        LaCarpeta(LX, LY, LK, 1 - cierra, salta, delegate
        {
            if (f >= 0)
            {
                double sale = w < 0.4 + SALTO / 2 ? -110 : -236;           // (el primer salto es desde adentro)
                Cosa(0, 0, sale - (w < 0.4 + SALTO / 2 ? 246 : 120) * 4 * f * (1 - f), 14 * Math.Sin(Math.PI * f) * (((int)((w - 0.4) / SALTO)) % 2 == 0 ? 1 : -1), 0.92, 0);
            }
            if (hunde >= 420) return;
            dc.PushClip(new RectangleGeometry(new Rect(-900, -900, 1800, 890)));       // (que no salga por debajo)
            dc.PushTransform(new TranslateTransform(0, hunde));
            Asoma(asi, g);
            dc.Pop(); dc.Pop();
        }, Colors.White, true);
        if (!Quieto && asi > 0 && asi < 2.4)
            for (int i = 0; i < 26; i++)                                    // y saltan las piezas
            {
                double v = 330 + (i * i * 61 + i * 173) % 720, ang = (-90 + ((i * i * 29 + i * 71) % 130 - 65)) * Math.PI / 180;
                double x = LX + Math.Cos(ang) * v * asi * 0.9, y = LY - 220 + Math.Sin(ang) * v * asi + 620 * asi * asi;
                if (y < H + 60) Cosa(4 + i % 4, x, y, (i % 2 == 0 ? 1 : -1) * 260 * asi + i * 31, 0.42 + (i % 3) * 0.1, i);
            }
        if (s < 0.4)
        {
            dc.PushClip(new RectangleGeometry(new Rect(0, 150, 640, 290)));
            Texto(cifras, "100", 282, M - 15, 416 - 320 * Vai(s / Dur(0.4)), B(TINTA));
            dc.Pop();
        }
        Sube(clash, "Listo.", 168, M - 10, 262, B(TINTA), Sal((s - 0.28) / Dur(0.7)));
        string[] c = cuenta.Split('\t');
        int cl = 0, co = 0;
        if (c.Length == 3) { int.TryParse(c[0], out cl); int.TryParse(c[1], out co); }
        double px = M;
        if (cl > 0) px = Contador(cl, cl == 1 ? "cliente" : "clientes", 1, px, s - 0.75);
        if (co > 0) Contador(co, co == 1 ? "comprobante" : "comprobantes", 2, px, s - 0.95);
        double b = Sal((s - 1.05) / Dur(0.5)) * (1 - Lim(w / 0.2));
        // solo si hay algo que saber: un aviso, o que quedó una copia afuera
        string nota = avisos.Count > 0 ? avisos[0] : quedan.Count > 0 ? "Los originales siguen en " + quedan[0] : "";
        if (nota.Length > 0) Texto(media, media.Recortar(nota, 14, 500), 14, M, 496, B(TINTA, 0.75 * b));
        Rect q = Pastilla("abrir", "Abrir", M, 526, 27, true, MANGO, () => { if (abriendo < 0) { abriendo = t; foco = null; Arrancar(Path.Combine(Carpeta, Inst.EXE)); } }, b);
        Redondo("ver", 1, q.Right + 12, 532, 56, () => Abrir(Carpeta), b, true);
    }

    // Lo que asoma al terminar: las cosas de adentro y el comprobante, que sale
    void Asoma(double asi, double g)
    {
        Abanico(9, 0);
        if (asi <= 0 || recibo == null) return;
        double an = 246, al = an * recibo.Height / recibo.Width;
        dc.PushTransform(new MatrixTransform(Matrix.Identity.Girado(4.5 * g, 1, 4, Mez(-90, -262, g))));
        for (int i = 7; i > 0; i--) Rec(TINTA, 0.026, new Rect(-an / 2 - i * 2, -al / 2 - i * 2 + 7, an + i * 4, al + i * 4), 5 + i * 2);
        dc.DrawImage(A(recibo, an * LK), new Rect(-an / 2, -al / 2, an, al));
        dc.Pop();
    }

    // Una ficha que sube contando: los clientes en un día de la agenda, los comprobantes en una hoja
    double Contador(int total, string que, int tipo, double x, double s)
    {
        double a = Quieto ? 1 : Lim(s / 0.5), g = Quieto ? 1 : s <= 0 ? 0 : 1 - Math.Exp(-7 * s) * Math.Cos(10 * s);
        string n = ((int)Math.Round(total * Sal(s / Dur(1.1)))).ToString();
        double an = Math.Max(semi.Ancho(que, 14) + 36, Math.Max(112, clash.Ancho(total.ToString(), 58) + 44));
        if (a > 0)
        {
            dc.PushOpacity(a);
            dc.PushTransform(new MatrixTransform(Matrix.Identity.Girado(tipo == 1 ? -3 * (1 - g) : 3 * (1 - g), 0.7 + 0.3 * g, x + an / 2, 366 + 40 * (1 - g))));
            Rec(tipo == 1 ? ROSA : Colors.White, 1, new Rect(-an / 2, -56, an, 112), 20);
            Texto(clash, n, 58, -clash.Ancho(n, 58) / 2, 8, B(tipo == 1 ? Colors.White : TINTA));
            Texto(semi, que, 14, -semi.Ancho(que, 14) / 2, 36, B(tipo == 1 ? Colors.White : TINTA));
            dc.Pop(); dc.Pop();
        }
        return x + an + 12;
    }

    // ---- No se pudo
    void PintarError()
    {
        double s = t - te;
        Rec(COLORES[color], 1, new Rect(0, 0, W, H), 0);
        double queda = Avance / 100 * W * (1 - Vai(s / Dur(0.5)));              // la mancha se devuelve
        if (queda > 1) { manto = new Rect(0, 0, queda, H); mantoR = 0; mantoTinta = TINTA; Rec(MANGO, 1, manto, 0); }
        // lo de adentro sale volando y la carpeta se cierra diciendo que no
        double no = Quieto ? 0 : 15 * Math.Exp(-4 * Math.Max(0, s - 0.35)) * Math.Sin(30 * Math.Max(0, s - 0.35));
        LaCarpeta(LX + no, LY, LK, 1 - Sal((s - 0.15) / Dur(0.45)), 0, delegate
        {
            if (Quieto || s > 0.9) return;
            for (int i = 0; i < 4; i++)
                Cosa(i, ASOMA[i, 0] * (1 + 1.3 * s), ASOMA[i, 1] - 860 * s, ASOMA[i, 2] + (i < 2 ? -190 : 190) * s, 1, i);
        }, Colors.White, true);
        Sube(clash, "No se", 116, M - 7, 226, B(Colors.White), Sal((s - 0.3) / Dur(0.6)));
        Sube(clash, "pudo.", 116, M - 7, 336, B(Colors.White), Sal((s - 0.38) / Dur(0.6)));
        var ps = new List<Palabra>();
        Decir(ps, mensaje, false);
        double px = 21;
        while (Repartir(ps, semi, px, 510, 1.4) > 118 && px > 12) px -= 1;
        Frase(ps, semi, px, M, 372, B(Colors.White), B(Colors.White), false, 0.55, 1.4);
        double b = Sal((s - 0.8) / Dur(0.5));
        Pastilla("otro", "Otro disco", M, 526, 27, true, COLORES[color], Volver, b);
    }

    void PintarFlecha(Point p)
    {
        double e = 1 - 0.14 * Pulsado;
        if (Pulsado > 0) dc.DrawEllipse(B(TINTA, 0.16 * Pulsado), null, p, 26 * Pulsado, 26 * Pulsado);
        dc.PushTransform(new TranslateTransform(p.X, p.Y));
        dc.PushTransform(new ScaleTransform(1.25 * e, 1.25 * e));
        dc.DrawGeometry(Brushes.White, new Pen(B(TINTA), 1.5) { LineJoin = PenLineJoin.Round }, Geometry.Parse("M0,0 L0,19 L4.6,15 L7.6,21.6 L11,20 L8.1,13.7 L14,13.4 Z"));
        dc.Pop(); dc.Pop();
    }

    // ================= Mouse y teclado =================
    public Zona En(Point p) { for (int i = Zonas.Count - 1; i >= 0; i--) if (Zonas[i].R.Contains(p)) return Zonas[i]; return null; }
    public void Raton(Point p) { raton = p; conTeclado = false; Despertar(0.05); }

    Point Punto(MouseEventArgs e) { Point p = e.GetPosition(this); return new Point(p.X * W / ActualWidth, p.Y * H / ActualHeight); }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        Raton(Punto(e));
        Cursor = En(raton) != null ? Cursors.Hand : Cursors.Arrow;
    }

    protected override void OnMouseLeave(MouseEventArgs e) { raton = new Point(-1, -1); Despertar(0.05); }

    Zona apretada;
    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        Raton(Punto(e));
        apretada = En(raton);
        if (apretada == null) { Window v = Window.GetWindow(this); if (v != null) v.DragMove(); }
        else CaptureMouse();
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        ReleaseMouseCapture();
        Zona z = En(Punto(e)), a = apretada;
        apretada = null;
        if (z != null && a != null && z.Id == a.Id) z.Al();
    }

    public void Tecla(Key k, bool atras)
    {
        Despertar(0.1);
        if (k == Key.Escape)
        {
            if (Esc == Escena.Carpeta || Esc == Escena.Error) Volver();
            else if (Esc != Escena.Instalando) Cerrar();
            return;
        }
        if (telon >= 0 || Zonas.Count == 0) return;
        if (k == Key.Left || k == Key.Up) { k = Key.Tab; atras = true; }
        else if (k == Key.Right || k == Key.Down) { k = Key.Tab; atras = false; }
        int i = Zonas.FindIndex(z => z.Id == foco);
        if (k == Key.Tab)
        {
            conTeclado = true;
            i = i < 0 ? (atras ? Zonas.Count - 1 : 0) : (i + (atras ? -1 : 1) + Zonas.Count) % Zonas.Count;
            foco = Zonas[i].Id;
        }
        else if (k == Key.Enter || k == Key.Space)
        {
            Zona z = i >= 0 ? Zonas[i] : Zonas.Find(x => x.Id == "instalar" || x.Id == "abrir" || x.Id == "otro");
            if (z != null) z.Al();
        }
    }

    public Point Centro(string id) { Zona z = Zonas.Find(x => x.Id == id); return z == null ? new Point(-1, -1) : new Point(z.R.X + z.R.Width * 0.5, z.R.Y + z.R.Height * 0.55); }
}

// ---------------------------------------------------------------------------------------------------------- la ventana
class Ventana : Window
{
    readonly Lienzo l = new Lienzo();
    readonly Stopwatch reloj = Stopwatch.StartNew();
    readonly Paquete paquete;
    public int Codigo;

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int atributo, ref int valor, int tam);

    public Ventana(Paquete p, string carpeta)
    {
        paquete = p;
        Title = "Instalar Comprobantes";
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.CanMinimize;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = Brushes.White;
        UseLayoutRounding = true;
        double k = Math.Min(1.15, Math.Min(SystemParameters.WorkArea.Width * 0.94 / Lienzo.W, SystemParameters.WorkArea.Height * 0.9 / Lienzo.H));
        Width = Lienzo.W * k;
        Height = Lienzo.H * k;
        Content = l;
        try { Icon = BitmapFrame.Create(Assembly.GetExecutingAssembly().GetManifestResourceStream("icono.png"), BitmapCreateOptions.None, BitmapCacheOption.OnLoad); } catch { }
        l.Quieto = !SystemParameters.ClientAreaAnimation;
        l.Discos = LeerDiscos();
        l.Actual = Inst.CarpetaActual;
        if (l.Actual != null && Inst.Igual(l.Actual, Inst.CarpetaVieja) && !Inst.TieneDatos(Path.Combine(l.Actual, "DATOS"))) l.Actual = null;   // (la 2 estaba escondida en AppData: hay que elegir)
        l.HayQueMudar = Inst.HayQueMudar;
        l.Impedimento = c => Inst.Impedimento(c, Instalacion.HacenFalta(paquete, c));
        l.ElegirCarpeta = c => Elegir.Carpeta(new WindowInteropHelper(this).Handle, c);
        l.Instalar = Instalar;
        l.Abrir = q => Inst.Abrir(q);
        l.Arrancar = Arrancar;
        l.Cerrar = Close;
        l.Minimizar = () => WindowState = WindowState.Minimized;
        if (carpeta != null) l.Ir(carpeta);
        CompositionTarget.Rendering += delegate { if (l.Mover(reloj.Elapsed.TotalSeconds)) l.InvalidateVisual(); };
        PreviewKeyDown += (s, e) => { l.Tecla(e.Key, (Keyboard.Modifiers & ModifierKeys.Shift) != 0); e.Handled = e.Key != Key.System; };
        Loaded += delegate { l.Focus(); Activate(); };
        Closing += (s, e) => { if (l.Esc == Escena.Instalando) e.Cancel = true; };
        // un disco que se conecta o se quita con la ventana abierta (se lee en otro hilo: uno dormido puede tardar)
        int leyendo = 0;
        var cada = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1.5) };
        cada.Tick += delegate
        {
            if (l.Esc != Escena.Discos || Interlocked.Exchange(ref leyendo, 1) == 1) return;
            ThreadPool.QueueUserWorkItem(delegate { try { l.PonerDiscos(LeerDiscos()); } catch { } finally { Interlocked.Exchange(ref leyendo, 0); } });
        };
        cada.Start();
    }

    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

    // Abre el programa y se queda, con su ícono saltando, hasta que ya se ve
    void Arrancar(string exe)
    {
        Process p = Inst.Abrir(exe);
        if (p == null) { Close(); return; }
        Stopwatch lleva = Stopwatch.StartNew();
        var mira = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(100) };
        mira.Tick += delegate
        {
            IntPtr h = IntPtr.Zero;
            bool acabo;
            try { p.Refresh(); acabo = p.HasExited; if (!acabo) h = p.MainWindowHandle; } catch { acabo = true; }
            double s = lleva.Elapsed.TotalSeconds;
            if (s < 1 || h == IntPtr.Zero && !acabo && s < 25) return;
            mira.Stop();
            if (h != IntPtr.Zero) SetForegroundWindow(h);
            Close();
        };
        mira.Start();
    }

    protected override void OnSourceInitialized(EventArgs e)
    {
        base.OnSourceInitialized(e);
        try { int redondo = 2; DwmSetWindowAttribute(new WindowInteropHelper(this).Handle, 33, ref redondo, 4); } catch { }   // Windows 11
    }

    List<Disco> LeerDiscos()
    {
        var ds = new List<Disco>();
        long falta = Instalacion.HacenFalta(paquete, null);
        foreach (DriveInfo d in DriveInfo.GetDrives())
        {
            try
            {
                if ((d.DriveType != DriveType.Fixed && d.DriveType != DriveType.Removable) || !d.IsReady || d.TotalSize < (1L << 30)) continue;
                string n = d.VolumeLabel;
                if (string.IsNullOrEmpty(n)) n = d.DriveType == DriveType.Removable ? "Memoria USB" : "Disco local";
                ds.Add(new Disco { Raiz = d.Name, Nombre = n, Libre = d.AvailableFreeSpace, Total = d.TotalSize,
                                   No = d.AvailableFreeSpace < falta ? "No cabe" : null });
            }
            catch { }
        }
        if (ds.Count > 5) ds.RemoveRange(5, ds.Count - 5);       // los demás, en «otra carpeta»
        return ds;
    }

    void Instalar(string carpeta)
    {
        var ins = new Instalacion(paquete, carpeta);
        ins.Evento = (a, b) => { if (a == "FALLO") Codigo = 1; else if (a == "FIN") Codigo = 0; l.Encolar(a, b); };
        ins.Fraccion = l.PonerFraccion;
        var hilo = new Thread(() => { Thread.Sleep(700); ins.Ejecutar(); });      // (la mancha termina de abrirse)
        hilo.SetApartmentState(ApartmentState.STA);
        hilo.IsBackground = true;
        hilo.Start();
    }
}

// La ventana moderna de Windows para elegir una carpeta (la de WinForms es un árbol diminuto)
static class Elegir
{
    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class Dialogo { }

    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IFileDialog
    {
        [PreserveSig] int Show(IntPtr padre);
        void SetFileTypes(uint n, IntPtr t);
        void SetFileTypeIndex(uint i);
        void GetFileTypeIndex(out uint i);
        void Advise(IntPtr e, out uint c);
        void Unadvise(uint c);
        void SetOptions(uint o);
        void GetOptions(out uint o);
        void SetDefaultFolder(IShellItem i);
        void SetFolder(IShellItem i);
        void GetFolder(out IShellItem i);
        void GetCurrentSelection(out IShellItem i);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string n);
        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string n);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string t);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string t);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string t);
        void GetResult(out IShellItem i);
    }

    [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellItem
    {
        void BindToHandler(IntPtr b, ref Guid h, ref Guid r, out IntPtr o);
        void GetParent(out IShellItem i);
        void GetDisplayName(uint tipo, [MarshalAs(UnmanagedType.LPWStr)] out string n);
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHCreateItemFromParsingName(string ruta, IntPtr b, [MarshalAs(UnmanagedType.LPStruct)] Guid r, out IShellItem i);

    public static string Carpeta(IntPtr padre, string empezar)
    {
        try
        {
            var d = (IFileDialog)new Dialogo();
            d.SetOptions(0x20 | 0x40 | 0x8);                    // carpetas, del sistema de archivos, sin cambiar la carpeta actual
            d.SetTitle("¿Dónde se queda Comprobantes?");
            d.SetOkButtonLabel("Usar esta carpeta");
            string c = empezar;
            while (!string.IsNullOrEmpty(c) && !Directory.Exists(c)) c = Path.GetDirectoryName(c);
            if (!string.IsNullOrEmpty(c))
            {
                try { IShellItem i; SHCreateItemFromParsingName(c, IntPtr.Zero, typeof(IShellItem).GUID, out i); d.SetFolder(i); } catch { }
            }
            if (d.Show(padre) != 0) return null;
            IShellItem r; string ruta;
            d.GetResult(out r);
            r.GetDisplayName(0x80058000, out ruta);
            return ruta;
        }
        catch { return null; }
    }
}

// ---------------------------------------------------------------------------------------------------------- demostración
// Dibuja una instalación simulada cuadro por cuadro, sin abrir la ventana ni instalar nada
static class Demo
{
    public static int Hacer(string carpeta, string cual)
    {
        Directory.CreateDirectory(carpeta);
        const long G = 1L << 30;
        var l = new Lienzo();
        l.Discos.Add(new Disco { Raiz = "C:\\", Nombre = "Disco local", Libre = 352 * G, Total = 953 * G });
        l.Discos.Add(new Disco { Raiz = "D:\\", Nombre = "Trabajos", Libre = 549 * G, Total = 931 * G });
        l.Discos.Add(new Disco { Raiz = "E:\\", Nombre = "Cinema", Libre = 88 * G, Total = 465 * G });
        if (cual == "mudar" || cual == "actualizar") l.Actual = @"D:\" + Inst.NOMBRE;
        l.HayQueMudar = c => cual == "mudar" || cual == "error";
        string elegido = cual == "actualizar" ? "disco1" : "disco2";
        double T = 0, instala = -1;
        l.Instalar = c => instala = T;
        bool usb = cual != "nuevo";
        l.Measure(new Size(Lienzo.W, Lienzo.H));
        l.Arrange(new Rect(0, 0, Lienzo.W, Lienzo.H));
        // el puntero: (cuándo llega, a qué, si hace clic)
        var guion = new List<Tuple<double, string, bool>> {
            Tuple.Create(2.3, elegido == "disco2" ? "disco0" : "otra", false), Tuple.Create(3.5, elegido, true), Tuple.Create(6.6, "instalar", true) };
        if (cual != "error") guion.Add(Tuple.Create(16.4, "abrir", true));
        var pos = new Point(900, 700);
        int hechos = 0;
        double fin = cual == "error" ? 14 : 19.2, clic = -9;
        Point de = pos; double tDe = 1.4;
        int dejar = 0;
        for (int f = 0; f / 30.0 < fin; f++)
        {
            T = f / 30.0;
            if (!usb && T > 1.9)
            {
                usb = true;
                var ds = new List<Disco>(l.Discos);
                ds.Add(new Disco { Raiz = "F:\\", Nombre = "Memoria USB", Libre = 41 * G, Total = 119 * G });
                l.PonerDiscos(ds);
            }
            if (hechos < guion.Count && (guion[hechos].Item2 != "abrir" || T > 14.6))
            {
                Tuple<double, string, bool> g = guion[hechos];
                if (g.Item2 == "abrir" && tDe < 14.6) { de = pos; tDe = 14.6; }
                Point a = l.Centro(g.Item2);
                double u = Math.Max(0, Math.Min(1, (T - tDe) / Math.Max(0.1, g.Item1 - 0.15 - tDe)));
                u = u * u * (3 - 2 * u);
                if (a.X >= 0) pos = new Point(de.X + (a.X - de.X) * u, de.Y + (a.Y - de.Y) * u);
                l.Raton(pos);
                if (T >= g.Item1)
                {
                    if (g.Item3) { Zona z = l.En(pos); if (z != null) z.Al(); clic = T; }
                    hechos++; de = pos; tDe = Math.Max(T + 0.1, g.Item1 + (g.Item3 ? 1.6 : 0.2));
                }
            }
            else if (T > clic + 0.8) { pos = new Point(pos.X, pos.Y + 14); l.Raton(pos); }
            l.Flecha = pos;
            l.Pulsado = Math.Max(0, 1 - Math.Abs(T - clic) / 0.22);
            if (instala >= 0)
            {
                double s = T - instala;
                if (s > 0.7) l.Encolar("PASO", "1");
                double real = Math.Max(0, Math.Min(1, (s - 0.9) / 3.6));
                l.PonerFraccion(real * real * (3 - 2 * real));
                if (cual == "error" && s > 3) { l.Encolar("FALLO", "El disco se desconectó. Conéctalo y prueba otra vez."); instala = -1; l.PonerFraccion(-1); }
                if (s > 4.6) l.Encolar("PASO", "2");
                if (s > 5.5) { l.Encolar("PASO", "3"); if (cual == "mudar" && s < 5.54) l.Encolar("CUENTA", "62\t10\t2"); }
                if (s > 6.1) l.Encolar("FIN", "");
            }
            l.Mover(T);
            l.InvalidateVisual();
            l.UpdateLayout();
            var bmp = new RenderTargetBitmap(1620, 960, 144, 144, PixelFormats.Pbgra32);
            bmp.Render(l);
            var cod = new JpegBitmapEncoder { QualityLevel = 93 };
            cod.Frames.Add(BitmapFrame.Create(bmp));
            using (var fs = File.Create(Path.Combine(carpeta, f.ToString("0000") + ".jpg"))) cod.Save(fs);
            if (++dejar % 60 == 0) GC.Collect();
        }
        return 0;
    }
}

// ---------------------------------------------------------------------------------------------------------- inicio
static class Programa
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string clase, string titulo);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int como);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

    static int Correr(string[] args)
    {
        bool desinstalar = false, silencioso = false;
        string carpeta = null, cuadros = null, demo = "nuevo";
        foreach (string a0 in args)
        {
            string a = a0.Trim(), al = a.ToLowerInvariant();
            if (al == "/desinstalar") desinstalar = true;
            else if (al == "/silencioso") silencioso = true;
            else if (al.StartsWith("/carpeta=")) carpeta = a.Substring(9).Trim('"');
            else if (al.StartsWith("/cuadros=")) cuadros = a.Substring(9).Trim('"');
            else if (al.StartsWith("/demo=")) demo = al.Substring(6);
            else if (al.StartsWith("/prueba=")) Inst.ModoPrueba(a.Substring(8).Trim('"'));
        }
        if (cuadros != null) { new Application(); return Demo.Hacer(cuadros, demo); }
        if (desinstalar) return Instalacion.Desinstalar(silencioso);

        bool primero;
        using (new Mutex(true, "ComprobantesCinemaProductions.Instalador", out primero))
        {
            if (!primero)                                           // ya hay un instalador abierto: ese al frente
            {
                IntPtr otra = silencioso ? IntPtr.Zero : FindWindow(null, "Instalar Comprobantes");
                if (otra != IntPtr.Zero) { ShowWindow(otra, 9); SetForegroundWindow(otra); }
                return silencioso ? 3 : 0;
            }
            Paquete paquete = Paquete.Abrir(Assembly.GetExecutingAssembly().Location);
            if (paquete == null)
            {
                if (!silencioso) MessageBox.Show("Este instalador está incompleto. Descárgalo otra vez.", "Instalar Comprobantes", MessageBoxButton.OK, MessageBoxImage.Error);
                return 1;
            }
            string actual = Inst.CarpetaActual;
            if (actual != null && Inst.NumeroVersion(Inst.VersionInstalada) > Inst.NumeroVersion(VersionApp.V))
            {
                if (!silencioso) Inst.Abrir(Path.Combine(actual, Inst.EXE));      // ya tiene una versión más nueva: se abre
                return 0;
            }
            if (silencioso)
            {
                if (carpeta == null) carpeta = actual;
                if (carpeta == null) { Console.Error.WriteLine("Falta /carpeta=<ruta>"); return 2; }
                var ins = new Instalacion(paquete, Inst.Destino(carpeta));
                ins.Evento = (t, s) => { if (t == "FALLO") Console.Error.WriteLine(s); };
                return ins.Ejecutar() ? 0 : 1;
            }
            var app = new Application();
            var v = new Ventana(paquete, carpeta);
            app.Run(v);
            return v.Codigo;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try { return Correr(args); }
        catch (Exception ex)                       // nunca cerrarse sin decir nada
        {
            if (Array.IndexOf(args, "/silencioso") >= 0) Console.Error.WriteLine(ex);
            else MessageBox.Show("El instalador no pudo seguir. No se cambió nada de lo que tenías.\n\n" + ex.Message, "Instalar Comprobantes",
                                 MessageBoxButton.OK, MessageBoxImage.Error);
            return 1;
        }
    }
}
