using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
class SecondRnsPatch {
 static byte[] Resource(string name){using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name)){if(stream==null)throw new Exception("Патч повреждён: "+name);using(var mem=new MemoryStream()){stream.CopyTo(mem);return mem.ToArray();}}}
 static string Hash(byte[] bytes){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();}
 [STAThread] static int Main(string[] args){
  bool test=args.Length==2&&args[0]=="--test-root";
  string root=test?Path.GetFullPath(args[1]):Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","RnsCalibration");
  var backups=new List<string>();var targets=new List<string>();
  try{
   if(!test&&Process.GetProcessesByName("CalibrationRNS").Length>0)throw new Exception("Сначала завершите запись и закройте приложение «Калибровка РНС».");
   if(!File.Exists(Path.Combine(root,"CalibrationRNS.exe")))throw new Exception("Установленное приложение не найдено.");
   string project=Path.Combine(root,"resources","project");
   string[] paths={"calibration/workflow.py","calibration/live.py","calibration/coordinates.py","calibration/server.py","calibration/processing.py","web/index.html","web/map.js","web/app.js","calibration/navworkspace.py","dist/geofactor.html","dist/geodesic.html","web/chart-base.js"};
   string[] hashes=Encoding.UTF8.GetString(Resource("AllowedHashes")).Split('\n');
   var contents=new List<byte[]>();
   for(int i=0;i<paths.Length;i++){
    string file=Path.Combine(project,paths[i].Replace('/',Path.DirectorySeparatorChar));
    if(!File.Exists(file))throw new Exception("Не найден файл приложения: "+paths[i]);
    byte[] data=Resource("File"+i);string current=Hash(File.ReadAllBytes(file));
    if(Array.IndexOf(hashes[i].Trim().Split(' '),current)<0&&current!=Hash(data))throw new Exception("Версия файла отличается от проверенной: "+paths[i]+". Обновление отменено, данные не изменены.");
    targets.Add(file);contents.Add(data);
   }
   try{
    for(int i=0;i<targets.Count;i++){
     string tmp=targets[i]+".patch-"+Guid.NewGuid().ToString("N"),backup=tmp+".bak";
     try{File.WriteAllBytes(tmp,contents[i]);File.Replace(tmp,targets[i],backup);backups.Add(backup);}finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
   }catch{for(int i=backups.Count-1;i>=0;i--)if(File.Exists(backups[i]))File.Replace(backups[i],targets[i],null);throw;}
   finally{foreach(string backup in backups)if(File.Exists(backup))File.Delete(backup);}
   if(!test)MessageBox.Show("Патч установлен. Запустите приложение и настройте второй приёмник РНС.","Калибровка РНС",MessageBoxButtons.OK,MessageBoxIcon.Information);
   return 0;
  }catch(Exception e){if(test)Console.Error.WriteLine(e);else MessageBox.Show("Не удалось установить патч.\n\n"+e.Message,"Калибровка РНС",MessageBoxButtons.OK,MessageBoxIcon.Error);return 2;}
 }
}
