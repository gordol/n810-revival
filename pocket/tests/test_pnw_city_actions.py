from pathlib import Path
import math
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.city_climbs import escape,vault
from pnw.road_recovery import clear_lane
from pnw.shop_counter import CounterMenu
from pnw.shop_rooms import Room
from pnw.storefronts import style
from pnw.vehicle_impact import Body


class CityActionTests(unittest.TestCase):
    def test_fremont_beetle_leaves_the_hand_and_stays_where_parked(self):
        from geometry import HeightField,Vec
        from pnw.fremont_troll import beetle_pose
        from pnw.scene import RainierView
        x,z,_=beetle_pose()
        view=RainierView(SimpleNamespace())
        view.regional=True
        view.outing='fremont-troll'
        view.world=(HeightField(2,2,Vec(x-50,0,z-50),100,100,(0,)*4,'meters'),None)
        view.neighborhood=SimpleNamespace(parking={},escapes=[],room=None)
        view.camera=(x+1.4,z,0.,0.)
        with patch('pnw.street_furniture.hire_points',return_value=[]):
            view.refresh_parked_cars(x,z)
            car,=view.parked_cars
            self.assertEqual((car.actor_kind,car.x,car.z),(61,x,z))
            self.assertTrue(view.change_car())
            self.assertIs(view.road,car)
            for _ in range(80):car.advance(.05,(0,-1))
            self.assertGreater(math.dist((x,z),(car.x,car.z)),10)
            view.door_transition=None
            view.change_car()
            view.refresh_parked_cars(x+2000,z)
            view.refresh_parked_cars(x,z)
            self.assertEqual(view.parked_cars,[car])
            view.camera=view.trip_pose
            view.door_transition=None
            view.change_car()
            self.assertIs(view.road,car)

    def test_delivery_is_paid_once_and_meals_cost_the_listed_price(self):
        origin=Room('Cafe','cafe',0,0,1,0,2,(),0)
        end=Room('Gallery','gallery',27,0,1,0,2,(),0)
        v=SimpleNamespace(neighborhood=SimpleNamespace(doors=[origin,end]),wallet=20,food_order=None,age=1)
        def choose(room,prefix):
            menu=CounterMenu(v,room)
            menu.tap_xy(0,next(i for i,row in enumerate(menu.lines(80)) if row.startswith(prefix)))
        choose(origin,'Coffee')
        self.assertEqual(v.wallet,17)
        choose(origin,'Deliver lunch')
        self.assertEqual(v.food_order,(end.name,end.x,end.z))
        self.assertNotIn('Hand over order',CounterMenu(v,origin).lines(80))
        choose(end,'Hand over order')
        self.assertEqual(v.wallet,25)
        self.assertNotIn('Hand over order',CounterMenu(v,end).lines(80))

    def test_ladder_and_vault_land_on_opposite_sides(self):
        base,top=escape([(0,0),(12,0),(12,8),(0,8)],lambda x,z:0,8,lambda *args:None)
        self.assertLess(base[1],0)
        self.assertGreater(top[1],0)
        self.assertEqual(top[2],8)
        with patch('pnw.city_climbs.fence_segments',return_value=[((0,0),(10,0))]):
            self.assertIsNone(vault(5,1,0,lambda x,z:0))
            self.assertLess(vault(5,1,math.pi,lambda x,z:0)[1][1],0)

    def test_obstructing_car_moves_only_when_traffic_needs_the_lane(self):
        car=Body(0,0,0,0,0,0,1500,2,.95)
        car.parked_at=0
        driver=Body(0,-7,0,0,0,0,1500,2,.95)
        with patch('pnw.road_recovery.service_frontage',return_value=((4.,12.),(1.,0.))):
            def tick(t,traffic):return clear_lane(car,2,t,.1,lambda x,z:0,traffic,())
            self.assertIsNone(tick(26,[]))
            self.assertIsNotNone(tick(27,[driver]))
            for n in range(150):tick(27+n*.1,[driver])
            self.assertLess(math.dist((car.x,car.z),(2.95,12.)),.15)
            self.assertIsNone(car.recovery)

    def test_named_institutions_render_their_fitted_rooms(self):
        from pnw.storefronts import Frontages
        for kind in ('school','library','post_office','fire_station','police','office'):
            with self.subTest(kind=kind):
                shops=Frontages()
                shops.add(4,1,'Public building','office=government' if kind=='office' else 'amenity='+kind)
                faces=[];doors=[]
                def face(points,color,material):faces.append(points)
                outline=[(0,0),(10,0),(10,10),(0,10)]
                shops.draw(outline,lambda *_:0.,face,True,doors)
                self.assertEqual([r.kind for r in doors],[kind])
                faces.clear()
                shops.draw(outline,lambda *_:0.,face,True,[],doors[0])
                self.assertTrue(faces)

    def test_public_venues_get_distinct_interiors(self):
        categories=('amenity=pub','amenity=restaurant','shop=bakery','tourism=museum','tourism=gallery','amenity=cinema')
        self.assertEqual(len(set(map(style,categories))),len(categories))
