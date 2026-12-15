"""Assemble Windows x64 app from verified Electron/Python archives and wheels.
Downloads cache: /tmp/calibration-desktop-downloads. No user measurement files are copied.
"""
from pathlib import Path
import json,shutil,subprocess,zipfile,hashlib
ROOT=Path(__file__).resolve().parent.parent
CACHE=Path('/tmp/calibration-desktop-downloads');OUT=ROOT/'dist/desktop-win'
archive=CACHE/'electron-complete.zip'
expected=next(line.split()[0] for line in (CACHE/'SHASUMS256.txt').read_text().splitlines() if line.split()[-1].lstrip('*')=='electron-v45.2.3-win32-x64.zip')
if hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:raise SystemExit('Electron SHA-256 mismatch')
OUT.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(archive) as z:z.extractall(OUT)
exe=OUT/'CalibrationRNS.exe'
if exe.exists():exe.unlink()
(OUT/'electron.exe').rename(exe)
resources=OUT/'resources';application=resources/'app';application.mkdir(exist_ok=True)
for name in ('main.cjs','interface-zoom.cjs','gateway.cjs','package.json','backend.py','icon.png','icon.ico'):shutil.copy2(ROOT/'desktop'/name,application/name)
source=subprocess.check_output(['wslpath','-w',str(ROOT)],text=True).strip()
(application/'config.json').write_text(json.dumps({'sourceRoot':source},ensure_ascii=False),encoding='utf-8')
python=resources/'python';python.mkdir(exist_ok=True)
with zipfile.ZipFile(CACHE/'python.zip') as z:z.extractall(python)
site=python/'Lib/site-packages';site.mkdir(parents=True,exist_ok=True)
for wheel in (CACHE/'wheels').glob('*.whl'):
    with zipfile.ZipFile(wheel) as z:z.extractall(site)
(python/'python312._pth').write_text('python312.zip\n.\nLib/site-packages\nimport site\n')
project=resources/'project'
if project.exists(): shutil.rmtree(project)
project.mkdir(parents=True, exist_ok=True)
for directory in ('web','calibration','vendor'):
    shutil.copytree(ROOT/directory,project/directory,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
(project/'dist').mkdir(exist_ok=True);shutil.copy2(ROOT/'dist/geofactor.html',project/'dist/geofactor.html');shutil.copy2(ROOT/'dist/geodesic.html',project/'dist/geodesic.html')
for name in ('requirements.txt','LICENSE'):shutil.copy2(ROOT/name,project/name)
print('Windows app:',exe)
print('Development sources:',source)
print('Bundled fallback includes app + calculator + offline map; measurements stay in their existing storage.')

# Brand the executable as well as window and shortcut icons.
subprocess.run([str(OUT / 'resources/python/python.exe'),
    subprocess.check_output(['wslpath', '-w', str(ROOT / 'tools/set_windows_icon.py')], text=True).strip(),
    subprocess.check_output(['wslpath', '-w', str(OUT / 'CalibrationRNS.exe')], text=True).strip(),
    subprocess.check_output(['wslpath', '-w', str(ROOT / 'desktop/icon.ico')], text=True).strip()], check=True)
