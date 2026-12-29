"""Spatial jobs with selectable equipment. Local coordinates are metres from the door."""
import math
from pnw import neighbors
from pnw.block_jobs import Round,Stop
from pnw.opening_hours import open_now
from pnw.professions import Labor

# Interleave the departments. Each three-book load visits all three ranges.
BOOKS=(('Northwest birds',598),('Jazz history',781),('Poetry',811),
       ('Orchard care',634),('Wood carving',736),('Ancient Rome',937),
       ('Cats at home',636),('Theater',792),('Puget Sound',979))
SECTIONS=('500-699','700-799','800-999')
BINS=('Local','Outbound','Heavy')
DRAWER=('Pay client','5','10','20','Undo')


def fitted(room):
    return room.kind in JOBS and room.width>=2.1 and not room.form


def fixtures(room):
    w=room.width
    if room.kind=='bank':
        return {name:((i-2)*.57,2.54) for i,name in enumerate(DRAWER)}
    if room.kind=='library':
        return {'Returns':(1.18-w,1.46),**{name:((i-1)*w*.62,3.75) for i,name in enumerate(SECTIONS)}}
    return {'Scale':(w-1.12,1.55),**{name:((i-1)*w*.62,3.73) for i,name in enumerate(BINS)}}


def clearance(room,u,d):
    if room.kind=='bank':
        # The public and teller sides are separated by a solid desk.
        d=min(2.,d)
    elif .55<d<2.36:
        # Slide along the nearest edge, including on the way back from a shelf.
        side=-1 if room.kind=='library' else 1
        edge=room.width-(1.90 if side<0 else 1.95)
        if side*u>edge:
            if side*u-edge<min(d-.55,2.36-d):u=side*edge
            else:d=.55 if d<1.45 else 2.36
    return room.point(u,d)


def stand(room,key):
    u,d=fixtures(room)[key]
    if key=='Returns':return room.point(u+1.14,d)
    if key=='Scale':return room.point(u-1.14,d)
    return room.point(u,d-.98)


def focus(room,camera):
    x,z,yaw,_=camera
    best=None
    for name,(u,d) in fixtures(room).items():
        a,b=room.point(u,d)
        dx,dz=a-x,b-z
        length=math.hypot(dx,dz)
        if not .1<length<2.25:continue
        dot=(math.sin(yaw)*dx+math.cos(yaw)*dz)/length
        if dot>.91 and (not best or dot>best[0]):best=dot,name
    return best and best[1]


def prop(room,ground,where,level,model,step):
    x,z=room.point(*where)
    return 73,x,room.floor(ground,x,z)+level,z,math.degrees(math.atan2(room.nx,room.nz)),model,step


class Shift(Round):
    def __init__(self,v,room):
        key=neighbors.business(room)
        self.serial=int(key[:6],16)+v.street.memory.shifts.get(key,0)
        self.occupation=self.wage.code
        self.yaw=0.
        super().__init__(self.role,[Stop(room,self.first,stand(room,self.start))],self.wage,room)

    def label(self):
        return f'{self.name} · {self.employer.name}   +${self.pay}'

    def available(self,v):
        return open_now(v,self.employer)

    def inside(self,v):
        return (v.on_city_foot() and not v.upper_room and v.neighborhood.room==self.employer
                and self.employer.contains(*v.camera[:2]))

    def ready(self,m,v):
        return self.inside(v) and self.available(v) and bool(focus(self.employer,v.camera))

    def update(self,m,v):
        room=self.employer
        m.target=(room.name,*self.stops[0].point)
        m.title=self.first
        m.at_equipment=False
        if not self.available(v):m.title='Closed · return during opening hours'
        elif self.inside(v):
            key=focus(room,v.camera)
            m.at_equipment=True
            self.yaw=v.camera[2]
            m.target=(self.request(),room.x,room.z)
            m.title='E · '+self.prompt(key) if key else 'Face a fixture within reach'

    def in_hand(self,room,x,z,ground,model):
        a=math.sin(self.yaw)
        b=math.cos(self.yaw)
        return (73,x+.54*a+.22*b,room.floor(ground,x,z)+(1.04 if model else .83),
                z+.54*b-.22*a,math.degrees(self.yaw),model,1)

    def work(self,m,v):
        if v.career.mission is not m or not self.inside(v):return False
        key=focus(self.employer,v.camera)
        if not self.available(v):note='Closed'
        elif not key:note='Move closer and face the equipment'
        else:note=self.act(key)
        if self.done():
            neighbors.log_shift(v,self.employer)
            m.finish(v,True)
        else:
            v.photo_hint=note
            v.hint_until=v.age+2
            self.update(m,v)
        return True


