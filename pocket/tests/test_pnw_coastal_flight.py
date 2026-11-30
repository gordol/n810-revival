"""Optional airfield calls, off-field rolls and mapped waterfront activity."""
import unittest
from pathlib import Path
import sys
from types import SimpleNamespace

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw import airport_traffic,coastal_sites,outings


class CoastalFlightTests(unittest.TestCase):
    def test_radio_respects_local_traffic(self):
        traffic=airport_traffic.RunwayTraffic()
        thun,narrows,*_=airport_traffic.circuits()
        self.assertIn('broadcast',traffic.request(*thun[:2],0,False))
        self.assertIsNone(traffic.reservation)
        traffic.flights[1]=(100.,54.,False)
        self.assertIn('hold short',traffic.request(*narrows[:2],100.,False))
        self.assertIn('extend approach',traffic.request(*narrows[:2],100.,True))
        traffic.flights[1]=(100.,32.,False)
        self.assertIn('cleared',traffic.request(*narrows[:2],100.,True))
        airport_traffic.aircraft_near(*narrows[:2],103.,lambda *_:0.,traffic,1000.)
        self.assertEqual(traffic.flights[1][1],33.)
        self.assertIn('range',traffic.request(1e6,1e6,100.,False))

    def test_land_and_depart_off_field_without_radio(self):
        height=lambda *_:100.
        limits=(-1e6,1e6,-1e6,1e6)
        plane=outings.SoundVehicle('plane',SimpleNamespace(height=height))
        plane.x=plane.z=0.
        self.assertIsNone(plane.runway_at(0.,0.))
        plane.altitude=101.
        plane.speed=plane.aircraft.approach
        plane.descending=True
        for _ in range(100):plane.advance(.1,height,limits)
        self.assertEqual(plane.roll_state,'parked')
        plane.descending=True
        for _ in range(165):plane.advance(.1,height,limits)
        self.assertGreater(plane.clearance,20.)

    def test_facilities_include_roof_markings_and_marina_craft(self):
        rows=coastal_sites.sites()
        self.assertEqual({r[0] for r in rows},{'marina','police','hospital','helipad'})
        pad=next(r for r in rows if r[0]=='helipad' and r[1]=='Pad 1')
        roof=SimpleNamespace(roof_height=lambda *_:52.)
        actors=coastal_sites.actors(*pad[2:4],0.,lambda *_:17.,[roof])
        self.assertAlmostEqual(actors[0][2],52.05)
        marina=next(r for r in rows if r[1]=='Bremerton Marina' and r[4])
        actors=coastal_sites.actors(*marina[2:4],0.,lambda *_:0.,[])
        self.assertTrue(set(coastal_sites.CRAFT.values())<={actor[0] for actor in actors})
        self.assertIn('Bremerton',coastal_sites.navigation(marina,*marina[2:4]))
