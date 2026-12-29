"""Local household economy. Only paid goods and committed activities persist."""
from pnw.professions import Labor
import math
from pnw.hiking import HikeMenu
from pnw.field_trips import NEIGHBORS,FLOWERS,MEAL,SUPPER,ROWAN
from pnw.river_camp import CAMP
from pnw.river_walk import channel
from pnw.river_overlay import hit
from pnw import world_edits,decor,neighbors

# Product, recipe and companion indices are save IDs. Append, never reorder.
AISLES={
    'Produce':(('Potato',1),('Onion',1),('Lemon',1),('Apple',1),('Berries',4),('Greens',2),('Tomato',1)),
    'Seafood & meat':(('Salmon',9),('Clams',5),('Ham',4),('Franks',4),('Chicken',6),('Bacon',5)),
    'Dairy & eggs':(('Milk',3),('Butter',4),('Eggs',3),('Cheddar',4),('Cream cheese',3),('Cream',3)),
    'Bakery & pantry':(('Bread',3),('Bun',1),('Cereal',4),('Flour',3),('Rice',2),('Pasta',2),('Coffee',5),('Peanut butter',4)),
    'Pet supplies':(('Pet food',3),('Hay',2),('Fish flakes',1)),
    'Home & garden':tuple((name.title(),world_edits.PRICES[name]) for name in
                          ('bench','planter','lamp','sofa','table','shelf','bed','hedge')),
    'Outdoor supplies':(('Dry firewood',6),('Trail mix',3),('Camp stove',25),('Flowers',4),('Tent',45),('Seed & feed',4)),
    **decor.AISLES,
}
GROCERY=tuple(AISLES)[:4]
CAPACITY={'Cart':12,'Basket':6,'Hands':2}
GOODS=dict(item for name,items in AISLES.items() if name not in decor.AISLES for item in items)
GOODS.update(decor.STOCK)
INDEX={name:i for i,name in enumerate(GOODS)}
RECIPES=(
    ('Lemon butter salmon',('Salmon','Lemon','Butter','Rice')),
    ('Clam chowder',('Clams','Cream','Potato','Onion')),
    ('Berry pancakes',('Berries','Flour','Milk','Eggs')),
    ('Seattle dog',('Bun','Franks','Cream cheese','Onion')),
    ('Cereal',('Cereal','Milk')),
    ('Grilled cheese',('Bread','Cheddar','Butter')),
    ('Ham sandwich',('Bread','Ham','Greens','Tomato')),
    ('Chicken salad',('Chicken','Greens','Apple')),
    ('Breakfast skillet',('Bacon','Eggs','Potato')),
    ('Tomato pasta',('Tomato','Pasta','Butter')),
    ('Apple toast',('Bread','Apple','Peanut butter')),
    ('Coffee with cream',('Coffee','Cream')),
)
PETS=(('Dog',65,'Pet food'),('Cat',40,'Pet food'),('Fish',12,'Fish flakes'),('Guinea pig',25,'Hay'))
SHOPS={'outdoor':'Outdoor supplies','market':'Shop with cart','fuel':'Shop with cart','travel_center':'Shop with cart',
       'hardware':'Home & garden','garden':'Home & garden','shelter':'Adopt a companion','pet':'Pet shop'}


