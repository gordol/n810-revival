"""Counter menus and a single active local delivery for the current game."""
from pnw.professions import Labor
import math
from pnw.hiking import HikeMenu
from pnw.domestic import LifeMenu,SHOPS
from pnw.river_overlay import hit
from pnw.opening_hours import interruption

MENUS={'cafe':(('Coffee',3),('Pastry',4)), 'restaurant':(('Lunch special',12),('Seattle dog',6),('Soup and bread',7)),
       'bakery':(('Fresh bread',5),('Pastry',4)), 'bar':(('Fish and chips',12),('Rainier',5),('Ginger beer',4)),
       'brewery':(('Pretzel',5),('Ginger beer',4)), 'market':(('Fresh fruit',2),('Deli sandwich',6),('Trail mix',3)),
       'fuel':(('Travel mug refill',2),('Trail mix',3)), 'travel_center':(('Hot coffee',2),('Breakfast wrap',6)),
       'cinema':(('Popcorn',4),)}


ERRANDS={'market':'groceries','fuel':'a supply box','travel_center':'a parcel',
         'bakery':'fresh bread','cafe':'lunch','post_office':'a parcel','hardware':'tools','garden':'seedlings',
         'library':'a book','clothing':'a package','retail':'a package','laundry':'clean laundry'}


CUISINES={'pizza':('Pizza slice','Side salad'),'mexican':('Tacos','Burrito'),'japanese':('Rice bowl','Miso soup'),
          'sushi':('Sushi roll','Miso soup'),'thai':('Pad thai','Green curry'),'chinese':('Dumplings','Fried rice'),
          'vietnamese':('Pho','Banh mi'),'indian':('Chana masala','Samosa'),'italian':('Pasta','Bruschetta'),
          'burger':('Burger','Fries'),'sandwich':('Deli sandwich','Soup'),'seafood':('Fish and chips','Chowder')}


def menu_for(room):
    for cuisine in room.cuisine.lower().split(';'):
        dishes=CUISINES.get(cuisine.strip())
        if dishes:return ((dishes[0],10),(dishes[1],6))
    return MENUS.get(room.kind,())


