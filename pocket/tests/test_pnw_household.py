"""Offline household, shop, gallery and regional trail integration checks."""
import math
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import tempfile
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import domestic as life,world_edits as edits,valley_link as valley
from pnw.career import Career
from pnw.outings import ExploreMenu
from pnw.scene import RainierView
from pnw.shop_counter import CounterMenu
from pnw.shop_rooms import Room
from pnw.storefronts import style


def flat(x,z):return 5.


class HomeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.view=v=RainierView(NS())
        v.career.open_mode=False
        v.career.load(v,Path(tmp.name)/'career.json')
        v.wallet=2500
        v.regional=True
        v.outing='market'
        v.camera=(0.,0.,0.,0.)
        v.walk_height=v.terrain_height=flat
        self.home=edits.Edit('lot',0.,0.,0.,6)
        v.career.edits.append(self.home)
        v.edit_tile=edits.mesh(v.career.edits,flat)
        self.room=Room('Market','market',120,0,0,-1,4.8,(),0)
        v.neighborhood=NS(room=None,doors=[],escapes=[])
        self.h=v.career.household

    def press(self,label):
        m=self.view.notebook
        lines=m.lines(80)
        m.selected_row=next(i for i,row in enumerate(lines) if label in row)
        m.menu_button(0)

    def test_reduce_wallpaper_to_matching_accent_without_another_kit(self):
        from pnw import decor
        v=self.view
        self.h.stock[life.INDEX['Midnight vine']]=1
        v.change_car()
        self.press('Decorate')
        self.press('Living area')
        self.press('Walls')
        self.press('All walls · Midnight')
        self.press('DIY')
        self.press('Fit and finish')
        self.assertEqual(self.h.count('Midnight vine'),0)
        self.assertEqual(decor.chosen(v.career.edits[0],0,'Walls'),1)
        self.press('Walls')
        self.press('Accent · Fern')
        self.assertIn('Buy',v.notebook.note)
        self.press('Back')
        self.press('Accent · Midnight')
        self.press('DIY')
        self.press('Fit and finish')
        v.career.load(v,v.career.path)
        self.assertEqual(decor.chosen(v.career.edits[0],0,'Walls'),9)
        self.assertEqual(v.wallet,2500)
        with self.assertRaises(ValueError):
            edits.decode(edits.encode([edits.Edit('lot',0.,0.,0.,6,12<<40)]))

    def test_accent_and_ceiling_paper_only_cover_selected_faces(self):
        from pnw import decor
        plain=edits.Edit('lot',0.,0.,0.,6,edits.ROOMS)
        def paper_points(tile,style):
            return [tuple(tile[i:i+3]) for i in range(0,len(tile),7)
                    if abs(tile[i+6]-.299)<.0001 and round(tile[i+5]*16)==style]
        lot=plain
        for room in range(3):
            lot=decor.preview(lot,room,'Walls',9+room)
        tile=edits.mesh([lot],flat)
        for style,depth in enumerate((2.83,-2.83,-.19),1):
            points=paper_points(tile,style)
            self.assertEqual({round(z,2) for x,y,z in points},{depth})
        ceiling=decor.preview(plain,2,'Ceiling',2)
        points=paper_points(edits.mesh([ceiling],flat),2)
        self.assertEqual({round(y,2) for x,y,z in points},{8.43})

    def test_dark_paint_accent_and_ceiling_are_independent(self):
        from pnw import decor
        v=self.view
        goods=('Marsh flight','Ink blue','Hollyhocks','Deep plum')
        self.h.basket.extend(goods)
        self.h.checkout(v)
        v.change_car()
        self.press('Decorate')
        self.press('Living area')
        for surface,item in (('Ceiling','Marsh flight'),('Wall paint','Ink blue'),
                             ('Walls','Accent · Hollyhocks'),('Wall paint','Deep plum')):
            self.press(surface)
            self.press(item)
            self.press('DIY')
            self.press('Fit and finish')
        self.assertEqual(v.wallet,2500-sum(life.GOODS[g] for g in goods))
        self.assertFalse(any(self.h.stock))
        v.career.load(v,v.career.path)
        lot,=v.career.edits
        self.assertEqual(decor.chosen(lot,0,'Ceiling'),4)
        self.assertEqual(decor.WALLS[decor.background(lot,0)][0],'Deep plum')
        self.assertEqual(decor.WALLS[decor.chosen(lot,0,'Walls')][0],'Hollyhocks')
        self.press('Walls')
        self.press('Remove accent')
        self.press('DIY')
        self.press('Fit and finish')
        lot,=v.career.edits
        self.assertEqual(decor.WALLS[decor.chosen(lot,0,'Walls')][0],'Deep plum')
        self.assertEqual(decor.chosen(lot,0,'Ceiling'),4)

    def test_room_extension_preserves_old_rooms_and_stock(self):
        from pnw import decor
        self.assertEqual([life.INDEX[n] for n in ('Tidepool','Meadow bloom','Honey oak')],[45,50,54])
        old=edits.Edit('lot',0.,0.,0.,6,edits.ROOMS|edits.FARM|(123<<8)|(0x91<<40))
        packed=edits.encode([old])
        self.assertTrue(packed.startswith('W1'))
        lot,=edits.decode(packed)
        for room in (1,2):
            lot=decor.preview(lot,room,'Walls',decor.PAINT_IDS[-1])
            lot=decor.preview(lot,room,'Walls',decor.ACCENTS[room+3])
            lot=decor.preview(lot,room,'Ceiling',room+4)
            lot=decor.preview(lot,room,'Floor',3)
        packed=edits.encode([lot,self.home])
        self.assertTrue(packed.startswith('W2'))
        self.assertEqual(edits.decode(packed),[lot,self.home])
        self.assertEqual(lot.key&((1<<48)-1),old.key)
        self.assertEqual(decor.room_finishes(lot.key,0),(1,1,2,0))
        self.assertEqual(decor.room_finishes(lot.key,1),(20,5,3,8))
        self.assertEqual(decor.room_finishes(lot.key,2),(21,6,3,8))
        tile=edits.mesh([lot],flat)
        styles={round(tile[i-1]*16) for i in range(6,len(tile),7) if abs(tile[i]-.299)<.0001}
        self.assertTrue({1,5,6,10,11}<=styles)
        for kind,key in (('lot',4<<64),('lot',(2<<64)|(3<<44)),('fir',1<<64)):
            with self.assertRaises(ValueError):
                edits.decode(edits.encode([edits.Edit(kind,0.,0.,0.,0,key)]))

    def test_hardware_aisles_and_room_finishes(self):
        from pnw import decor
        v=self.view
        room=v.neighborhood.room=Room('Paint shop','hardware',100.,0.,0.,-1.,4.,(),0)
        panels=[]
        room.render(flat,lambda corners,color,material:panels.append(corners))
        self.assertTrue(panels)
        for side,item in zip((-0.8,-2.2,.8,2.2),('Tidepool','Midnight vine','Fired rosette','Shelf')):
            v.camera=(*room.point(side,1.6),0.,0.)
            v.change_car()
            self.assertEqual(v.notebook.page,v.shelf_department())
            self.press(item)
            self.press('Back')
            self.press('Back')
        self.assertFalse(any(self.h.stock))
        v.notebook=life.LifeMenu(v,room)
        self.press('Review')
        self.press('Pay')
        self.assertEqual(self.h.count('Midnight vine'),1)
        v.neighborhood.room=None
        v.camera=(0.,0.,0.,0.)
        edits.build(v,'rooms')
        v.edit_tile=edits.mesh(v.career.edits,flat)
        v.change_car()
        self.press('Decorate')
        self.press('Bathroom')
        self.press('Ceiling')
        self.press('Meadow bloom')
        self.assertIn('Buy',v.notebook.note)
        original,sample=v.notebook.finish_preview
        self.assertEqual(decor.chosen(sample,2,'Ceiling'),2)
        self.assertEqual(v.career.edits[0],original)
        self.press('Back')
        self.assertIsNone(v.notebook.finish_preview)
        self.press('Midnight vine')
        self.press('DIY')
        self.press('Back')
        self.assertEqual(self.h.count('Midnight vine'),1)
        cash=v.wallet
        v.wallet=0
        self.press('Hire')
        self.assertIn('Need',v.notebook.note)
        self.assertEqual(self.h.count('Midnight vine'),1)
        v.wallet=cash
        self.press('Ceiling')
        self.press('Midnight vine')
        self.press('Hire')
        self.press('Floor')
        self.press('Fired rosette')
        self.press('DIY')
        self.press('Fit and finish')
        self.press('Wall paint')
        self.press('Tidepool')
        self.press('DIY')
        self.press('Fit and finish')
        self.assertEqual(v.wallet,cash-125)
        self.assertEqual(sum(self.h.stock),1)
        # The same 64-bit lot also stores crops. A harvest must preserve decor.
        key=v.career.edits[0].key
        self.assertIn('ready',edits.build(v,'garden'))
        self.h.stock[life.INDEX['Seed & feed']]=1
        with patch('time.time',return_value=100):edits.build(v,'garden')
        with patch('time.time',return_value=500):edits.build(v,'garden')
        v.career.load(v,v.career.path)
        lot=v.career.edits[0]
        self.assertEqual(lot.key,key|edits.FARM)
        self.assertEqual([decor.chosen(lot,2,k) for k in decor.SURFACES],[5,1,2])
        self.assertEqual(decor.chosen(lot,0,'Walls'),0)
        tile=edits.mesh([lot],flat)
        styles={round(tile[i-1]*16) for i in range(6,len(tile),7) if abs(tile[i]-.299)<.0001}
        self.assertTrue({1,5,7,8}<=styles)

    def test_shop_cook_serve_reload(self):
        v=self.view
        v.notebook=CounterMenu(v,self.room)
        self.press('Shop with cart')
        self.press('Supper job')
        self.assertEqual(self.h.order,0)
        self.assertIn("Salmon",self.h.guide(v,100,0,0)[1])
        for aisle,item in [('Produce','Lemon'),('Seafood','Salmon'),('Dairy','Butter'),('Bakery','Rice')]:
            self.press(aisle)
            self.press(item)
            self.press('Back')
        self.assertFalse(any(self.h.stock))
        self.press('Review')
        self.press('Pay')
        self.assertEqual(v.wallet,2484)
        self.assertIn("Home",self.h.guide(v,100,0,0)[1])
        self.press('Back')
        self.assertTrue(v.change_car())
        self.press('Kitchen')
        self.press('Lemon butter')
        self.assertEqual(self.h.servings,2)
        self.assertIn("Serve family",self.h.guide(v,0,0,0)[1])
        self.assertFalse(any(self.h.stock))
        self.press('Serve family')
        self.assertEqual((self.h.jobs,self.h.served,self.h.order,v.wallet),(1,1,-1,2515))
        saved=Career()
        saved.load(v,v.career.path)
        self.assertEqual(saved.household.record(),self.h.record())
        self.assertFalse(saved.household.basket)
        v.stamina=.1
        self.press('Eat')
        self.assertEqual((v.stamina,self.h.servings,self.h.meal),(1.,0,-1))
        self.h.serve(v,True)
        self.assertEqual(v.wallet,2515)

    def test_cart_reservation_capacity_and_departure(self):
        v=self.view
        v.notebook=life.LifeMenu(v,self.room)
        self.press('Produce')
        for i in range(15):self.press('Potato')
        self.assertEqual(len(self.h.basket),12)
        v.wallet=10
        self.h.checkout(v)
        self.assertEqual((v.wallet,self.h.count('Potato')),(10,0))
        self.h.visit(self.room)
        self.assertEqual(self.h.total(),12)
        self.h.visit(None)
        self.assertFalse(self.h.basket)
        self.assertFalse(any(self.h.stock))
        for name in ('ff','a'*1000,'11 11'):
            with self.assertRaises(ValueError):life.Household([name,*self.h.record()[1:]])
        with self.assertRaises(ValueError):life.Household(['',10,0,-1,-1,0,0,0])

    def test_all_recipes_and_pets(self):
        v=self.view
        for i,(dish,ingredients) in enumerate(life.RECIPES):
            self.assertIn('Need',self.h.cook(i))
            self.h.basket.extend(ingredients)
            self.h.checkout(v)
            self.assertIn(dish,self.h.cook(i))
            self.h.serve(v,False)
            self.h.serve(v,False)
        for i,(name,cost,food) in enumerate(life.PETS):
            h=life.Household()
            before=v.wallet
            h.adopt(v,i)
            h.adopt(v,i)
            self.assertEqual(v.wallet,before-cost)
            self.assertIn('Need',h.feed())
            h.basket.append(food)
            h.checkout(v)
            self.assertIn(name,h.feed())
            self.assertEqual((h.count(food),h.fed),(0,2))
            self.assertEqual(list(h.actors(v,0,0,0,flat))[0][6],i+1)
        self.assertEqual(style('amenity=animal_shelter'),'shelter')
        self.assertEqual(style('shop=pet'),'pet')

    def test_go_for_a_walk(self):
        v=self.view
        v.notebook=life.LifeMenu(v)
        self.press('Companions')
        self.press('Adopt Dog')
        self.press('Go for a walk')
        list(self.h.actors(v,0,0,0,flat))
        actor,=self.h.actors(v,0,3,0,flat)
        self.assertAlmostEqual(actor[3],1.65)
        self.assertTrue(self.h.walking)
        self.assertEqual(self.h.fed,0)
        self.assertFalse(life.Household(self.h.record()).walking)

    def test_paid_goods_only_consumed_on_valid_placement(self):
        v=self.view
        self.h.basket.append('Sofa')
        self.h.checkout(v)
        for allowed in (False,True):
            with patch.object(edits,'site_clear',return_value=allowed):
                edits.build(v,'place sofa')
            self.assertEqual((v.wallet,self.h.count('Sofa')),(2120,int(not allowed)))
        self.assertEqual(v.career.edits[-1].kind,'sofa')

    def test_entry_glass_and_finishes(self):
        v=self.view
        for command in ('siding','paint blue','fireplace','porch'):edits.build(v,command)
        lot,=edits.decode(edits.encode(v.career.edits))
        self.assertEqual(lot.key,edits.VERTICAL|edits.PORCH|edits.HEARTH|2)
        self.assertFalse(edits.open_doors([lot],0,-9))
        self.assertEqual(edits.open_doors([lot],0,-2),(lot,))
        closed=edits.mesh([lot],flat,doors=())
        opened=edits.mesh([lot],flat,doors=(lot,))
        self.assertLess(len(opened),len(closed))
        materials=[round(float(m),3) for m in closed[6::7]]
        self.assertEqual(materials[-48:],[.298]*48)
        self.assertIn(.297,materials)
        self.assertIn(.291,materials)

    def test_shop_shelf_collision_and_cart(self):
        v=self.view
        v.neighborhood.room=r=self.room
        for side,index in ((-.9,0),(-2.1,1),(.9,2),(2.1,3)):
            v.camera=(*r.point(side,1.5),0.,0.)
            self.assertTrue(v.change_car())
            self.assertEqual(v.notebook.page,life.GROCERY[index])
        self.assertNotEqual(r.aisle_clearance(*r.point(1.5,2)),r.point(1.5,2))
        self.h.basket.append('Milk')
        cart,=self.h.actors(v,r.x,1.,0,flat)
        self.assertEqual((cart[0],cart[-1]),(70,1))
        self.assertFalse(list(self.h.actors(v,0,0,0,flat)))
        self.assertEqual(self.h.total(),0)

    def test_dispenser_failure_is_local_and_repairable(self):
        from pnw import fuel
        v=self.view
        v.road=NS(x=3,z=0,bridge_roads=None,fuel_use=True,fuel=.5,speed=0,actor_kind=1)
        v.neighborhood.counters=[NS(kind='fuel',pumps=((1.,0.),(17.,0.)),x=9,z=0)]
        with patch.object(v.career,'save'):
            edits.impact(v,(1.2,0))
            v.career.edits=edits.decode(edits.encode(v.career.edits))
            self.assertFalse(fuel.at_pump(v))
            self.assertIn('out of service',fuel.gauge(v))
            v.road.x=19
            self.assertTrue(fuel.at_pump(v))
            self.assertIn('paid $30',fuel.refuel(v))
            self.assertEqual(v.road.fuel,1.)
            v.road=None
            self.assertIn('repaired',edits.build(v,'rebuild'))
            self.assertFalse(any(e.kind=='pump' for e in v.career.edits))

    def test_all_grocery_tags_match_camera_selection_on_both_faces(self):
        from dataclasses import replace
        from pnw.shop_goods import artwork,focus,products,tag
        from pnw.shop_floor import rows,light_footprints
        v=self.view
        self.assertEqual(len(artwork()),512*512*4)
        seen=set()
        for angle in (0.,1.35,math.pi):
            r=replace(self.room,nx=math.sin(angle),nz=math.cos(angle),width=7.,depth=11.,form='grocery',level=5.)
            v.neighborhood.room=r
            self.assertLessEqual(len(list(light_footprints(r))),8)
            for mid,start,end in rows(r):
                for side in (-1,1):
                    for section in (0,1):
                        for level in range(4):
                            d=start+(end-start)*(.25+section*.5)
                            pitch=math.atan2(1.275-(.23+level*.355),.53)
                            v.camera=(*r.point(mid+side*.90,d),angle+side*math.pi/2,pitch)
                            name,price=focus(r,v.camera)
                            self.assertEqual(life.GOODS[name],price)
                            seen.add(name)
                            self.assertTrue(v.change_car())
                            menu=v.notebook
                            self.assertEqual(life.AISLES[menu.page][menu.selected_row-1],(name,price))
                            v.notebook=None
                    tags=[]
                    tag(lambda *args:tags.append(args),name,mid,d,1.,side)
                    (left,right,*_),uv,mat=tags[0]
                    self.assertGreater((right[2]-left[2])*side,0.)
                    self.assertLess(uv[0],uv[2])
        self.assertEqual(seen,set(products()))

    def test_coolers_endcaps_and_perimeter_have_matching_goods(self):
        from dataclasses import replace
        from pnw.shop_goods import focus
        r=replace(self.room,width=7.,depth=11.,form='grocery',level=5.)
        def look(u,d,yaw,pitch):
            return focus(r,(*r.point(u,d),yaw,pitch))
        self.assertEqual(look(-1.62,2.7,0,.15),('Tomato',1))
        self.assertEqual(look(5.4,4.58,math.pi/2,.39),('Lemon',1))
        self.assertEqual(look(-5.4,5.51,-math.pi/2,.39),('Apple',1))
        self.assertEqual(look(0.,9.3,0.,.41),('Cream cheese',3))
        self.assertIsNone(look(0.,1.7,math.pi,0.))

    def test_pickup_review_and_payment_at_self_checkout(self):
        from dataclasses import replace
        from pnw.shop_floor import registers
        v,h=self.view,self.h
        v.neighborhood.room=r=replace(self.room,width=7.,depth=11.,form='grocery',level=5.)
        self.assertFalse(v.take_product())
        v.camera=(*r.point(.72,5.2),math.pi/2,0.)
        h.visit(r)
        h.carrier='Hands'
        self.assertTrue(v.take_product())
        self.assertIsNone(v.notebook)
        def tap(action):
            x,y,w,b=next(box for key,_,box in v.walk_tools(78,24) if key==action)
            v.scene_tap(x+w/2,y+b/2,78,24)
        tap('take-item')
        v.take_product()
        self.assertIn('full',v.photo_hint)
        self.assertEqual((h.basket,h.count('Milk'),v.wallet),(['Milk','Milk'],0,2500))
        tap('review-cart')
        self.assertFalse(v.take_product())
        self.press('Remove one')
        self.press('Pay')
        self.assertEqual((h.total(),v.wallet),(3,2500))
        v.notebook=None
        kiosk=list(registers(r,12))[2][0]
        v.camera=(*r.point(kiosk,.78),0.,0.)
        self.assertTrue(v.change_car())
        self.press('Pay')
        self.assertEqual((h.basket,h.count('Milk'),v.wallet),([],1,2497))

    def test_carried_stock_fits_each_carrier_and_upload_budget(self):
        from pnw.shop_goods import carried_mesh,products
        for carrier,capacity in life.CAPACITY.items():
            for name in products():
                mesh,solid=carried_mesh(carrier,(name,)*capacity)
                vertices=memoryview(mesh).cast('f')
                self.assertLessEqual(len(vertices)//8,4096)
                self.assertEqual(len(vertices)%32,0)
                self.assertGreater(solid,0)
                self.assertLessEqual(solid*8,len(vertices))
                if name=='Milk':self.assertLess(solid*8,len(vertices))
                if carrier!='Hands':
                    w,d=(.22,.32) if carrier=='Cart' else (.128,.188)
                    self.assertLessEqual(max(map(abs,vertices[::8])),w)
                    self.assertLessEqual(max(map(abs,vertices[2::8])),d)

    def test_grocery_checkout_shift_and_capacity(self):
        from dataclasses import replace
        from pnw.shop_floor import registers,employees,clearance
        v=self.view
        v.neighborhood.room=r=replace(self.room,width=7.,depth=11.,form='grocery',level=5.)
        self.assertEqual(sum(p[0]==0 for p in employees(r,12,flat,None)),2)
        self.assertEqual(sum(p[0]==0 for p in employees(r,2,flat,None)),1)
        v.time_mode=2
        first,second,kiosk,_=registers(r,2)
        v.camera=(*r.point(second[0],.76),0,0)
        self.assertEqual(r.register(v),'Lane closed')
        self.assertTrue(v.change_car())
        self.assertIn('closed',v.photo_hint)
        v.camera=(*r.point(.8,4.6),0,0)
        self.assertTrue(v.change_car())
        self.assertEqual(v.notebook.page,'Dairy & eggs')
        self.press('Milk')
        self.h.basket.extend(('Apple','Tomato'))
        v.notebook=life.LifeMenu(v,r)
        self.press('Carry by hand')
        self.assertEqual(self.h.carrier,'Cart')
        self.press('Take basket')
        self.assertEqual(self.h.carrier,'Basket')
        v.camera=(*r.point(kiosk[0],.78),0,0)
        self.assertEqual(r.register(v),'Self checkout')
        self.assertTrue(v.change_car())
        self.press('Pay $')
        self.assertEqual((self.h.count('Milk'),self.h.basket),(1,[]))
        self.assertNotEqual(clearance(r,*r.point(first[0],1.5)),r.point(first[0],1.5))

    def test_admission_follows_transport_to_matching_ward(self):
        from dataclasses import replace
        from pnw import emergency_room as er
        v=self.view
        room=replace(self.room,kind='health',form='hospital',depth=9.,level=5.)
        v.neighborhood.room=room
        contacts=v.foot_contacts
        key=0,341
        case=NS(destination=room.name,advance=lambda *_:None,service=lambda *_:([],None,True),
                x=0,z=0,status='',fatal=False)
        contacts.incidents[key]=case
        sim=NS(separate_walker=lambda x,z,y:(x,z))
        contacts.update([],10,(0,0),flat,[],sim,None)
        v.age=11.
        self.assertFalse(contacts.incidents)
        self.assertEqual(er.patients(v,room),[key])
        self.assertFalse(er.patients(v,replace(room,name='Elsewhere')))
        v.camera=(*room.point(-1.5,6.5),0.,0.)
        self.assertTrue(v.change_car())
        self.assertIn(key,contacts.visited)
        v.camera=(*room.point(0,8),0.,0.)
        self.assertIn('staff only',er.action(v,room))
        contacts.update([],915,(0,0),flat,[],sim,None)
        self.assertFalse(contacts.admissions or contacts.visited)

    def test_grocery_pickup_requires_the_customer_car(self):
        from dataclasses import replace
        from pnw.work_shifts import offers
        v=self.view
        v.neighborhood.room=r=replace(self.room,width=7.,depth=11.,form='grocery',level=5.)
        self.assertEqual([job.name for job in offers(v,[r],[])],['Personal shopper'])
        slot=('surface',1230,-90)
        car=NS(x=123,z=-9,garage_slot=slot)
        v.parked_cars.append(car)
        v.neighborhood.parking={slot:(123,-9,0,'lot')}
        route,=(job for job in offers(v,[r],[]) if job.name=='Grocery pickup')
        for stop in route.stops:
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(stop.ready(v))
        v.parked_cars.remove(car)
        self.assertFalse(route.stops[-1].ready(v))

    def test_gallery_stairs_and_lift(self):
        from dataclasses import replace
        v=self.view
        v.neighborhood.room=r=replace(self.room,lounge=42.)
        self.assertTrue(r.gallery())
        v.notebook=CounterMenu(v,r)
        self.press('Lift to gallery')
        self.assertEqual(v.upper_drop,3.6)
        prev=r.point(0,1)
        x,z,drop=r.upper_move(*r.point(0,3),prev,3.6)
        self.assertEqual(drop,3.6)
        self.assertLess(z,2.6)
        for offsets,goal in ((range(-31,32),0.),(range(31,-32,-1),3.6)):
            for step in offsets:
                x,z,new=r.upper_move(*r.point(step/10,3),prev,drop)
                self.assertLessEqual(abs(new-drop),.181)
                prev=x,z
                drop=new
            self.assertAlmostEqual(drop,goal)
        self.assertTrue(v.change_car())
        self.assertIsNone(v.upper_room)
        self.assertFalse(replace(r,width=3.).gallery())


    def test_homestead_meal_supply_once_per_cycle(self):
        v=self.view
        self.assertIn('Greenhouse',edits.build(v,'garden'))
        self.assertEqual(v.wallet,1850)
        self.assertIn('Buy Seed',edits.build(v,'garden'))
        self.h.basket.append('Seed & feed')
        self.h.checkout(v)
        with patch('time.time',return_value=1000):
            self.assertIn('Watered',edits.build(v,'garden'))
            self.assertIn('180 seconds',edits.build(v,'garden'))
            edits.build(v,'paint sage')
        self.assertEqual(v.wallet,1646)
        v.career.load(v,v.career.path)
        h=v.career.household
        self.assertEqual(h.count('Seed & feed'),0)
        self.assertTrue(edits.mesh(v.career.edits,flat))
        with patch('time.time',return_value=1180):
            h.stock[life.INDEX['Milk']]=99
            self.assertIn('space',edits.build(v,'garden'))
            self.assertEqual(h.count('Eggs'),0)
            h.stock[life.INDEX['Milk']]=0
            self.assertIn('Harvested',edits.build(v,'garden'))
            v.career.load(v,v.career.path)
            self.assertIn('Buy Seed',edits.build(v,'garden'))
        self.assertEqual([v.career.household.count(k) for k in ('Milk','Tomato','Eggs')],[1,3,2])

    def test_room_and_hearth_upgrades(self):
        v=self.view
        v.career.edits.append(edits.Edit('bed',2,0,0))
        self.assertIn('Remove',edits.build(v,'rooms'))
        v.career.edits.pop()
        self.assertIn('fitted',edits.build(v,'rooms'))
        self.assertEqual(v.wallet,1600)
        self.assertIn('lit',edits.build(v,'fireplace'))
        self.assertIn('out',edits.build(v,'fireplace'))
        self.assertIn('Buy dry',edits.build(v,'fireplace'))
        self.h.basket.append('Dry firewood')
        self.h.checkout(v)
        self.assertIn('lit',edits.build(v,'fireplace'))
        self.assertEqual(self.h.count('Dry firewood'),0)
        tile=edits.mesh(v.career.edits,flat)
        self.assertEqual(sum(abs(m-.297)<.0001 for m in tile[6::7]),6)
        from pnw.vehicle_impact import walk_past_obstacles
        pos=(0.,-5.)
        for z in range(-49,9):
            pos=walk_past_obstacles(pos,(0.,z/10),lambda x,z:5.4,[tile.obstacles])
        self.assertAlmostEqual(pos[1],.8)
        for side in (-1,1):
            pos=walk_past_obstacles((0,-1.5),(1.68*side,-1.5),lambda x,z:5.4,[tile.obstacles])
            self.assertAlmostEqual(pos[0],1.68*side)

    def test_neighbor_trip_tent_and_memories(self):
        from pnw.field_trips import FieldRadio
        v=self.view
        self.h.basket.extend(('Flowers','Camp stove','Trail mix','Tent'))
        self.h.checkout(v)
        v.notebook=life.LifeMenu(v)
        self.press('Neighbors')
        self.press('Invite Rowan')
        self.press('Give Rowan')
        self.assertEqual(self.h.count('Flowers'),0)
        self.press('Say goodbye')
        v.career.load(v,v.career.path)
        self.assertIsNone(v.career.circle.guest)
        v.notebook=ExploreMenu(v)
        self.press('Pocket field')
        self.assertIsInstance(v.notebook,FieldRadio)
        self.press('Invite Rowan')
        self.assertEqual(v.career.circle.guest,0)
        v.camera=(120.,0.,0.,0.)
        with patch.object(edits,'site_clear',return_value=False):
            self.assertIn('clear',edits.build(v,'pitch camp'))
        with patch.object(edits,'site_clear',return_value=True):
            v.notebook=FieldRadio(v)
            self.press('Pitch')
            self.assertIn('Pack',edits.build(v,'pitch camp'))
        self.assertTrue(edits.mesh(v.career.edits,flat))
        v.stamina=.3
        v.notebook=FieldRadio(v)
        self.press('Camp supper')
        self.assertEqual(v.stamina,1.)
        self.assertEqual(v.career.household.count('Trail mix'),0)
        self.assertEqual(v.career.circle.memories,[7,0])
        v.camera=(120.,10.,0.,0.)
        self.assertIn('Walk',edits.build(v,'pack camp'))
        v.camera=(120.,1.,0.,0.)
        self.assertIn('packed',edits.build(v,'pack camp'))
        self.assertEqual(v.career.household.count('Tent'),1)

    def test_gym_and_practice(self):
        from pnw.bouldering import Climb,ROWS
        from pnw.field_trips import Circle,CLIMB,PRACTICE
        from bake_region import place_type
        from dataclasses import replace
        self.assertEqual(style(place_type(dict(leisure='sports_centre',sport='climbing'))),'climbing')
        v=self.view
        v.career.circle.invite(1)
        gym=replace(self.room,kind='climbing')
        geometry=[]
        gym.render(flat,lambda *args:geometry.append(args))
        self.assertTrue(geometry)
        for room in (None,gym):
            game=Climb(v,room)
            for _ in range(20):
                paths=[game.path]
                for row in game.holds[1:]:
                    paths=[p+[col] for p in paths for col in row if abs(p[-1]-col)<=2]
                self.assertTrue(paths)
                for step in range(ROWS-1):
                    self.assertIsNotNone(game.hint())
                    game.move(game.hint())
                self.assertEqual(len(game.path),ROWS)
                self.assertEqual(v.career.circle.memories,[0,PRACTICE|CLIMB if room else PRACTICE])
                game.move(0)
        for bad in ([],[0,0,0,1],[0,True,0],[6,0,0],[-1,1,0]):
            with self.assertRaises(ValueError):Circle(bad)

    def test_firewood_and_camp_kitchen(self):
        from pnw.field_trips import JULES,SUPPER
        v=self.view
        tent=edits.Edit('camp',50.,80.,1.2)
        v.career.edits.append(tent)
        v.camera=(*tent.point(0,-3),tent.yaw,0.)
        v.career.circle.invite(JULES)
        for name in life.RECIPES[0][1]:self.h.stock[life.INDEX[name]]=1
        self.assertTrue(v.change_car())
        self.press('Light campfire')
        self.assertIn('Buy dry firewood',v.notebook.note)
        self.press('Kitchen')
        self.press('Lemon butter')
        self.assertIn('stove',v.notebook.note)
        self.press('Back')
        self.h.stock[life.INDEX['Dry firewood']]=1
        self.press('Light campfire')
        self.assertFalse(self.h.count('Dry firewood'))
        self.assertIn('Put out',edits.build(v,'pack camp'))
        lit=edits.decode(edits.encode(v.career.edits))[-1]
        self.assertTrue(lit.key&edits.HEARTH)
        tile=edits.mesh([lit],flat)
        self.assertEqual(sum(abs(m-.297)<.0001 for m in tile[6::7]),12)
        v.edit_walls=tile.obstacles
        self.press('Ask Jules')
        self.press('Lemon butter')
        c=v.career.circle
        self.assertIsNone(v.notebook)
        self.assertTrue(c.cooking)
        for _ in range(55):c.update(v,.1)
        self.assertEqual(self.h.servings,2,v.photo_hint)
        self.assertLess(math.dist(c.last,lit.point(1.72,-2.25)),.13)
        two=edits.mesh([lit],flat,plating=(lit,0,2))
        one=edits.mesh([lit],flat,plating=(lit,0,1))
        self.assertGreater(len(two),len(one))
        self.assertGreater(len(one),len(tile))
        v.change_car()
        self.assertNotIn('Serve family',v.notebook.lines(80))
        self.press('Share with Jules')
        self.assertEqual(c.memories[JULES],SUPPER)
        self.press('Eat')
        self.press('Put out')
        self.press('Pack tent')
        self.assertIsNone(v.notebook)
        v.career.load(v,v.career.path)
        self.assertEqual(v.career.edits,[self.home])
        self.assertFalse(v.career.household.servings)
        self.assertFalse(any(v.career.household.stock))

    def test_friend_cooking_only_commits_on_arrival(self):
        v=self.view
        c=v.career.circle
        c.invite(0)
        h=self.h
        for name in life.RECIPES[1][1]:h.stock[life.INDEX[name]]=1
        before=h.record()
        v.edit_walls=v.edit_tile.obstacles
        def ask():
            v.change_car()
            self.press('Ask Rowan')
            self.press('Clam chowder')
            self.assertIsNone(v.notebook)
            c.update(v,.1)
            self.assertEqual(before,h.record())
        ask()
        v.camera=(30.,30.,0.,0.)
        c.update(v,.1)
        self.assertIsNone(c.cooking)
        v.camera=(0.,0.,0.,0.)
        ask()
        v.change_car()
        self.press('Stop cooking')
        self.assertIsNone(c.cooking)
        self.press('Back')
        ask()
        c.last=(0.,0.)
        with patch('pnw.vehicle_impact.walk_past_obstacles',side_effect=lambda start,*args:start):
            for _ in range(120):c.update(v,.1)
        self.assertIsNone(c.cooking)
        self.assertIn('blocked',v.photo_hint)
        ask()
        for _ in range(60):c.update(v,.1)
        self.assertEqual(h.servings,2,v.photo_hint)
        self.assertFalse(any(h.stock))
        v.career.load(v,v.career.path)
        self.assertEqual(h.record(),v.career.household.record())

    def test_first_camp_by_controller(self):
        from pnw.field_trips import WalkerMenu,FieldRadio,CAMP,SUPPLIES,CAMPING,HIKE,ROWAN
        v=self.view
        v.regional=False
        v.outing=None
        v.notebook=WalkerMenu(v)
        v.notebook.menu_button(14)
        v.notebook.menu_button(0)
        v.camera=(*CAMP,0.,0.)
        v.notebook=FieldRadio(v)
        self.press('Meet Rowan')
        for name,x,z in SUPPLIES:
            v.camera=(x,z,0.,0.)
            v.notebook=FieldRadio(v)
            self.press('Gather '+name)
        v.camera=(*CAMP,0.,0.)
        v.notebook=FieldRadio(v)
        self.press('Build camp')
        self.assertTrue(v.camp_built and v.tent)
        v.career.load(v,v.career.path)
        self.assertEqual(v.career.circle.record(),[1,CAMPING|HIKE,0])
        v.notebook=FieldRadio(v)
        self.press('Invite Rowan')
        self.assertEqual(v.career.circle.guest,ROWAN)

        v.notebook=FieldRadio(v)
        self.press('Camp kitchen')
        self.press('Ask Rowan')
        self.press('Berry pancakes')
        for _ in range(60):v.career.circle.update(v,.1)
        self.assertEqual(v.career.household.servings,2,v.photo_hint)
        v.camp_action(None)
        self.assertFalse(any(v.career.household.stock))

    def test_radio_walk_and_airlift(self):
        from pnw.field_trips import FieldRadio,guide_step,route,CAMP
        from pnw.river_explore import walk_to
        from pnw.river_walk import channel
        v=self.view
        v.regional=False
        v.outing=None
        owner=NS(x=0.,z=0.,yaw=0.)
        v.notebook=FieldRadio(v)
        self.press('Walk to base')
        for _ in range(100):
            guide_step(v,owner.x,owner.z)
            if v.destination:v.destination=walk_to(owner,v.destination,.1)
        self.assertLess(math.dist(CAMP,(owner.x,owner.z)),.28)
        self.assertFalse(v.path_steps)
        v.camera=owner.x,owner.z,owner.yaw,0.
        v.notebook=FieldRadio(v)
        with patch.object(v,'start_outing') as ride:
            self.press('Request airlift')
            ride.assert_called_once_with('helicopter')
        for end in ((-40.,113.),(15.,8.)):
            job=route((0.,0.),end)
            with self.assertRaises(StopIteration) as result:
                for _ in range(301):next(job)
            points=result.exception.value
            self.assertEqual(bool(points),end[0]<0)
            for point in points:self.assertIsNone(channel().water_height(*point))

    def test_airlift_from_trailhead_and_dismount(self):
        from pnw.field_trips import FieldRadio,guide_step,CAMP,ROWAN
        from pnw.river_explore import walk_to
        v=self.view
        v.regional=False
        v.outing=None
        v.career.circle.invite(ROWAN)
        owner=NS(x=0.,z=0.,yaw=0.,pitch=0.,cancel_keys=lambda:None)
        with patch.object(v,'start_outing') as start:
            v.notebook=FieldRadio(v)
            self.press('Request airlift')
            self.assertTrue(v.path_search)
            v.controller_button(1)
            self.assertFalse(v.radio_ride or v.destination or v.path_search or v.path_steps)
            v.notebook=FieldRadio(v)
            self.press('Request airlift')
            ride=v.radio_ride
            for _ in range(150):
                ride.advance(v,owner,.1)
                if ride.phase=='hoist':break
                guide_step(v,owner.x,owner.z)
                if v.destination:v.destination=walk_to(owner,v.destination,.1)
            start.assert_called_once_with('helicopter')
        self.assertLess(math.dist(ride.spot,CAMP),.3)
        self.assertTrue(ride.waiting())
        low=ride.hoist(v,5.)[2][1]
        ride.advance(v,owner,ride.HOIST)
        self.assertFalse(ride.waiting())
        self.assertGreater(ride.hoist(v,5.)[2][1],low+50)
        v.regional=True
        v.glider=NS(look=(0.,0.),look_yaw=0.,look_pitch=0.)
        ride.board(NS(glider=v.glider,elevation=flat))
        left=ride.distance
        for _ in range(int(ride.CRUISE+ride.LANDING)-1):
            ride.advance(v,owner,1.)
            remaining=math.dist((owner.x,owner.z),ride.finish)
            self.assertLessEqual(remaining,left)
            self.assertGreater(v.glider.clearance,0.)
            left=remaining
        ride.advance(v,owner,1.)
        self.assertIsNone(v.radio_ride)
        self.assertTrue(v.on_city_foot())
        self.assertEqual(v.outing,'hangar')
        self.assertEqual((owner.x,owner.z),ride.finish)
        self.assertEqual(v.career.circle.guest,ROWAN)

    def test_radio_taxi_dispatch_coverage_and_arrival(self):
        from concurrent.futures import Future
        from pnw.field_trips import FieldRadio
        from pnw.radio_rides import taxi_trip,taxi_stops
        v=self.view
        title,outing,end=taxi_stops()[0]
        origin=v.camera[:2]
        far={'points':[(0,0.,0.),(10,200.,0.)]}
        local={'points':[(0,*origin),(10,*end)]}
        with patch('pnw.destination_search.route_choices',return_value=[far]) as choices:
            with self.assertRaises(ValueError):taxi_trip(origin,end,0.,title)
            choices.return_value=[far,local]
            trip=taxi_trip(origin,end,0.,title)
        self.assertEqual(trip.route,(origin,end))
        job=Future()
        with patch.object(v,'submit_asset',return_value=job),patch('pnw.destination_search.router_available',return_value=True):
            v.notebook=FieldRadio(v)
            self.press('Taxi to Pike')
            v.controller_button(1)
            self.assertTrue(job.cancelled())
            self.assertIsNone(v.radio_ride)
        with patch.object(v,'submit_asset') as dispatch,patch.object(v,'start_outing') as start:
            from pnw.radio_rides import Taxi
            cab=Taxi(title,outing,end)
            cab.request(v)
            dispatch.return_value.result.side_effect=ValueError()
            cab.advance(v,None,.1)
            self.assertFalse(v.radio_ride)
            start.assert_not_called()
            dispatch.return_value.result.side_effect=None
            dispatch.return_value.result.return_value=trip
            cab.request(v)
            cab.advance(v,None,.1)
            start.assert_called_once_with('car',trip=trip)
            v.road=NS(autopilot=NS(arrived=False))
            cab.board(v)
            cab.advance(v,None,.1)
            self.assertEqual(start.call_count,1)
            cab.driver.arrived=True
            cab.advance(v,None,.1)
            start.assert_called_with(outing)

    def test_shared_firsts_and_invitations(self):
        from pnw.field_trips import FieldRadio,HIKE,RIDE,ROWAN,JULES
        from pnw.bouldering import Climb
        v=self.view
        c=v.career.circle
        c.invite(ROWAN)
        c.remember(HIKE)
        v.road=NS(has_cabin=True)
        c.update(v,1)
        v.camera=(160.,0.,0.,0.)
        c.update(v,1)
        v.road=None
        v.career.load(v,v.career.path)
        c=v.career.circle
        self.assertEqual(c.memories,[HIKE|RIDE,0])
        c.memories[JULES]=HIKE
        v.destination=(0.,0.)
        c.update(v,500)
        self.assertIsNone(c.offer)
        v.destination=None
        c.update(v,76)
        self.assertIsNone(v.notebook)
        self.assertEqual(c.offer,(ROWAN,'Camping trip'))
        v.notebook=FieldRadio(v)
        self.press('Maybe later')
        v.notebook=None
        c.update(v,210)
        self.assertIsNone(c.offer)
        c.update(v,31)
        self.assertEqual(c.offer,(JULES,'Pocket climbing'))
        v.notebook=FieldRadio(v)
        v.pause_owner=NS(cancel_keys=lambda:None,clock=lambda:10.,paused_total=0.)
        self.press('Join Jules')
        self.assertIsInstance(v.notebook.game,Climb)
        self.assertIsNone(c.offer)
        self.assertEqual(c.guest,JULES)

    def test_companion_speech_uses_only_their_own_history(self):
        from pnw.field_trips import ROWAN,JULES,HIKE,CLIMB
        from pnw.street_dialogue import prompt,LOCAL
        v=self.view
        c=v.career.circle
        st=v.street
        st.bank={'slt/hello':b''}
        st.last=1.
        st.listener=(0.,0.)
        ids=[]
        for i,flag,detail in ((ROWAN,HIKE,'hiking at Rainier'),(JULES,CLIMB,'topping out at the gym'),(ROWAN,HIKE,'hiking at Rainier')):
            c.invite(i)
            c.remember(flag)
            pose=st.accompany(c,(0,1.,5.,1.,0.,12.5,c.appearance))
            st.previous[pose[6]]=pose
            self.assertTrue(st.begin_companion(c))
            ids.append(st.person)
            self.assertEqual(c.shared(),(detail,))
            self.assertIn(detail,st.setting)
            message=prompt(st.person,LOCAL['together'],0,False,'walk',None,'',st.setting,st.persona)
            self.assertIn(st.persona,message)
            self.assertIn(detail,message)
            self.assertNotIn('topping out' if i==ROWAN else 'hiking at Rainier',message)
            st.stop()
            self.assertFalse(st.persona)
        self.assertEqual(ids[0],ids[2])
        self.assertNotEqual(ids[0],ids[1])
        with patch.object(st.dialogue,'binary','local'),patch.object(st.dialogue,'ask') as ask:
            st.narrator=object()
            self.assertTrue(st.begin_companion(c))
            self.assertIn('Remember?',st.labels)
            # The player's hello is playing, the friend's reply is queued.
            self.assertEqual(st.queue.pop(0),(0,'greet'))
            st.selected=st.labels.index('Next trip?')
            v.controller_button(0)
            v.controller_button(0)
            ask.assert_called_once()
            self.assertEqual(c.offer,(ROWAN,'Camping trip'))
            self.assertEqual(ask.call_args.args[4],c.offer[1])
            self.assertIsNone(v.notebook)
            st.stop()
            st.narrator=None
        st.listener=(10.,0.)
        self.assertFalse(st.begin_companion(c))


class ValleyTests(unittest.TestCase):
    def test_coordinates_and_return(self):
        from pnw.street_map import coordinates
        lat,lon=coordinates(*valley.project(0,0))
        self.assertAlmostEqual(lat,46.73561964,6)
        self.assertAlmostEqual(lon,-121.57003939,6)
        v=RainierView(NS())
        v.camera=(47.,62.,-.87,.12)
        with patch.object(v,'start_outing') as start:
            m=ExploreMenu(v)
            m.activate_row(m.lines(80).index('Ohanapecosh regional trails'))
        outing,landing=start.call_args.args
        self.assertEqual(outing,'transit-stop')
        v.regional=True
        v.outing=outing
        original=v.camera
        v.camera=landing
        with patch.object(v,'release'):v.return_to_valley()
        for recovered,wanted in zip(v.valley_pose,original):self.assertAlmostEqual(recovered,wanted)

    def test_walking_to_edge_reuses_prefetch_and_honors_party(self):
        from concurrent.futures import Future
        v=RainierView(NS())
        v.camera=(0.,0.,0.,0.)
        owner=NS(x=950,z=48,yaw=.5,pitch=.2)
        prepared=Future()
        with patch.object(v,'submit_asset',return_value=prepared) as submit:
            v.party=True
            v.check_trail_edge(owner)
            submit.assert_not_called()
            v.party=None
            v.check_trail_edge(owner)
            owner.x=1018
            v.check_trail_edge(owner)
            submit.assert_called_once()
        self.assertIs(v.travel_job,prepared)
        self.assertEqual(v.stair_landing,valley.pose(1018,48,.5,.2))

    def test_survey_matches_usgs_and_parent(self):
        from geometry import HeightField,Vec
        from pnw.river_walk import site
        from pnw.elevation import surface
        base=HeightField(2,2,Vec(0.,0.,0.),10.,10.,(400.,)*4,'meters')
        rgb,(grid,mesh)=valley.survey(base)
        self.assertEqual(len(rgb),512*512*3)
        self.assertEqual(len(mesh),129*129*7)
        self.assertAlmostEqual(surface(grid,valley.X,valley.Z),surface(site()[0],0,0))
        self.assertEqual(surface(grid,valley.X-1024,valley.Z),400.)
        marks=set()
        cell=math.floor(valley.X/512),math.floor(valley.Z/512)
        valley.draw(cell,flat,lambda vertices,color,m:marks.add(m),set())
        self.assertEqual(marks,{.192,.53})
        self.assertTrue(valley.forest(*cell))
        self.assertFalse(valley.forest(0,0))
