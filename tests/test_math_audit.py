"""Independent numerical controls and active-versus-historical model boundaries."""
import base64
import copy
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.geometry import Reference
from calibration.uncertainty import calculate
from calibration.coordinates import Coordinates
from calibration.live import sentence
from helper import opened

class MathAuditTests(unittest.TestCase):
    def test_active_model_is_shared_by_live_and_calculator_and_survives_switch(self):
        with TemporaryDirectory() as folder:
            app=opened(Path(folder));model=copy.deepcopy(app.model());first=app.active_rns_id()
            other=copy.deepcopy(model);other.update(delay1=5.5,delay2=9.8,speed=299.7)
            other['slave1']={'lat':61.2,'lon':29.1}
            second=app.api('/api/rns-systems/save',{'model':other})['id']
            app.api('/api/rns-systems/activate',{'id':second})
            edited=copy.deepcopy(app.model());edited['delay1']=5.6
            app.api('/api/model',{'model':edited})
            active=next(s for s in app.api('/api/rns-systems')['systems'] if s['active'])
            self.assertEqual(active['model'],app.model())
            app.capture.config={'model':app.model()};app.capture.state.update(running=True,ports={'gnss':'test'})
            app.capture.consume('gnss',sentence('GNGGA,120000,5430.000,N,02000.000,E,1,08,1.0,0,M,0,M,,'))
            point=Coordinates(edited).receiver({'lat':54.5,'lon':20},'gnss')
            expected=Reference(edited).calculate(point['lat'],point['lon'])
            self.assertEqual((app.capture.latest['ref1'],app.capture.latest['ref2']),expected)
            app.capture.state['running']=False
            app.api('/api/rns-systems/activate',{'id':second})
            self.assertEqual(app.model()['delay1'],5.6)
            app.api('/api/rns-systems/activate',{'id':first})
            app.api('/api/rns-systems/activate',{'id':second})
            self.assertEqual(app.model()['delay1'],5.6)
            self.assertEqual(app.model()['slave1'],other['slave1'])
            app.close()

    def test_sigma_matches_independent_central_difference_inverse(self):
        with TemporaryDirectory() as folder:
            app=opened(Path(folder));model=app.model();ref=Reference(model)
            for lat,lon in [(59.029,26.0545),(55.27,18.53),(58.5,21.2)]:
                columns=[]
                for bearing in [0,90]:
                    plus=ref.geodesic.Direct(lat,lon,bearing,.5);minus=ref.geodesic.Direct(lat,lon,bearing,-.5)
                    a=ref.calculate(plus['lat2'],plus['lon2']);b=ref.calculate(minus['lat2'],minus['lon2'])
                    columns.append([a[i]-b[i] for i in [0,1]])
                (a,c),(b,d)=columns;det=a*d-b*c
                expected=.1*math.sqrt(a*a+b*b+c*c+d*d)/abs(det)
                self.assertAlmostEqual(calculate(model,lat,lon)['rms'],expected,places=3)
            app.close()

    def test_mismatched_station_delays_never_apply_loaded_corrections(self):
        from calibration.grid_table import write
        with TemporaryDirectory() as folder:
            app=opened(Path(folder));w=app.workflow
            raw=write('Mismatch',5.5,9.8,[{'cell':'5930N02600E','lp1':1,'lp2':2}])
            app.api('/api/grid/import',{'content':base64.b64encode(raw.encode()).decode()})
            w.options({'apply':True,'position_source':'gnss'})
            result=w.correct({'lp1':1000,'lp2':1001,'gnss_lat':59.25,'gnss_lon':26.25},app.model())
            self.assertIn('не совпадают',result['correction_status'])
            self.assertIsNone(result['correction1'])
            app.close()

    def test_export_current_layer_preserves_untrusted_values_and_delays(self):
        from calibration.grid_table import write
        with TemporaryDirectory() as folder:
            app=opened(Path(folder));w=app.workflow
            content=write('Layer',5.5,9.8,[{'cell':'5930N02600E','lp1':1,'lp2':2}])
            app.api('/api/grid/import',{'content':base64.b64encode(content.encode()).decode()})
            draft=w.cell_preview('5900N02600E');w.cell_save(draft|{'lp1':3,'lp2':4,'reliable':False})
            exported=app.api('/api/grid/export',{'effective':True})
            app.api('/api/grid/import',{'content':base64.b64encode(exported['content'].encode()).decode()})
            self.assertEqual((w.table()['delay1'],w.table()['delay2']),(5.5,9.8))
            trusted=w.cell_preview('5930N02600E');untrusted=w.cell_preview('5900N02600E')
            self.assertTrue(trusted['reliable']);self.assertFalse(untrusted['reliable'])
            self.assertEqual(untrusted['values'],{'lp1':3,'lp2':4})
            app.close()
