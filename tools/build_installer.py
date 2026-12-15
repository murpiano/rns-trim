"""Build a self-contained Windows installer from the local desktop runtime.

Run the compiler step on Windows after this script. The payload never includes
user measurements or workspace configuration.
"""
from pathlib import Path
import json
import shutil
import tempfile
import zipfile
import subprocess

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / 'dist' / 'desktop-win'
STAGE = Path(tempfile.gettempdir()) / 'rns-windows-installer-stage'
ARCHIVE = Path(tempfile.gettempdir()) / 'rns-windows-installer-payload.zip'

if not (RUNTIME / 'CalibrationRNS.exe').is_file():
    raise SystemExit('Не найдена основа Windows-сборки dist/desktop-win.')
if STAGE.exists():
    shutil.rmtree(STAGE)
shutil.copytree(RUNTIME, STAGE, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
application = STAGE / 'resources' / 'app'
# Recreate shell resources so local debug configuration cannot enter releases.
if application.exists():
    shutil.rmtree(application)
application.mkdir(parents=True)
for name in ('main.cjs', 'interface-zoom.cjs', 'gateway.cjs', 'package.json', 'backend.py', 'icon.png', 'icon.ico'):
    shutil.copy2(ROOT / 'desktop' / name, application / name)
(application / 'config.json').write_text(json.dumps({'bundledOnly': True}), encoding='utf-8')
project = STAGE / 'resources' / 'project'
if project.exists(): shutil.rmtree(project)
project.mkdir(parents=True, exist_ok=True)
for directory in ('web', 'calibration', 'vendor'):
    target = project / directory
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / directory, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
(project / 'dist').mkdir(exist_ok=True)
for name in ('geofactor.html', 'geodesic.html'):
    shutil.copy2(ROOT / 'dist' / name, project / 'dist' / name)
for name in ('requirements.txt', 'LICENSE'):
    shutil.copy2(ROOT / name, project / name)

# Brand the executable as well as window and shortcut icons.
subprocess.run([str(STAGE / 'resources/python/python.exe'),
    subprocess.check_output(['wslpath', '-w', str(ROOT / 'tools/set_windows_icon.py')], text=True).strip(),
    subprocess.check_output(['wslpath', '-w', str(STAGE / 'CalibrationRNS.exe')], text=True).strip(),
    subprocess.check_output(['wslpath', '-w', str(ROOT / 'desktop/icon.ico')], text=True).strip()], check=True)

with zipfile.ZipFile(ARCHIVE, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
    for file in sorted(STAGE.rglob('*')):
        if file.is_file():
            archive.write(file, file.relative_to(STAGE).as_posix())
print('Payload:', ARCHIVE, 'bytes:', ARCHIVE.stat().st_size)

# Compile with the compact application icon and installer-only artwork.
import subprocess
win = lambda path: subprocess.check_output(['wslpath', '-w', str(path)], text=True).strip()
compiler = '/mnt/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe'
subprocess.run([compiler, '/nologo', '/target:winexe',
    '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll',
    '/reference:System.IO.Compression.dll', '/reference:System.IO.Compression.FileSystem.dll',
    '/reference:Microsoft.CSharp.dll', '/win32icon:' + win(ROOT / 'desktop/icon.ico'),
    '/resource:' + win(ARCHIVE) + ',RnsPayload',
    '/resource:' + win(ROOT / 'resources/logo/rns-trim.png') + ',RnsArtwork',
    '/resource:' + win(ROOT / 'desktop/icon.ico') + ',RnsIcon',
    '/out:' + win(ROOT / 'dist/RNS-Trim-Setup.exe'), win(ROOT / 'desktop/installer.cs')], check=True)
