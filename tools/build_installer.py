"""Build a self-contained Windows installer from the local desktop runtime.

Run the compiler step on Windows after this script. The payload never includes
user measurements or workspace configuration.
"""
from pathlib import Path
import json
import shutil
import tempfile
import zipfile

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
for name in ('main.cjs', 'interface-zoom.cjs', 'gateway.cjs', 'package.json', 'backend.py', 'icon.png', 'icon.ico'):
    shutil.copy2(ROOT / 'desktop' / name, application / name)
(application / 'config.json').write_text(json.dumps({'bundledOnly': True}), encoding='utf-8')
project = STAGE / 'resources' / 'project'
for directory in ('web', 'calibration', 'vendor'):
    target = project / directory
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / directory, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
(project / 'dist').mkdir(exist_ok=True)
for name in ('geofactor.html', 'geodesic.html'):
    shutil.copy2(ROOT / 'dist' / name, project / 'dist' / name)
shutil.copy2(ROOT / 'requirements.txt', project / 'requirements.txt')
with zipfile.ZipFile(ARCHIVE, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
    for file in sorted(STAGE.rglob('*')):
        if file.is_file():
            archive.write(file, file.relative_to(STAGE).as_posix())
print('Payload:', ARCHIVE, 'bytes:', ARCHIVE.stat().st_size)
