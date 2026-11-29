using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

internal static class RadarPatchCore {
    const string Start = "/* radar-compact-patch:start */";
    const string End = "/* radar-compact-patch:end */";
    static string ReplaceOnce(string text, string oldValue, string newValue) {
        int at=text.IndexOf(oldValue,StringComparison.Ordinal);
        if(at<0 || text.IndexOf(oldValue,at+oldValue.Length,StringComparison.Ordinal)>=0)
            throw new InvalidOperationException("Версия приложения несовместима с этим патчем.");
        return text.Substring(0,at)+newValue+text.Substring(at+oldValue.Length);
    }
    static string ReplaceVersioned(string text, string updated, params string[] previous) {
        if(text.Contains(updated))return text;
        foreach(string oldValue in previous)if(text.Contains(oldValue))return ReplaceOnce(text,oldValue,updated);
        throw new InvalidOperationException("Версия интерфейса трека несовместима с этим патчем.");
    }
    public static void Apply(string root, string patch, string missingCheck, string oldRow, string newRow, string xlsStyles, string xlsRow, string mapOld, string mapPrevious, string mapNew, string keysOld, string keysNew, string radarOld, string radarNew) {
        string exe=Path.Combine(root,"CalibrationRNS.exe");
        string project=Path.Combine(root,"resources","project");
        string cssPath=Path.Combine(project,"web","style.css");
        string jsPath=Path.Combine(project,"web","app.js");
        string pyPath=Path.Combine(project,"calibration","processing.py");
        string mapPath=Path.Combine(project,"web","map.js");
        if(!File.Exists(exe)||!File.Exists(cssPath)||!File.Exists(jsPath)||!File.Exists(pyPath)||!File.Exists(mapPath))
            throw new InvalidOperationException("Установленное приложение не найдено. Сначала установите «Калибровка РНС».");
        if(!patch.StartsWith(Start)||!patch.EndsWith(End)||!missingCheck.Contains("# missing-receiver-patch:start"))throw new InvalidDataException("Патч повреждён.");
        string css=File.ReadAllText(cssPath,Encoding.UTF8),js=File.ReadAllText(jsPath,Encoding.UTF8),py=File.ReadAllText(pyPath,Encoding.UTF8),map=File.ReadAllText(mapPath,Encoding.UTF8);
        if(!css.Contains("#measurement-view .receiver-cloud")||!css.Contains("#measurement-view .radar"))throw new InvalidOperationException("Версия приложения несовместима с этим патчем.");
        int start=css.IndexOf(Start,StringComparison.Ordinal);
        if(start>=0){int end=css.IndexOf(End,start,StringComparison.Ordinal);if(end<0)throw new InvalidDataException("Неполный предыдущий патч.");css=css.Remove(start,end+End.Length-start);}
        css=css.TrimEnd()+"\r\n\r\n"+patch+"\r\n";
        if(!py.Contains("# missing-receiver-patch:start"))py=ReplaceOnce(py,"    by_time={}\n",missingCheck+"    by_time={}\n");
        if(!js.Contains("track-analysis-suspect-row"))js=ReplaceOnce(js,oldRow,newRow);
        if(!js.Contains("ss:ID=\"suspect-${id}\""))js=ReplaceOnce(js,"<Style ss:ID=\"mean\">",xlsStyles+"<Style ss:ID=\"mean\">");
        if(!js.Contains("style=(v,normal)=>flagged?")){
            int a=js.IndexOf("  const data=result.rows.map",StringComparison.Ordinal),b=a<0?-1:js.IndexOf("\n  const range=",a,StringComparison.Ordinal);
            if(a<0||b<0)throw new InvalidOperationException("Версия экспорта Excel несовместима с этим патчем.");
            js=js.Substring(0,a)+xlsRow+js.Substring(b);
        }
        // A later application already includes the track fixes plus a second receiver.
        // Replacing its track code with the older patch would remove those fields.
        if (!(map.Contains("rns2_lp1") && map.Contains("track-highlight") && map.Contains("suspect-")))
            map=ReplaceVersioned(map,mapNew,mapOld,mapPrevious);
        map=ReplaceVersioned(map,keysNew,keysOld,keysNew.Replace("event.key==='='", "event.key==='+'"));
        js=ReplaceVersioned(js,radarNew,radarOld);
        var files=new[]{cssPath,jsPath,pyPath,mapPath};var content=new[]{css,js,py,map};var backups=new List<string>();
        try{
            for(int i=0;i<files.Length;i++){
                string tmp=files[i]+".patch-"+Guid.NewGuid().ToString("N")+".tmp",backup=tmp+".bak";
                try{File.WriteAllText(tmp,content[i],new UTF8Encoding(false));File.Replace(tmp,files[i],backup);backups.Add(backup);}
                finally{if(File.Exists(tmp))File.Delete(tmp);}
            }
        }catch{
            for(int i=backups.Count-1;i>=0;i--)if(File.Exists(backups[i]))File.Replace(backups[i],files[i],null);
            throw;
        }finally{foreach(string backup in backups)if(File.Exists(backup))File.Delete(backup);}
    }
}
