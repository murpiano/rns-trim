import base64
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from helper import opened
from calibration.grid_editor import SeaMask, estimate
from calibration.grid_table import write
from calibration.uncertainty import calculate


class GridEditorTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.app=opened(Path(self.temp.name));self.w=self.app.workflow
        raw=write('Test',10,10,[{'cell':'5930N02600E','lp1':1.,'lp2':2.},{'cell':'5930N02700E','lp1':3.,'lp2':4.}])
        self.app.api('/api/grid/import',{'content':base64.b64encode(raw.encode('utf-8')).decode()})
    def tearDown(self):self.app.close();self.temp.cleanup()
    def test_predictions_do_not_approve_or_feed_back_and_edits_survive_reopen(self):
        preview=self.w.cell_preview('5900N02600E')
        self.assertFalse(preview['reliable']);self.assertTrue(1<preview['values']['lp1']<3)
        self.assertEqual(preview['provenance']['lp1']['method'],'idw')
        other_before=self.w.cell_preview('5900N02700E')['values']
        saved=self.w.cell_save(preview|{'lp1':99.,'lp2':98.,'reliable':False})
        self.assertFalse(saved['reliable']);self.assertIsNone(next(c for c in self.w.cells() if c['cell']==saved['cell'])['approved'])
        self.assertEqual(self.w.cell_preview('5900N02700E')['values'],other_before)
        saved=self.w.cell_save(saved|saved['values']|{'reliable':True})
        self.assertTrue(saved['reliable']);self.assertEqual(saved['provenance']['lp1']['method'],'manual')
        with self.assertRaisesRegex(ValueError,'изменился'):self.w.cell_save(preview|{'lp1':4,'lp2':5,'reliable':True})
        key=self.app.work['id'];self.app.open_work(key)
        self.assertEqual(self.app.workflow.cell_preview(saved['cell'])['values'],{'lp1':99.,'lp2':98.})
    def test_close_does_not_save_and_stale_layer_is_rejected(self):
        original=self.w.cell_preview('5930N02600E')
        original['values']['lp1']=88
        self.assertEqual(self.w.cell_preview('5930N02600E')['values']['lp1'],1)
        self.w.tables(active='')
        with self.assertRaisesRegex(ValueError,'изменился'):self.w.cell_save(original|{'lp1':2,'lp2':3,'reliable':True})
    def test_demoting_a_file_cell_removes_approval_and_cache_does_not_mutate(self):
        preview=self.w.cell_preview('5930N02600E')
        self.w.cell_save(preview|preview['values']|{'reliable':False})
        self.assertIsNone(next(cell for cell in self.w.cells() if cell['cell']==preview['cell'])['approved'])
        guessed=self.w.cell_preview('5900N02600E')
        self.assertEqual(guessed['values']['lp1'],3.)
        guessed['provenance']['lp1']['sources'].clear()
        self.assertTrue(self.w.cell_preview('5900N02600E')['provenance']['lp1']['sources'])

    def test_partial_or_empty_predictions_stay_missing(self):
        result,origin=estimate(self.w.grid,[{'cell':'5930N02600E','approved':{'lp1':2.,'lp2':None}}],'5900N02600E')
        self.assertEqual(result['lp1'],2);self.assertIsNone(result['lp2']);self.assertEqual(origin['lp2']['method'],'missing')
        with self.assertRaisesRegex(ValueError,'обе поправки'):
            self.w.cell_save(self.w.cell_preview('5900N02600E')|{'lp1':2,'lp2':None,'reliable':True})
    def test_sea_coast_land_and_inland_lake(self):
        shape={'features':[{'geometry':{'type':'Polygon','coordinates':[[[0,0],[4,0],[4,4],[0,4],[0,0]],[[1,1],[2,1],[2,2],[1,2],[1,1]]]}}]}
        mask=SeaMask(shape)
        self.assertFalse(mask.has_water(.2,.2,.8,.8))
        self.assertFalse(mask.has_water(1.1,1.1,1.8,1.8))
        self.assertTrue(mask.has_water(-1,-1,.5,.5))
        self.assertTrue(mask.has_water(-3,-3,-2,-2))
    def test_uncertainty_radius_and_degenerate_point(self):
        model=self.app.model();small=calculate(model,59,26,.1);large=calculate(model,59,26,.2)
        self.assertAlmostEqual(large['rms'],small['radius2']);self.assertAlmostEqual(small['diameter2'],4*small['rms'])
        with self.assertRaisesRegex(ValueError,'совпадает'):calculate(model,**model['master'])
        self.assertTrue(math.isfinite(small['rms']))