class Household:
    def __init__(self,record=None):
        self.stock=bytearray(len(GOODS))
        self.basket=[]
        self.carrier='Cart'
        self.store=self.trail=None
        self.walking=False
        self.meal=self.order=self.pet=-1
        self.servings=self.fed=self.served=self.jobs=0
        if record is None:return
        if not isinstance(record,list) or len(record)!=8:raise ValueError
        pantry,*values=record
        if not isinstance(pantry,str) or len(pantry)>len(GOODS)*2:raise ValueError
        raw=bytes.fromhex(pantry)
        limits=((-1,len(RECIPES)-1),(0,2),(-1,len(RECIPES)-1),(-1,len(PETS)-1),
                (0,3),(0,1000000),(0,1000000))
        if (raw.rstrip(b"\0").hex()!=pantry or any(n>99 for n in raw)
                or any(type(n)!=int or not lo<=n<=hi for n,(lo,hi) in zip(values,limits))
                or (values[0]==-1)!=(values[1]==0)):raise ValueError
        self.stock[:len(raw)]=raw
        self.meal,self.servings,self.order,self.pet,self.fed,self.served,self.jobs=values

    def record(self):
        return [self.stock.rstrip(b'\0').hex(),self.meal,self.servings,self.order,self.pet,self.fed,self.served,self.jobs]

    def visit(self,room):
        key=(room.x,room.z,room.kind) if room else None
        if key!=self.store:
            self.basket.clear()
            self.store=key
            self.carrier='Cart'

    def count(self,name):
        return self.stock[INDEX[name]]

    def take(self,name):
        if len(self.basket)>=CAPACITY[self.carrier]:
            return self.carrier+' full · review or switch carrier'
        self.basket.append(name)
        return ''

    def total(self):
        return sum(GOODS[name] for name in self.basket)

    def checkout(self,view):
        amount=self.total()
        if not amount:return 'Nothing to pay for'
        if view.wallet<amount:return 'Insufficient funds · remove an item'
        if any(self.count(p)+self.basket.count(p)>99 for p in self.basket):return 'Storage full'
        for name in self.basket:self.stock[INDEX[name]]+=1
        view.wallet-=amount
        self.basket.clear()
        view.career.save(view)
        return f'Paid ${amount} · goods in your pack'

    def guide(self,view,x,z,yaw):
        from pnw.shop_counter import delivery_guide
        title,needs=RECIPES[self.order]
        missing=[name for name in needs if not self.count(name)]
        if self.meal==self.order:step='Home · Serve family'
        elif missing:step='Buy '+', '.join(missing)
        else:step='Home · Kitchen · Prepare'
        if not missing or self.meal==self.order:
            lot=world_edits.closest((o for o in view.career.edits if o.stage==6),x,z,('lot',),math.inf)
            if not lot:step='Finish your house first'
            elif lot.distance(x,z)>6:
                _,step=delivery_guide(('Home',*lot.point(0,-3)),x,z,yaw)
                step='Home · '+step
        return 'Supper · '+title,step

    def missing(self,index):
        _,needs=RECIPES[index]
        if self.servings:return 'Finish the current dish first'
        missing=[n for n in needs if not self.count(n)]
        if missing:return 'Need '+', '.join(missing)
        return ''

    def cook(self,index):
        note=self.missing(index)
        if note:return note
        dish,needs=RECIPES[index]
        for name in needs:self.stock[INDEX[name]]-=1
        self.meal,self.servings=index,2
        return dish+' · two servings ready'

    def serve(self,view,family):
        if not self.servings:return 'Prepare a meal first'
        message='Served family' if family else 'Ate '+RECIPES[self.meal][0]
        if family:
            self.served=min(1000000,self.served+1)
            if self.meal==self.order:
                pay=Labor('35-2013.00',40).quote(view).pay+sum(GOODS[n] for n in RECIPES[self.meal][1])
                view.wallet+=pay
                self.order=-1
                self.jobs=min(1000000,self.jobs+1)
                message+=f' · supper complete +${pay}'
        else:view.stamina=1.
        self.servings-=1
        if not self.servings:self.meal=-1
        return message

    def adopt(self,view,index):
        name,cost,_=PETS[index]
        if self.pet>=0:return 'You already have a companion'
        if not any(o.kind=='lot' and o.stage==6 for o in view.career.edits):return 'Finish a house first'
        if view.wallet<cost:return 'Insufficient funds'
        view.wallet-=cost
        self.pet,self.fed=index,1
        return name+' is waiting at home'

    def feed(self):
        if self.pet<0:return 'No pet at home'
        name,_,food=PETS[self.pet]
        if self.fed>=3:return name+' is full'
        if not self.count(food):return 'Need '+food
        self.stock[INDEX[food]]-=1
        self.fed+=1
        return 'Fed '+name

    def actors(self,view,x,z,yaw,ground):
        room=view.neighborhood.room if view.neighborhood else None
        if self.store:
            self.visit(room if room and room.contains(x,z) and not view.upper_room else None)
            if self.store and room.kind in ('market','fuel','travel_center'):
                reach=.92 if self.carrier=='Cart' else .34
                side=.31 if self.carrier=='Basket' else 0.
                a,b=room.constrain(x+reach*math.sin(yaw)+side*math.cos(yaw),z+reach*math.cos(yaw)-side*math.sin(yaw))
                a,b=room.aisle_clearance(a,b)
                if self.carrier!='Hands' or self.basket:
                    yield 70,a,room.floor(ground,a,b)+.025,b,math.degrees(yaw),float(tuple(CAPACITY).index(self.carrier)),len(self.basket)
        if view.edit_tile and (self.servings or self.served or self.pet>=0):
            home=world_edits.closest(view.edit_tile.lots,x,z,('lot',),24)
            if home and home.stage==6:
                if self.servings:
                    a,b=home.point(-2.06,2.3)
                    yield 72,a,view.terrain_height(home.x,home.z)+1.385,b,math.degrees(home.yaw),self.meal,self.servings
                if self.servings or self.served:
                    from pnw.market_life import shopper
                    a,b=home.point(1.17,1.38)
                    yield 0,a,ground(a,b),b,math.degrees(home.yaw)+190,12.5,shopper('family',1)
                if self.pet>=0 and not self.walking:
                    a,b=home.point(-1.05,1.16)
                    yield 71,a,ground(a,b),b,math.degrees(home.yaw)+155,view.age,self.pet+1
        if self.walking and self.pet in (0,1):
            # Follow the walker's actual path through doors rather than orbiting on turns.
            if self.trail is None or math.dist(self.trail,(x,z))>6:
                self.trail=x-.74*math.sin(yaw),z-.74*math.cos(yaw)
            a,b=self.trail
            distance=math.hypot(x-a,z-b)
            if distance>1.35:
                self.trail=a,b=x+(a-x)*1.35/distance,z+(b-z)*1.35/distance
            yield 71,a,view.walk_height(a,b),b,math.degrees(math.atan2(x-a,z-b)),view.age*9 if distance>1.35 else 0.,self.pet+1


