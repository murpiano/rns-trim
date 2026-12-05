import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import threading
from datetime import datetime, timedelta
import unittest
from calibration.core import nmea_fields,nmea_rma
from calibration.geometry import DEFAULT_MODEL
from calibration.live import sentence
from helper import opened

# Synthetic fixture, unrelated to the connected receivers or their current position.
BODY='MRRMA,A,6005.7400,N,02603.2690,E,00689.100,02655.500,00.0,000.0,,,A'


class RmaTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.app=opened(Path(self.temp.name));self.c=self.app.capture
        self.c.config={'model':copy.deepcopy(DEFAULT_MODEL),'mapping':{},'tolerance':2}
        self.c.state|={'running':True,'gnss':{},'rns':{},'ports':{'gnss':'COM5','rns':'COM2'}}
    def tearDown(self):self.app.capture.stop();self.temp.cleanup()
    def test_rnp_history_is_independent_of_gnss_and_receiver_solution(self):
        self.c.config['model']['rns2_datum']='sk42'
        self.c.consume('rns',sentence(BODY))
        self.c.consume('rns2',sentence(BODY))
        snap=self.c.snapshot()
        for role in ('rns','rns2'):
            self.assertEqual(len(snap['rnp_positions'][role]),1)
            self.assertEqual(snap['rnp_positions'][role][0]['lp1'],689.1)
            self.assertEqual(snap['rnp_positions'][role][0]['lp2'],2655.5)
        self.assertIsNone(self.c.latest)
        self.c.consume('rns',sentence(BODY.replace('RMA,A,','RMA,V,')))
        self.assertEqual(len(self.c.snapshot()['rnp_positions']['rns']),1)

    def test_second_receiver_track_preserves_reported_position_and_lp(self):
        self.c.config['rns2']={'port':'COM3'}
        self.c.config['model']['rns2_datum']='sk42'
        self.c.state['ports']['rns2']='COM3'
        self.c.consume('rns2',sentence(BODY))
        self.assertIn('map_position',self.c.snapshot()['rns2']['reported_fix'])
        row=self.c.recording_fallback()
        self.assertAlmostEqual(row['rns2_lat'],60+5.74/60)
        self.assertEqual(row['rns2_lp1'],689.1)
        self.assertEqual(row['rns2_quality'],'valid')
        rec=self.app.api('/api/logger/start',{'name':'Трек','interval':1})
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,5.50,359.9,101126,,,A'))
        self.c.consume('rns',sentence(BODY))
        self.app.api('/api/logger/stop',{})
        rows=self.app.workflow.rows({'recordings':[rec['id']]})
        self.assertTrue(rows);self.assertEqual(rows[0]['rns2_lp1'],689.1)
        self.assertAlmostEqual(rows[0]['rns2_lat'],60+5.74/60)
        track=self.app.workflow.track_rows(rec['id'])['rows'][0]
        self.assertEqual(track['rns2_lp1'],689.1)
        self.assertAlmostEqual(track['rns2_lat'],60+5.74/60)
        converted=self.app.workflow.track_rows(rec['id'],datum='wgs84')['rows'][0]
        self.assertNotEqual(converted['rns2_lat'],track['rns2_lat'])
        analysis=self.app.api('/api/processing/track-analysis',{'recording':rec['id'],'rns_datum':'sk42','fields':['rns2_delta1','rns2_north']})
        self.assertEqual(analysis['rows'][0]['rns2_lp1'],689.1)
        self.assertIsNotNone(analysis['rows'][0]['rns2_view_lat'])
        self.assertIsNotNone(analysis['rows'][0]['rns2_delta1'])

    def test_second_receiver_missing_and_invalid_are_not_relabelled_valid(self):
        self.c.config['rns2']={'port':'COM3'}
        self.c.config['model']['rns2_datum']='sk42'
        self.assertEqual(self.c.recording_fallback()['rns2_quality'],'missing')
        self.c.consume('rns2',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        row=self.c.recording_fallback()
        self.assertEqual(row['rns2_quality'],'invalid')
        self.assertEqual(row['rns2_lp1'],689.1)
        self.assertAlmostEqual(row['rns2_lat'],60+5.74/60)

    def test_invalid_coordinates_and_lp_are_recorded_for_all_receivers(self):
        self.c.config['rns2']={'port':'COM3'}
        self.c.config['model']['gnss_datum']='sk42'
        self.c.config['model']['rns2_datum']='sk42'
        self.c.state['ports']['rns2']='COM3'
        record=self.app.api('/api/logger/start',{'name':'Трек','interval':1})
        self.c.consume('gnss',sentence('GNRMC,120000.00,V,6001.740,N,02703.269,E,5.50,359.9,101126,,,N'))
        self.c.consume('rns',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        self.c.consume('rns2',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        row=self.c.recording_fallback()
        self.assertEqual([row[k] for k in ('gnss_quality','rns_quality','rns2_quality')],['invalid']*3)
        self.assertAlmostEqual(row['gnss_lat'],60+1.74/60)
        self.assertAlmostEqual(row['receiver_lat'],60+5.74/60)
        self.assertAlmostEqual(row['rns2_lat'],60+5.74/60)
        self.assertIsNone(self.c.latest)
        self.app.measurement(row)
        saved=self.app.workflow.track_rows(record['id'])['rows'][0]
        for key in ('gnss_lat','receiver_lat','rns2_lat','lp1','rns2_lp1','gnss_quality','rns_quality','rns2_quality'):
            self.assertEqual(saved[key],row[key])
        self.app.api('/api/logger/stop',{})

    def test_invalid_gga_and_rmc_keep_positions_without_inventing_lp(self):
        self.c.config['model']['gnss_datum']='sk42'
        self.c.config['model']['rns2_datum']='sk42'
        self.c.config['rns2']={'port':'COM3'}
        self.c.state['ports']['rns2']='COM3'
        invalid=sentence('GNGGA,120000,6001.740,N,02703.269,E,0,00,99.99,,,,,,')
        for role in ('gnss','rns','rns2'):self.c.consume(role,invalid)
        row=self.c.recording_fallback()
        self.assertEqual([row[k] for k in ('gnss_quality','rns_quality','rns2_quality')],['invalid']*3)
        for key in ('gnss_lat','receiver_lat','rns2_lat'):self.assertAlmostEqual(row[key],60+1.74/60)
        self.assertNotIn('lp1',row);self.assertNotIn('rns2_lp1',row)
        self.assertIsNone(self.c.latest)

    def test_rma_sentence_decodes_td_and_reported_position(self):
        data=nmea_rma(nmea_fields(sentence(BODY)))
        self.assertTrue(data['valid']);self.assertEqual(data['lp1'],689.1);self.assertEqual(data['lp2'],2655.5)
        self.assertAlmostEqual(data['position']['lat'],60+5.74/60);self.assertEqual(data['position']['cog'],0);self.assertEqual(data['position']['sog'],0)
    def test_rma_autodetection_displays_rns_without_gnss_outside_grid_region(self):
        self.app.work.update(lat=0.,lon=0.)
        self.c.consume('rns',sentence(BODY));s=self.c.snapshot()
        self.assertEqual(s['mapping'],{'sentence':'MRRMA','lp1':6,'lp2':7,'time':0})
        self.assertEqual(s['rns']['lp1'],689.1);self.assertIsNone(s['rns']['error'])
        self.assertIsNotNone(s['measurement']);self.assertNotIn('gnss_lat',s['measurement'])
        self.assertIn('receiver_lat',s['measurement']);self.assertIn('rns_lat',s['measurement'])
        self.assertEqual(s['measurement']['time_source'],'Приём РНС')
        self.assertIn('модели',s['rns']['model_warning'])
    def test_invalid_gnss_does_not_erase_autonomous_rns(self):
        self.c.consume('rns',sentence(BODY));original=self.c.snapshot()['measurement']
        for body in ('GNGGA,120000,,,,,0,00,99.99,,,,,,','GNRMC,120000,V,,,,,,,101126,,,N'):
            self.c.consume('gnss',sentence(body))
            self.assertEqual(self.c.snapshot()['measurement'],original)
        self.assertEqual(self.c.state['gnss']['satellites'],0)
    def test_invalid_rma_status_preserves_raw_lp_but_no_navigation_solution(self):
        self.c.consume('rns',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        s=self.c.snapshot();self.assertEqual(s['rns']['lp1'],689.1);self.assertIsNone(s.get('measurement'))
        self.assertIsNone(s['rns']['reported_fix']);self.assertIn('недостовер',s['rns']['error'])
    def test_track_keeps_timed_rows_with_invalid_and_missing_rns(self):
        record=self.app.api('/api/logger/start',{'name':'Трек','interval':1})
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,5.50,359.9,101126,,,A'))
        self.c.consume('rns',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        deadline=time.monotonic()+4
        while self.app.workflow.status()['count']<1 and time.monotonic()<deadline:time.sleep(.05)
        rows=self.app.workflow.rows({'recordings':[record['id']]});self.assertGreaterEqual(len(rows),1)
        self.assertEqual(rows[0]['rns_quality'],'invalid');self.assertEqual(rows[0]['lp1'],689.1)
        self.assertIsNotNone(rows[0]['gnss_lat']);self.assertIsNotNone(rows[0]['receiver_lat'])
        deadline=time.monotonic()+4
        while self.app.workflow.status()['count']<3 and time.monotonic()<deadline:time.sleep(.05)
        self.app.api('/api/logger/pause',{});count=self.app.workflow.status()['count'];time.sleep(1.4)
        self.assertEqual(self.app.workflow.status()['count'],count)
        self.app.api('/api/logger/resume',{});deadline=time.monotonic()+4
        while self.app.workflow.status()['count']==count and time.monotonic()<deadline:time.sleep(.05)
        self.app.api('/api/logger/stop',{})
        rows=self.app.workflow.rows({'recordings':[record['id']]});self.assertGreater(len(rows),count)
        self.assertTrue(any(row.get('rns_quality')=='missing' and row.get('lp1') is None for row in rows))
        analysis=self.app.api('/api/processing/track-analysis',{'recording':record['id']})
        self.assertIn('lp1',analysis['rows'][0]['suspicions'])
    def test_emulated_gnss_still_records_when_rns_is_invalid(self):
        self.c.state['gnss_emulated']=True
        record=self.app.api('/api/logger/start',{'name':'Трек','interval':1})
        self.c.consume('rns',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,5.50,359.9,101126,,,A'))
        self.app.api('/api/logger/stop',{})
        rows=self.app.workflow.rows({'recordings':[record['id']]})
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['rns_quality'],'invalid')
        self.assertAlmostEqual(rows[0]['lp1'],689.1);self.assertIsNotNone(rows[0]['gnss_lat'])
    def test_recording_continues_beyond_radar_window_during_analysis(self):
        self.c.state['gnss_emulated']=True
        record=self.app.api('/api/logger/start',{'name':'Длинная запись','interval':1})
        self.c.consume('rns',sentence(BODY.replace('MRRMA,A,','MRRMA,V,')))
        errors=[]
        def receive():
            try:
                start=datetime(2026,11,10,12,0,0)
                for i in range(340):
                    stamp=(start+timedelta(seconds=i)).strftime('%H%M%S')
                    self.c.consume('gnss',sentence(f'GNRMC,{stamp}.00,A,6001.740,N,02703.269,E,5.50,359.9,101126,,,A'))
            except Exception as exc:errors.append(exc)
        thread=threading.Thread(target=receive,daemon=True);thread.start()
        while thread.is_alive():
            snapshot=self.c.snapshot()
            self.assertTrue(snapshot['running'])
            self.app.api('/api/processing/track-analysis',{'recording':record['id'],'fields':[]})
            thread.join(.01)
        self.assertEqual(errors,[])
        self.assertEqual(self.app.workflow.status()['count'],340)
        snapshot=self.c.snapshot();self.assertEqual(len(snapshot['gnss_positions']),300)
        self.assertIsNotNone(snapshot['gnss']['fix'])
        self.app.api('/api/logger/stop',{})
        self.assertEqual(len(self.app.workflow.track_rows(record['id'])['rows']),340)

    def test_manual_mapping_is_not_overwritten_by_auto_profile(self):
        self.c.config['mapping']={'sentence':'OTHER','lp1':1,'lp2':2,'time':0}
        self.c.consume('rns',sentence(BODY))
        self.assertEqual(self.c.config['mapping']['sentence'],'OTHER');self.assertNotIn('lp1',self.c.state['rns'])
    def test_invalid_gnss_checksum_does_not_erase_independent_rns(self):
        self.c.consume('rns',sentence(BODY));original=self.c.snapshot()['measurement']
        self.c.consume('gnss','$GNGGA,120000,,,,,0,00,99.99,,,,,,*00')
        self.assertEqual(self.c.snapshot()['measurement'],original)
