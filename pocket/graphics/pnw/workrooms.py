"""Spatial jobs with selectable equipment. Local coordinates are metres from the door."""
import math
from pnw import neighbors,branch_layout as layout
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


BOXES=('101','102','103')


def fixtures(room):
    w=room.width
    if room.kind=='bank':
        u,d,_,_=layout.desk(room)
        return {name:(u+(i-2)*.57,d) for i,name in enumerate(DRAWER)}
    if room.kind=='library':
        if room.depth>=9:
            return {'Returns':(1.18-w,1.58),**{k:(x,d-r) for k,(x,d,_,r) in zip(SECTIONS,layout.stacks(room))}}
        return {'Returns':(1.18-w,1.46),**{name:((i-1)*w*.62,3.75) for i,name in enumerate(SECTIONS)}}
    if room.depth>=9:
        return {'Scale':layout.scale(room),**{k:((i-1)*.52*w,room.depth-.72) for i,k in enumerate(BINS)},
                **dict(zip(BOXES,layout.bays(room)))}
    return {'Scale':(w-1.12,1.55),**{name:((i-1)*w*.62,3.73) for i,name in enumerate(BINS)}}


def stand(room,key):
    u,d=fixtures(room)[key]
    if key=='Returns' or (key=='Scale' and room.depth>=9):return room.point(u+1.14,d)
    if key=='Scale':return room.point(u-1.14,d)
    if room.kind=='bank' or key in BOXES:return room.point(u,layout.behind(room))
    return room.point(u,d-.98)


def staff_side(room,camera):
    if room.kind=='library' or (room.kind=='post_office' and room.depth<9):return True
    u,d=room.local(*camera[:2])
    x,desk,w,_=layout.desk(room)
    return d>desk+.45 and (room.kind!='bank' or abs(u-x)<=w)


