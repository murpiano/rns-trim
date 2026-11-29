"""Check every application script, including map and workflow modules."""
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parent.parent
for script in sorted([*(root/'web').glob('*.js'),*(root/'geofactor').glob('*.js'),*(root/'desktop').glob('*.cjs')]):
    subprocess.run(['node','--check',str(script)],check=True)
print('Syntax: all application scripts passed.')
