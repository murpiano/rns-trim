"""Independent numerical controls for the portable JavaScript calculator."""
import json
from pathlib import Path
import subprocess
import unittest
from calibration.geometry import DEFAULT_MODEL,Reference

ROOT=Path(__file__).resolve().parent.parent
NODE=r"""
const G=require('./geofactor/math.js'),fs=require('fs');
const tasks=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify(tasks.map(t=>{try{return {ok:true,result:G[t.method](...t.args)}}catch(e){return {ok:false,error:e.message}}})));
"""


def run(tasks):
    return json.loads(subprocess.run(['node','-e',NODE],cwd=ROOT,input=json.dumps(tasks),text=True,encoding='utf-8',capture_output=True,check=True).stdout)


class GeofactorTests(unittest.TestCase):
    def setUp(self):self.ref=Reference(DEFAULT_MODEL)
    def test_known_orthogonal_geometry_factor_one(self):
        p={'lat':58.,'lon':23.};stations=[]
        for angle in (45,315,135):
            q=self.ref.geodesic.Direct(p['lat'],p['lon'],angle,100000)
            stations.append({'lat':q['lat2'],'lon':q['lon2']})
        r=run([{'method':'calculate','args':[p,stations,.1,299.53]}])[0]['result']
        self.assertTrue(r['finite']);self.assertAlmostEqual(r['factor'],1,places=10)
        self.assertAlmostEqual(r['crossing'],90,places=9)
        self.assertAlmostEqual(r['rms'],29.953,places=8)
    def test_matches_independent_finite_differences_on_krasovsky(self):
        p={'lat':59.029,'lon':26.0544833333333}
        r=run([{'method':'calculate','args':[p]}])[0]['result']
        columns=[]
        for bearing in (0,90):
            plus=self.ref.geodesic.Direct(p['lat'],p['lon'],bearing,1)
            minus=self.ref.geodesic.Direct(p['lat'],p['lon'],bearing,-1)
            a=self.ref.calculate(plus['lat2'],plus['lon2']);b=self.ref.calculate(minus['lat2'],minus['lon2'])
            columns.append([(a[i]-b[i])*DEFAULT_MODEL['speed']/2 for i in (0,1)])
        a,c=columns[0];b,d=columns[1]
        expected=(a*a+b*b+c*c+d*d)**.5/abs(a*d-b*c)
        self.assertLess(abs(r['factor']/expected-1),1e-6)
        for row,key in zip(r['observations'],('master','slave1','slave2')):
            self.assertAlmostEqual(row['lat'],DEFAULT_MODEL[key]['lat'],places=12)
            self.assertAlmostEqual(row['lon'],DEFAULT_MODEL[key]['lon'],places=12)
    def test_baseline_extension_is_singular(self):
        rows=run([{'method':'calculate','args':[{'lat':0,'lon':-1},[{'lat':0,'lon':i} for i in (0,1,2)]]}])
        self.assertTrue(rows[0]['ok']);self.assertFalse(rows[0]['result']['finite'])
    def test_at_station_has_no_direction(self):
        rows=run([{'method':'calculate','args':[DEFAULT_MODEL['master']]}])
        self.assertFalse(rows[0]['result']['finite']);self.assertIn('совпадает',rows[0]['result']['reason'])
    def test_minutes_comma_hemisphere_and_limits(self):
        tasks=[{'method':'coordinate','args':[58,'0,0','N',True]},
               {'method':'coordinate','args':[25,'0.0','W',False]},
               {'method':'coordinate','args':[0,60,'N',True]},
               {'method':'coordinate','args':[90,.1,'N',True]},
               {'method':'coordinate','args':['',0,'N',True]},
               {'method':'coordinate','args':[60.5,0,'N',True]}]
        r=run(tasks);self.assertAlmostEqual(r[0]['result'],DEFAULT_MODEL['master']['lat'],places=12)
        self.assertLess(r[1]['result'],0);self.assertTrue(all(not t['ok'] for t in r[2:]))
    def test_input_errors_and_zero_sigma(self):
        p={'lat':60.,'lon':27.}
        tasks=[{'method':'calculate','args':[p,None,-.1]},
               {'method':'calculate','args':[p,[],.1]},
               {'method':'calculate','args':[p,None,.1,500]},
               {'method':'calculate','args':[{'lat':91,'lon':0}]}]
        self.assertTrue(all(not r['ok'] for r in run(tasks)))
        zero=run([{'method':'calculate','args':[p,[DEFAULT_MODEL[k] for k in ('master','slave1','slave2')],0]}])[0]
        self.assertTrue(zero['ok']);self.assertEqual(zero['result']['rms'],0)
    def test_bundle_is_single_file_without_external_assets(self):
        text=(ROOT/'dist/geofactor.html').read_text()
        self.assertNotIn('<script src=',text);self.assertNotIn('<link rel="stylesheet"',text)
        self.assertIn('Permission is hereby granted',text)
        self.assertIn('GeographicLib 2.2.0',text)
        for path in ('web/style.css','web/chart-base.js','geofactor/style.css','geofactor/math.js','geofactor/map.js','geofactor/example.js','geofactor/app.js'):
            self.assertTrue((ROOT/path).read_text().replace('</script','<\\/script') in text,'Outdated portable bundle: '+path)

    def test_three_coordinate_formats_and_roundtrips(self):
        tasks=[{'method':'coordinateValue','args':[mode,parts,True]} for mode,parts in [
            ('dms',{'degrees':59,'minutes':1,'seconds':'44,4','hemisphere':'N'}),
            ('dd',{'degrees':'59,029','hemisphere':'S'})]]
        r=run(tasks);self.assertAlmostEqual(r[0]['result'],59.029,places=12);self.assertEqual(r[1]['result'],-59.029)
        for mode in ('dm','dms','dd'):
            for value,latitude in [(59.029,True),(-26.0544833333333,False),(90,True),(-180,False)]:
                parts=run([{'method':'split','args':[value,latitude,mode]}])[0]['result']
                result=run([{'method':'coordinateValue','args':[mode,parts,latitude]}])[0]
                self.assertTrue(result['ok']);self.assertAlmostEqual(result['result'],value,places=9)
    def test_dms_limits_and_rounding_carry(self):
        invalid=[('dms',{'degrees':60,'minutes':1.5,'seconds':0,'hemisphere':'N'}),
                 ('dms',{'degrees':60,'minutes':1,'seconds':60,'hemisphere':'N'}),
                 ('dms',{'degrees':90,'minutes':0,'seconds':.1,'hemisphere':'N'}),
                 ('dd',{'degrees':90.1,'hemisphere':'N'})]
        self.assertTrue(all(not r['ok'] for r in run([{'method':'coordinateValue','args':[m,p,True]} for m,p in invalid])))
        r=run([{'method':'split','args':[59+59/60+59.9999999/3600,True,'dms']}])[0]['result']
        self.assertEqual(r,{'degrees':60,'minutes':0,'seconds':'0.000000','hemisphere':'N'})

    def test_world_offline_assets_cover_both_hemispheres(self):
        land=json.loads((ROOT/'web/world-land.geojson').read_text())
        values=[]
        def walk(value):
            if value and isinstance(value[0],(float,int)):values.append(value)
            else:
                for v in value:walk(v)
        for feature in land['features']:walk(feature['geometry']['coordinates'])
        self.assertLess(min(v[0] for v in values),-179)
        self.assertGreater(max(v[0] for v in values),179)
        self.assertLess(min(v[1] for v in values),-70)
        self.assertGreater(max(v[1] for v in values),70)
        for name in ('web/world-relief.png','geofactor/world-relief.png'):
            self.assertTrue((ROOT/name).read_bytes().startswith(bytes.fromhex('89504e470d0a1a0a')))
