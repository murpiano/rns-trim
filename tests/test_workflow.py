import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from helper import opened
from calibration.server import Application
from calibration.workflow import Workflow, Grid, COLUMNS, fingerprint, SK42_GEODESIC
from calibration.geometry import DEFAULT_MODEL,Reference
from calibration.live import sentence


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.root=Path(self.temp.name);self.app=opened(self.root);self.w=self.app.workflow
        self.lat,self.lon=self.app.work['lat'],self.app.work['lon']
    def tearDown(self):self.app.capture.stop();self.temp.cleanup()
    CELL='5930N02600E'
    EAST='5930N02700E'
    def east(self):
        """A position in the cell east of the one the readings fall in."""
        lat,lon=self.w.grid.position(20,20);return lat,lon+self.w.grid.lon_step
    def reading(self,i=0,d1=.4,d2=-.7,point='14'):
        # Avoid a floating boundary; the measured location is inside cell 5930N02600E.
        lat,lon=self.w.grid.position(20,20);a,b=Reference(DEFAULT_MODEL).calculate(lat,lon)
        p=Reference(DEFAULT_MODEL).solve(a-d1,b-d2,lat,lon)
        return {'utc':f'2026-11-10T12:00:{i:02d}+00:00','source_time':f'12:00:{i:02d}','gnss_lat':lat,'gnss_lon':lon,'ref1':a,'ref2':b,'lp1':a-d1,'lp2':b-d2,'delta1':d1,'delta2':d2,'rns_lat':p['lat'],'rns_lon':p['lon'],'north':p['north'],'east':p['east'],'distance':p['distance'],'demo':False}
    def record(self,values):
        self.w.start({'name':'test','point':'14'},DEFAULT_MODEL)
        for i,(a,b) in enumerate(values):self.w.write(self.reading(i,a,b),clock=i*2)
        return self.w.command('stop')
    def test_track_analysis_uses_raw_measurements_and_recorded_model(self):
        model=copy.deepcopy(DEFAULT_MODEL)
        record=self.w.start({'name':'Трек','raw_only':True},model)
        row=self.reading();row.update(receiver_lat=row['gnss_lat']-.001,receiver_lon=row['gnss_lon']+.002)
        self.w.write(row,clock=0)
        self.w.write_raw_message('gnss','$GNGGA,example*00','2026-11-26T12:00:00+00:00',False)
        self.w.command('stop')
        with self.w.db() as db:
            raw=json.loads(db.execute('SELECT body FROM track_raw WHERE recording=?',(record['id'],)).fetchone()[0])
            message=json.loads(db.execute('SELECT body FROM track_messages WHERE recording=?',(record['id'],)).fetchone()[0])
        self.assertNotIn('ref1',raw);self.assertNotIn('delta1',raw);self.assertFalse(message['checksum_valid'])
        before=self.w.rows()
        self.assertNotIn('ref1',before[0]);self.assertNotIn('delta1',before[0]);self.assertNotIn('geometric_factor',before[0])
        result=self.app.api('/api/processing/track-analysis',{'recording':record['id'],'model':'recorded'})
        self.assertTrue(result['raw_recorded']);self.assertEqual(result['recording']['status'],'stopped');self.assertAlmostEqual(result['rows'][0]['delta1'],.4,places=5)
        self.assertLess(result['rows'][0]['north'],0);self.assertGreater(result['rows'][0]['east'],0)
        from calibration.workflow import vector
        expected_shift=vector(row['gnss_lat'],row['gnss_lon'],row['receiver_lat'],row['receiver_lon'])
        self.assertAlmostEqual(result['rows'][0]['bearing'],expected_shift['bearing'])
        self.assertAlmostEqual(result['rows'][0]['distance'],expected_shift['distance'])
        self.assertEqual(result['summary']['delta1']['count'],1);self.assertEqual(self.w.rows(),before)
        from calibration.coordinates import Coordinates
        converted=self.app.api('/api/processing/track-analysis',{'recording':record['id'],'model':'recorded','gnss_datum':'wgs84','rns_datum':'sk42','fields':['north','east']})
        expected=Coordinates(model).convert(row['gnss_lat'],row['gnss_lon'])
        self.assertAlmostEqual(converted['rows'][0]['gnss_view_lat'],expected['lat'])
        self.assertAlmostEqual(converted['rows'][0]['rns_view_lat'],row['receiver_lat'])
        self.assertAlmostEqual(converted['rows'][0]['north'],result['rows'][0]['north'])
        self.assertEqual(self.w.rows(),before)
        changed=copy.deepcopy(model);changed['delay1']+=2
        self.app.api('/api/model',{'model':changed})
        with self.assertRaises(ValueError):self.app.api('/api/processing/track-analysis',{'recording':record['id'],'model':'current'})
        other=self.app.api('/api/processing/track-analysis',{'recording':record['id']})
        self.assertAlmostEqual(other['rows'][0]['delta1'],result['rows'][0]['delta1'],places=6)
        self.assertEqual(other['model']['delay1'],model['delay1'])
        self.assertEqual(self.w.rows(),before)
        with self.w.db() as db:db.execute('DELETE FROM track_raw WHERE recording=?',(record['id'],))
        legacy=self.app.api('/api/processing/track-analysis',{'recording':record['id'],'model':'recorded'})
        self.assertFalse(legacy['raw_recorded']);self.assertAlmostEqual(legacy['rows'][0]['delta1'],.4,places=5)
        with self.w.file_path(record).open(encoding='utf-8-sig') as f:header=f.readline()
        self.assertNotIn('Δ',header);self.assertNotIn('Геометрический',header)
    def test_track_analysis_mean_vector_and_rms(self):
        record=self.w.start({'name':'Трек','raw_only':True},DEFAULT_MODEL)
        first=self.reading();first.update(receiver_lat=first['gnss_lat'],receiver_lon=first['gnss_lon']-.001)
        second=self.reading(2);second.update(receiver_lat=second['gnss_lat'],receiver_lon=second['gnss_lon']+.001)
        self.w.write(first,clock=0);self.w.write(second,clock=2);self.w.command('stop')
        result=self.app.api('/api/processing/track-analysis',{'recording':record['id'],'fields':['north','east','distance','delta1','delta2']})
        summary=result['summary'];self.assertEqual(summary['mean_vector']['count'],2)
        self.assertLess(summary['mean_vector']['distance'],.001)
        self.assertGreater(summary['distance']['mean'],50)
        self.assertAlmostEqual(summary['distance']['rms']**2,summary['north']['rms']**2+summary['east']['rms']**2,places=5)
        self.assertAlmostEqual(summary['delta1']['mean'],.4,places=5)
    def test_track_suspicions_preserve_values_and_explain_reasons(self):
        from calibration.processing import _track_suspicions
        rows=[{'utc':f'2026-11-10T12:00:{i:02d}+00:00','segment':1,'gnss_lat':60+i*.00001,'gnss_lon':28.,'delta1':.2,'delta2':.3,'lp1':100.,'lp2':200.} for i in range(9)]
        rows[4]['delta1']=2.2;rows[4]['lp1']=98.;rows[4]['gnss_lat']=61.
        before=copy.deepcopy(rows)
        messages=[{'role':'gnss','source_time':'120003','checksum_valid':True,'fix_valid':False},
                  {'role':'rns','source_time':'120005','checksum_valid':False,'fix_valid':False}]
        _track_suspicions(rows,messages)
        self.assertIn('delta1',rows[4]['suspicions']);self.assertIn('lp1',rows[4]['suspicions'])
        self.assertIn('gnss_view_lat',rows[4]['suspicions']);self.assertIn('gnss_view_lat',rows[3]['suspicions'])
        self.assertNotIn('suspicions',rows[5])
        self.assertEqual([{k:v for k,v in row.items() if k!='suspicions'} for row in rows],before)
        duplicate=[dict(before[3]),dict(before[3])];_track_suspicions(duplicate,messages)
        self.assertTrue(all('suspicions' not in row for row in duplicate))
    def test_input_datums_are_saved_and_applied_to_receivers(self):
        from calibration.coordinates import Coordinates
        model=copy.deepcopy(self.app.model());model.update(gnss_datum='sk42',rns_datum='wgs84')
        self.app.api('/api/model',{'model':model})
        stored=self.app.model();self.assertEqual((stored['gnss_datum'],stored['rns_datum']),('sk42','wgs84'))
        fix={'lat':60.,'lon':28.}
        gnss=Coordinates(stored).receiver(fix,'gnss');rns=Coordinates(stored).receiver(fix,'rns')
        self.assertEqual(gnss['lat'],60.);self.assertNotEqual(rns['lat'],60.)
        self.assertEqual(rns['input_datum'],'wgs84')
        record=self.w.start({'raw_only':True},stored)
        self.assertEqual(record['model']['rns_datum'],'wgs84')
        self.w.command('stop')

    def test_missing_receiver_fields_are_flagged_without_quality_metadata(self):
        record=self.w.start({'name':'Трек','raw_only':True},DEFAULT_MODEL)
        samples=[]
        for i in range(4):
            row=self.reading(i*2);row.update(receiver_lat=row['gnss_lat'],receiver_lon=row['gnss_lon'])
            if i==1:row['gnss_lat']=None;row['gnss_lon']=None
            if i==2:row['receiver_lat']=None;row['receiver_lon']=None
            if i==3:row['lp1']=None
            samples.append(copy.deepcopy(row));self.w.write(row,clock=i*2)
        self.w.command('stop')
        result=self.app.api('/api/processing/track-analysis',{'recording':record['id']})['rows']
        self.assertNotIn('suspicions',result[0])
        self.assertIn('gnss_view_lat',result[1]['suspicions'])
        self.assertIn('rns_view_lat',result[2]['suspicions'])
        self.assertIn('lp1',result[3]['suspicions'])
        self.assertIsNone(result[1]['gnss_lat']);self.assertIsNone(result[2]['receiver_lat']);self.assertIsNone(result[3]['lp1'])

    def test_resume_and_receiver_quality_are_marked_without_changing_measurements(self):
        record=self.w.start({'name':'Трек','raw_only':True},DEFAULT_MODEL)
        first=self.reading(0);first.update(gnss_quality='valid',rns_quality='valid')
        self.w.write(first,clock=0)
        self.w.command('pause');self.w.command('resume')
        second=self.reading(2);second.update(gnss_quality='valid',rns_quality='missing')
        self.w.write(second,clock=2)
        analysis=self.app.api('/api/processing/track-analysis',{'recording':record['id']})
        self.assertEqual(analysis['recording']['status'],'recording')
        self.assertEqual(len(analysis['rows']),2)
        self.assertIn('segment',analysis['rows'][1]['suspicions'])
        self.assertIn('lp1',analysis['rows'][1]['suspicions'])
        self.assertEqual(self.w.track_rows(record['id'])['rows'][1]['rns_quality'],'missing')
        self.w.command('stop')

    def test_logger_start_pause_resume_stop_and_cadence(self):
        self.assertFalse(self.w.write(self.reading(),clock=0))
        r=self.w.start({'interval':3},DEFAULT_MODEL);path=self.w.file_path(r)
        self.assertTrue(self.w.write(self.reading(0),clock=0));self.assertFalse(self.w.write(self.reading(1),clock=1))
        self.w.command('pause');size=path.stat().st_size
        self.assertFalse(self.w.write(self.reading(4),clock=4));self.assertEqual(path.stat().st_size,size)
        self.w.command('resume');self.assertTrue(self.w.write(self.reading(5),clock=5));self.w.command('stop')
        text=path.read_text('utf-8-sig');self.assertIn('\n\n\n',text)
        self.assertEqual(path.parent,self.w.data/'recordings')
        self.assertEqual([r['segment'] for r in self.w.rows()],[1,2])
        second=self.w.start({},DEFAULT_MODEL);self.assertNotEqual(second['filename'],r['filename']);self.w.command('stop')
    def test_interval_follows_measurement_time_not_the_wall_clock(self):
        # An accelerated emulation delivers a second of data far quicker than a second
        # passes here; the step of the recording still follows the measurements.
        self.w.start({'interval':1},DEFAULT_MODEL)
        written=[self.w.write(self.reading(i),clock=0) for i in range(4)]
        self.assertEqual(written,[True,True,True,True])
        self.w.command('stop')
        self.assertEqual([row['source_time'] for row in self.w.rows()],
                         ['12:00:00','12:00:01','12:00:02','12:00:03'])

    def test_interval_skips_measurements_inside_the_step(self):
        self.w.start({'interval':3},DEFAULT_MODEL)
        self.assertTrue(self.w.write(self.reading(0),clock=0))
        self.assertFalse(self.w.write(self.reading(1),clock=0))
        self.assertFalse(self.w.write(self.reading(2),clock=0))
        self.assertTrue(self.w.write(self.reading(3),clock=0))
        self.w.command('stop')

    def test_work_isolation_and_legacy_preservation(self):
        self.record([(.4,-.7)])
        old=self.app.work['id'];new=self.app.api('/api/works/create',{'name':'Другая','lat':self.lat,'lon':self.lon})['id']
        self.assertNotEqual(new,old);self.assertEqual(self.app.work['id'],old)
        self.app.api('/api/works/open',{'id':new});self.assertEqual(self.app.workflow.rows(),[])
        self.app.api('/api/works/open',{'id':old});self.assertEqual(len(self.app.workflow.rows()),1)
        self.assertEqual(opened(self.root).workflow.rows(),self.app.workflow.rows())
    def test_work_archive_and_restore_preserves_measurements(self):
        new=self.app.api('/api/works/create',{'name':'Временная'})['id'];self.app.api('/api/works/open',{'id':new})
        self.app.workflow.start({'point':'14'},DEFAULT_MODEL)
        self.app.workflow.write(self.reading(),clock=0)
        self.app.workflow.command('stop')
        self.app.api('/api/works/archive',{'id':new})
        self.assertIsNone(self.app.work)
        self.assertTrue(self.app.works.get(new)['archived'])
        with self.assertRaises(ValueError):self.app.api('/api/works/open',{'id':new})
        self.app.api('/api/works/restore',{'id':new})
        self.app.api('/api/works/open',{'id':new})
        self.assertEqual(len(self.app.workflow.rows()),1)
    def test_compact_csv_and_point_filter(self):
        self.record([(.4,-.7)])
        path=self.w.file_path(self.w.recordings()[0])
        with path.open(encoding='utf-8-sig',newline='') as file:
            import csv
            rows=list(csv.reader(file,delimiter=';'))
        self.assertEqual(len(rows[0]),16)
        self.assertIn('СК-42',rows[0][2])
        self.assertEqual(len(self.w.rows({'points':['14']})),1)

    def test_track_factor_is_recorded_only_while_enabled(self):
        import csv
        import subprocess
        recording=self.w.start({'name':'Трек','interval':1},DEFAULT_MODEL)
        self.w.write(self.reading(0),clock=0)
        settings={'session':recording['id'],'name':'Трек','interval':1,'coordinate_datum':'sk42'}
        self.w.track_settings(settings|{'geometric_factor_enabled':True})
        fix=self.reading(1);self.w.write(fix,clock=1)
        missing=self.reading(2);missing['gnss_lat']=missing['gnss_lon']=None;self.w.write(missing,clock=2)
        self.w.track_settings(settings|{'geometric_factor_enabled':False})
        self.w.write(self.reading(3),clock=3);self.w.command('stop')
        rows=self.w.track_rows(recording['id'])['rows']
        self.assertEqual([row['geometric_factor'] is not None for row in rows],[False,True,False,False])
        task={'point':{'lat':fix['gnss_lat'],'lon':fix['gnss_lon']},'stations':[DEFAULT_MODEL[k] for k in ('master','slave1','slave2')]}
        code="const G=require('./geofactor/math.js'),v=JSON.parse(process.argv[1]);console.log(G.calculate(v.point,v.stations).factor)"
        expected=float(subprocess.check_output(['node','-e',code,json.dumps(task)],text=True))
        self.assertAlmostEqual(rows[1]['geometric_factor'],expected,places=9)
        with self.w.file_path(recording).open(encoding='utf-8-sig',newline='') as file:csvrows=list(csv.reader(file,delimiter=';'))
        factor=csvrows[0].index('Геометрический фактор')
        self.assertEqual([bool(row[factor]) for row in csvrows[1:]],[False,True,False,False])

    def test_track_discrepancies_and_model_snapshot(self):
        import csv
        model=copy.deepcopy(DEFAULT_MODEL);model.update(delay1=12.5,delay2=7.25)
        recording=self.w.start({'name':'Трек'},model)
        model['delay1']=99
        first=self.reading();first.update(receiver_lat=first['gnss_lat']-.001,receiver_lon=first['gnss_lon']+.002)
        self.w.write(first,clock=0)
        second=self.reading(1);self.w.write(second,clock=1)
        self.w.command('stop')
        rows=self.w.track_rows(recording['id'])['rows']
        self.assertAlmostEqual(rows[0]['delta_lat'],.001);self.assertAlmostEqual(rows[0]['delta_lon'],-.002)
        self.assertAlmostEqual(rows[0]['delta1'],.4);self.assertAlmostEqual(rows[0]['delta2'],-.7)
        self.assertGreater(rows[0]['receiver_distance'],0);self.assertIsNotNone(rows[0]['receiver_bearing'])
        self.assertIsNone(rows[1]['delta_lat']);self.assertIsNone(rows[1]['receiver_distance'])
        saved=next(item for item in self.w.recordings() if item['id']==recording['id'])
        self.assertEqual((saved['model']['delay1'],saved['model']['delay2']),(12.5,7.25))
        self.w.track_settings({'session':recording['id'],'name':'Трек','interval':1,'coordinate_datum':'wgs84'})
        with self.w.file_path(recording).open(encoding='utf-8-sig',newline='') as f: data=list(csv.reader(f,delimiter=';'))
        self.assertEqual(len(data[0]),len(data[1]));self.assertIn('Δ ЛП1 эталон − РНС, мкс',data[0])

    def test_track_datum_rebuilds_history_and_future_without_changing_measurements(self):
        import csv
        from calibration.coordinates import Coordinates
        recording=self.w.start({'name':'Трек','interval':3},DEFAULT_MODEL)
        first=self.reading();first.update(receiver_lat=first['rns_lat'],receiver_lon=first['rns_lon'])
        self.w.write(first,clock=0)
        original=self.w.rows()
        settings={'session':recording['id'],'name':'Промер','coordinate_datum':'wgs84','interval':3}
        self.w.track_settings(settings)
        self.assertEqual(self.w.rows(),original)
        self.assertEqual(self.w.status()['name'],'Промер')
        expected=Coordinates(DEFAULT_MODEL).convert(first['gnss_lat'],first['gnss_lon'])
        converted=self.w.track_rows(recording['id'],datum='wgs84')['rows'][0]
        self.assertAlmostEqual(converted['gnss_lat'],expected['lat'])
        self.assertNotEqual(converted['receiver_lat'],first['receiver_lat'])
        self.assertEqual(self.w.track_rows(recording['id'])['rows'][0]['gnss_lat'],first['gnss_lat'])
        self.assertFalse(self.w.write(self.reading(1),clock=1))
        self.assertTrue(self.w.write(self.reading(3),clock=3))
        self.w.command('pause')
        with self.assertRaises(ValueError):self.w.track_settings(settings|{'interval':1})
        self.w.track_settings(settings)
        self.w.command('resume');self.w.write(self.reading(6),clock=6)
        path=self.w.file_path(recording)
        with path.open(encoding='utf-8-sig') as file:rows=list(csv.reader(file,delimiter=';'))
        self.assertIn('WGS-84',rows[0][2]);self.assertAlmostEqual(float(rows[1][2]),expected['lat'],places=7)
        self.assertEqual(len([row for row in rows[1:] if row]),3)
        self.assertIn([],rows)
        self.w.command('stop')
        raw=self.w.rows();self.w.track_settings(settings|{'coordinate_datum':'sk42'})
        self.assertEqual(self.w.rows(),raw)
        with path.open(encoding='utf-8-sig') as file:rows=list(csv.reader(file,delimiter=';'))
        self.assertIn('СК-42',rows[0][2]);self.assertAlmostEqual(float(rows[1][2]),first['gnss_lat'],places=7)
        self.assertIn([],rows)

    def test_track_csv_rebuild_failure_keeps_current_file_and_settings(self):
        recording=self.w.start({'name':'Трек','coordinate_datum':'wgs84'},DEFAULT_MODEL)
        self.w.write(self.reading(),clock=0)
        path=self.w.file_path(recording);before=path.read_bytes()
        with patch('calibration.workflow.os.replace',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError):
                self.w.track_settings({'session':recording['id'],'name':'Новый','coordinate_datum':'sk42','interval':1})
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.w.status()['coordinate_datum'],'wgs84')
        self.assertEqual(self.w.status()['interval'],1)
        self.assertEqual(list(path.parent.glob('*.tmp')),[])
        self.assertEqual(self.w.rows({'points':['15']}),[])
    def test_unnamed_recordings_use_selected_folder_directly(self):
        folder=self.root/'direct logs';folder.mkdir()
        self.w.log_settings({'folder':str(folder),'name':''})
        record=self.w.start({'point':'14'},DEFAULT_MODEL)
        self.assertEqual(self.w.file_path(record).parent,folder)
        self.w.command('stop')
    def test_default_desktop_folder_is_shown_and_used(self):
        root=self.root/'desktop';root.mkdir();folder=self.root/'Документы'/'Калибровка РНС'
        app=Application(root,folder)
        try:
            app.open_work(app.works.create({'name':'Проверка'})['id'])
            self.assertEqual(app.api('/api/log/settings')['effective_folder'],str(folder))
            record=app.workflow.start({},DEFAULT_MODEL)
            self.assertEqual(app.workflow.file_path(record).parent,folder)
            app.workflow.command('stop')
        finally:app.close()
    def test_log_folder_and_name_are_used_for_new_recordings(self):
        folder=self.root/'custom logs';folder.mkdir()
        self.assertEqual(self.w.log_settings({'folder':str(folder),'name':'Съёмка 14'}),{'folder':str(folder),'name':'Съёмка 14'})
        record=self.w.start({'point':'14'},DEFAULT_MODEL)
        self.assertEqual(self.w.file_path(record).parent,folder/'Съёмка 14')
        self.w.write(self.reading(),clock=0);self.w.command('stop')
        self.assertTrue(self.w.file_path(record).exists())
        with self.assertRaises(ValueError):self.w.log_settings({'folder':str(folder),'name':'../bad'})
    def test_grid_capture_averages_and_approves_when_leaving_cell(self):
        self.w.begin_grid_capture(DEFAULT_MODEL)
        for i,(a,b) in enumerate(((.2,-.4),(.6,-.8))):
            row=self.reading(i,a,b);self.assertTrue(self.w.write(row,clock=i*2));self.w.observe_grid(row,DEFAULT_MODEL)
        first=next(c for c in self.w.cells() if c['cell']==self.CELL)
        self.assertIsNone(first['approved']);self.assertEqual(first['proposal']['count'],2)
        row=self.reading(3,.3,-.5);row['gnss_lat'],row['gnss_lon']=self.east()
        self.assertTrue(self.w.write(row,clock=6));self.w.observe_grid(row,DEFAULT_MODEL)
        first=next(c for c in self.w.cells() if c['cell']==self.CELL)
        self.assertAlmostEqual(first['approved']['lp1'],.4);self.assertAlmostEqual(first['approved']['lp2'],-.6)
        self.w.end_grid_capture();self.assertIsNotNone(next(c for c in self.w.cells() if c['cell']==self.EAST)['approved'])
    def test_model_delay_change_starts_phase_with_current_delay(self):
        changed=copy.deepcopy(DEFAULT_MODEL);changed['delay1']=8.4;changed['delay2']=9.8
        self.app.api('/api/model',{'model':changed})
        phase=self.w.phase();self.assertEqual((phase['delay1'],phase['delay2']),(8.4,9.8))
    def test_legacy_wrong_phase_delays_keep_recorded_history(self):
        changed=copy.deepcopy(DEFAULT_MODEL);changed['delay1']=8.4;changed['delay2']=9.8
        self.app.api('/api/model',{'model':changed})
        phase=self.w.phase();phase['delay1']=phase['delay2']=10
        with self.w.db() as db:db.execute('UPDATE phases SET body=? WHERE id=?',(json.dumps(phase),phase['id']))
        self.w.start({},changed);self.w.write(self.reading(),clock=0);self.w.command('stop')
        reloaded=Workflow(self.app.data,self.app.work,changed)
        self.assertEqual((reloaded.phases()[-2]['delay1'],reloaded.phases()[-2]['delay2']),(10,10))
        self.assertEqual((reloaded.phase()['delay1'],reloaded.phase()['delay2']),(8.4,9.8))
    def test_work_switch_and_delay_change_reject_active_logger(self):
        self.w.start({},DEFAULT_MODEL)
        other=self.app.works.create({'name':'Другой'})['id']
        with self.assertRaises(ValueError):self.app.open_work(other)
        with self.assertRaises(ValueError):self.app.api('/api/works/archive',{'id':self.app.work['id']})
        with self.assertRaises(ValueError):self.w.phase_create({'delay1':10,'delay2':10,'common1':0,'common2':0},DEFAULT_MODEL)
        self.w.command('stop')
    def test_selection_and_equal_weight_groups(self):
        self.record([(.1,.2),(.1,.2),(.1,.2)])
        self.w.start({'point':'15'},DEFAULT_MODEL);self.w.write(self.reading(4,1.1,1.2),clock=0);self.w.command('stop')
        s=self.w.summary({});self.assertAlmostEqual(s['mean1'],.6);self.assertEqual(s['groups'],2)
        ids=[r['id'] for r in self.w.rows()[:2]];selected=self.w.summary({'ids':ids})
        self.assertEqual(selected['count'],2);self.assertAlmostEqual(selected['mean1'],.1)
        self.assertEqual(self.w.summary({'ids':[]})['count'],0)
    def test_grid_only_measured_approved_values_and_no_interpolation(self):
        self.record([(.4,-.7),(.4,-.7)])
        cells=self.w.build({},DEFAULT_MODEL)['cells'];self.assertEqual(len(cells),1);self.assertIsNone(cells[0]['approved'])
        self.w.options({'apply':True,'position_source':'gnss'})
        row=self.reading();self.assertNotEqual(self.w.correct(row,DEFAULT_MODEL)['correction_status'],'Применена')
        self.w.approve({'cells':[cells[0]['cell']]});c=self.w.correct(row,DEFAULT_MODEL)
        self.assertEqual(c['correction_status'],'Применена');self.assertAlmostEqual(c['corrected_lp1'],row['ref1'])
        self.assertLess(c['corrected_distance'],.001)
        self.w.approve({'cells':[cells[0]['cell']],'approve':False});self.assertNotEqual(self.w.correct(row,DEFAULT_MODEL)['correction_status'],'Применена')
    def test_a_correction_file_replaces_the_layer_and_applies_without_a_model(self):
        """A file written ashore is the layer at sea: chosen by hand, applied as it stands.

        The ship does not measure squares; it loads the table that was measured.
        So an imported file needs no approval and carries no model of its own,
        and choosing none shows the scenario's own squares again.
        """
        import base64
        from calibration import grid_table
        self.record([(.4,-.7)]);built=self.w.build({},DEFAULT_MODEL)['cells'][0]
        name,content=self.w.table_export('Балтика')
        self.assertIn(built['cell'],content)
        imported=self.app.api('/api/grid/import',{'name':'Балтика','file':'baltika.xls',
                                                  'content':base64.b64encode(content.encode()).decode()})
        self.assertEqual(imported['active'],imported['tables'][0]['id'])
        self.assertEqual(imported['tables'][0]['count'],1)
        self.assertEqual(imported['tables'][0]['delay1'],self.w.phase()['delay1'])
        cell=self.w.cells()[0]
        self.assertEqual(cell['cell'],built['cell']);self.assertEqual(cell['approved']['source'],'table')
        self.assertAlmostEqual(cell['approved']['lp1'],built['proposal']['lp1'])
        # Never approved in this scenario, and the file knows no model: it applies anyway.
        self.assertIsNone(self.w.measured()[0]['approved'])
        self.w.options({'apply':True,'position_source':'gnss'})
        row=self.reading();applied=self.w.correct(row,DEFAULT_MODEL)
        self.assertEqual(applied['correction_status'],'Применена');self.assertLess(applied['corrected_distance'],.001)
        self.assertEqual(self.app.api('/api/grid/tables',{'active':''})['active'],None)
        self.assertIsNone(self.w.cells()[0]['approved'])
        self.assertNotEqual(self.w.correct(row,DEFAULT_MODEL)['correction_status'],'Применена')
        removed=self.app.api('/api/grid/remove',{'id':imported['tables'][0]['id']})
        self.assertEqual(removed['tables'],[])
        # A square of another lattice is refused by name: it would overlap the real ones.
        off=content.replace(built['cell'],'5915N02600E')
        with self.assertRaises(ValueError):grid_table.read(off.encode(),self.w.grid.check)
    def test_partial_correction_table_preserves_unknown_and_cannot_solve_position(self):
        import base64
        from calibration import grid_table
        content=grid_table.write('Partial',5.5,9.8,[{'cell':self.CELL,'lp1':.4,'lp2':None,'count':4},{'cell':self.EAST,'lp1':None,'lp2':-.7,'count':3}])
        parsed=grid_table.read(content.encode(),self.w.grid.check)
        self.assertIsNone(parsed['cells'][0]['lp2'])
        self.assertEqual(parsed['cells'][0]['lp1'],.4)
        self.assertIsNone(parsed['cells'][1]['lp1'])
        self.assertEqual(parsed['cells'][1]['lp2'],-.7)
        self.app.api('/api/grid/import',{'content':base64.b64encode(content.encode()).decode(),'file':'partial.xls'})
        self.w.options({'apply':True,'position_source':'gnss'})
        self.assertNotEqual(self.w.correct(self.reading(),DEFAULT_MODEL)['correction_status'],'Применена')
        empty=content.replace('>0.4<','><')
        with self.assertRaises(ValueError):grid_table.read(empty.encode(),self.w.grid.check)
    def test_accepted_manifest_prevents_raw_rebuild_from_bypassing_selection(self):
        self.record([(.4,-.7)])
        with self.w.db() as db:
            db.execute('INSERT INTO work_options VALUES(?,?)',('grid_source_policy',json.dumps({'mode':'accepted-manifest','version':'paired-moments-v1'})))
        with self.assertRaisesRegex(ValueError,'утверждённому реестру'):
            self.app.api('/api/grid/build',{})
        self.assertEqual(self.w.measured(),[])
    def test_rebuilding_does_not_silently_replace_approval(self):
        self.record([(.4,-.7)]);cell=self.w.build({},DEFAULT_MODEL)['cells'][0];self.w.approve({'cells':[cell['cell']]})
        original=copy.deepcopy(self.w.cells()[0]['approved'])
        self.record([(1.,-2.)]);self.w.build({},DEFAULT_MODEL)
        self.assertEqual(self.w.cells()[0]['approved'],original)
    def test_new_phase_does_not_reuse_old_grid_or_double_subtract(self):
        self.record([(.4,-.7)])
        phase=self.w.phase_create({'delay1':10.4,'delay2':9.3,'common1':.4,'common2':-.7},DEFAULT_MODEL)
        self.assertEqual(self.w.cells(),[])
        before=self.w.build({'baseline':'before','common1':.4,'common2':-.7},DEFAULT_MODEL)['cells'][0]
        self.assertAlmostEqual(before['proposal']['lp1'],0)
        self.w.start({},DEFAULT_MODEL);self.w.write(self.reading(2,.02,-.03),clock=0);self.w.command('stop')
        after=self.w.build({'phase':phase['id'],'baseline':'after'},DEFAULT_MODEL)['cells'][0]
        self.assertAlmostEqual(after['proposal']['lp1'],.02);self.assertAlmostEqual(after['proposal']['lp2'],-.03)
    def test_mixed_phases_cannot_produce_recommendation(self):
        self.record([(.4,-.7)]);self.w.phase_create({'delay1':10,'delay2':10,'common1':.4,'common2':-.7},DEFAULT_MODEL);self.record([(.02,-.03)])
        self.assertIsNone(self.w.summary({})['mean1'])
        with self.assertRaises(ValueError):self.w.build({},DEFAULT_MODEL)
    def test_autonomous_rns_solution_and_correction_without_gnss(self):
        row=self.reading();self.record([(.4,-.7)]);cell=self.w.build({},DEFAULT_MODEL)['cells'][0];self.w.approve({'cells':[cell['cell']]})
        p=self.w.autonomous(row['lp1'],row['lp2'],DEFAULT_MODEL)
        # The other crossing of the same two lines of position is 77 km away; a known
        # place on that side of the pair selects it instead.
        far=self.w.autonomous(row['lp1'],row['lp2'],DEFAULT_MODEL,(58.5751,27.0505))
        self.assertGreater(SK42_GEODESIC.Inverse(p['lat'],p['lon'],far['lat'],far['lon'])['s12'],50000)
        line=SK42_GEODESIC.Inverse(p['lat'],p['lon'],far['lat'],far['lon'])
        middle=SK42_GEODESIC.Direct(p['lat'],p['lon'],line['azi1'],line['s12']/2)
        with self.assertRaises(ValueError):
            self.w.autonomous(row['lp1'],row['lp2'],DEFAULT_MODEL,(middle['lat2'],middle['lon2']))
        autonomous={'lp1':row['lp1'],'lp2':row['lp2'],'rns_lat':p['lat'],'rns_lon':p['lon'],'demo':False}
        self.w.options({'apply':True,'position_source':'rns'});c=self.w.correct(autonomous,DEFAULT_MODEL)
        self.assertEqual(c['correction_status'],'Применена');self.assertNotIn('corrected_distance',c)
        self.assertAlmostEqual(c['corrected_lat'],row['gnss_lat'],places=8)
    def test_capture_emits_autonomous_rows_without_reference_fields(self):
        c=self.app.capture;c.config={'model':DEFAULT_MODEL,'mapping':{'sentence':'PRNS','lp1':2,'lp2':3,'time':1},'tolerance':2}
        c.state|={'running':True,'gnss':{},'rns':{},'ports':{'rns':'test'}}
        row=self.reading();c.consume('rns',sentence(f"PRNS,120000,{row['lp1']},{row['lp2']}"))
        m=c.snapshot()['measurement'];self.assertIn('rns_lat',m);self.assertNotIn('gnss_lat',m);self.assertNotIn('delta1',m)
    def test_gnss_read_recovers_after_serial_error(self):
        c=self.app.capture
        c.config={'model':DEFAULT_MODEL,'gnss':{'port':'COM5','baud':4800}}
        c.state={'running':True,'demo':False,'gnss':{'count':0},'rns':{},'ports':{'gnss':'COM5'},'recording':False}
        class Failed:
            in_waiting=1
            is_open=True
            def read(self,_):raise OSError('USB reset')
            def close(self):self.is_open=False
        class Recovered:
            in_waiting=1
            is_open=True
            def read(self,_):
                c.stop_event.set()
                return (sentence('GNGGA,120000,6001.740,N,02703.269,E,1,08,1.0,0,M,0,M,,')+'\r\n').encode()
            def close(self):self.is_open=False
        failed=Failed();recovered=Recovered();c.ports=[failed]
        c.stop_event.wait=lambda _:False
        with patch('calibration.serial_transport.open_port',return_value=recovered) as opener:c._read('gnss',failed,0)
        opener.assert_called_once();self.assertEqual(c.state['gnss']['count'],1);self.assertIsNotNone(c.state['gnss']['fix'])
    def test_receive_alone_creates_no_disk_logs(self):
        c=self.app.capture;c.config={'model':DEFAULT_MODEL};c.state|={'running':True,'gnss':{},'rns':{},'ports':{'gnss':'test'}}
        c.path=self.app.data/'should-not-exist.jsonl'
        c._log({'line':'test'});c.consume('gnss',sentence('GNGGA,120000,6001.740,N,02703.269,E,1,08,1.0,0,M,0,M,,'))
        self.assertFalse(c.path.exists());self.assertEqual(self.app.navigation.snapshot()['track'],[]);self.assertEqual(self.w.rows(),[])
    def test_interrupted_record_retained_and_invalid_intervals_rejected(self):
        self.w.start({},DEFAULT_MODEL);restarted=Workflow(self.app.data,self.app.work,DEFAULT_MODEL)
        self.assertEqual(restarted.recordings()[0]['status'],'interrupted');self.assertEqual(restarted.status()['status'],'stopped')
        for value in (0,2,120):
            with self.assertRaises(ValueError):restarted.start({'interval':value},DEFAULT_MODEL)
    def test_a_cell_keeps_its_name_when_the_district_moves(self):
        # The point of naming a cell after its own corner: a printed correction stays
        # valid when the district is moved or widened later.
        before=self.w.grid.key(57.3,20.8)
        self.assertEqual(before,'5730N02000E')
        work=self.app.works.set_centre(self.app.work['id'],{'lat':54.,'lon':24.,'radius':900000})
        self.assertEqual(Grid(work).key(57.3,20.8),before)
        # A different step renames cells, which is why it opens a new layer.
        work=self.app.works.set_centre(self.app.work['id'],{'lat':54.,'lon':24.,'radius':900000,'lat_step':1,'lon_step':2})
        self.assertEqual(Grid(work).key(57.3,20.8),'5800N02000E')
        self.assertEqual(Grid(work).key(57.8,21.8),'5800N02000E')

    def test_a_district_still_bounds_what_the_scenario_accepts(self):
        from geographiclib.geodesic import Geodesic
        far=Geodesic(6378245,1/298.3).Direct(self.lat,self.lon,225,700000)
        with self.assertRaises(ValueError):self.w.grid.key(far['lat2'],far['lon2'])
        work=self.app.works.set_centre(self.app.work['id'],{'lat':self.lat,'lon':self.lon,'radius':900000})
        self.assertTrue(Grid(work).key(far['lat2'],far['lon2']))

    def lane_record(self,shifts,lane=12.8):
        """A recording of two receivers: the second one caught a lane away."""
        model=copy.deepcopy(DEFAULT_MODEL);model['lane1']=model['lane2']=lane
        self.w.start({'name':'дорожка'},model)
        for i,(first,second) in enumerate(shifts):
            row=self.reading(i)
            row['lp1']=row['ref1']-first
            row['rns2_lp1']=None if second is None else row['ref1']-second
            row['rns2_lp2']=row['lp2']
            self.w.write(row,clock=i*2)
        self.w.command('stop')
        return model

    def test_lane_is_chosen_against_the_district_norm_and_receivers_are_averaged(self):
        # One receiver reads the line of position honestly, the other a whole lane away.
        # Folding must bring the second back and the two must average, not fight.
        model=self.lane_record([(.4,13.2)]*4)
        rows,folding=self.w.grid_rows({},model)
        self.assertEqual(len(rows),4)
        self.assertAlmostEqual(folding['norm1'],.4,places=3)
        self.assertEqual(folding['folded1'],4)
        self.assertEqual(folding['dropped1'],0)
        for row in rows:self.assertAlmostEqual(row['delta1'],.4,places=6)
        # Without a lane width nothing is folded and the average is halfway out.
        plain=copy.deepcopy(model);plain.pop('lane1');plain.pop('lane2')
        rows,folding=self.w.grid_rows({},plain)
        self.assertEqual(folding['folded1'],0)
        self.assertAlmostEqual(rows[0]['delta1'],6.8,places=6)

    def test_a_reading_no_lane_can_explain_is_dropped_not_folded(self):
        # A residual of 6 microseconds sits between two lanes: neither 6.0 nor -6.8 is
        # anywhere near the district norm, so the reading is bad rather than shifted.
        model=self.lane_record([(.4,None)]*4+[(6.,None)])
        rows,folding=self.w.grid_rows({'threshold':3},model)
        self.assertEqual(len(rows),4)
        self.assertEqual(folding['dropped1'],1)
        self.assertAlmostEqual(folding['norm1'],.4,places=3)
        # Without a threshold the bad reading joins in and skews its square.
        rows,folding=self.w.grid_rows({'threshold':''},model)
        self.assertEqual(len(rows),5);self.assertEqual(folding['dropped1'],0)
        with self.assertRaises(ValueError):self.w.grid_rows({'threshold':6.4},model)
        with self.assertRaises(ValueError):self.w.grid_rows({'threshold':0},model)

    def test_lane_width_does_not_make_past_measurements_incomparable(self):
        from calibration.workflow import fingerprint
        model=copy.deepcopy(DEFAULT_MODEL)
        before=fingerprint(model)
        model['lane1']=model['lane2']=12.8
        self.assertEqual(fingerprint(model),before)
        model['rns2_datum']='wgs84'
        self.assertEqual(fingerprint(model),before)
        model['delay1']=model['delay1']+1
        self.assertNotEqual(fingerprint(model),before)

    def test_grid_geometry_rejects_sides_outside_the_measured_range(self):
        from calibration.workflow import grid_geometry,DEFAULT_RADIUS
        self.assertEqual(grid_geometry({}),((Grid.LAT_STEP,Grid.LON_STEP),DEFAULT_RADIUS))
        self.assertEqual(grid_geometry({'lat_step':.25,'lon_step':.5,'radius':700000}),((.25,.5),700000))
        for bad in ({'lat_step':.001},{'lat_step':3},{'lon_step':2.5},{'radius':999},
                    {'radius':1000001},{'lat_step':.02}):
            with self.assertRaises(ValueError):grid_geometry(bad)

    def test_resizing_the_district_opens_a_new_layer_and_keeps_the_old_squares(self):
        self.record([(.4,-.7)])
        old=self.w.build({},DEFAULT_MODEL)['cells'];self.w.approve({'cells':[c['cell'] for c in old]})
        self.assertEqual(len(self.w.cells()),1)
        phases=len(self.w.phases())
        self.app.api('/api/work/centre',{'lat':self.lat,'lon':self.lon,'lat_step':.25,'lon_step':.5,'radius':400000})
        self.assertEqual(len(self.w.phases()),phases+1)
        self.assertEqual(self.w.phase()['name'],"Район сетки: квадрат 15' на 30', радиус 400 км")
        self.assertEqual(self.w.phase()['grid_origin']['lat_step'],.25)
        # The new layer starts empty; the approved square stays readable under its phase.
        self.assertEqual(self.w.cells(),[])
        with self.w.db() as db:
            kept=db.execute('SELECT COUNT(*) FROM grid_cells WHERE phase=?',(phases,)).fetchone()[0]
        self.assertEqual(kept,1)
        self.assertEqual((self.w.grid.lat_step,self.w.grid.lon_step),(.25,.5))

    def test_unchanged_district_does_not_create_a_phase(self):
        phases=len(self.w.phases())
        self.app.api('/api/work/centre',{'lat':self.lat,'lon':self.lon})
        self.assertEqual(len(self.w.phases()),phases)

    def test_fit_area_covers_every_recorded_fix(self):
        from geographiclib.geodesic import Geodesic
        geod=Geodesic(6378245,1/298.3)
        with self.assertRaises(ValueError):self.w.fit_area()
        # A line of fixes 200 km long: the centre has to sit on the line, not at the
        # scenario origin, and the radius has to reach both ends.
        legs=[geod.Direct(self.lat,self.lon,45,d) for d in (0,50000,100000,150000,200000)]
        self.w.start({'name':'Переход'},DEFAULT_MODEL)
        for i,leg in enumerate(legs):
            row=self.reading(i);row|={'gnss_lat':leg['lat2'],'gnss_lon':leg['lon2']}
            self.w.write(row,clock=i*2)
        self.w.command('stop')
        fit=self.w.fit_area()
        self.assertEqual(fit['points'],len(legs))
        furthest=max(geod.Inverse(fit['lat'],fit['lon'],leg['lat2'],leg['lon2'])['s12'] for leg in legs)
        self.assertLess(furthest,101000)
        self.assertGreaterEqual(fit['radius'],furthest)
        self.assertEqual(fit['radius']%10000,0)
        # The suggestion is usable as it stands.
        grid=Grid(self.app.works.set_centre(self.app.work['id'],{'lat':fit['lat'],'lon':fit['lon'],'cell':25000,'radius':fit['radius']}))
        for leg in legs:grid.key(leg['lat2'],leg['lon2'])

    def test_a_cell_name_reads_as_degrees_and_minutes(self):
        self.assertEqual(Grid.label(57.5,20.),'5730N02000E')
        self.assertEqual(Grid.label(-57.5,-20.),'5730S02000W')
        self.assertEqual(Grid.corner('5730N02000E'),(57.5,20.))
        for bad in ('0:0','5730X02000E','5730N02000',''):
            with self.assertRaises(ValueError):Grid.corner(bad)
        # A cell is named after its north-west corner, so 5730N02000E runs south from
        # 57 degrees 30 minutes. Its corners are listed south-west, south-east,
        # north-east, north-west.
        self.assertEqual(self.w.grid.polygon('5730N02000E'),[[57.,20.],[57.,21.],[57.5,21.],[57.5,20.]])
        self.assertEqual(self.w.grid.centre('5730N02000E'),[57.25,20.5])
        with self.assertRaises(ValueError):self.w.grid.key(0,0)

    def test_dr_seed_disambiguates_between_two_approved_cells(self):
        # A precise (DR/GNSS) seed deterministically selects a single
        # candidate cell by grid key; genuine multi-cell ambiguity (>1 match) is only
        # possible in the blind, no-position-estimate path (see test below).
        raw=self.reading();self.record([(.4,-.7)])
        lat,lon=self.east();a,b=Reference(DEFAULT_MODEL).calculate(lat,lon)
        other=self.reading(4);other|={'gnss_lat':lat,'gnss_lon':lon,'ref1':a,'ref2':b,'delta1':a-raw['lp1'],'delta2':b-raw['lp2']}
        self.w.start({},DEFAULT_MODEL);self.w.write(other,clock=0);self.w.command('stop')
        cells=self.w.build({},DEFAULT_MODEL)['cells'];self.w.approve({'cells':[c['cell'] for c in cells]})
        self.w.options({'apply':True,'position_source':'rns'})
        row={k:v for k,v in raw.items() if not k.startswith('gnss')}
        row['dr_lat'],row['dr_lon']=raw['gnss_lat'],raw['gnss_lon']
        result=self.w.correct(row,DEFAULT_MODEL)
        self.assertEqual(result['correction_status'],'Применена');self.assertEqual(result['cell'],self.CELL)

    def test_blind_rns_correction_still_works_without_any_dr_or_gnss(self):
        raw=self.reading();self.record([(.4,-.7)])
        cells=self.w.build({},DEFAULT_MODEL)['cells'];self.w.approve({'cells':[c['cell'] for c in cells]})
        self.w.options({'apply':True,'position_source':'rns'})
        row={k:v for k,v in raw.items() if not k.startswith('gnss')}
        result=self.w.correct(row,DEFAULT_MODEL)
        self.assertEqual(result['correction_status'],'Применена')

    def test_dr_falls_back_to_blind_scan_when_dr_drift_fails_tight_gate(self):
        # A modest DR drift (tens of metres - plausible after a few minutes without
        # GNSS) must not make the correction *less* reliable than having no DR at all:
        # it should fall back to the blind per-cell-centre scan, not give up.
        raw=self.reading();self.record([(.4,-.7)])
        cells=self.w.build({},DEFAULT_MODEL)['cells'];self.w.approve({'cells':[c['cell'] for c in cells]})
        self.w.options({'apply':True,'position_source':'rns'})
        row={k:v for k,v in raw.items() if not k.startswith('gnss')}
        from calibration.workflow import SK42_GEODESIC
        drifted=SK42_GEODESIC.Direct(raw['gnss_lat'],raw['gnss_lon'],0,60)  # 60 m north
        row['dr_lat'],row['dr_lon']=drifted['lat2'],drifted['lon2']
        result=self.w.correct(row,DEFAULT_MODEL)
        self.assertEqual(result['correction_status'],'Применена')

    def test_time_filter_is_utc_inclusive_and_circular_course_is_not_180(self):
        self.w.start({},DEFAULT_MODEL)
        a=self.reading();a['cog']=359;self.w.write(a,clock=0)
        b=self.reading(1);b['cog']=1;self.w.write(b,clock=2);self.w.command('stop')
        self.assertEqual(len(self.w.rows({'end':'2026-11-10T12:00:00Z'})),1)
        self.assertEqual(len(self.w.rows({'start':'2026-11-10T15:00:01+03:00'})),1)
        self.assertLess(min(self.w.summary({})['metrics']['cog']['mean'],360-self.w.summary({})['metrics']['cog']['mean']),1e-6)
        with self.assertRaises(ValueError):self.w.rows({'start':'bad'})

    def test_existing_points_appear_in_analysis_once_and_keep_original_samples(self):
        from calibration.core import Sample
        a=self.reading();p=self.app.save_point('14','calibration',[Sample(a['source_time'],a['gnss_lat'],a['gnss_lon'],a['lp1'],a['lp2'])],DEFAULT_MODEL)
        self.assertEqual(len(self.w.rows()),1)
        restarted=opened(self.root)
        self.assertEqual(len(restarted.workflow.rows()),1);self.assertEqual(restarted.points()[0]['id'],p['id'])
        self.assertEqual(restarted.workflow.rows()[0]['source_time'],a['source_time']);self.assertIsNone(restarted.workflow.rows()[0]['utc'])

    def test_model_change_creates_new_phase_and_preserves_old_readings(self):
        self.record([(.4,-.7)]);old=self.w.phase()['id'];model=copy.deepcopy(DEFAULT_MODEL);model['delay1']+=.1
        self.app.api('/api/model',{'model':model});self.assertGreater(self.w.phase()['id'],old)
        self.assertEqual(self.w.rows()[0]['model_version'],fingerprint(DEFAULT_MODEL));self.assertEqual(self.app.model()['delay1'],10.1)

    def test_csv_is_compact_and_database_retains_correction_provenance(self):
        row=self.reading();self.record([(.4,-.7)]);cell=self.w.build({},DEFAULT_MODEL)['cells'][0];self.w.approve({'cells':[cell['cell']]});self.w.options({'apply':True,'position_source':'gnss'})
        corrected=row|self.w.correct(row,DEFAULT_MODEL)
        record=self.w.start({},DEFAULT_MODEL);self.w.write(corrected,clock=0);self.w.command('stop')
        import csv
        with (self.app.workflow.file_path(record)).open(encoding='utf-8-sig') as f:data=list(csv.DictReader(f,delimiter=';'))[0]
        self.assertEqual(float(data['РНС ЛП1, мкс']),round(row['lp1'],3))
        self.assertEqual(len(data),16)
        stored=self.w.rows()[-1]
        self.assertNotEqual(stored['lp1'],stored['corrected_lp1'])
        self.assertTrue(stored['grid_version'])

    def test_exact_lp_seed_does_not_hide_degenerate_station_geometry(self):
        model=copy.deepcopy(DEFAULT_MODEL);model['slave1']=model['master'];model['slave2']=model['master']
        ref=Reference(model);a,b=ref.calculate(self.lat,self.lon)
        with self.assertRaisesRegex(ValueError,'геометрия'):ref.solve(a,b,self.lat,self.lon)

    def test_stale_rns_measurement_is_not_kept_fresh_by_gnss(self):
        import time
        c=self.app.capture;c.config={'model':DEFAULT_MODEL,'tolerance':2}
        c.state|={'running':True,'gnss':{'fix':{'lat':self.lat,'lon':self.lon},'fix_received':time.monotonic()},'rns':{'lp_received':time.monotonic()-10},'measurement':self.reading()}
        self.assertIsNone(c.snapshot()['measurement'])

    def test_gnss_motion_and_date_reach_display_and_record_row(self):
        c=self.app.capture;c.config={'model':DEFAULT_MODEL,'tolerance':2};c.state|={'running':True,'gnss':{},'rns':{},'ports':{'gnss':'test'}}
        c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,5.50,359.9,101126,,,A'))
        row=c.snapshot()['measurement'];self.assertEqual(row['cog'],359.9);self.assertEqual(row['sog'],5.5);self.assertTrue(row['utc'].startswith('2026-11-10T12:00:00'))
