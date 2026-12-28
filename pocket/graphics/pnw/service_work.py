"""Small shifts at mapped counters. Tickets use the same fixtures as the room."""
import math

from pnw import neighbors
from pnw.block_jobs import Round,Stop
from pnw.residents import resident
from pnw.occupations import ROLES
from pnw.professions import catalog

DINING=('restaurant','cafe','bakery')
PLACES={kind for _,_,places,_ in ROLES for kind in places}

# Location in the fitted interior, then prompt. Activities share fixtures.
ACTIONS={
    'order':('table','Take order'), 'kitchen':('right','Collect {}'),
    'serve':('table','Serve {}'), 'bill':('till','Take payment'), 'clear':('table','Clear table'),
    'greet':('till','Greet customer'), 'select':('display','Find {}'),
    'price':('other','Check price'), 'sell':('till','Ring up {}'),
    'wrap':('right','Wrap purchase'), 'record':('ledger','Log sale'),
    'receive':('left','Receive carton'), 'check':('till','Check delivery'),
    'tag':('right','Tag {}'), 'stock':('left','Stock {}'), 'inventory':('till','Count stock'),
}


def standing(v,room):
    memory=v.street.memory
    count=memory.shifts.get(neighbors.business(room),0)
    who=neighbors.staff(v,room)
    friend=who if who and memory.locals[who][2]>=2 else None
    return count,friend


def offers(v,room):
    count,friend=standing(v,room)
    if room.width<2.1:return
    roles=[r for r in ROLES if room.kind in r[2]]
    if not roles:return
    number=int(neighbors.business(room)[:6],16)+count+int(v.age//90)
    base_code,_,_,base_steps=roles[0]
    for code,name,_,steps in roles:
        yield ServiceShift(room,code,name,steps,number,0)
    # A single relief position per site, even when multiple roles use the till.
    if v.career.open_mode or count>=2 or (count and friend):
        role='Cover for '+resident(friend).name if friend else 'Shift cover'
        yield ServiceShift(room,base_code,role,base_steps,number,1)
    if v.career.open_mode or count>=4:
        yield ServiceShift(room,base_code,'Shift lead',base_steps,number,2)


def fixture(room,place,side,steps):
    i={'left':-1,'right':1,'till':0,'display':side,'other':-side,
       'ledger':0 if 'wrap' in steps else 1,'table':side}[place]
    point=room.point(i*(room.width-1.27),1.83) if place=='table' else room.point(i*(room.width-.67),2.90)
    return i,point


def stations(room,identity):
    roles=[steps for _,_,places,steps in ROLES if room.kind in places]
    steps=roles[identity%len(roles)]
    return [fixture(room,ACTIONS[key][0],1 if identity%2 else -1,steps)[1] for key in steps]


class ServiceShift(Round):
    def __init__(self,room,code,name,steps,number,rank):
        from pnw.shop_counter import menu_for
        self.occupation=code
        self.side=side=1 if number%2 else -1
        menu=menu_for(room)
        if menu:item=menu[number%len(menu)][0]
        elif room.kind=='clothing':item=('tee','sweater','shirt')[number%3]
        else:item='order'
        self.item=item
        stops=[]
        def add(place,action):
            i,point=fixture(room,place,side,steps)
            stops.append(Stop(room,action,point,station=i))
        if rank==2:add('till','Open till')
        self.delivery=self.clear=None
        for key in steps:
            if rank and key=='kitchen':add('left','Prep '+item)
            if rank and key=='price':add('till','Check exchange')
            place,action=ACTIONS[key]
            add(place,action.format(item))
            if key in ('serve','select','receive','price') and self.delivery is None:self.delivery=len(stops)
            if key in ('clear','stock','wrap','sell'):self.clear=len(stops)
        if rank==2:
            add('left','Check supplies')
            add('till','Reconcile till')
        self.customer='receive' not in steps
        super().__init__(name,stops,catalog()[code].rate(rank),room)

    def label(self):
        return f'{self.name} · {self.employer.name}   +${self.pay}'

    def completed(self,v):
        from pnw.street_memory import remember
        room=self.employer
        memory=v.street.memory
        count,_=standing(v,room)
        remember(memory.shifts,neighbors.business(room),min(255,count+1))
        memory.dirty=True
        who=neighbors.staff(v,room)
        if who:neighbors.bond(v,who)
        else:memory.save()
        if count==3:return 'Shift lead available'
        if count<2:return 'Ask about more work'
        return ''

    def props(self,stage,x,z,ground,room):
        if room!=self.employer:return
        from pnw.market_life import shopper
        angle=math.degrees(math.atan2(-room.nx,-room.nz))
        visible=self.delivery is not None and self.clear is not None and self.delivery<=stage<self.clear
        if room.kind in DINING:
            u=self.side*(room.width-.62)
            a,b=room.point(u,1.08)
            yield 0,a,room.floor(ground,a,b),b,angle,12.5,shopper(room.name,47)
            if visible:
                a,b=room.point(u,1.83)
                yield 72,a,room.floor(ground,a,b)+.76,b,angle,0,1
        else:
            if self.customer:
                a,b=room.point(.54,2.12)
                yield 0,a,room.floor(ground,a,b),b,angle,12.5,shopper(room.name,48)
            if visible:
                a,b=room.point(.46,3.73)
                if room.kind=='clothing':
                    yield 73,a,room.floor(ground,a,b)+1.06,b,angle,12,{'tee':0,'sweater':1}.get(self.item,2)
                else:yield 73,a,room.floor(ground,a,b)+1.06,b,angle,2,0
