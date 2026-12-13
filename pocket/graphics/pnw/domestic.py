"""Local household economy. Only paid goods and committed activities persist."""
import math
from pnw.hiking import HikeMenu
from pnw.field_trips import NEIGHBORS,FLOWERS,MEAL
from pnw.river_overlay import hit
from pnw import world_edits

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
}
GROCERY=tuple(AISLES)[:4]
GOODS=dict(item for items in AISLES.values() for item in items)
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

    def count(self,name):
        return self.stock[INDEX[name]]

    def total(self):
        return sum(GOODS[name] for name in self.basket)

    def checkout(self,view):
        amount=self.total()
        if not amount:return 'Cart is empty'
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

    def cook(self,index):
        dish,needs=RECIPES[index]
        if self.servings:return 'Finish the current dish first'
        missing=[n for n in needs if not self.count(n)]
        if missing:return 'Need '+', '.join(missing)
        for name in needs:self.stock[INDEX[name]]-=1
        self.meal,self.servings=index,2
        return dish+' · two servings ready'

    def serve(self,view,family):
        if not self.servings:return 'Prepare a meal first'
        message='Served family' if family else 'Ate '+RECIPES[self.meal][0]
        if family:
            self.served=min(1000000,self.served+1)
            if self.meal==self.order:
                pay=15+sum(GOODS[n] for n in RECIPES[self.meal][1])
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
                a,b=room.constrain(x+.92*math.sin(yaw),z+.92*math.cos(yaw))
                a,b=room.aisle_clearance(a,b)
                yield 70,a,ground(a,b)+.025,b,math.degrees(yaw),0.,len(self.basket)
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


class LifeMenu(HikeMenu):
    def __init__(self,view,room=None):
        super().__init__(view)
        self.house=view.career.household
        self.room=room
        self.boxes=[]
        self.page=self.note=''
        self.house.visit(room)

    def rows(self):
        h=self.house
        if self.page in AISLES:
            for name,price in AISLES[self.page]:
                mark='* ' if h.order>=0 and name in RECIPES[h.order][1] else '  '
                yield f'{mark}{name:<16} ${price:<4} Pack {h.count(name)}   Cart {h.basket.count(name)}','add',name
        elif self.page=='Cart':
            for name in dict.fromkeys(h.basket):
                yield f'Remove one   {name}  x{h.basket.count(name)}','remove',name
            yield f'Pay ${h.total()}','pay',None
        elif self.page=='Kitchen':
            for i,(dish,items) in enumerate(RECIPES):
                have=sum(bool(h.count(n)) for n in items)
                yield f'{dish:<24} {have}/{len(items)}   '+('Prepare' if have==len(items) else 'Check list'),'cook',i
        elif self.page=='Furnish':
            for name,_ in AISLES['Home & garden']:
                if h.count(name):yield f'Place {name}  x{h.count(name)}','build','place '+name.lower()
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
                if h.order<0:
                    i=(abs(round(self.room.x)+round(self.room.z))+h.jobs)%len(RECIPES)
                    yield 'Supper job · '+RECIPES[i][0],'order',i
                else:
                    yield 'Shopping list · '+RECIPES[h.order][0],'list',None
                    yield 'Cancel supper job','cancel',None
            if kind in ('garden','hardware'):yield 'Home & garden','page','Home & garden'
            else:yield 'Pet supplies','page','Pet supplies'
            if kind not in ('shelter','pet'):yield 'Outdoor supplies','page','Outdoor supplies'
            yield f'Cart {len(h.basket)}/12 · Review & pay ${h.total()}','page','Cart'
            if kind in ('market','fuel','travel_center'):yield 'Push cart · E to shop again','push',None
        else:
            yield 'Kitchen · recipes and pantry','page','Kitchen'
            if h.servings:
                yield f'Eat {RECIPES[h.meal][0]} · {h.servings} left','eat',None
                yield 'Serve family','serve',None
            if h.order>=0:
                yield 'Supper job · '+RECIPES[h.order][0],'list',None
                yield 'Cancel supper job','cancel',None
            yield 'Companions · care and adoption','page','Companions'
            if h.served:yield 'Game night · Switchyard','game',None
            yield 'Neighbors · invite or go out together','page','Neighbors'
            lot=world_edits.inside(self.view.career.edits,*self.view.camera[:2])
            if lot:
                farm=('Collect produce / check growth' if lot.key>>8 else 'Plant, water & feed · 1 Seed & feed')
                yield farm if lot.key&world_edits.FARM else 'Add greenhouse & livestock   $650','build','garden'
            yield 'Tend fireplace','build','fireplace'
            yield 'Paint, siding and porch','page','Finishes'
            yield 'Place purchased furniture','page','Furnish'
        yield 'Back','back',None

    def lines(self,width):
        return (self.page or (self.room.name if self.room else 'Home'),*(row[0] for row in self.rows()))

    def activate_row(self,index):
        rows=list(self.rows())
        if not 1<=index<=len(rows):return True
        _,action,value=rows[index-1]
        h=self.house
        v=self.view
        self.note=''
        if action=='back':
            if not self.page:return False
            self.page=''
        elif action=='page':self.page=value
        elif action=='push':
            v.photo_hint='Walk up to a shelf · E to pick · pay at Counter'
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
            v.career.circle.remember(MEAL)
            v.career.save(v)
            self.note='Friends · invite them by field radio'
        elif action=='climb':
            from pnw.bouldering import Climb
            v.notebook=None
            v.pause_game()
            v.notebook.game=Climb(v)
            return True
        elif action=='game':
            from pnw.pocket_arcade import Switchyard
            v.notebook=None
            v.pause_game()
            v.notebook.game=Switchyard()
            return True
        elif action=='add':
            if len(h.basket)<12:h.basket.append(value)
            else:self.note='Cart full · check out first'
        elif action=='remove':h.basket.remove(value)
        elif action=='pay':
            self.note=h.checkout(v)
            if not h.basket:self.page=''
        elif action=='build':self.note=world_edits.build(v,value)
        else:
            if action=='cook':
                self.note=h.cook(value)
                if h.servings:self.page=''
            elif action in ('eat','serve'):self.note=h.serve(v,action=='serve')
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
        ink.fill((1,1,w,4.5+step*(len(rows)-1)),0x0E2127F8)
        ink.fill((1,1,w,.17),0xEFC484FF)
        cash=f'${self.view.wallet}'
        ink.label(2,1.6,rows[0][:w-len(cash)-4],0xFFF3D4)
        ink.label(w-len(cash),1.6,cash,0xABEDBC)
        hint='Choose a department' if self.room else f'Family meals {h.served} · Supper jobs {h.jobs}'
        if h.order>=0:hint='Serve at home · '+RECIPES[h.order][0]
        if self.page=='Finishes' and self.view.career.open_mode:hint='Open mode · changes are free'
        if self.page=='Furnish':hint='Buy at a home store · face the placement spot'
        if self.page in AISLES:hint=f'Add to cart   {len(h.basket)}/12   ${h.total()}    * Supper list'
        ink.label(2,3.1,(self.note or hint)[:w-2],0xFFD181)
        self.boxes=[]
        for i,label in enumerate(rows[1:],1):
            y=5+(i-1)*step
            box=1.6,y,w-1.2,step-.1
            self.boxes.append(box)
            ink.fill(box,0x356459FF if i==(self.selected_row or 1) else 0x1A3539FF)
            ink.label(2.5,y+(step-1)/2,label[:w-3],0xFFF6DF)

    def tap_xy(self,x,y):
        for i,box in enumerate(self.boxes,1):
            if hit(box,x+.5,y+.5):return self.activate_row(i)
        return True
