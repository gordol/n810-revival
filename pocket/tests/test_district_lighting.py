"""Fictional roads, terminals and neighborhoods in the offline scenery index."""
from array import array
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tools'),str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from bake_region import build
from pnw.district_lighting import district,lamp_sample,road_code,roadside,rim,site_profile
from pnw.regional_roads import SEGMENT
from pnw.regional_scenery import light_points,StreetMesh


class LightingTests(unittest.TestCase):
    def test_widened_street_moves_the_post_and_its_light_together(self):
        from pnw.district_lighting import Fixture,verge_fixture
        segments=[(0.,0.,40.,0.,1600.,4.2)]
        lamp=Fixture(7.,-2.3,7.8,.78)
        fitted=verge_fixture(lamp,segments)
        self.assertAlmostEqual(fitted.z,-4.65)
        self.assertAlmostEqual(fitted.light()[1],-3.5)
        self.assertIs(verge_fixture(lamp._replace(z=0.),segments),None)
        clear=lamp._replace(z=6.)
        self.assertIs(verge_fixture(clear,segments),clear)

    def test_no_inferred_rural_corridor_and_explicit_lighting_wins(self):
        line=(0.,10.,184.,0.,184.**2,8.)
        def highway(lit,city):
            return roadside([line],[road_code('motorway',lit)],city,[])[0]
        self.assertFalse(highway(None,False))
        self.assertFalse(highway('no',True))
        self.assertEqual(highway('yes',False),highway(None,True))
        full=highway('yes',False)
        self.assertEqual(len(full),6)
        self.assertTrue(all(abs(p.z-10)>=10.6 for p in full))
        from pnw.district_lighting import Fixture,verge_fixture
        fitted=verge_fixture(Fixture(40.,.2,9.,.78),[line])
        self.assertAlmostEqual(fitted.z,-.6)
        halves=[(x,10.,92.,0.,92.**2,8.) for x in (0,92)]
        self.assertEqual(roadside(halves,[],True,[])[0],full)
        self.assertEqual(roadside([line],[],True,[])[0],full)
        self.assertFalse(roadside([line],[road_code('residential',None)],True,[])[3])

    def test_freeway_and_merge_pools_overlap_across_lanes_but_windows_cast_none(self):
        line=(0.,10.,184.,0.,184.**2,8.)
        for kind,group in (('motorway',0),('motorway_link',2)):
            fixtures=roadside([line],[road_code(kind,None)],True,[])[group]
            self.assertGreaterEqual(len(fixtures),6)
            p,q=fixtures[:2]
            mesh=array('f')
            light_points(mesh,[p.light(),(100,5,4,.45)],lambda x,z:12.-abs(x)*.1,street=True)
            self.assertEqual(len(mesh),7*6)
            self.assertAlmostEqual(mesh[1],12.+p.height,places=5)
            self.assertAlmostEqual(mesh[6],.352)
            self.assertAlmostEqual(mesh[-1],.351)
            radius=-mesh[3]
            # At the midpoint, even the opposite pavement edge gets light.
            self.assertGreater(radius**2,((q.x-p.x)/2)**2+(2*line[-1]+.25)**2)

    def test_streetside_sources_face_the_road_and_avoid_centroids(self):
        tags=['railway=station','shop=supermarket','leisure=park','amenity=fuel','office=company']
        sites=[(10,20+40*i,*site_profile(tag)) for i,tag in enumerate(tags)]
        lines=[(0,40*i,0,40,1600,4) for i in range(5)]
        _,fixtures,_,_=roadside(lines,[],False,sites)
        self.assertEqual(len(fixtures),5)
        for p in fixtures:
            self.assertTrue(4<p.x<10)
            self.assertLess(p.dx,0.)
        self.assertLess(fixtures[2].height,fixtures[0].height)
        self.assertIsNone(site_profile('shop=vacant'))
        self.assertFalse(roadside([],[],True,sites)[1])

    def test_inferred_freeway_mast_clears_an_adjacent_exit_as_well_as_its_own_road(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'merge.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                db.execute('CREATE TABLE road_lighting(tx,tz,data)')
                codes=bytes([road_code('motorway','yes'),road_code('motorway_link','no')])
                db.execute('INSERT INTO road_lighting VALUES(0,0,?)',(zlib.compress(codes),))
            # The middle post clears its parent by 2.6 m, but only clears
            # the exit by 2 m. Keep the upstream and downstream lights.
            roads=[(0.,30.,100.,0.,10000.,8.),(20.,13.2,28.,0.,784.,4.2)]
            with (patch('pnw.district_lighting.tile',return_value=roads),
                  patch('pnw.district_lighting.available',return_value=False)):
                _,added=district(path,1,0,0)
            self.assertEqual([p.x for p in added if p.freeway],[0.,68.])

    def test_dense_local_streets_leave_room_for_freeway_yard_and_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixtures.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                def insert(kind,row):
                    db.execute('INSERT INTO features VALUES(0,0,?,?)',(kind,zlib.compress(json.dumps(row).encode())))
                insert('yard_light',[400,4700])
                insert('place',[1500,3850,'Station','public_transport=station'])
                insert('street_lamp',[200,200,'pole','LED','9',True])
                lines=[(x,z,x+400,z,35) for z in range(300,4100,400) for x in range(0,4800,400)]
                codes=[road_code('residential','yes')]*len(lines)
                for z in (4200,4500,4800):
                    lines.append((0,z,5000,z,80))
                    codes.append(road_code('motorway','yes'))
                for name,data in [('road_tiles',b''.join(SEGMENT.pack(*l) for l in lines)),('road_lighting',bytes(codes))]:
                    db.execute(f'CREATE TABLE {name}(tx,tz,data)')
                    db.execute(f'INSERT INTO {name} VALUES(0,0,?)',(zlib.compress(data),))
            mapped,added=district(path,1,0,0)
            self.assertEqual(mapped[0].tone,1.)
            self.assertEqual(len(added),80)
            self.assertTrue({6,10,13,15}.issubset({p.height for p in added}))
            selected=lamp_sample(mapped+added,80)
            self.assertEqual(len(selected),80)
            for z in (420,450,480):
                lamps=[p for p in selected if p.freeway and abs(p.z-z)<12]
                self.assertGreaterEqual(len(lamps),14)
            points=array('f')
            light_points(points,[mapped[0].light()],lambda x,z:10.,street=True)
            mesh=StreetMesh()
            mesh.lights[0,0]=points
            tile,=mesh.split_buildings(None)
            self.assertEqual(tile,points)
            self.assertAlmostEqual(tile[6],.352)
            self.assertAlmostEqual(tile[-1],.352)
            self.assertEqual(set(tile[5::7]),{1.})

    def test_port_rim_and_unlit_lots(self):
        self.assertFalse(list(rim([(0,0),(1,0),(0,1)],60)))
        polygon=[(0,0),(.002,0),(.002,.002),(0,.002),(0,0)]
        data=[{'geometry':{'type':'Polygon','coordinates':[polygon]},'properties':p}
              for p in ({'industrial':'port'},{'amenity':'parking','lit':'no'})]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'port.sqlite'
            counts=build([BytesIO(b'\n'.join(json.dumps(f).encode() for f in data))],path)
            self.assertGreater(counts['yard_light'],1)
            self.assertEqual(counts['unlit_parking_lot'],1)