def cook_site(v,camp):
    if v.travel_job or v.radio_ride or v.party:return None
    if not camp:return v.home_site()
    if v.regional:return v.camp_site()
    if v.tent and math.dist(CAMP,v.camera[:2])<6:return CAMP


def kitchen_check(v,site,index):
    if not site:return 'Stay near the kitchen'
    h=v.career.household
    if (site!=CAMP and site.kind=='camp' and index not in (4,6) and not
            (site.key&world_edits.HEARTH or h.count('Camp stove') or v.career.open_mode or v.career.circle.guest==ROWAN)):
        return 'Light the fire or bring a camp stove'
    if site!=CAMP and site.kind!='camp' and index not in (4,6) and getattr(v,'camera',None):
        from pnw import block_power
        if block_power.low_pressure(v,*v.camera[:2]):return 'Water pressure low · choose a cold meal'
        if block_power.dark(v,*v.camera[:2]):return 'Power out · choose a cold meal'
    return h.missing(index)


class Cooking:
    """Keep ingredients in the pack until the cook reaches the counter."""
    def __init__(self,site,index):
        self.site,self.index=site,index
        self.camp=site==CAMP or site.kind=='camp'
        if site==CAMP:
            self.counter=CAMP[0],CAMP[1]+2.5
            self.goal=CAMP[0],CAMP[1]+1.35
        elif self.camp:
            u,v=world_edits.CAMP_TABLE
            self.counter=site.point(u,v)
            self.goal=site.point(u,v-.97)
        else:
            self.counter=site.point(-.76,2.22)
            self.goal=site.point(-.76,1.31)
        self.moving=True
        self.heading=self.elapsed=self.prep=0.

    def advance(self,v,circle,dt):
        if cook_site(v,self.camp)!=self.site:return 'Cooking stopped · supplies kept'
        self.elapsed+=dt
        if self.elapsed>11:return 'Path blocked · try closer to the kitchen'
        if not circle.last:
            circle.walker(v,*v.camera[:3])
            if not circle.last:return
        a,b=circle.last
        distance=math.dist(circle.last,self.goal)
        self.moving=distance>.12
        x,z=self.goal if self.moving else self.counter
        self.heading=math.degrees(math.atan2(x-a,z-b))
        if self.moving:
            t=min(1.,1.65*dt/distance)
            step=a+(x-a)*t,b+(z-b)*t
            if v.regional:
                from pnw.vehicle_impact import walk_past_obstacles
                step=walk_past_obstacles(circle.last,step,v.walk_height,[w for w in v.wall_layers if w])
            elif channel().water_height(*step) is not None:return 'Path blocked by water'
            circle.phase=(circle.phase+math.dist(circle.last,step)*7)%12
            circle.last=step
            return
        self.prep+=dt
        if self.prep<2.5:return
        note=kitchen_check(v,self.site,self.index)
        if note:return note
        result=v.career.household.cook(self.index)
        v.career.save(v)
        return result


