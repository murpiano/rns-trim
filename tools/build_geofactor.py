"""Build a single offline HTML file; the calculator needs no Python at runtime."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from calibration.coordinates import Coordinates
from calibration.geometry import DEFAULT_MODEL

ROOT = Path(__file__).resolve().parent.parent
source = ROOT/'geofactor'
# The overview coast is converted once, never mixed with SK-42 overlays.
coast=json.loads((ROOT/'web/baltic.geojson').read_text())
coords=Coordinates(DEFAULT_MODEL)
def convert(value):
    if value and isinstance(value[0],(int,float)):
        p=coords.convert(value[1],value[0],inverse=True)
        return [round(p['lon'],7),round(p['lat'],7)]
    return [convert(v) for v in value]
for feature in coast['features']:
    feature['geometry']['coordinates']=convert(feature['geometry']['coordinates'])
coast['crs_note']='SK-42; converted offline from WGS84 via inverse EPSG:5044; overview only'
(source/'coast.js').write_text('window.GeoFactorCoast='+json.dumps(coast,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
(source/'world-coast.js').write_text('window.GeoFactorWorldCoast='+(source/'world-land-sk42.geojson').read_text()+';\n')
def build(template,target_name,scripts,styles):
    html=(source/template).read_text(encoding='utf-8')
    for href,path in [('../web/content-layout.css',ROOT/'web/content-layout.css'),('../web/style.css',ROOT/'web/style.css'),('../web/map-controls.css',ROOT/'web/map-controls.css'),('../web/preferences.css',ROOT/'web/preferences.css'),('../vendor/leaflet/leaflet.css',ROOT/'vendor/leaflet/leaflet.css'),*[(name,source/name) for name in styles]]:
        html=html.replace(f'<link rel="stylesheet" href="{href}">','<style>\n'+path.read_text(encoding='utf-8')+'\n</style>')
    for name in scripts:
        script=(source/name).read_text(encoding='utf-8').replace('</script','<\\/script')
        if name.startswith('vendor/'):
            script='/* GeographicLib 2.2.0\n'+(source/'vendor/LICENSE-GeographicLib.txt').read_text(encoding='utf-8')+'\n*/\n'+script
        if name=='../vendor/leaflet/leaflet.js':
            script='/* Leaflet license\n'+(ROOT/'vendor/leaflet/LICENSE').read_text()+'\n*/\n'+script
        html=html.replace(f'<script src="{name}"></script>','<script>\n'+script+'\n</script>')
    target=ROOT/'dist'/target_name;target.parent.mkdir(exist_ok=True);target.write_text(html,encoding='utf-8')
    print(f'Built {target.relative_to(ROOT)} ({target.stat().st_size:,} bytes)')

common=('../web/preferences.js','vendor/geographiclib-geodesic.min.js','math.js','../vendor/leaflet/leaflet.js','../web/chart-labels.js','../web/chart-base.js','world-coast.js','coast.js')
build('index.html','geofactor.html',(*common,'map.js','example.js','coordinate-input.js','app.js','../web/content-layout.js'),('style.css',))
build('geodesic.html','geodesic.html',(*common,'coordinate-input.js','geodesic-math.js','scenario-layer.js','geodesic.js','../web/content-layout.js'),('style.css','geodesic.css'))
