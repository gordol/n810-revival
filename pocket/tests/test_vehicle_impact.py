from array import array
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.vehicle_impact import Body, StreetObstacles, collide


class ImpactTests(unittest.TestCase):
    def test_collision_index_reads_only_the_static_mesh_prefix(self):
        mesh=array('f')
        def face(points,material):
            for x,y,z in points:mesh.extend((x,y,z,.2,.3,.4,material))
        face(((0,0,0),(0,3,0),(4,0,0)),0)
        face(((0,0,0),(4,0,0),(0,0,4)),.249)
        face(((32,0,32),(32,3,32),(40,0,32)),0)
        packed=StreetObstacles(mesh,6)
        generic=StreetObstacles(mesh.tolist(),6)
        self.assertEqual((packed.cells,packed.pavement),(generic.cells,generic.pavement))
        self.assertIsNotNone(packed.contact(2,.3,1,.5))
        self.assertIsNone(packed.contact(34,32.3,1,.5))
        self.assertEqual(packed.top_surface(packed.pavement,1,1),0)
        self.assertIsInstance(packed.cells[0,0],tuple)
        self.assertIsInstance(packed.pavement[0,0],tuple)
        merged=StreetObstacles([],0)
        merged.include(packed)
        packed.add_wall(0.,4.,4.,4.,0.,3.)
        self.assertIsNotNone(packed.contact(2.,4.2,1.,.5))
        self.assertIsNone(merged.contact(2.,4.2,1.,.5))

    def test_rising_bridge_edge_only_blocks_at_its_local_height(self):
        # Two upright triangles form the side of a 0.8 m thick inclined deck.
        a,b,c,d=(0.,0.,0.),(0.,.8,0.),(10.,6.8,0.),(10.,6.,0.)
        mesh=array('f')
        for x,y,z in (a,b,c,a,c,d):mesh.extend((x,y,z,.2,.3,.4,0.))
        tile=StreetObstacles(mesh,6)
        walls=StreetObstacles([],0)
        walls.include(tile)
        for x in (1.,5.,9.):
            bottom=.6*x
            self.assertIsNone(walls.contact(x,.2,bottom-.6,.4))
            self.assertIsNone(walls.contact(x,.2,bottom+1.4,.4))
            self.assertIsNotNone(walls.contact(x,.2,bottom+.4,.4))
        walls.height_offset=lambda x,z:190.
        self.assertIsNone(walls.contact(9.,.2,190.75,1.))
        self.assertIsNotNone(walls.contact(9.,.2,195.8,1.))

    def test_high_altitude_wall_rejection_tracks_added_walls_and_survey(self):
        walls=StreetObstacles([],0)
        walls.add_wall(0,0,4,0,0,3)
        walls.height_offset=lambda x,z:5.
        self.assertIsNone(walls.contact(2,.3,10,.5))
        walls.add_wall(0,0,4,0,3,6)
        self.assertIsNotNone(walls.contact(2,.3,10,.5))

    def test_sideswipe_slides_along_a_barrier_and_stops_at_a_corner(self):
        from types import SimpleNamespace
        from pnw.vehicle_impact import strike_scenery
        wall=StreetObstacles([],0)
        wall.add_wall(0.,-15.,0.,15.,0.,3.)
        car=SimpleNamespace(x=.75,z=3.,heading=0.,speed=15.,slip=-1.25,actor_kind=14,damage=0.)
        strike_scenery(car,(1.,0.),lambda x,z:0.,[wall])
        self.assertGreaterEqual(car.x,.95)
        self.assertAlmostEqual(car.z,3.)
        self.assertAlmostEqual(car.speed,15.)
        self.assertAlmostEqual(car.slip,0.)
        wall.add_wall(0.,7.,5.,7.,0.,3.)
        old=car.x,car.z
        car.z+=6.
        strike_scenery(car,old,lambda x,z:0.,[wall])
        self.assertGreater(car.z,3.)
        self.assertLess(car.z,5.)
        self.assertAlmostEqual(car.speed,0.)

    def test_combined_neighborhood_shares_finished_cells_until_a_wall_changes(self):
        tile=StreetObstacles([],0)
        tile.add_wall(3,3,7,3,0,4)
        merged=StreetObstacles([],0)
        merged.include(tile)
        self.assertIs(merged.cells[0,0],tile.cells[0,0])
        tile.add_wall(3,5,7,5,0,4)
        self.assertIsNone(merged.contact(5,5.2,2,.4))
        merged.add_wall(3,8,7,8,0,4)
        self.assertIsNone(tile.contact(5,8.2,2,.4))
        merged.include(tile)
        self.assertEqual(len(merged.cells[0,0]),3)
        self.assertIsNotNone(merged.contact(5,5.2,2,.4))

    def test_offset_hit_transfers_momentum_and_spins(self):
        car=Body(.6,0,0,0,25,0,1500,2.2,.95)
        other=Body(0,3.9,0,0,0,0,1500,2.2,.95)
        self.assertGreater(collide(car,other),0)
        self.assertGreater(other.vz,0)
        self.assertGreater(abs(other.spin),.1)
        self.assertGreater(other.damage,0)
        self.assertAlmostEqual(car.vz+other.vz,25)
        z=other.z
        other.coast(.1)
        self.assertGreater(other.z,z)

    def test_freeway_bumper_tap_preserves_speed_and_traffic_route(self):
        from types import SimpleNamespace
        from pnw.traffic import Traffic
        mph=.44704
        key=(50,0,1)
        car=SimpleNamespace(x=0.,z=1.,heading=0.,speed=65*mph,slip=0.,spin=0.,actor_kind=14,damage=0.)
        other=Body(0.,4.6,0.,0.,60*mph,0.,1500.,2.2,.95)
        traffic=Traffic()
        traffic.bodies[key]=other
        traffic.cars[key]=(100.,60*mph,False)
        traffic.strike(car,(0.,0.))
        self.assertAlmostEqual(car.speed/mph,62.45)
        self.assertAlmostEqual(traffic.cars[key][1]/mph,62.55)
        self.assertEqual((car.damage,other.damage),(0.,0.))
        self.assertIn(key,traffic.bodies)
        self.assertNotIn(key,traffic.wrecks)

    def test_head_on_disables_both_vehicles_and_repair_restores_drive(self):
        from pnw.outings import StreetRide
        from pnw.traffic import Traffic
        from unittest.mock import patch
        car=StreetRide('sr99-northbound')
        car.x,car.z,car.heading,car.speed=0.,1.,0.,72*.44704
        other=Body(0.,4.6,math.pi,0.,-45*.44704,0.,1500.,2.2,.95)
        key=(50,0,1)
        traffic=Traffic()
        traffic.bodies[key]=other
        traffic.cars[key]=(100.,45*.44704,False)
        traffic.strike(car,(0.,0.))
        self.assertTrue(car.disabled)
        self.assertIs(traffic.wrecks[key],other)
        self.assertGreaterEqual(other.damage,.9)
        car.speed=0.
        for pedal in (-1.,1.):
            car.advance(.1,(0.,pedal))
            self.assertEqual(car.speed,0.)
        self.assertIn('disabled',car.hint())
        with patch.object(car,'at_shop',return_value=True):
            self.assertEqual(car.shop_action('repair'),'Repaired')
        car.advance(.1,(0.,-1.))
        self.assertGreater(car.speed,0.)

    def test_parked_bicycle_yields_to_a_car_on_its_deck(self):
        from pnw.outings import StreetRide
        from pnw.scene import RainierView
        from pnw.traffic import Traffic
        from types import SimpleNamespace
        car=StreetRide('sr99-northbound')
        car.x,car.z,car.heading,car.speed=0.,1.,0.,12.
        bike=StreetRide('bicycle')
        bike.x,bike.z,bike.heading=0.,3.5,0.
        body=RainierView.parked_body(SimpleNamespace(parked_level=lambda _:4.),bike)
        sim=Traffic()
        sim.strike(car,(0.,0.),12.,cycles=[(bike,body)])
        self.assertIsNone(bike.parked_motion)
        sim.strike(car,(0.,0.),4.,cycles=[(bike,body)])
        self.assertGreater(car.speed,11.8)
        self.assertEqual(car.damage,0.)
        self.assertIs(bike.parked_motion,body)
        self.assertGreater(body.vz,0.)
        self.assertGreater(bike.z,3.5)

    def test_bumping_a_moving_recovery_truck_preserves_its_forward_speed(self):
        from types import SimpleNamespace
        from pnw.traffic import Traffic
        car=SimpleNamespace(x=0.,z=1.,heading=0.,speed=15.,slip=0.,spin=0.,actor_kind=14,damage=0.)
        truck=Body(0.,5.,0.,0.,13.,0.,3100.,3.,1.)
        Traffic().strike(car,(0.,0.),stationary=[truck])
        self.assertAlmostEqual(car.speed,13.)

    def test_heavy_vehicle_absorbs_less_speed(self):
        def hit(mass):
            a=Body(0,0,0,0,19,0,1500,2.2,.95)
            b=Body(0,4,0,0,0,0,mass,2.2,.95)
            collide(a,b)
            return b.vz
        self.assertLess(hit(10000),hit(1500))