class LifeMenu(HikeMenu):
    def __init__(self,view,room=None,*,camp=False,visit=None,mailbox=None):
        self.mailbox=mailbox
        if mailbox:
            from pnw import block_jobs
            self.routes=list(block_jobs.offers(view,mailbox))
        self.visit=visit
        if visit:
            self.who=neighbors.settle(view,visit)
            self.host=neighbors.resident(self.who).name
            self.location=visit.room(*view.camera[:2],False)
            self.level=neighbors.unit(view,visit)
        self.camp=camp
        super().__init__(view)
        self.house=view.career.household
        self.room=room
        self.boxes=[]
        self.page=self.note=''
        self.area=0
        self.selection=None
        self.house.visit(room)

    @property
    def finish_preview(self):
        if self.page in ('Install','DIY','Sample'):
            lot,surface,index=self.selection
            return lot,decor.preview(lot,self.area,surface,index)

    def rows(self):
        h=self.house
        job=neighbors.meal_job(self.view)
        if self.mailbox:
            yield 'Local paper · Help wanted','paper',None
            yield 'Check mail','check-mail',None
            for floor in range(1,self.mailbox.floors):
                who=neighbors.address(self.mailbox,floor)
                parcel=self.view.street.memory.parcels.get(who)
                if parcel:
                    status='Received' if parcel[1] else 'By the door'
                    yield f'Parcel · F{floor+1} · {status}','parcel',who
            for route in self.routes:yield route.label(),'round',route
            yield 'Household directory','directory',None
        elif self.page in AISLES:
            for name,price in AISLES[self.page]:
                mark='* ' if (job and name in job.items or h.order>=0 and name in RECIPES[h.order][1]) else '  '
                yield f'{mark}{name:<16} ${price:<4} Pack {h.count(name)}   {h.carrier} {h.basket.count(name)}','add',name
        elif self.page=='Cart':
            for name in dict.fromkeys(h.basket):
                yield f'Remove one   {name}  x{h.basket.count(name)}','remove',name
            yield f'Pay ${h.total()}','pay',None
        elif self.page in ('Kitchen','Cook together'):
            for i,(dish,items) in enumerate(RECIPES):
                have=sum(bool(h.count(n)) for n in items)
                yield f'{dish:<24} {have}/{len(items)}   '+('Prepare' if have==len(items) else 'Check list'),'cook' if self.page=='Kitchen' else 'helper',i
        elif self.page=='Furnish':
            for name,_ in AISLES['Home & garden']:
                if h.count(name):yield f'Place {name}  x{h.count(name)}','build','place '+name.lower()
        elif self.page=='Decorate':
            lot=world_edits.inside(self.view.career.edits,*self.view.camera[:2])
            if lot:
                for i,name in enumerate(decor.ROOM_NAMES):
                    if i and not lot.key&world_edits.ROOMS:break
                    yield name,'area',i
        elif self.page=='Surfaces':
            yield 'Wall paint','page','Wall paint'
            yield 'Walls · accent or whole room','page','Walls'
            yield 'Ceiling','page','Ceiling'
            yield 'Floor','page','Floor'
        elif self.page in decor.SURFACES or self.page=='Wall paint':
            lot=world_edits.inside(self.view.career.edits,*self.view.camera[:2])
            if lot:
                paint=self.page=='Wall paint'
                surface='Walls' if paint else self.page
                products=decor.SURFACES[surface]
                current=decor.background(lot,self.area) if paint else decor.chosen(lot,self.area,surface)
                options=(0,*products)
                if surface=='Walls':options=decor.PAINT_IDS if paint else (0,*decor.ACCENTS,*decor.FULL)
                for i in options:
                    name=products[i][0] if i else 'Original'
                    label=name
                    if surface=='Walls' and not i and current in decor.ACCENTS:label='Remove accent'
                    if surface=='Walls' and i and not paint:
                        label=('Accent · ' if i in decor.ACCENTS else 'All walls · ')+name
                    if i==current:status='Installed'
                    elif self.view.career.open_mode or not decor.needs_kit(lot,self.area,surface,i):status='Available'
                    else:status=f'Pack {h.count(name)}'
                    yield f'{label:<26} {status}','sample',(lot,surface,i)
        elif self.page=='Sample':pass
        elif self.page=='Install':
            _,surface,index=self.selection
            fee=0 if self.view.career.open_mode else decor.LABOR[surface]
            yield 'DIY · prepare surface','page','DIY'
            yield f'Hire installer · ${fee} labor','install',True
        elif self.page=='DIY':
            yield 'Fit and finish '+self.selection[1].lower(),'install',False
        elif self.page=='Finishes':
            for name in world_edits.FINISHES:yield 'Paint '+name+'   $200','build','paint '+name
            yield 'Change siding   $350','build','siding'
            yield 'Bedroom & bath   $900 · remove free','build','rooms'
            yield 'Toggle porch   $550 to extend','build','porch'
        elif self.page=='Neighbors':
            circle=self.view.career.circle
            for i,name in enumerate(NEIGHBORS):
                if circle.guest is None:
                    relation='Friend' if circle.memories[i] else 'Neighbor'
                    yield f'{relation} · Invite {name} over','invite',i
                elif circle.guest==i:
                    yield f'Give {name} flowers · {h.count("Flowers")} in pack','gift',i
                    if h.servings:yield f'Share {RECIPES[h.meal][0]} with {name}','share',i
                    if circle.memories[i]:yield 'Trip together · open field radio','radio',None
                    yield 'Practice a climb together · Pocket','climb',None
                    yield f'Say goodbye to {name}','invite',None
        elif self.page=='Companions':
            if h.pet<0:
                for i,(name,cost,_) in enumerate(PETS):
                    if self.room and (self.room.kind=='shelter')!=(i<2):continue
                    yield f'Adopt {name}   ${cost}','adopt',i
            else:
                name,_,food=PETS[h.pet]
                yield f'Feed {name} · {food} x{h.count(food)}    Fullness {h.fed}/3','feed',None
                if h.pet<2:yield ('End walk' if h.walking else 'Go for a walk'),'walk',None
        elif self.room:
            kind=self.room.kind
            if kind in ('shelter','pet'):yield 'Companions','page','Companions'
            if kind in ('market','fuel','travel_center'):
                for i,aisle in enumerate(GROCERY):
                    yield f'0{1+i//2}  {aisle}','page',aisle
                if job:
                    yield 'Supper list · '+job.dish,'ingredients',job.index
                elif h.order<0:
                    i=(abs(round(self.room.x)+round(self.room.z))+h.jobs)%len(RECIPES)
                    yield 'Supper job · '+RECIPES[i][0],'order',i
                else:
                    yield 'Shopping list · '+RECIPES[h.order][0],'list',None
                    yield 'Cancel supper job','cancel',None
            if kind=='hardware':
                for i,name in enumerate(decor.HARDWARE):yield f'0{1+i//2}  {name}','page',name
            elif kind=='garden':yield 'Home & garden','page','Home & garden'
            else:yield 'Pet supplies','page','Pet supplies'
            if kind not in ('shelter','pet'):yield 'Outdoor supplies','page','Outdoor supplies'
            yield f'{h.carrier} {len(h.basket)}/{CAPACITY[h.carrier]} · Review & pay ${h.total()}','page','Cart'
            if kind in ('market','fuel','travel_center'):
                for carrier,label in (('Cart','Push cart'),('Basket','Take basket'),('Hands','Carry by hand')):
                    yield f'{label} · {CAPACITY[carrier]} items','push',carrier
        elif self.visit:
            v,e=self.view,self.visit
            if e.floors>1 and e.local(*v.camera[:2])[1]<1.55:
                for i in range(e.floors):
                    if i!=self.level:
                        name=neighbors.resident(neighbors.address(e,i)).name
                        yield f'Lift · {i+1}   {name}'+(' · Street' if i==0 else ''),'lift',i
            if self.location=='Kitchen' and not h.servings:
                yield 'Kitchen · recipes and pantry','page','Kitchen'
            if h.servings:yield f'Eat {RECIPES[h.meal][0]} · {h.servings} left','eat',None
            if job:yield 'Supper list · '+job.dish,'ingredients',job.index
            relative=neighbors.relative(self.who,e)
            if relative and self.location in ('Kitchen','Living room'):
                role,key=relative
                name=neighbors.resident(key).name
                yield f'{role} · Talk to '+name,'talk',key
                if key in v.street.memory.locals:
                    yield f'Give flowers to {name}','bouquet',key
                    if self.location=='Living room' and v.street.memory.locals[key][2]:
                        yield name+' invites you · Shoot hoops outside','hoops',key
            if neighbors.home_now(v,self.who):
                if self.location=='Living room':
                    if h.servings:yield 'Share with '+self.host,'host',None
                    yield 'Talk to '+self.host,'talk',self.who
                    if v.street.memory.locals[self.who][2]:
                        yield self.host+' invites you · Shoot hoops outside','hoops',self.who
                    yield f'Give flowers · {h.count("Flowers")} in pack','bouquet',self.who
            if not v.career.target and h.order<0:
                dinner=neighbors.offer(v,e)
                if dinner:yield dinner.label(),'dinner',None
            yield 'About '+self.host,'about',None
        else:
            circle=self.view.career.circle
            if circle.cooking:
                yield 'Stop cooking · keep ingredients','stop',None
            elif not h.servings:
                yield 'Kitchen · recipes and pantry','page','Kitchen'
                if circle.guest is not None:
                    yield 'Ask '+NEIGHBORS[circle.guest]+' to cook','page','Cook together'
            if h.servings:
                yield f'Eat {RECIPES[h.meal][0]} · {h.servings} left','eat',None
                if circle.guest is not None:
                    yield 'Share with '+NEIGHBORS[circle.guest],'share',circle.guest
                if not self.camp:yield 'Serve family','serve',None
            if self.camp:
                tent=self.view.camp_site()
                if tent:
                    lit=tent.key&world_edits.HEARTH
                    yield 'Put out campfire' if lit else 'Light campfire · Dry firewood','fire',None
                    if not lit:yield 'Pack tent','pack',None
                yield 'Back','back',None
                return
            if h.order>=0:
                yield 'Supper job · '+RECIPES[h.order][0],'list',None
                yield 'Cancel supper job','cancel',None
            yield 'Companions · care and adoption','page','Companions'
            yield 'Neighbors · invite or go out together','page','Neighbors'
            lot=world_edits.inside(self.view.career.edits,*self.view.camera[:2])
            if lot:
                yield 'Decorate · walls, ceiling and floor','page','Decorate'
                farm=('Collect produce / check growth' if lot.key&world_edits.CROP_MASK else 'Plant, water & feed · 1 Seed & feed')
                yield farm if lot.key&world_edits.FARM else 'Add greenhouse & livestock   $650','build','garden'
            yield 'Tend fireplace','build','fireplace'
            yield 'Paint, siding and porch','page','Finishes'
            yield 'Place purchased furniture','page','Furnish'
        yield 'Back','back',None

    def lines(self,width):
        title=self.room.name if self.room else 'Camp kitchen' if self.camp else 'Home'
        if self.mailbox:title=self.mailbox.label
        if self.visit:
            title=self.location+' · '+self.host
            if self.visit.floors>1:title+=f' · Floor {self.level+1}'
            title+=' · '+self.visit.label
        return (self.page or title,*(row[0] for row in self.rows()))

    def activate_row(self,index):
        rows=list(self.rows())
        if not 1<=index<=len(rows):return True
        _,action,value=rows[index-1]
        h=self.house
        v=self.view
        self.note=''
        if self.visit and (neighbors.inside(v)!=self.visit or v.neighborhood.downstairs
                           or self.visit.room(*v.camera[:2],False)!=self.location
                           or neighbors.unit(v,self.visit)!=self.level):return False
        if self.mailbox:
            from pnw import block_jobs,field_missions
            if block_jobs.near_box(v)!=self.mailbox:return False
            if action=='parcel':
                self.note='For '+neighbors.resident(value).name+' · '+self.mailbox.label
                return True
            if action=='check-mail':
                from pnw.mail_service import describe
                self.note=describe(v,self.mailbox)
                return True
            if action=='paper':
                from pnw.classifieds import Classifieds
                v.notebook=Classifieds(v)
                return True
            if action=='round':
                self.note=field_missions.start(v,value)
                return bool(self.note)
            if action=='directory':
                self.note=' · '.join(f'F{i+1} '+neighbors.resident(neighbors.address(self.mailbox,i)).name
                                     for i in range(self.mailbox.floors))
                return True
            return False
        if action=='lift':
            if self.visit.local(*v.camera[:2])[1]>=1.55:return False
            v.apartment=(self.visit.x,self.visit.z),value
            v.photo_hint=f'Floor {value+1} · E for lift'
            v.hint_until=v.age+3
            v.pixel_dirty=True
            return False
        if action=='host':self.note=neighbors.share(v,self.who)
        elif action=='dinner':
            self.note=neighbors.start(v)
            if not self.note:return False
        elif action=='ingredients':self.note=', '.join(RECIPES[value][1])
        elif action=='talk':
            if neighbors.talk(v,value):return False
            self.note='Move closer and enable street voices'
        elif action=='about':
            p=neighbors.resident(self.who,v.street.memory.professions.get(self.who))
            self.note=p.work+' · '+p.project
        elif action=='bouquet':
            if not h.count('Flowers'):self.note='Find flowers in Outdoor supplies'
            else:
                h.stock[INDEX['Flowers']]-=1
                neighbors.bond(v,value)
                v.career.save(v)
                self.note='Gave flowers to '+neighbors.resident(value).name
        elif action=='back':
            if not self.page:return False
            if self.page=='DIY':self.page='Install'
            elif self.page in ('Install','Sample'):
                _,surface,index=self.selection
                self.page='Wall paint' if surface=='Walls' and index in decor.PAINT_IDS else surface
            elif self.page in decor.SURFACES or self.page=='Wall paint':self.page='Surfaces'
            elif self.page=='Surfaces':self.page='Decorate'
            else:self.page=''
        elif action=='area':
            self.area=value
            self.page='Surfaces'
        elif action=='sample':
            self.selection=value
            lot,surface,index=value
            if decor.preview(lot,self.area,surface,index)==lot:self.note='Already installed'
            elif (not v.career.open_mode and decor.needs_kit(lot,self.area,surface,index)
                  and not h.count(decor.SURFACES[surface][index][0])):
                self.note='Buy at a hardware store · one kit per surface'
                self.page='Sample'
            else:self.page='Install'
        elif action=='install':
            self.note=decor.install(v,self.selection[0],self.area,*self.selection[1:],value)
            self.page='Surfaces'
        elif action=='page':self.page=value
        elif action=='push':
            if len(h.basket)>CAPACITY[value]:
                self.note=f'Remove {len(h.basket)-CAPACITY[value]} items first'
                return True
            h.carrier=value
            v.photo_hint=value+' · E at shelf to pick items · pay at Counter'
            v.hint_until=v.age+5
            return False
        elif action=='radio':
            from pnw.field_trips import FieldRadio
            v.notebook=FieldRadio(v)
        elif action=='invite':self.note=v.career.circle.invite(value)
        elif action=='gift':
            if h.count('Flowers'):
                h.stock[INDEX['Flowers']]-=1
                v.career.circle.remember(FLOWERS)
                v.career.save(v)
                self.note='Friends · invite them by field radio'
            else:self.note='Find flowers in Outdoor supplies'
        elif action=='share':
            h.servings-=1
            if not h.servings:h.meal=-1
            v.career.circle.remember(SUPPER if self.camp else MEAL)
            v.career.save(v)
            self.note='Friends · invite them by field radio'
        elif action=='climb':
            from pnw.bouldering import Climb
            v.notebook=None
            v.pause_game()
            v.notebook.game=Climb(v)
            return True
        elif action=='hoops':
            from pnw.hoops import invite
            self.note=invite(v,self.visit,value)
            return bool(self.note)
        elif action=='add':self.note=h.take(value)
        elif action=='remove':h.basket.remove(value)
        elif action=='pay':
            if self.room and self.room.sales_floor and self.room.register(v) in (None,'Lane closed'):
                self.note='Take items to an open checkout by the entrance'
                return
            self.note=h.checkout(v)
            if not h.basket:self.page=''
        elif action=='fire':self.note=world_edits.build(v,'campfire')
        elif action=='pack':
            v.photo_hint=world_edits.build(v,'pack camp')
            v.hint_until=v.age+4
            return False
        elif action=='stop':v.career.circle.cooking=None
        elif action in ('cook','helper'):
            if self.visit:
                if self.visit.room(*v.camera[:2],False)!='Kitchen':return False
                self.note=h.missing(value)
            else:
                site=cook_site(v,self.camp)
                self.note=kitchen_check(v,site,value)
            if self.note:return True
            if action=='helper':
                circle=v.career.circle
                if circle.guest is None:return False
                circle.cooking=Cooking(site,value)
                v.photo_hint=NEIGHBORS[circle.guest]+' is making '+RECIPES[value][0]
                v.hint_until=v.age+4
                return False
            self.note=h.cook(value)
            self.page=''
            v.career.save(v)
        elif action=='build':self.note=world_edits.build(v,value)
        else:
            if action in ('eat','serve'):self.note=h.serve(v,action=='serve')
            elif action=='cancel':h.order=-1
            elif action=='order':
                if not any(o.kind=='lot' and o.stage==6 for o in v.career.edits):self.note='Finish your house first'
                elif h.servings:self.note='Finish the current meal first'
                else:h.order=value
            elif action=='adopt':self.note=h.adopt(v,value)
            elif action=='feed':self.note=h.feed()
            elif action=='walk':
                if not h.fed and not h.walking:
                    self.note='Feed your pet first'
                    return True
                h.walking=not h.walking
                h.trail=None
                if h.walking:h.fed-=1
                v.career.save(v)
                return False
            if action in ('order','list') and h.order>=0:
                self.note=', '.join(RECIPES[h.order][1])
            v.career.save(v)
        return True

    def draw(self,ink,width,height):
        rows=self.lines(width)
        h=self.house
        w=min(54,width-2)
        step=min(2.55,(height-6)/(len(rows)-1))
        top=height-5-step*(len(rows)-1) if self.finish_preview else 1.
        ink.fill((1,top,w,4.5+step*(len(rows)-1)),0x0E2127F8)
        ink.fill((1,top,w,.17),0xEFC484FF)
        cash=f'${self.view.wallet}'
        ink.label(2,top+.6,rows[0][:w-len(cash)-4],0xFFF3D4)
        ink.label(w-len(cash),top+.6,cash,0xABEDBC)
        hint='Choose a department' if self.room else f'Family meals {h.served} · Supper jobs {h.jobs}'
        if self.visit:
            _,place,points,last=self.view.street.memory.locals[self.who]
            where='At work · ' if neighbors.at_work(self.view,self.who) else 'Works at '
            if not neighbors.at_work(self.view,self.who) and not neighbors.home_now(self.view,self.who):
                where='Walking · '
            if place=='Home studio':where,place='Works from home',''
            hint=neighbors.relation(points)+' · '+where+place
            if self.page=='Kitchen':hint='Select a recipe to cook or see missing items'
        if self.mailbox:hint='Neighborhood jobs · Choose a round'
        if self.camp:hint='Cook on a stove or over a fire'
        if not self.visit and h.order>=0:hint='Serve at home · '+RECIPES[h.order][0]
        if self.page=='Decorate':hint='Get supplies at a hardware or paint store'
        if self.page in decor.SURFACES or self.page=='Surfaces':hint=decor.ROOM_NAMES[self.area]+' · one kit per surface'
        if self.page=='Wall paint':hint='Paint the room · keep your accent wallpaper'
        if self.page=='Walls':hint='Accent · '+decor.FEATURES[self.area]+' wall only'
        if self.page in ('Install','DIY','Sample'):
            _,surface,index=self.selection
            label=decor.SURFACES[surface][index][0] if index else 'Original'
            if surface=='Walls' and index in decor.ACCENTS:surface=decor.FEATURES[self.area]+' wall'
            hint=f'{decor.ROOM_NAMES[self.area]} · {surface} · {label}'
        if self.page=='Finishes' and self.view.career.open_mode:hint='Open mode · changes are free'
        if self.page=='Furnish':hint='Buy at a home store · face the placement spot'
        if self.page in AISLES:hint=f'{h.carrier}   {len(h.basket)}/{CAPACITY[h.carrier]}   ${h.total()}    * Supper list'
        ink.label(2,top+2.1,(self.note or hint)[:w-2],0xFFD181)
        self.boxes=[]
        for i,label in enumerate(rows[1:],1):
            y=top+4+(i-1)*step
            box=1.6,y,w-1.2,step-.1
            self.boxes.append(box)
            ink.fill(box,0x356459FF if i==(self.selected_row or 1) else 0x1A3539FF)
            ink.label(2.5,y+(step-1)/2,label[:w-3],0xFFF6DF)

    def tap_xy(self,x,y):
        for i,box in enumerate(self.boxes,1):
            if hit(box,x+.5,y+.5):return self.activate_row(i)
        return True