class CounterMenu(HikeMenu):
    def __init__(self,view,room):
        super().__init__(view)
        self.boxes=[]
        self.room=room
        from pnw.neighbors import staff
        self.worker=staff(view,room)
        self.board=None
        self.job=None
        self.shifts={}
        if room==getattr(view.neighborhood,'room',None) and getattr(view,'camera',None):
            from pnw import block_jobs,work_shifts
            homes=[e for e in getattr(view.neighborhood,'entries',()) if e.post and math.dist(e.post,(room.x,room.z))<120]
            for route in work_shifts.offers(view,[room],homes):
                route.quote(view)
                self.shifts[route.label()]=route
            locker=room.locker()
            if locker:
                home=min((e for e in homes if e.floors>1),key=lambda e:math.dist(e.post,locker),default=None)
                if home:
                    route=block_jobs.locker_run(room,home)
                    route.quote(view)
                    self.shifts[route.label()]=route
        if getattr(room,'edge',None) and hasattr(view,'completed_work'):
            from pnw.street_jobs import callout
            self.job=callout(room,view)
        self.items={f'{item}  ${price}':(item,price) for item,price in menu_for(room)}
        cargo=ERRANDS.get(room.kind,'lunch' if self.items else None)
        self.offers={}
        self.cargo=cargo
        street=getattr(view,'street',None)
        # One job per distance band. Keep the closest short job and rotate
        # among nearby doors as the player completes deliveries.
        options=[(math.hypot(d.x-room.x,d.z-room.z),d) for d in view.neighborhood.doors if not interruption(view,d)]
        for low,high,minutes in ((18,100,15),(100,220,25),(220,400,35)):
            band=[(dist,d) for dist,d in options if low<dist<=high]
            if not cargo or not band:continue
            pay=Labor('43-5021.00',minutes).quote(view,(room.x,room.z)).pay
            nearest=min(dist for dist,_ in band)
            dist,d=min(((dist,d) for dist,d in band if dist<=nearest+50),
                       key=lambda pair:(street.memory.deliveries(pair[1]) if street else 0,pair[0]))
            self.offers[f'Deliver {cargo} to {d.name} (+${pay})']=d,round(dist),pay
        self.offer=next(iter(self.offers),None)
        self.destination=self.offers[self.offer][0] if self.offer else None

    def lines(self,width):
        v=self.view
        if self.board:return self.board.rows()
        if interruption(v,self.room) and v.food_order and v.food_order[1:]==(self.room.x,self.room.z):
            return (self.room.name,'Leave order','Back')
        rows=[f'{self.room.name} · ${v.wallet}',*self.items]
        if self.worker:
            from pnw.residents import resident
            from pnw.neighbors import meal_job
            request=meal_job(v)
            if request and request.who==self.worker and v.career.household.meal==request.index:
                rows.insert(1,'Give lunch to '+request.name)
            rows.append('Talk to '+resident(self.worker).name)
        if getattr(self.room,'lounge',None) is not None:
            rows.append('Lift to sky lounge')
            if self.room.gallery():rows.append('Lift to gallery · stairs to lounge')
        if self.room.kind in SHOPS:rows.append(SHOPS[self.room.kind])
        if self.shifts and not v.career.target:
            rows.append('Ask about work')
            if self.room.kind in ('warehouse','post_office','laundry','cleaners','market','fuel','travel_center'):
                rows.extend(self.shifts)
        if self.room.kind=='climbing':rows.append('Climb the wall')
        if self.room.kind=='arcade' and self.room==v.neighborhood.room:rows.append('Shoot hoops')
        if self.room.kind in ('dmv','garage','dealer'):
            rows.append('Car lot' if self.room.kind=='dealer' else 'Garage')
        if v.food_order:
            target=v.food_order
            if (self.room.x,self.room.z)==target[1:]:rows.insert(1,'Hand over order')
            else:rows.append('Cancel delivery')
        elif getattr(v,'career',None) and v.career.target:
            if v.career.project and v.career.target[1:]==(self.room.x,self.room.z):rows.insert(1,v.career.title)
        elif not getattr(v,'sale',None):
            if self.job and self.job.available(v) and v.work_order in (None,self.job):
                rows.append(self.job.label)
            if not getattr(v,'work_order',None):rows.extend(self.offers)
        return (*rows,'Back')

    def draw(self,ink,width,height):
        rows=self.lines(width)
        panel=min(width-2,48)
        top=1
        step=min(2.6,(height-6)/(len(rows)-1))
        left=1
        ink.fill((left,top,panel,4+step*(len(rows)-1)),0x122024F5)
        ink.fill((left,top,panel,.16),0xF0CC78FF)
        cash=f'${self.view.wallet}'
        title=rows[0] if self.board else self.room.name
        ink.label(left+1,top+.6,title[:panel-len(cash)-3],0xFFF6DA)
        ink.label(left+panel-len(cash)-1,top+.6,cash,0xA7E3C0)
        target=self.view.food_order
        if self.board:note=self.board.note()
        elif target:
            note='Order for '+target[0]
        elif getattr(self.room,'hours',''):note=self.room.hours
        elif self.offer:note=f'Paid work   Deliver {self.cargo}'
        else:note='Menu'
        ink.label(left+1,top+2.1,note[:panel-2],0xFFD15A)
        self.boxes=[]
        for i,label in enumerate(rows[1:],1):
            y=top+3.7+(i-1)*step
            box=left+.5,y,panel-1,step-.1
            self.boxes.append(box)
            selected=i==(self.selected_row or 1)
            ink.fill(box,0x3E6159FF if selected else 0x20352FFF)
            if selected:ink.fill((box[0],y,.3,step-.1),0xF0CC78FF)
            if self.board and i<=3:
                color=(0x75E4ABFF,0xFFCF58FF,0xFA625CFF)[self.board.lights[i-1]]
                ink.fill((left+panel-3,y+.4,1.6,step-.9),color)
            if label in self.offers:
                dest,metres,pay=self.offers[label]
                label=f'+${pay:<2}  {metres:>3} m   {dest.name}'
            if label=='Hand over order':label+=f'   +${self.view.delivery_pay}'
            ink.label(left+1.5,y+(step-1)/2,label[:panel-3],0xFFF6DA)

    def tap_xy(self,x,y):
        if not self.boxes:return self.activate_row(int(y))
        for i,box in enumerate(self.boxes,1):
            if hit(box,x+.5,y+.5):return self.activate_row(i)
        return True

    def activate_row(self,index):
        rows=self.lines(80)
        if not 0<index<len(rows):return True
        label=rows[index];v=self.view
        if self.worker and not self.board and label.startswith('Give lunch to '):
            from pnw.neighbors import share
            note=share(v,self.worker,counter=self.room)
            if v.career.mission:
                v.photo_hint=note
                v.hint_until=v.age+3
            return False
        if self.worker and not self.board and label.startswith('Talk to '):
            from pnw.neighbors import talk
            if not talk(v,self.worker):
                v.photo_hint='Move closer and enable street voices'
                v.hint_until=v.age+4
            return False
        if not self.board and label=='Ask about work':
            from pnw.classifieds import Classifieds
            v.notebook=Classifieds(v,counter=self)
            return True
        if not self.board and label in self.shifts:
            from pnw.field_missions import start
            v.photo_hint=start(v,self.shifts[label]) or v.career.mission.title
            v.hint_until=v.age+5
            return False
        if not self.board and label==SHOPS.get(self.room.kind):
            v.notebook=LifeMenu(v,self.room)
            return True
        if not self.board and label.startswith('Lift to '):
            v.use_lift(self.room,gallery=label.startswith('Lift to gallery'))
            return False
        if not self.board and label=='Climb the wall':
            from pnw.bouldering import Climb
            v.notebook=None
            v.pause_game()
            v.notebook.game=Climb(v,self.room)
            return True
        if not self.board and label=='Shoot hoops':
            from pnw.hoops import Hoops
            v.hoops=Hoops(v,self.room)
            return False
        if not self.board and label in ('Car lot','Garage'):
            v.notebook=None
            v.pause_game()
            v.notebook.page=label
            return True
        if self.board:
            if label=='Back':
                self.board=None
                return True
            self.board.press(index-1)
            if not any(self.board.lights):message=self.board.job.finish(v)
            elif self.board.left:return True
            else:message='Out of moves · try again'
            self.board=None
        elif getattr(v,'career',None) and v.career.target and label==v.career.title:
            message=v.career.work(v)
            v.career.save(v)
        elif self.job and label==self.job.label:
            from pnw.street_jobs import LightBoard
            from pnw.block_power import dark
            if self.job.blackout and not dark(v,self.job.x,self.job.z):
                message='Blackout required · find the gold panel outside'
            else:
                self.board=LightBoard(self.job)
                return True
        elif label in self.items:
            meal,price=self.items[label]
            if v.wallet<price:message='Insufficient funds'
            else:
                v.wallet-=price
                v.stamina=1.
                message=f'Enjoyed {meal.lower()} · ${v.wallet} left'
        elif label=='Cancel delivery' and v.food_order:
            v.food_order=None
            message='Delivery cancelled'
        elif label in ('Hand over order','Leave order') and v.food_order:
            v.wallet+=v.delivery_pay;v.food_order=None
            if getattr(v,'street',None):v.street.delivered(self.room)
            if getattr(v,'career',None):v.career.save(v)
            message=f'Delivered · earned ${v.delivery_pay} · balance ${v.wallet}'
        elif label in self.offers and not v.food_order:
            d,_,v.delivery_pay=self.offers[label]
            v.food_order=d.name,d.x,d.z
            message='Go to the marked entrance and use Counter'
        else:return label!='Back'
        v.photo_hint=message;v.hint_until=v.age+4;v.pixel_dirty=True
        v.notebook=None
        return False

