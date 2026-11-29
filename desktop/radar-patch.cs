using System;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

internal static class RadarPatch {
    static string Resource(string name){using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name))using(var reader=new StreamReader(stream,Encoding.UTF8))return reader.ReadToEnd();}
    [STAThread] static int Main(string[] args) {
        bool test=args.Length==2&&args[0]=="--test-root";
        string root=test?Path.GetFullPath(args[1]):Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","RnsCalibration");
        try{
            RadarPatchCore.Apply(root,Resource("RadarStyles").Trim(),Resource("MissingCheck"),Resource("OldRow"),Resource("NewRow"),Resource("ExcelStyles"),Resource("ExcelRow"),Resource("MapOld"),Resource("MapPrevious"),Resource("MapNew"),Resource("KeysOld"),Resource("KeysNew"),Resource("RadarOld"),Resource("RadarNew"));
            if(!test)MessageBox.Show("Патч мишеней и подсветки установлен. Завершите запись и перезапустите приложение, чтобы применить изменения.","Калибровка РНС",MessageBoxButtons.OK,MessageBoxIcon.Information);
            return 0;
        }catch(Exception error){
            if(test)Console.Error.WriteLine(error);
            else MessageBox.Show("Не удалось установить патч.\n\n"+error.Message,"Калибровка РНС",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 2;
        }
    }
}
