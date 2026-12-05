import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.grid_table import write
from helper import opened

class GridUpdateTests(unittest.TestCase):
    def test_imported_grid_is_visible_beyond_scenario_radius_and_view_window(self):
        with TemporaryDirectory() as folder:
            app=opened(Path(folder))
            rows=[{'cell':key,'lp1':i+1,'lp2':i+2,'reliable':i==0}
                  for i,key in enumerate(['6030N02700E','5430N01000E','6500N02200E'])]
            content=write('Baltic',10,10,rows)
            app.api('/api/grid/import',{'file':'baltic.xls','content':base64.b64encode(content.encode()).decode()})
            for lat,lon in [(60,27),(54,10)]:
                view=app.api('/api/grid/view',{'lat':lat,'lon':lon,'half':1})
                self.assertEqual({cell['cell'] for cell in view['cells']},{row['cell'] for row in rows})
                self.assertEqual(sum(cell['reliable'] for cell in view['cells']),1)
            app.close()

    def test_reload_same_filename_replaces_values_and_clears_old_manual_override(self):
        with TemporaryDirectory() as folder:
            app=opened(Path(folder));w=app.workflow
            def load(value,file='same.xls'):
                content=write('Test',10,10,[{'cell':'6030N02700E','lp1':value,'lp2':value+1}])
                return app.api('/api/grid/import',{'file':file,'content':base64.b64encode(content.encode()).decode()})
            first=load(1);key=first['active'];draft=w.cell_preview('6030N02700E')
            w.cell_save(draft|{'lp1':77,'lp2':88,'reliable':True})
            updated=load(3)
            self.assertTrue(updated['replaced']);self.assertEqual(updated['active'],key)
            self.assertEqual(len(updated['tables']),1)
            self.assertEqual(w.cell_preview('6030N02700E')['values'],{'lp1':3,'lp2':4})
            other=load(9,'other.xls')['active']
            app.api('/api/grid/remove',{'id':key})
            self.assertEqual(w.tables()['active'],other)
            self.assertEqual(w.cell_preview('6030N02700E')['values']['lp1'],9)
            app.api('/api/grid/remove',{'id':other})
            self.assertEqual(w.tables()['tables'],[]);self.assertEqual(w.cells(),[])
            view=app.api('/api/grid/view',{'lat':app.work['lat'],'lon':app.work['lon'],'half':2})
            self.assertEqual(view['cells'],[])
            app.close()
