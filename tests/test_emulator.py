import copy
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from calibration.emulator import Emulator
from calibration.geometry import DEFAULT_MODEL
from calibration.live import Capture


class EmulatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.capture = Capture(Path(self.temp.name))
        self.model = copy.deepcopy(DEFAULT_MODEL) | {
            'crs':'EPSG:4284','gnss_datum':'wgs84','rns_datum':'sk42','datum_operation':'epsg5044'
        }
        self.emulator = Emulator(self.capture, lambda:self.model)

    def tearDown(self):
        self.emulator.stop(); self.temp.cleanup()

    def test_second_receiver_can_run_without_first_receiver(self):
        self.emulator.prepare({'route':[{'lat':60,'lon':27}], 'rns_emulated':False,
                               'rns2_emulated':True, 'rns_quantum':0})
        snapshot=self.capture.snapshot()
        self.assertTrue(snapshot['rns2']['reported_fix'])
        self.assertGreater(snapshot['rns2']['count'],0)
        self.assertEqual(snapshot['rns']['count'],0)
        self.assertGreater(self.emulator.snapshot()['rns2_sent'],0)

    def test_two_emulated_receivers_keep_separate_streams(self):
        self.emulator.prepare({'route':[{'lat':60,'lon':27}], 'rns_emulated':True,
                               'rns2_emulated':True, 'rns_quantum':0})
        snapshot=self.capture.snapshot()
        self.assertTrue(snapshot['rns']['reported_fix'])
        self.assertTrue(snapshot['rns2']['reported_fix'])
        self.assertIsNot(snapshot['rns'],snapshot['rns2'])

    def test_internal_stream_produces_paired_nmea_and_bias(self):
        route=[{'name':'A','lat':59.029,'lon':26.054},{'name':'B','lat':60.039,'lon':27.064}]
        self.emulator.start({'route':route,'speed_knots':10,'time_scale':10,'gnss_sigma':0,
                             'rns_quantum':0,'bias1':1.25,'bias2':-0.75})
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and self.capture.state.get('last_pair') is None: time.sleep(.02)
        pair=self.capture.state['last_pair']
        self.assertIsNotNone(pair)
        self.assertAlmostEqual(pair['delta1'],1.25,places=4)
        self.assertAlmostEqual(pair['delta2'],-.75,places=4)
        self.assertGreaterEqual(self.capture.state['gnss']['count'],2)
        self.assertGreaterEqual(self.capture.state['rns']['count'],1)
        self.emulator.command('pause'); self.assertEqual(self.emulator.snapshot()['status'],'paused')
        self.emulator.command('resume'); self.assertEqual(self.emulator.snapshot()['status'],'running')

    def test_rns_delays_change_reported_position_and_can_update_when_ready(self):
        from geographiclib.geodesic import Geodesic
        route=[{'lat':59.029,'lon':26.054}]
        self.emulator.prepare({'route':route,'gnss_sigma':0,'rns_quantum':0,'bias1':0,'bias2':0,'rns_emulated':True})
        before=self.capture.snapshot()['rns']['reported_fix']
        geod=Geodesic(6378245,1/298.3)
        self.assertLess(geod.Inverse(route[0]['lat'],route[0]['lon'],before['lat'],before['lon'])['s12'],1)
        self.emulator.update({'bias1':1.25,'bias2':-0.75,'rns_quantum':0})
        snapshot=self.capture.snapshot();after=snapshot['rns']['reported_fix'];pair=snapshot['last_pair']
        self.assertGreater(geod.Inverse(before['lat'],before['lon'],after['lat'],after['lon'])['s12'],10)
        self.assertAlmostEqual(pair['delta1'],1.25,places=4);self.assertAlmostEqual(pair['delta2'],-.75,places=4)
        self.assertLess(geod.Inverse(after['lat'],after['lon'],pair['position']['lat'],pair['position']['lon'])['s12'],1)

    def test_real_gnss_port_drives_rns_without_route_and_updates_delay(self):
        import queue
        from calibration.live import sentence
        class Port:
            def __init__(self):self.queue=queue.Queue();self.is_open=True;self.port='COM61'
            @property
            def in_waiting(self):return 1
            def read(self,n):
                try:return self.queue.get(timeout=.05)
                except queue.Empty:return b''
            def close(self):self.is_open=False
        port=Port()
        with patch('calibration.serial_transport.open_port',return_value=port) as opened:
            result=self.emulator.prepare({'route':[], 'physical_gnss':{'port':'COM61','baud':9600,'bits':8,'parity':'N','stop':1},'rns_emulated':True,'rns_quantum':0,'bias1':0,'bias2':0})
            self.assertEqual(result['status'],'running');self.assertFalse(result['gnss_emulated']);self.assertTrue(self.capture.state['running']);opened.assert_called_once()
            port.queue.put((sentence('GNGGA,120000,5901.7400,N,02603.2690,E,1,10,0.9,5,M,0,M,,')+'\r\n').encode())
            deadline=time.monotonic()+3
            while time.monotonic()<deadline and self.capture.state.get('last_pair') is None:time.sleep(.02)
            initial=self.capture.snapshot();self.assertIsNotNone(initial['gnss']['fix']);self.assertIsNotNone(initial['rns']['reported_fix']);self.assertAlmostEqual(initial['last_pair']['delta1'],0,places=3)
            self.emulator.update({'bias1':1.25,'bias2':-.75,'rns_quantum':0})
            deadline=time.monotonic()+3
            while time.monotonic()<deadline and abs((self.capture.snapshot().get('last_pair') or {}).get('delta1',0)-1.25)>.01:time.sleep(.02)
            changed=self.capture.snapshot();self.assertAlmostEqual(changed['last_pair']['delta1'],1.25,places=3);self.assertAlmostEqual(changed['last_pair']['delta2'],-.75,places=3)
            self.assertNotEqual(initial['rns']['reported_fix']['lat'],changed['rns']['reported_fix']['lat'])
            self.assertEqual(self.emulator.snapshot()['gnss_sent'],0)
            port.queue.put((sentence('GNGGA,120001,5901.7400,N,02603.2690,E,0,00,99.9,5,M,0,M,,')+'\r\n').encode())
            deadline=time.monotonic()+3
            while time.monotonic()<deadline and self.capture.snapshot()['gnss']['fix'] is not None:time.sleep(.02)
            self.assertIsNone(self.capture.snapshot()['gnss']['fix'])
            sent=self.emulator.snapshot()['rns_sent'];time.sleep(.2)
            self.assertEqual(self.emulator.snapshot()['rns_sent'],sent)
            port.queue.put((sentence('GNGGA,120002,6001.7500,N,02603.2690,E,1,10,0.9,5,M,0,M,,')+'\r\n').encode())
            deadline=time.monotonic()+3
            while time.monotonic()<deadline and self.emulator.snapshot()['rns_sent']==sent:time.sleep(.02)
            self.assertGreater(self.emulator.snapshot()['rns_sent'],sent)
            self.emulator.stop();self.assertFalse(port.is_open)

    def test_accepts_stationary_route_with_one_point(self):
        self.emulator.start({'route':[{'lat':60,'lon':27}], 'gnss_sigma':0, 'rns_quantum':0})
        self.assertEqual(self.emulator.snapshot()['position']['lat'], 60)

    def test_live_speed_and_time_scale_update_without_restart(self):
        result=self.emulator.start({'route':[{'lat':60,'lon':27},{'lat':60.1,'lon':27.1}],
                                    'speed_knots':2,'time_scale':1,'gnss_sigma':0,'rns_quantum':0,
                                    'start_time':'2026-11-20T08:15:30Z'})
        self.assertEqual(result['start_time'],'2026-11-20T08:15:30+00:00')
        changed=self.emulator.update({'speed_knots':12,'time_scale':25})
        self.assertEqual(changed['speed_knots'],12)
        self.assertEqual(changed['time_scale'],25)
        self.assertEqual(changed['status'],'running')

    def test_target_index_and_paused_route_update(self):
        route=[{'id':'a','name':'A','lat':60,'lon':27},{'id':'b','name':'B','lat':60.1,'lon':27.1},
               {'id':'c','name':'C','lat':60.2,'lon':27.2}]
        started=self.emulator.start({'route':route,'speed_knots':.1,'time_scale':.1,'gnss_sigma':0,'rns_quantum':0})
        self.assertEqual(started['target_index'],1)
        self.emulator.command('pause')
        changed=copy.deepcopy(route);changed[1]['lat']=60.15
        with self.assertRaises(ValueError):self.emulator.update_route(changed)
        changed=copy.deepcopy(route);changed[2]['lat']=60.25
        updated=self.emulator.update_route(changed)
        self.assertEqual(updated['status'],'paused')
        self.assertEqual(updated['route'][2]['lat'],60.25)
        self.emulator.command('resume')
        deadline=time.monotonic()+1
        while time.monotonic()<deadline and self.emulator.snapshot()['route'][2]['lat']!=60.25:time.sleep(.01)
        self.assertEqual(self.emulator.snapshot()['target_index'],1)

    def test_accelerated_run_samples_every_simulated_second(self):
        stamps=[]
        emit=self.emulator._emit
        def spy(role,line):
            if role=='gnss' and line.startswith('$GNRMC'):stamps.append(line.split(',')[1])
            return emit(role,line)
        self.emulator._emit=spy
        self.emulator.start({'route':[{'lat':60,'lon':27},{'lat':60.9,'lon':27}],'speed_knots':20,
                             'time_scale':60,'gnss_sigma':0,'rns_quantum':0,'start_time':'2026-11-24T10:00:00Z'})
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and len(stamps)<30: time.sleep(.05)
        self.emulator.command('pause')
        def seconds(value):return int(value[0:2])*3600+int(value[2:4])*60+float(value[4:])
        values=[seconds(item) for item in stamps[:30]]
        self.assertGreaterEqual(len(values),30)
        self.assertEqual({round(b-a,6) for a,b in zip(values,values[1:])},{1.0})

    def test_point_ahead_is_followed_while_running_without_identifiers(self):
        # The saved route carries no identifiers, the map sends them back with one.
        route=[{'name':'A','lat':60,'lon':27},{'name':'B','lat':60.1,'lon':27},{'name':'C','lat':60.2,'lon':27}]
        self.emulator.start({'route':route,'speed_knots':80,'time_scale':100,'gnss_sigma':0,'rns_quantum':0})
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and self.emulator.snapshot()['target_index']<1: time.sleep(.05)
        self.assertEqual(self.emulator.snapshot()['target_index'],1)
        moved=[dict(point,id=point['name'].lower()) for point in route]
        moved[2]['lon']=28.0
        self.assertEqual(self.emulator.update_route(moved)['route'][2]['lon'],28.0)
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and self.emulator.snapshot()['position']['lon']<27.05: time.sleep(.05)
        self.assertGreater(self.emulator.snapshot()['position']['lon'],27.05)

    def test_prepare_waits_for_start_and_stop_resets_without_disconnect(self):
        route=[{'name':'A','lat':60,'lon':27},{'name':'B','lat':60.1,'lon':27.1}]
        ready=self.emulator.prepare({'route':route,'speed_knots':8,'time_scale':1,
                                     'gnss_sigma':0,'rns_quantum':0,'rns_emulated':False,
                                     'start_time':'2026-11-20T08:15:30Z'})
        self.assertEqual(ready['status'],'ready')
        self.assertFalse(ready['rns_emulated'])
        self.assertTrue(self.capture.state['running'])
        prepared_count=self.capture.state['gnss']['count']
        self.assertEqual(prepared_count,2)
        time.sleep(.05)
        self.assertEqual(self.capture.state['gnss']['count'],prepared_count)
        running=self.emulator.start({'route':route,'speed_knots':8,'time_scale':1,
                                     'gnss_sigma':0,'rns_quantum':0,'rns_emulated':False,
                                     'start_time':'2026-11-20T09:00:00Z'})
        self.assertEqual(running['status'],'running')
        deadline=time.monotonic()+1
        while time.monotonic()<deadline and self.capture.state['gnss']['count']<1:time.sleep(.02)
        reset=self.emulator.command('stop')
        self.assertEqual(reset['status'],'ready')
        self.assertEqual(reset['position']['lat'],route[0]['lat'])
        self.assertEqual(reset['elapsed'],0)
        self.assertTrue(self.capture.state['running'])

    def test_gnss_only_emulation_does_not_mark_or_feed_rns(self):
        self.emulator.start({'route':[{'lat':60,'lon':27}], 'gnss_sigma':0, 'rns_quantum':0,
                             'rns_emulated':False})
        deadline=time.monotonic()+1
        while time.monotonic()<deadline and self.capture.state['gnss']['count']<1:time.sleep(.02)
        self.assertGreater(self.capture.state['gnss']['count'],0)
        self.assertEqual(self.capture.state['rns']['count'],0)
        self.assertNotIn('rns',self.capture.state['ports'])

    def test_each_receiver_uses_selected_input_datum(self):
        route=[{'lat':59.029,'lon':26.054},{'lat':60.030,'lon':27.055}]
        self.emulator.start({'route':route,'speed_knots':8,'time_scale':1,'gnss_sigma':0,'rns_quantum':0,
                             'gnss_datum':'sk42','rns_datum':'wgs84'})
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and self.capture.state.get('last_pair') is None:time.sleep(.02)
        self.assertEqual(self.capture.state['gnss']['fix']['input_datum'],'sk42')
        self.assertEqual(self.capture.state['rns']['reported_fix']['input_datum'],'wgs84')
        self.assertAlmostEqual(self.capture.state['gnss']['fix']['lat'],route[0]['lat'],places=4)
        self.assertAlmostEqual(self.capture.state['rns']['reported_fix']['lat'],route[0]['lat'],places=4)

    def test_external_outputs_are_opened_for_independent_roles(self):
        class Writer:
            def __init__(self, port, role):self.port=port;self.role=role
            def close(self):pass
        with patch('calibration.serial_transport.open_output',side_effect=lambda port,role,**_:Writer(port,role)) as opened:
            writers=self.emulator._open_writers({'gnss_port':'COM11','rns_port':'COM13','gnss_baud':9600,'rns_baud':4800})
        self.assertEqual([(writer.port,writer.role) for writer in writers],[('COM11','gnss'),('COM13','rns')])
        self.assertEqual([call.kwargs['baudrate'] for call in opened.call_args_list],[9600,4800])


if __name__ == '__main__': unittest.main()