class Teller(Shift):
    role='Bank teller'
    wage=Labor('43-3071.00',30)
    start='10'
    first='Face the cash drawer'
    def __init__(self,v,room):
        super().__init__(v,room)
        self.amount=30+5*(self.serial%7)
        self.small=self.serial%2
        self.notes=[]
        self.paid=False

    def request(self):
        condition='no $20s' if self.small else 'include a $5'
        return f'Withdraw ${self.amount} · {condition} · Tray ${sum(self.notes)}'

    def prompt(self,key):
        return 'Add $'+key if key.isdigit() else key

    def act(self,key):
        if key=='Undo':
            if self.notes:self.notes.pop()
            return 'Last bill returned'
        if key=='Pay client':
            if sum(self.notes)!=self.amount:return 'Check the total'
            if not self.small and 5 not in self.notes:return 'Client needs a five'
            self.paid=True
            return 'Withdrawal complete'
        if key=='20' and self.small:return 'Small bills only'
        if sum(self.notes)+int(key)>self.amount:return 'Too much · use Undo'
        self.notes.append(int(key))
        return f'{len(self.notes)} bills in tray'

    def done(self):return self.paid

    def props(self,stage,x,z,ground,room):
        if room==self.employer and self.notes:
            yield prop(room,ground,(-1.14,2.62),1.045,34,1)


class Returns(Shift):
    role='Library assistant'
    wage=Labor('43-4121.00',30)
    start='Returns'
    first='Take a book from the cart'
    def __init__(self,v,room):
        super().__init__(v,room)
        self.stack=[BOOKS[(self.serial+4*i)%len(BOOKS)] for i in range(3)]
        self.carrying=False

    def request(self):
        if not self.carrying:return f'{3-len(self.stack)}/3 shelved · Collect a return'
        title,number=self.stack[-1]
        return f'{title} · Dewey {number}'

    def prompt(self,key):
        return 'Take book' if key==self.start else 'Shelve in '+key

    def act(self,key):
        if not self.carrying:
            if key!=self.start:return 'The returns cart is by the entrance'
            self.carrying=True
            return 'Match the spine number to a shelf'
        if key==self.start:return 'Shelve the book in hand first'
        number=self.stack[-1][1]
        low,high=map(int,key.split('-'))
        if not low<=number<=high:return 'Wrong section · check the number'
        self.stack.pop()
        self.carrying=False
        return 'Shelved'

    def done(self):return not self.stack

    def props(self,stage,x,z,ground,room):
        if room!=self.employer:return
        left=len(self.stack)-int(self.carrying)
        if left:yield prop(room,ground,fixtures(room)[self.start],.99,33,left)
        if self.carrying:
            yield self.in_hand(room,x,z,ground,33)


class Dispatch(Shift):
    role='Postal clerk'
    wage=Labor('43-5051.00',30)
    start='Scale'
    first='Weigh the next parcel'
    def __init__(self,v,room):
        super().__init__(v,room)
        self.batch=0
        self.weighed=False

    def parcel(self):
        n=self.serial+self.batch
        return ('Local' if n%2 else 'Outbound'),(4,15,29,8,22)[n%5]

    def request(self):
        if not self.weighed:return f'{self.batch}/3 sorted · Weigh at scale'
        route,pounds=self.parcel()
        return f'{route} · {pounds} lb · Over 20 goes to Heavy'

    def prompt(self,key):
        return 'Weigh parcel' if key==self.start else 'Send to '+key

    def act(self,key):
        if key==self.start:
            self.weighed=True
            return 'Read the routing label'
        if not self.weighed:return 'Weigh before dispatch'
        route,pounds=self.parcel()
        if key!=('Heavy' if pounds>20 else route):return 'Wrong chute · parcel returned'
        self.batch+=1
        self.weighed=False
        return 'Dispatched'

    def done(self):return self.batch==3

    def props(self,stage,x,z,ground,room):
        if room!=self.employer:return
        if self.weighed:yield self.in_hand(room,x,z,ground,0)
        else:yield prop(room,ground,fixtures(room)[self.start],1.15,0,0)


JOBS={'bank':Teller,'library':Returns,'post_office':Dispatch}


def employee(room,age,ground,identity):
    """A local work cycle, sampled directly from the clock when the room is visible."""
    keys=fixtures(room)
    phase=(age+identity%37)/6
    task=int(phase)
    def station(i):
        if room.kind=='bank':return ('Pay client','20','10','Pay client')[i%4]
        if not i%2:return JOBS[room.kind].start
        return (SECTIONS if room.kind=='library' else BINS)[(i//2+identity)%3]
    key=station(task)
    a=stand(room,key)
    b=stand(room,station(task+1))
    progress=max(0.,math.dist(a,b)-(1-phase%1)*7)
    t=progress/max(.01,math.dist(a,b))
    x,z=(u+(v-u)*t for u,v in zip(a,b))
    dx,dz=b if t else room.point(*keys[key])
    heading=math.degrees(math.atan2(dx-x,dz-z))
    return 0,x,room.floor(ground,x,z),z,heading,progress*9%12 if t else 12.5,identity


def pieces(room,age,ground,staff):
    yield staff
    if room.kind=='bank':
        yield prop(room,ground,(-1.14,2.62),1.045,34,1)
    elif int((age+staff[6]%37)/6)%2==0:
        if room.kind=='library':yield prop(room,ground,fixtures(room)['Returns'],.99,33,0)
        else:yield prop(room,ground,fixtures(room)['Scale'],1.15,0,0)


def client(room,ground):
    from pnw.market_life import shopper
    x,z=room.point(-1.14,3.46)
    return 0,x,room.floor(ground,x,z),z,math.degrees(math.atan2(room.nx,room.nz)),12.5,shopper(room.name,2)
