"""Numerical checks against Python GeographicLib and the existing vector contract."""
import json
import math
from pathlib import Path
import subprocess
import unittest
from calibration.workflow import vector

ROOT=Path(__file__).resolve().parent.parent

class GeodesicTests(unittest.TestCase):
    def calculate(self,a,b):
        code="const T=require('./geofactor/geodesic-math.js');const [a,b]=JSON.parse(process.argv[1]);console.log(JSON.stringify(T.inverse(a,b)));"
        return json.loads(subprocess.check_output(['node','-e',code,json.dumps([a,b])],cwd=ROOT,text=True))
    def test_matches_existing_krasovsky_vector(self):
        for a,b in [((59.9,30.2),(60.,29.8)),((0.,179.9),(0.,-179.9)),((-60.,-25.),(-61.,-26.)),((89.,10.),(89.,-170.))]:
            with self.subTest(a=a,b=b):
                r=self.calculate(dict(zip(('lat','lon'),a)),dict(zip(('lat','lon'),b)))
                expected=vector(*a,*b)
                for k in ['distance','bearing','north','east']:self.assertAlmostEqual(r[k],expected[k],places=6)
    def test_meridian_equator_and_coincident(self):
        for a,b,bearing in [((0,0),(0,1),90),((0,0),(1,0),0),((0,0),(-1,0),180)]:
            r=self.calculate(dict(zip(('lat','lon'),a)),dict(zip(('lat','lon'),b)))
            self.assertAlmostEqual(r['bearing'],bearing)
        r=self.calculate({'lat':60,'lon':30},{'lat':60,'lon':30})
        self.assertEqual(r['distance'],0);self.assertIsNone(r['bearing']);self.assertEqual(r['north'],0);self.assertEqual(r['east'],0)
    def test_antipodes_direction_undefined(self):
        for a,b in [({'lat':30,'lon':10},{'lat':-30,'lon':-170}),({'lat':90,'lon':0},{'lat':-90,'lon':0})]:
            r=self.calculate(a,b);self.assertTrue(r['ambiguous']);self.assertIsNone(r['bearing']);self.assertIsNone(r['north']);self.assertIsNone(r['east']);self.assertGreater(r['distance'],20000000)
