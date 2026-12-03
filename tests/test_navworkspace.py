import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.navworkspace import MapWorkspace
from calibration.navigation import Navigation

class MapWorkspaceTests(unittest.TestCase):
    def test_routes_description_persistence_and_revision_conflict(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read();doc['routes']=[{'id':'r1','name':'Маршрут','manager_order':6,'deleted':False}]
            doc['points']=[{'id':'p1','name':'Точка','route':'r1','lat':60.,'lon':30.,'symbol':'flag','order':1,'description':'Описание','created_at':'2026-01-01T12:00:00Z','deleted':False}]
            saved=store.save(doc);self.assertEqual(saved['revision'],1);self.assertEqual(saved['routes'][0]['manager_order'],6);self.assertEqual(MapWorkspace(folder).read()['points'][0]['description'],'Описание');self.assertEqual(MapWorkspace(folder).read()['points'][0]['created_at'],'2026-01-01T12:00:00Z')
            with self.assertRaisesRegex(ValueError,'другом окне'):store.save(doc)
            self.assertEqual(store.read(),saved);self.assertFalse((Path(folder)/'navigation.lock').exists())

    def test_empty_route_visibility_and_extended_symbol_persist(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['routes']=[{'id':'empty','name':'Пустой маршрут','visible':False,'deleted':False}]
            saved=store.save(doc)
            self.assertEqual(saved['routes'][0]['visible'],False)
            self.assertEqual(saved['points'],[])
            saved['points']=[{'id':'anchor','name':'Якорная','route':'empty','lat':60.,'lon':30.,'symbol':'anchor:#d92d20','order':1,'description':'','deleted':False}]
            self.assertEqual(store.save(saved)['points'][0]['symbol'],'anchor:#d92d20')
    def test_invalid_document_leaves_previous_data(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);saved=store.save(store.read())
            for mutate in [lambda d:d['display']['gnss'].update(color='red'),lambda d:d.update(points=[{'id':'p','name':'P','lat':float('nan'),'lon':0,'symbol':'circle','order':1}]),lambda d:d.update(routes=[{'id':'../x','name':'x'}])]:
                with self.subTest(mutate=mutate):
                    d=copy.deepcopy(saved);mutate(d)
                    with self.assertRaises(ValueError):store.save(d)
                    self.assertEqual(store.read(),saved)
    def test_import_existing_sk42_points_without_modifying_database(self):
        with TemporaryDirectory() as folder:
            nav=Navigation(Path(folder));p=nav.waypoint({'name':'Старая точка','lat':60,'lon':30})
            store=MapWorkspace(folder);doc=store.read();self.assertEqual(doc['points'][0]['id'],p['id']);self.assertIsNone(doc['points'][0]['route'])
            doc['points'][0]['name']='Изменена';store.save(doc)
            self.assertEqual(nav.snapshot()['waypoints'][0]['name'],'Старая точка')
    def test_layer_persists_and_route_point_must_share_layer(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['layers']=[{'id':'survey','name':'Съёмка','visible':False}]
            doc['routes']=[{'id':'r1','name':'Маршрут','layer':'survey','deleted':False}]
            doc['points']=[{'id':'p1','name':'Точка','route':'r1','layer':'survey','lat':60.,'lon':30.,'symbol':'circle','order':1,'description':'','deleted':False}]
            saved=store.save(doc)
            self.assertEqual(saved['layers'][0]['visible'],False)
            self.assertEqual(MapWorkspace(folder).read()['points'][0]['layer'],'survey')
            saved['points'][0]['layer']='base'
            with self.assertRaisesRegex(ValueError,'одном слое'):store.save(saved)

    def test_point_names_are_unique_inside_each_route(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['routes']=[{'id':'r1','name':'Первый','deleted':False},{'id':'r2','name':'Второй','deleted':False}]
            point=lambda point_id,route:{'id':point_id,'name':'1','route':route,'lat':60.,'lon':30.,'symbol':'circle','order':1,'description':'','deleted':False}
            doc['points']=[point('p1','r1'),point('p2','r2')]
            saved=store.save(doc);self.assertEqual(len(saved['points']),2)
            saved['points'].append(point('p3','r2'))
            with self.assertRaisesRegex(ValueError,'одного маршрута'):store.save(saved)

    def test_active_point_requires_name(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['points']=[{'id':'p1','name':'','route':None,'lat':60.,'lon':30.,'symbol':'circle','order':1,'description':'','deleted':False}]
            with self.assertRaisesRegex(ValueError,'название'):store.save(doc)

    def test_soft_delete_restore_and_unknown_route(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read();p={'id':'p','name':'Точка','route':'missing','lat':1,'lon':2,'symbol':'circle','order':1,'description':'','deleted':False};doc['points']=[p]
            with self.assertRaisesRegex(ValueError,'Маршрут'):store.save(doc)
            p['route']=None;saved=store.save(doc);saved['points'][0]['deleted']=True;saved=store.save(saved);self.assertTrue(saved['points'][0]['deleted'])
            saved['points'][0]['deleted']=False;self.assertFalse(store.save(saved)['points'][0]['deleted'])

    def test_point_labels_manager_order_and_path_styles_persist(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['points']=[{'id':'p1','name':'Точка','route':None,'lat':60.,'lon':30.,'symbol':'circle:#125c78','order':1,'manager_order':3,'description':'','visible':False,'show_label':True,'deleted':False}]
            doc['paths']=[{'id':'path1','name':'Промер','session':'session1','layer':'base','visible':True,'deleted':False,'interval':5,'position_source':'rns','styles':{
                'gnss':{'visible':True,'color':'#125c78','width':2,'line':'solid','layer':'base'},
                'rns':{'visible':True,'color':'#b35729','width':3,'line':'dashed','layer':'base'}}}]
            doc['current_path']='path1'
            saved=store.save(doc)
            self.assertTrue(saved['points'][0]['show_label'])
            self.assertFalse(saved['points'][0]['visible'])
            self.assertEqual(saved['points'][0]['manager_order'],3)
            self.assertEqual(saved['paths'][0]['styles']['rns']['color'],'#b35729')
            self.assertEqual(saved['paths'][0]['interval'],5)
            self.assertEqual(saved['paths'][0]['position_source'],'rns')
            self.assertEqual(saved['paths'][0]['coordinate_datum'],'sk42')
            saved['paths'][0].update(coordinate_datum='wgs84',coordinate_format='dm')
            saved=store.save(saved)
            self.assertEqual(saved['paths'][0]['coordinate_datum'],'wgs84')
            self.assertEqual(saved['paths'][0]['coordinate_format'],'dm')
            invalid=copy.deepcopy(saved);invalid['paths'][0]['coordinate_datum']='unknown'
            with self.assertRaises(ValueError):store.save(invalid)
            self.assertEqual(saved['current_path'],'path1')
            self.assertEqual(MapWorkspace(folder).read()['paths'][0]['name'],'Промер')

    def test_track_description_persists_and_old_tracks_remain_compatible(self):
        with TemporaryDirectory() as folder:
            store=MapWorkspace(folder);doc=store.read()
            doc['paths']=[{'id':'track1','name':'Трек','session':'session1','description':'Описание трека','show_label':True}]
            saved=store.save(doc)
            self.assertEqual(MapWorkspace(folder).read()['paths'][0]['description'],'Описание трека')
            self.assertTrue(MapWorkspace(folder).read()['paths'][0]['show_label'])
            saved['paths'][0].pop('description')
            self.assertEqual(store.save(saved)['paths'][0]['description'],'')
            saved['paths'][0]['description']='x'*2001
            with self.assertRaises(ValueError):store.save(saved)
