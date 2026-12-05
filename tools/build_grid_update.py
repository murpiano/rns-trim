"""Build a hash-guarded patch against the installer retained in dist/."""
import argparse
import hashlib
import shutil
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--installer',type=Path,default=ROOT/'dist/RNS-Trim-Setup-Windows-x64.exe')
args=parser.parse_args()

def digest(data):return hashlib.sha256(data).hexdigest()
def win(path):return subprocess.check_output(['wslpath','-w',str(path)],text=True).strip()
def windows_path(name):
 value=subprocess.check_output(['powershell.exe','-NoProfile','-Command','$env:'+name],text=True).strip()
 return Path(subprocess.check_output(['wslpath','-u',value],text=True).strip())

stage=windows_path('TEMP')/'rns-grid-zoom-patch-build';stage.mkdir(parents=True,exist_ok=True)
baseline_hash=digest(args.installer.read_bytes())
local_installer=stage/'baseline-installer.exe';shutil.copy2(args.installer,local_installer)
payload=stage/'baseline.zip'
script=stage/'extract.ps1'
script.write_text("$ErrorActionPreference='Stop'\n$a=[Reflection.Assembly]::LoadFile('"+win(local_installer).replace("'","''")+"')\n$s=$a.GetManifestResourceStream('RnsPayload')\nif(-not $s){throw 'Installer payload missing'}\n$f=[IO.File]::Create('"+win(payload).replace("'","''")+"')\ntry{$s.CopyTo($f)}finally{$f.Dispose();$s.Dispose()}\n",encoding='utf-8-sig')
subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',win(script)],check=True)
paths=[]
for folder in ('web','calibration'):
 for source in sorted((ROOT/folder).rglob('*')):
  if source.is_file() and '__pycache__' not in source.parts and source.suffix!='.pyc':paths.append(('project/'+source.relative_to(ROOT).as_posix(),source))
for name in ('geofactor.html','geodesic.html'):paths.append(('project/dist/'+name,ROOT/'dist'/name))
for source in sorted((ROOT/'desktop').iterdir()):
 if source.is_file() and (source.suffix=='.cjs' or source.name in ('backend.py','package.json')):paths.append(('app/'+source.name,source))
manifest=[];resources=[]
with zipfile.ZipFile(payload) as baseline:
 known=set(baseline.namelist())
 for target,source in paths:
  key='resources/'+target;data=source.read_bytes();old=baseline.read(key) if key in known else None
  if old==data:continue
  index=len(resources);resource=stage/('file'+str(index));resource.write_bytes(data)
  hashes={digest(data),digest(old) if old is not None else 'missing'}
  manifest.append(target+'|'+' '.join(sorted(hashes)))
  resources.append((resource,'File'+str(index)))
if not manifest:raise SystemExit('No changes relative to the installer.')
manifest_file=stage/'manifest.txt';manifest_file.write_text('\n'.join(manifest)+'\n')
resources.append((manifest_file,'Manifest'))
out=stage/'RNS-Trim-Patch-Grid-Zoom.exe'
compiler=Path('/mnt/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')
options=['/nologo','/target:winexe','/reference:System.Windows.Forms.dll','/win32icon:'+win(ROOT/'desktop/icon.ico'),'/out:'+win(out),win(ROOT/'desktop/track-update-patch.cs')]
options+=['/resource:'+win(path)+','+name for path,name in resources]
rsp=stage/'compile.rsp';rsp.write_text('\n'.join('"'+value+'"' for value in options),encoding='utf-8-sig')
subprocess.run([str(compiler),'@'+win(rsp)],check=True)
assert digest(args.installer.read_bytes())==baseline_hash
output=ROOT/'dist'/out.name;output.write_bytes(out.read_bytes())
print('Baseline SHA256:',baseline_hash)
print('Changed files:',len(manifest))
print('Patch:',output,'bytes:',output.stat().st_size)
