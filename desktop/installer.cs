using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

internal static class Installer {
    static void Extract(string directory) {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("RnsPayload"))
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read)) {
            string root = Path.GetFullPath(directory).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
            foreach (var entry in zip.Entries) {
                string path = Path.GetFullPath(Path.Combine(root, entry.FullName.Replace('/', Path.DirectorySeparatorChar)));
                if (!path.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Недопустимый путь в установщике.");
                if (String.IsNullOrEmpty(entry.Name)) { Directory.CreateDirectory(path); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (var input = entry.Open()) using (var output = new FileStream(path, FileMode.Create, FileAccess.Write)) input.CopyTo(output);
            }
        }
    }
    static void Shortcut(string file, string exe) {
        Type type = Type.GetTypeFromProgID("WScript.Shell"); dynamic shell = Activator.CreateInstance(type);
        dynamic link = shell.CreateShortcut(file); link.TargetPath = exe; link.WorkingDirectory = Path.GetDirectoryName(exe);
        link.IconLocation = Path.Combine(Path.GetDirectoryName(exe), "resources", "app", "icon.ico"); link.Save();
    }
    static void Install(string destination, bool test) {
        if (!test && Process.GetProcessesByName("CalibrationRNS").Length > 0)
            throw new InvalidOperationException("Закройте приложение «RNS-Trim» перед установкой. Если идёт запись, сначала завершите её.");
        string parent = Path.GetDirectoryName(destination); Directory.CreateDirectory(parent);
        string stage = destination + ".new-" + Guid.NewGuid().ToString("N");
        string backup = destination + ".old-" + Guid.NewGuid().ToString("N");
        bool moved = false;
        try {
            Extract(stage);
            if (!File.Exists(Path.Combine(stage, "CalibrationRNS.exe"))) throw new InvalidDataException("Файлы приложения неполные.");
            if (Directory.Exists(destination)) { Directory.Move(destination, backup); moved = true; }
            try { Directory.Move(stage, destination); } catch { if (moved) Directory.Move(backup, destination); throw; }
            if (moved) try { Directory.Delete(backup, true); } catch { }
            if (!test) {
                string exe = Path.Combine(destination, "CalibrationRNS.exe");
                Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "RNS-Trim.lnk"), exe);
                string menu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "RNS-Trim");
                Directory.CreateDirectory(menu); Shortcut(Path.Combine(menu, "RNS-Trim.lnk"), exe);
            }
        } finally { if (Directory.Exists(stage)) try { Directory.Delete(stage, true); } catch { } }
    }
    static bool ConfirmInstall() {
        Application.EnableVisualStyles();
        using (var form = new Form()) {
            form.Text = "RNS-Trim"; form.ClientSize = new Size(620, 360);
            form.FormBorderStyle = FormBorderStyle.FixedDialog;
            form.MaximizeBox = false; form.MinimizeBox = false;
            form.StartPosition = FormStartPosition.CenterScreen;
            var assembly = Assembly.GetExecutingAssembly();
            using (var icon = assembly.GetManifestResourceStream("RnsIcon"))
                if (icon != null) form.Icon = new Icon(icon);
            var picture = new PictureBox { Dock = DockStyle.Left, Width = 280, SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.White };
            using (var image = assembly.GetManifestResourceStream("RnsArtwork"))
                if (image != null) picture.Image = new Bitmap(image);
            form.Controls.Add(picture);
            form.Controls.Add(new Label { Text = "RNS-Trim", Font = new Font("Segoe UI", 18, FontStyle.Bold), Location = new Point(304, 40), AutoSize = true });
            form.Controls.Add(new Label { Text = "Установить приложение для текущего пользователя?\n\nЗаписи и сценарии будут сохранены.", Location = new Point(304, 100), Size = new Size(290, 130) });
            var install = new Button { Text = "Установить", Location = new Point(304, 300), Size = new Size(130, 32), DialogResult = DialogResult.OK };
            var cancel = new Button { Text = "Отмена", Location = new Point(450, 300), Size = new Size(130, 32), DialogResult = DialogResult.Cancel };
            form.Controls.Add(install); form.Controls.Add(cancel);
            form.AcceptButton = install; form.CancelButton = cancel;
            return form.ShowDialog() == DialogResult.OK;
        }
    }
    [STAThread] static int Main(string[] args) {
        bool test = args.Length == 2 && args[0] == "--test-install";
        string destination = test ? Path.GetFullPath(args[1]) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "RnsCalibration");
        try {
            if (!test && !ConfirmInstall()) return 1;
            Install(destination, test);
            if (!test) MessageBox.Show("Установка завершена. Ярлык добавлен на рабочий стол и в меню «Пуск».", "RNS-Trim", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return 0;
        } catch (Exception error) {
            if (test) { try { File.WriteAllText(Path.Combine(Path.GetTempPath(), "rns-installer-test-error.txt"), error.ToString()); } catch { } }
            else MessageBox.Show("Не удалось установить приложение.\n\n" + error.Message, "RNS-Trim", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }
}
