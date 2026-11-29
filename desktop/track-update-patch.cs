using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;

internal static class TrackUpdatePatch {
    static byte[] Resource(string name) {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name)) {
            if (stream == null) throw new InvalidDataException("Патч повреждён: " + name);
            using (var memory = new MemoryStream()) { stream.CopyTo(memory); return memory.ToArray(); }
        }
    }
    static string Hash(byte[] bytes) {
        using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
    }
    [STAThread] static int Main(string[] args) {
        bool test = args.Length == 2 && args[0] == "--test-root";
        string root = test ? Path.GetFullPath(args[1]) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "RnsCalibration");
        try {
            if (!test && Process.GetProcessesByName("CalibrationRNS").Length > 0) throw new InvalidOperationException("Сначала завершите запись и закройте приложение.");
            if (!File.Exists(Path.Combine(root, "CalibrationRNS.exe"))) throw new FileNotFoundException("Установленное приложение не найдено.");
            string[] rows = Encoding.UTF8.GetString(Resource("Manifest")).Split(new[] {'\n'}, StringSplitOptions.RemoveEmptyEntries);
            var targets = new List<string>(); var payloads = new List<byte[]>(); var existed = new List<bool>();
            for (int i = 0; i < rows.Length; i++) {
                string[] fields = rows[i].Trim().Split('|');
                if (fields.Length != 2 || fields[0].Contains("..") || Path.IsPathRooted(fields[0])) throw new InvalidDataException("Патч повреждён.");
                string target = Path.Combine(root, "resources", fields[0].Replace('/', Path.DirectorySeparatorChar));
                bool present = File.Exists(target); string current = present ? Hash(File.ReadAllBytes(target)) : "missing";
                byte[] data = Resource("File" + i);
                if (Array.IndexOf(fields[1].Split(' '), current) < 0 && current != Hash(data)) throw new InvalidOperationException("Версия файла отличается от проверенной: " + fields[0] + ". Данные не изменены.");
                targets.Add(target); payloads.Add(data); existed.Add(present);
            }
            var backups = new List<string>();
            try {
                for (int i = 0; i < targets.Count; i++) {
                    string temporary = targets[i] + ".patch-" + Guid.NewGuid().ToString("N"); string backup = temporary + ".bak";
                    try {
                        Directory.CreateDirectory(Path.GetDirectoryName(targets[i])); File.WriteAllBytes(temporary, payloads[i]);
                        if (existed[i]) File.Replace(temporary, targets[i], backup); else File.Move(temporary, targets[i]);
                        backups.Add(backup);
                    } finally { if (File.Exists(temporary)) File.Delete(temporary); }
                }
            } catch {
                for (int i = backups.Count - 1; i >= 0; i--) {
                    if (existed[i] && File.Exists(backups[i])) File.Replace(backups[i], targets[i], null);
                    else if (!existed[i] && File.Exists(targets[i])) File.Delete(targets[i]);
                }
                throw;
            } finally { foreach (string backup in backups) if (File.Exists(backup)) File.Delete(backup); }
            if (!test) MessageBox.Show("Обновление установлено. Запустите приложение.", "RNS-Trim", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return 0;
        } catch (Exception error) {
            if (test) Console.Error.WriteLine(error); else MessageBox.Show("Не удалось установить обновление.\n\n" + error.Message, "RNS-Trim", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }
}