def bearing(u,v,x,z,yaw):
    relative=math.atan2(u-x,v-z)-yaw
    labels=('Ahead','Ahead right','Right','Back right','Behind','Back left','Left','Ahead left')
    return labels[round(relative/(math.pi/4))%8]


def delivery_guide(order,x,z,yaw,room=None,driving=False):
    name,u,v=order
    distance=math.hypot(u-x,v-z)
    if room and (room.x,room.z)==(u,v):action='Counter > Hand over order'
    elif driving and distance<15:action='Park and exit to deliver'
    elif distance<3:action='Enter the shop and use Counter'
    else:action=f'{bearing(u,v,x,z,yaw)}  {distance:.0f} m'
    return name,action


def draw_delivery(ink,order,pay,x,z,yaw,room,driving,width,job=None):
    name,action=delivery_guide(order,x,z,yaw,room,driving)
    if getattr(job,'target',None):
        if job.mission:
            distance=math.dist((x,z),order[1:])
            _,guide=delivery_guide(order,x,z,yaw)
            action=job.title if distance<1 or job.mission.at_equipment else job.title+(f' · {distance:.0f} m' if distance<3 else ' · '+guide)
            if not driving and job.mission.guide:
                _,u,v=job.mission.guide
                action=f'{job.title} · {bearing(u,v,x,z,yaw)} · {distance:.0f} m'
        elif math.dist((x,z),order[1:])<=6:
            action='Park and exit' if driving else 'Career > Construction'
        else:action=job.title+' · '+action
    elif job:
        if room and (room.x,room.z)==order[1:]:action='Counter > '+job.title
        elif driving and math.dist((x,z),order[1:])<15:action='Park and enter the shop'
    size=min(width-16,max(len(name)+len(str(pay))+6,len(action)+2,24))
    ink.fill((.5,7.4,size,2.9),0x122024ED)
    ink.fill((.5,7.4,.3,2.9),0xF0CC78FF)
    ink.label(1.5,7.65,(f'+${pay}  '+name)[:size-2],0xFFD15A)
    ink.label(1.5,8.9,action[:size-2],0xFFF6DA)
