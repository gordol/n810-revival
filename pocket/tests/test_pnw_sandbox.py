"""Offline sandbox, compact profile overlay and moving supports."""
from pathlib import Path
from types import SimpleNamespace as NS
import json
import math
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import freight,river_party,sandbox,world_edits as edits
from pnw.career import Career
from pnw.outings import PauseMenu,StreetRide,SoundVehicle
from pnw.scene import RainierView
from pnw.shop_rooms import Room
from pnw.storefronts import style
from pnw.vehicle_impact import StreetObstacles,strike_scenery,walk_past_obstacles


def flat(x,z):return 0.


class SandboxTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.path=path=root/'survey.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE features(tx,tz,model,data)')
            ring=[[-50,-50],[50,-50],[50,50],[-50,50]]
            blob=zlib.compress(json.dumps([8,ring,0,300,0,{'osm':'way/812'}]).encode())
            db.execute('INSERT INTO features VALUES(0,0,"building",?)',(blob,))
        self.v=v=RainierView(NS())
        v.regional=True
        v.outing='market'
        v.camera=(0.,0.,0.,0.)
        v.neighborhood=NS(room=None,optic_revision=1,scenery_path=path)
        v.movement_bounds=lambda:(-100,100,-100,100)
        v.terrain_height=v.walk_height=flat
        v.career.open_mode=False
        v.career.load(v,root/'career.json')
        v.resume_game=lambda:None
        self.menu=PauseMenu(v)
        for stub in (patch('pnw.inland_water.wet',return_value=False),
                     patch('pnw.carriageways.footprints',return_value=[])):
            stub.start()
            self.addCleanup(stub.stop)

    def cmd(self,line):return sandbox.execute(self.v,line)

    def console(self):
        m=self.menu
        m.selected=m.rows().index('Sandbox')
        m.button(0)
        return m.console

    def test_console_has_no_interpreter_and_limits_amounts(self):
        c=self.console()
        wallet=self.v.wallet
        for line in ('money 0','money -4','money 1e4','money 1000001','money 7; god','spawn ../../tool',
                     'reset please','__import__("os")','god && money 8'):
            for k in line:c.key(k)
            c.key('enter')
        self.assertFalse(c.confirm)
        self.assertFalse(self.v.god_mode)
        self.assertEqual(self.v.wallet,wallet)
        for k in 'money 234':c.key(k)
        c.key('enter')
        self.assertEqual(self.v.wallet,wallet+234)
        c.button(0)
        self.assertTrue(self.v.god_mode)
        self.v.road=StreetRide('sports-car',planned=True)
        self.v.road.damage=1.
        self.v.road.fuel=0.
        self.cmd('repair');self.cmd('fuel')
        self.assertEqual((self.v.road.damage,self.v.road.fuel),(0,1))
        for k in 'a'*65:c.key(k)
        self.assertEqual(len(c.text),48)

    def test_compact_bounded_and_canonical(self):
        records=[edits.Edit(kind,-1221.1,4444.4,math.pi) for kind in edits.KINDS]
        data=edits.encode(records)
        self.assertEqual(len(data),2+25*len(records))
        self.assertEqual(edits.encode(edits.decode(data)),data)
        for bad in ('W1a','W1z','W2',data+'1','W1'+'a'*(25*edits.LIMIT+1),
                    edits.encode([edits.Edit('lot',0,0,0,7)])):
            with self.assertRaises(ValueError):edits.decode(bad)

    def test_build_furnish_reopen_and_reset_keeps_survey_and_wallet(self):
        v=self.v
        original=self.path.read_bytes()
        self.assertIn('Need $',self.cmd('buy lot'))
        self.cmd('money 100000')
        wallet=v.wallet
        self.cmd('buy lot')
        for _ in range(6):self.cmd('build next')
        self.cmd('paint sage')
        self.assertEqual(v.wallet,wallet-sum(edits.COSTS)-200)
        v.edit_tile=edits.mesh(v.career.edits,flat)
        v.edit_walls=v.edit_tile.obstacles
        v.camera=(0,10,math.pi/2,0)
        self.assertIn('Placed',self.cmd('place sofa'))
        self.assertIn('empty',self.cmd('place table'))
        self.assertEqual(v.career.edits[-1].x,2.)
        self.assertIn('outdoors',self.cmd('spawn pickup'))
        v.career.garage={'17':[1,False]}
        v.career.save(v)
        path=v.career.path
        v.career=Career()
        v.career.load(v,path)
        self.assertEqual((v.career.edits[0].stage,v.career.edits[0].key),(6,1))
        self.assertEqual(v.career.edits[-1].kind,'sofa')
        self.assertIn('Nearest lot',self.cmd('home'))
        self.assertEqual(v.career.waypoint,('Your lot',0,10))
        c=self.console()
        c.text='reset';c.run();c.key('escape')
        self.assertEqual(len(v.career.edits),2)
        c.text='reset';c.run();c.run()
        self.assertEqual(v.career.edits,[])
        self.assertIsNone(v.career.waypoint)
        self.assertEqual(v.wallet,wallet-sum(edits.COSTS)-200-380)
        self.assertEqual(v.career.garage,{'17':[1,False]})
        self.assertEqual(self.path.read_bytes(),original)
        obj=json.loads(path.read_text())
        self.assertEqual(obj.pop('edits'),'W1')
        path.write_text(json.dumps(obj))
        legacy=Career()
        legacy.load(v,path)
        self.assertEqual((legacy.warning,legacy.edits),('',[]))
        path.write_text('[]')
        legacy.load(v,path)
        legacy.save(v)
        self.assertTrue(legacy.warning)
        self.assertEqual(path.read_text(),'[]')

    def test_placement_checks_and_free_build(self):
        v=self.v
        v.career.open_mode=True
        wallet=v.wallet
        with patch('pnw.inland_water.wet',return_value=True):
            self.cmd('place fir')
            self.cmd('spawn atv')
        with patch('pnw.carriageways.footprints',return_value=[((-3,1),(3,1),(3,9),(-3,9))]):
            self.cmd('buy lot')
        v.camera=(0,20,0,0)
        self.cmd('buy lot')
        v.camera=(0,0,0,0)
        v.terrain_height=lambda x,z:z
        self.cmd('buy lot')
        self.assertFalse(v.career.edits or v.parked_cars)
        v.terrain_height=flat
        self.cmd('place arcade')
        self.assertEqual(v.wallet,wallet)
        self.cmd('remove')
        self.assertFalse(v.career.edits)
        for kind in sandbox.VEHICLES:
            self.assertIn('parked',self.cmd('spawn '+kind))
            car=v.parked_cars.pop()
            self.assertEqual(car.actor_kind,StreetRide(kind,planned=True).actor_kind)
            self.assertLess(math.hypot(car.x,car.z),5)
        v.riding=True
        self.cmd('spawn pickup')
        self.assertFalse(v.parked_cars)

    def test_physical_door_and_walls(self):
        lot=edits.Edit('lot',0,10,0,6)
        tile=edits.mesh([lot],flat)
        def move(x):
            return walk_past_obstacles((x,0),(x,10),lambda x,z:edits.floor(tile.lots,flat,x,z) or 0,[tile.obstacles])
        self.assertAlmostEqual(move(0)[1],10)
        self.assertLess(move(2)[1],7)
        for kind in edits.PRICES:
            tile=edits.mesh([edits.Edit(kind,0,0,0)],flat)
            self.assertGreater(len(tile),0)
            self.assertEqual(len(tile)%21,0)

    def test_impact_records_one_mapped_facade_and_repairs_in_two_stages(self):
        v=self.v
        road=v.road=StreetRide('pickup',planned=True)
        road.x,road.z,road.speed,road.heading=0.,27.,20.,0.
        walls=StreetObstacles([],0)
        walls.add_wall(-5,25,5,25,0,9)
        hit=strike_scenery(road,(0.,20.),flat,[walls])
        self.assertAlmostEqual(hit[1],25.,delta=.5)
        for _ in range(2):edits.impact(v,hit)
        mark,=v.career.edits
        self.assertEqual(mark.key,(2<<62)|812)
        self.assertIsNone(edits.frontage(v.neighborhood,0,25,0,20,mark.key+1))
        self.assertGreater(len(edits.mesh([mark],flat,v.neighborhood)),0)
        v.camera=(0,20,0,0)
        v.road=None
        v.wallet=1000
        self.cmd('rebuild')
        self.assertEqual(v.career.edits[0].stage,1)
        self.cmd('rebuild')
        self.assertFalse(v.career.edits)
        self.assertEqual(v.wallet,250)

    def test_arcade_shots_use_walk_position_and_heading(self):
        from pnw.shop_counter import CounterMenu
        from pnw.pocket_phone import Handset
        v=self.v
        self.assertNotIn('Arcade',Handset(self.menu).apps())
        self.assertFalse(any('arcade' in presets for presets in sandbox.TABS.values()))
        self.assertEqual(style('leisure=amusement_arcade'),'arcade')
        room=Room('The Pier','arcade',0,0,1,0,2,(),2)
        room.render(flat,lambda *a:None)
        v.neighborhood.room=room
        v.neighborhood.doors=(room,)
        v.camera=(*room.point(0,1),-math.pi/2,0.)
        menu=CounterMenu(v,room)
        self.assertFalse(menu.activate_row(menu.lines(80).index('Shoot hoops')))
        g=v.hoops
        v.change_car()
        for _ in range(105):g.update(v,1/60)
        self.assertEqual(g.scores[0],1)
        v.camera=(*room.point(.64,1),-math.pi/2,0.)
        v.change_car()
        g.update(v,1.8)
        self.assertEqual((g.round,g.scores[0]),(2,1))
        v.camera=(*room.point(.64,1),math.pi/2,0.)
        v.change_car()
        self.assertIsNone(v.hoops)

    def test_placed_arcade_uses_its_orientation_and_leaves_with_cabinet(self):
        v=self.v
        cabinet=edits.Edit('arcade',2.,3.,.72)
        v.career.edits.append(cabinet)
        v.edit_tile=NS(items=[cabinet])
        v.camera=(*cabinet.point(0,-2.6),cabinet.yaw,0.)
        v.change_car()
        self.assertIsNone(v.notebook)
        v.change_car()
        v.hoops.update(v,1.8)
        self.assertEqual(v.hoops.scores[0],1)
        v.career.edits.clear()
        v.hoops.update(v,.1)
        self.assertIsNone(v.hoops)

    def test_seaplane(self):
        v=self.v
        v.outing='seaplane'
        v.glider=SoundVehicle('seaplane',NS(height=flat))
        self.assertTrue(v.glider.external)
        self.assertTrue(v.toggle_ground_view())
        self.assertFalse(v.glider.external)

    def test_moving_roof_matches_render_and_rejects_cross_traffic(self):
        track=([(0.,0.),(0.,100.),(0.,200.)],[0.,100.,200.],[0,2,0])
        with patch.object(freight,'corridors',return_value=(track,)):
            decks=[]
            actors,_=freight.nearby(0,0,156,0,flat,decks=decks)
            d=decks[0]
            pose=d.pose(0,flat,flat)
            self.assertEqual(pose[1],actors[1][3])
            self.assertAlmostEqual(pose[3],actors[1][2]+.48+2*2.591)
            self.assertFalse(d.contact(pose,0,156,0))
            self.assertTrue(d.contact(pose,2,156,2.5))
            craft=NS(speed=8.5,heading=0.,side_speed=0.)
            self.assertTrue(d.contact(pose,0,156,pose[3]+.2,craft))
            craft.heading=math.pi/2
            self.assertFalse(d.contact(pose,0,156,pose[3],craft))
            self.assertEqual(d.pose(2,flat,flat)[1],173.)
            self.assertIsNone(d.pose(6,flat,flat))
            self.v.world=(None,)
            self.v.camera=(2.,80.,0.,0.)
            self.v.freight_decks=[freight.Deck(0,80,0,8.5,3.251)]
            self.v.jump()
            self.assertIsNotNone(self.v.riding)
            self.v.jump()
            self.assertIsNone(self.v.riding)
            self.assertEqual(self.v.map_position,(3.,80.))

    def test_courtyard_skips_roof_cap_but_can_open_street_rooms(self):
        from pnw.regional_scenery import Neighborhood
        with sqlite3.connect(self.path) as db:
            ring=[[-120,-110],[120,-110],[120,110],[-120,110]]
            db.execute('UPDATE features SET data=?',(zlib.compress(json.dumps([32,ring,1000,1000,False]).encode()),))
            place=zlib.compress(json.dumps([1000,921,'Pier','leisure=amusement_arcade']).encode())
            db.execute('INSERT INTO features VALUES(0,0,"place",?)',(place,))
        hood=Neighborhood(source=self.path)
        self.addCleanup(hood.close)
        hood.update(100,86,flat,on_foot=True)
        room,=hood.doors
        self.assertEqual(room.kind,'arcade')
        hood.update(*room.point(0,1.5),flat,on_foot=True)
        self.assertAlmostEqual(hood.room.lounge,28.4)

    def test_lift_and_return_to_same_door(self):
        from pnw.shop_counter import CounterMenu
        v=self.v
        v.neighborhood.doors=[]
        def lobby(level=None):
            room=Room('Tower','office',0,0,0,-1,3,((0,0),(5,0)),2,lounge=level)
            v.neighborhood.room=room
            return CounterMenu(v,room)
        label='Lift to sky lounge'
        self.assertNotIn(label,lobby().lines(80))
        m=lobby(42.)
        self.assertFalse(m.activate_row(m.lines(80).index(label)))
        self.assertEqual(v.upper_room.lounge,42.)
        self.assertEqual(v.trip_pose[:2],m.room.point(0.,2.))
        self.assertTrue(m.room.contains(*m.room.constrain(100,-100)))
        self.assertTrue(v.change_car())
        self.assertIsNone(v.upper_room)
        self.assertEqual(v.trip_pose[:2],m.room.point(0.,2.))

    def test_lan_boundaries_and_invalid_states(self):
        for addr in ('8.8.8.8','0.0.0.0','224.0.0.1','192.0.2.33'):
            with self.assertRaises(ValueError):river_party.RiverParty(False,1234,addr)
        with patch('pnw.river_party.socket.socket') as socket:
            guest=river_party.RiverParty(False,1234)
            sock=socket.return_value
            state=river_party.STATE.pack(guest.state_tag,1234,1,1,0,90,0,2)
            host=river_party.PLAYER.pack(90,1,1)
            peer=river_party.PLAYER.pack(guest.ident,0,0)
            addr=('192.168.1.42',43817)
            sock.recvfrom.side_effect=[(state+host+peer,('203.0.113.4',43817)),
                (state+peer+peer,addr),(state+host+river_party.PLAYER.pack(guest.ident,0,30000),addr),
                (state+host+peer+b'extra',addr),BlockingIOError()]
            guest.step(0,0,0)
            self.assertIsNone(guest.server)
            sock.recvfrom.side_effect=[(state+host+peer,addr),BlockingIOError()]
            guest.step(0,0,1)
            self.assertEqual(guest.server,addr)
