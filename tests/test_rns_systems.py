import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from calibration.server import Application


class RnsSystemsTest(unittest.TestCase):
    def test_empty_new_scenario_active_system_and_historical_track_model(self):
        with TemporaryDirectory() as folder:
            app=Application(Path(folder))
            first=app.works.create({'name':'Первый'})['id']
            second=app.works.create({'name':'Второй'})['id']
            app.open_work(first)
            self.assertEqual(app.api('/api/rns-systems')['systems'],[])
            model=copy.deepcopy(app.model());model.update(system_name='Моя РНС',delay1=8.4,delay2=9.8)
            saved=app.api('/api/rns-systems/save',{'model':model});key=saved['id']
            self.assertTrue(saved['active']);self.assertEqual(app.model()['delay1'],8.4)
            self.assertTrue(app.api('/api/rns-systems')['systems'][0]['active'])
            app.capture.state.update(running=True,gnss_emulated=True,demo=False)
            record=app.api('/api/logger/start',{'name':'Трек'})
            app.api('/api/logger/stop',{})
            app.capture.state['running']=False
            other=copy.deepcopy(model);other.update(system_name='Другая РНС',delay1=5.2,delay2=6.3)
            other_id=app.api('/api/rns-systems/save',{'model':other})['id']
            self.assertEqual(app.model()['delay1'],8.4)
            app.api('/api/rns-systems/activate',{'id':other_id})
            self.assertEqual(app.model()['delay1'],5.2)
            analysis=app.api('/api/processing/track-analysis',{'recording':record['id']})
            self.assertEqual((analysis['model']['delay1'],analysis['model']['delay2']),(8.4,9.8))
            other.update(delay1=7.1,delay2=7.2)
            app.api('/api/rns-systems/save',{'id':other_id,'model':other})
            self.assertEqual((app.model()['delay1'],app.model()['delay2']),(7.1,7.2))
            app.open_work(second);self.assertEqual(app.api('/api/rns-systems')['systems'],[])
            app.open_work(first);self.assertEqual(app.active_rns_id(),other_id)
            app.api('/api/rns-systems/delete',{'id':other_id});self.assertIsNone(app.active_rns_id())
            self.assertEqual(len(app.api('/api/rns-systems')['systems']),1)
            app.close()

    def test_model_operations_require_selected_rns(self):
        with TemporaryDirectory() as folder:
            app=Application(Path(folder));app.open_work(app.works.create({'name':'Без РНС'})['id'])
            for path,data in [('/api/logger/start',{}),('/api/record/start',{}),('/api/emulator/prepare',{}),('/api/grid/mode',{'mode':'calculate'})]:
                with self.subTest(path=path),self.assertRaisesRegex(ValueError,'Выберите текущую РНС'):
                    app.api(path,data)
            self.assertIsNone(app.api('/api/state')['active_rns_id'])
            model=copy.deepcopy(app.model())
            selected=app.api('/api/rns-systems/save',{'model':model})['id']
            self.assertEqual(app.api('/api/state')['active_rns_id'],selected)
            app.api('/api/rns-systems/delete',{'id':selected})
            with self.assertRaisesRegex(ValueError,'Выберите текущую РНС'):app.require_rns()
            app.close()

    def test_legacy_current_system_remains_available(self):
        with TemporaryDirectory() as folder:
            app=Application(Path(folder));app.open_work(app.works.create({'name':'Сценарий'})['id'])
            import json
            model=app.model();model['delay1']=8.4
            with app.db() as db:
                db.execute('INSERT INTO settings VALUES (1,?)',(json.dumps(model),))
                db.execute('INSERT INTO rns_systems VALUES (?,?)',('current',json.dumps(model)))
            self.assertEqual(app.active_rns_id(),'current')
            self.assertEqual(app.api('/api/rns-systems')['systems'][0]['model']['delay1'],8.4)
            app.close()


if __name__=='__main__':unittest.main()
