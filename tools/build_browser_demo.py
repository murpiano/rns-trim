"""Build the static, synthetic-only browser demonstration in dist/browser-demo."""
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calibration.server import Application
from calibration.demo import create
from calibration.emulator import _coord
from calibration.live import sentence


def export_data():
    with TemporaryDirectory(prefix='rns-browser-demo-') as folder:
        app = Application(Path(folder))
        try:
            work = create(app)
            app.open_work(work)
            paths = ['state', 'works', 'map-workspace', 'recordings', 'workflow',
                     'navigation', 'grid', 'grid/tables', 'grid/fit', 'rns-systems',
                     'processing/state', 'processing/sources', 'log/settings']
            data = {path: app.api('/api/' + path) for path in paths}
            data['grid/view'] = app.api('/api/grid/view', {'lat':57.05,'lon':11.60,'half':8,'map_coordinates':True})
            data['settings'] = app.works.client_settings(work)
            recording = data['recordings']['recordings'][0]['id']
            data['map-workspace']['paths'][0]['interval'] = 60
            for role, width in [('gnss', 9), ('rns', 5), ('rns2', 2)]:
                data['map-workspace']['paths'][0]['styles'][role]['width'] = width
            data['track'] = {datum: app.workflow.track_rows(recording, datum=datum)
                             for datum in ('sk42', 'wgs84')}
            data['analysis'] = {}
            for gnss in ('sk42', 'wgs84'):
                for rns in ('sk42', 'wgs84'):
                    data['analysis'][gnss + '/' + rns] = app.api(
                        '/api/processing/track-analysis', {'recording': recording,
                         'gnss_datum': gnss, 'rns_datum': rns})
            data['processing/rows'] = app.api('/api/processing/rows', {
                'items': [{'work': work, 'recording': recording, 'after': 0}]})
            route = data['map-workspace']['points']
            app.emulator.prepare({'route': route, 'speed_knots': 12.728,
                                  'time_scale': 50, 'gnss_datum': 'wgs84',
                                  'rns_datum': 'sk42', 'rns2_emulated': True,
                                  'start_time': '2026-01-01T09:00:00+00:00'})
            data['emulator'] = app.emulator.snapshot()
            frames = []
            for row in data['analysis']['sk42/sk42']['rows']:
                stamp = row['utc'][11:19].replace(':', '') + '.000'
                lat, ns = _coord(row['gnss_raw_lat'], True)
                lon, ew = _coord(row['gnss_raw_lon'], False)
                app.capture.consume('gnss', sentence(f'GNGGA,{stamp},{lat},{ns},{lon},{ew},1,10,0.9,5.0,M,0.0,M,,'))
                app.capture.consume('gnss', sentence(f'GNRMC,{stamp},A,{lat},{ns},{lon},{ew},{row["sog"]:.3f},{row["cog"]:.3f},010126,,,A'))
                lat, ns = _coord(row['receiver_lat'], True)
                lon, ew = _coord(row['receiver_lon'], False)
                line = sentence(f'MRRMA,A,{lat},{ns},{lon},{ew},{row["lp1"]:.6f},{row["lp2"]:.6f},{row["sog"]:.3f},{row["cog"]:.3f},,A')
                for role in ('rns2', 'rns'):
                    app.capture.consume(role, line)
                frame = app.capture.snapshot()
                for key in ('raw', 'cloud_samples'):
                    frame[key] = []
                frame['file'] = ''
                frame['demo'] = True
                for name in ('positions', 'rns2_positions', 'gnss_positions'):
                    frame[name] = frame[name][-1:]
                    getattr(app.capture, name).clear()
                frame['events'] = frame['events'][-4:]
                for role in ('rns', 'rns2'):
                    frame['rnp_positions'][role] = frame['rnp_positions'][role][-1:]
                    app.capture.rnp_positions[role].clear()
                frames.append(frame)
            data['frames'] = frames
            # No temporary paths or machine-specific locations enter the public bundle.
            data['log/settings'] = {'folder': '', 'name': '', 'effective_folder': 'Browser demo (temporary session)'}
            return data
        finally:
            app.close()


def build(output=ROOT / 'dist/browser-demo'):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / 'LICENSE', output / 'LICENSE')
    # Explicit public asset list, shared with the desktop gateway. Never copy data roots.
    source = (ROOT / 'desktop/gateway.cjs').read_text()
    assets = re.findall(r"'(/[^']*)':\['([^']+)'", source.split('function createGateway')[0])
    for url, relative in assets:
        target = output / ('index.html' if url == '/' else url.lstrip('/') + ('.html' if url in ('/calculator', '/geodesic') else ''))
        target.parent.mkdir(parents=True, exist_ok=True)
        if relative == 'web/processing.css':
            continue  # Retired stylesheet, no longer referenced by the application.
        content = (ROOT / relative).read_bytes()
        if target.suffix in ('.html', '.js', '.css'):
            text = content.decode()
            # Keep the application portable below /rns-trim/ on GitHub Pages.
            text = re.sub(r'''(["'])/(?!/)([^"']+)''', r'\1./\2', text)
            text = text.replace('./calculator?', './calculator.html?').replace('./geodesic?', './geodesic.html?')
            text = text.replace("'./calculator'", "'./calculator.html'").replace("'./geodesic'", "'./geodesic.html'")
            if url in ('/calculator', '/geodesic'):
                text = text.replace('<head>', '<head><script>if(parent!==window)window.fetch=(...args)=>parent.fetch(...args);</script>', 1)
            if url == '/':
                text = text.replace('<head>', '<head><script src="./geographiclib.js"></script><script src="./demo-math.js"></script><script src="./browser-demo.js"></script>')
                # index has attributes directly after <head> in the application.
                text = text.replace('<head><meta', '<head><script src="./geographiclib.js"></script><script src="./demo-math.js"></script><script src="./browser-demo.js"></script><meta') if 'browser-demo.js' not in text else text
            content = text.encode()
        target.write_bytes(content)
    shutil.copyfile(ROOT / 'geofactor/vendor/geographiclib-geodesic.min.js', output / 'geographiclib.js')
    shutil.copyfile(ROOT / 'geofactor/math.js', output / 'demo-math.js')
    shutil.copyfile(ROOT / 'web/browser-demo.js', output / 'browser-demo.js')
    (output / 'demo-data.json').write_text(json.dumps(export_data(), ensure_ascii=False, separators=(',', ':'), allow_nan=False))
    shutil.copytree(ROOT / 'vendor/leaflet/images', output / 'images', dirs_exist_ok=True)
    shutil.copyfile(ROOT / 'vendor/leaflet/LICENSE', output / 'LICENSE-Leaflet.txt')
    shutil.copyfile(ROOT / 'geofactor/vendor/LICENSE-GeographicLib.txt', output / 'LICENSE-GeographicLib.txt')
    for name in ('CHART-SOURCES.txt', 'CHART-LABELS-SOURCES.txt'):
        shutil.copyfile(ROOT / 'web' / name, output / name)
    (output / '.nojekyll').touch()
    print(f'Browser demo: {output}')


if __name__ == '__main__':
    build()