def focus(room,camera):
    if not staff_side(room,camera):return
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
            if catalog_at(room,v.camera):m.title='E · Look up book in catalog'
            elif not staff_side(room,v.camera):
                m.title='Walk around the right end · Staff entrance'
            else:m.title='E · '+self.prompt(key) if key else 'Face a fixture within reach'

    def in_hand(self,room,x,z,ground,model):
        a=math.sin(self.yaw)
        b=math.cos(self.yaw)
        return (73,x+.54*a+.22*b,room.floor(ground,x,z)+(1.04 if model else .83),
                z+.54*b-.22*a,math.degrees(self.yaw),model,1)

    def work(self,m,v):
        if v.career.mission is not m or not self.inside(v):return False
        key=focus(self.employer,v.camera)
        if not self.available(v):note='Closed'
        elif catalog_at(self.employer,v.camera):note=catalog_lookup(v,self.employer,self.stack[-1] if self.carrying else None)
        elif not staff_side(self.employer,v.camera):note='Enter the staff aisle on the right'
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
        self.customer_time=v.age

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
            yield prop(room,ground,fixtures(room)['Pay client'],1.045,34,1)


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
        if key in BOXES:return 'Letters only'
        return 'Weigh parcel' if key==self.start else 'Send to '+key

    def act(self,key):
        if key==self.start:
            self.weighed=True
            return 'Read the routing label'
        if key in BOXES:return 'Take parcels to dispatch'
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
        if room.kind=='post_office' and room.depth>=9 and i%4==3:return BOXES[(i//4+identity)%3]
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
        yield prop(room,ground,fixtures(room)['Pay client'],1.045,34,1)
        return
    # Keep the item with the worker on the outward leg, then put it down.
    phase=(age+staff[6]%37)/6
    if int(phase)%2:return
    books=room.kind=='library'
    letters=not books and room.depth>=9 and int(phase)%4==2
    model=33 if books else 37 if letters else 0
    if staff[5]>=12:
        key=JOBS[room.kind].start
        yield prop(room,ground,fixtures(room)[key],.99 if books else 1.15,model,0)
    else:
        _,x,y,z,heading,*_=staff
        yaw=math.radians(heading)
        yield 73,x+.42*math.sin(yaw),y+.94,z+.42*math.cos(yaw),heading,model,1


class BoxClerk(Shift):
    role='PO box clerk'
    wage=Labor('43-5051.00',25)
    start='Scale'
    first='Collect letters in the mailroom'

    def __init__(self,v,room):
        super().__init__(v,room)
        self.mail=[BOXES[(self.serial+i*(1 if self.serial%2 else -1))%3] for i in range(3)]
        self.collected=False

    def request(self):
        if not self.collected:return 'Collect letters from the scale'
        return f'{len(self.mail)} left · Deliver to PO Box {self.mail[-1]}'

    def prompt(self,key):
        if key in BOXES:return 'File in '+key
        return 'Take letters' if key==self.start else 'Parcels only'

    def act(self,key):
        if not self.collected:
            if key!=self.start:return self.first
            self.collected=True
            return 'Find the numbered slots behind the counter'
        if key!=self.mail[-1]:return 'Check the box number'
        self.mail.pop()
        return 'Delivered'

    def done(self):return not self.mail

    def props(self,stage,x,z,ground,room):
        if room!=self.employer:return
        if self.collected:yield self.in_hand(room,x,z,ground,37)
        else:yield prop(room,ground,fixtures(room)[self.start],1.15,37,2)
        for key in BOXES:
            if key not in self.mail:
                u,d=fixtures(room)[key]
                yield prop(room,ground,(u,d+.48),1.42,37,2)


def catalog_at(room,camera):
    if room.kind!='library' or room.depth<9:return False
    x,z,yaw,_=camera
    for site in layout.terminals(room):
        u,d=room.point(*site)
        gap=math.hypot(u-x,d-z)
        if gap<2.35 and (u-x)*math.sin(yaw)+(d-z)*math.cos(yaw)>.86*gap:return True
    return False


def catalog_lookup(view,room,book=None):
    if not room.kiosks_online(view):return 'Catalog offline'
    if not book:
        index=getattr(view,'library_search',0)%len(BOOKS)
        view.library_search=index+1
        book=BOOKS[index]
    title,number=book
    section=next(s for s in SECTIONS if int(s[:3])<=number<=int(s[-3:]))
    return f'{title} · {number} · Range {section}'


class LetterSort(Shift):
    """Reserve a real piece of inbound mail until the player files or cancels."""
    role='Letter sorter'
    start='Scale'
    first='Check the address on the envelope'
    wage=Labor('43-5053.00',6)

    def __init__(self,v,room,to,home):
        super().__init__(v,room)
        self.memory=v.street.memory
        self.letters=(to,)
        self.address=home.label
        self.collected=self.filed=False

    def available(self,v):
        from pnw.mail_service import BRANCH
        row=self.memory.letters.get(self.letters[0])
        return bool(row and row[1]==BRANCH and super().available(v))

    def request(self):
        return 'Local · '+self.address if self.collected else self.first

    def prompt(self,key):
        return 'Sort into '+key if key in BINS else self.first

    def act(self,key):
        from pnw.mail_service import advance,BRANCH
        if not self.collected:
            if key!=self.start:return self.first
            self.collected=True
            return 'For '+neighbors.resident(self.letters[0]).name
        if key!='Local':return 'Check the delivery district'
        self.filed=advance(self.memory,self.letters[0],BRANCH)
        return 'Ready for dispatch'

    def done(self):return self.filed

    def props(self,stage,x,z,ground,room):
        if room!=self.employer:return
        if self.collected:yield self.in_hand(room,x,z,ground,37)
        else:yield prop(room,ground,fixtures(room)[self.start],1.15,37,1)


def sort_letter(room,elapsed,ground,identity):
    """Pick up the tracked envelope at the scale, then carry it to Local."""
    a,b=stand(room,'Scale'),stand(room,'Local')
    returning=elapsed>=6
    if returning:a,b=b,a
    t=max(0.,min(1.,(elapsed-6.)/3 if returning else (elapsed-1.)/4.5))
    x,z=(u+(v-u)*t for u,v in zip(a,b))
    y=room.floor(ground,x,z)
    yaw=math.atan2(b[0]-a[0],b[1]-a[1])
    yield 0,x,y,z,math.degrees(yaw),elapsed*10%12 if 0<t<1 else 12.5,identity
    if returning:return
    if t==0:yield prop(room,ground,fixtures(room)['Scale'],1.15,37,1)
    elif t==1:yield prop(room,ground,fixtures(room)['Local'],.98,37,1)
    else:
        dx,dz=math.sin(yaw),math.cos(yaw)
        yield 73,x+.19*dx+.26*dz,y+.91,z+.19*dz-.26*dx,math.degrees(yaw),37,1
