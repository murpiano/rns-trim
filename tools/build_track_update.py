"""Build a guarded Windows update from the verified installed baseline and source."""
import hashlib
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parent.parent
def windows_env(name):
    value=subprocess.check_output(['powershell.exe','-NoProfile','-Command',f'[Console]::Write($env:{name})'],text=True).strip()
    return Path(subprocess.check_output(['wslpath','-u',value],text=True).strip())
installed=windows_env('LOCALAPPDATA')/'Programs/RnsCalibration'
stage=windows_env('TEMP')/'rns-trim-patch-build'
stage.mkdir(parents=True,exist_ok=True)
old_patch=ROOT/'artifacts/CalibrationRNS-Patch-Second-RNS.exe'
old_paths=('calibration/workflow.py','calibration/live.py','calibration/coordinates.py','calibration/server.py','calibration/processing.py','web/index.html','web/map.js','web/app.js','calibration/navworkspace.py','dist/geofactor.html','dist/geodesic.html','web/chart-base.js')
old_hashes={}
if old_patch.exists():
    old_local=stage/'previous-second-rns.exe';old_local.write_bytes(old_patch.read_bytes())
    script="""$a=[Reflection.Assembly]::LoadFile((Join-Path $env:TEMP 'rns-trim-patch-build\\previous-second-rns.exe')); for($i=0;$i -lt 12;$i++){ $s=$a.GetManifestResourceStream('File'+$i); if($s){$f=[IO.File]::Create((Join-Path $env:TEMP ('rns-trim-patch-build\\old'+$i)));$s.CopyTo($f);$f.Close();$s.Close()} }"""
    subprocess.run(['powershell.exe','-NoProfile','-Command',script],check=True)
    for i,path in enumerate(old_paths):
        item=stage/('old'+str(i))
        if item.exists():old_hashes[path]=hashlib.sha256(item.read_bytes()).hexdigest()
paths=[]
def digest(data):return hashlib.sha256(data).hexdigest()
for folder in ('web','calibration'):
    for source in sorted((ROOT/folder).rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts or source.suffix=='.pyc':continue
        relative=source.relative_to(ROOT).as_posix();current=installed/'resources/project'/relative
        if not current.exists() or digest(current.read_bytes())!=digest(source.read_bytes()):paths.append(('project/'+relative,source,current,relative))
for relative in ('dist/geofactor.html','dist/geodesic.html'):
    source=ROOT/relative;current=installed/'resources/project'/relative
    if not current.exists() or digest(current.read_bytes())!=digest(source.read_bytes()):paths.append(('project/'+relative,source,current,relative))
source=ROOT/'desktop/main.cjs';current=installed/'resources/app/main.cjs'
if digest(current.read_bytes())!=digest(source.read_bytes()):paths.append(('app/main.cjs',source,current,'desktop/main.cjs'))
manifest=[];resources=[]
for index,(target,source,current,gitpath) in enumerate(paths):
    data=source.read_bytes();hashes={digest(data),digest(current.read_bytes()) if current.exists() else 'missing'}
    for revision in ('HEAD','HEAD^'):
        previous=subprocess.run(['git','show',revision+':'+gitpath],cwd=ROOT,capture_output=True)
        if previous.returncode==0:hashes.add(digest(previous.stdout))
    if gitpath in old_hashes:hashes.add(old_hashes[gitpath])
    resource=stage/('file'+str(index));resource.write_bytes(data)
    resources.append((resource,'File'+str(index)));manifest.append(target+'|'+' '.join(sorted(hashes)))
manifest_file=stage/'manifest.txt';manifest_file.write_text('\n'.join(manifest)+'\n',encoding='utf8');resources.append((manifest_file,'Manifest'))
out=stage/'RNS-Trim-Patch-Tracks.exe'
def win(path):return subprocess.check_output(['wslpath','-w',str(path)],text=True).strip()
args=['/nologo','/target:winexe','/reference:System.Windows.Forms.dll','/out:'+win(out),win(ROOT/'desktop/track-update-patch.cs')]+['/resource:'+win(path)+','+name for path,name in resources]
rsp=stage/'compile.rsp';rsp.write_text('\n'.join('"'+arg.replace('"','\\"')+'"' for arg in args),encoding='utf-8-sig')
csc='/mnt/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe'
subprocess.run([csc,'@'+win(rsp)],check=True)
target=ROOT/'artifacts/RNS-Trim-Patch-Tracks.exe';target.parent.mkdir(exist_ok=True);target.write_bytes(out.read_bytes())
print('Patch:',target,'files:',len(paths),'bytes:',target.stat().st_size)
