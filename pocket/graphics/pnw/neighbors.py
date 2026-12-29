"""Residents of fitted homes and their shifts at walkable businesses."""
from pnw.professions import Labor
import math

from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.home_interior import STOREY
from pnw.households import background
from pnw.residents import resident
from pnw.street_memory import identity,remember


def unit(v,e):
    door,level=getattr(v,'apartment',(None,0))
    return level if door==(e.x,e.z) and 0<=level<e.floors else 0


def inside(v):
    e=getattr(getattr(v,'neighborhood',None),'home',None)
    if e and v.camera and v.on_city_foot() and e.contains(*v.camera[:2]):return e


def address(e,level):
    # Rebuilding an elevation tile must not move a resident to a new address.
    return identity(level,-100,(e.x*10,e.z*10))


def business(room):
    return identity(0,room,None)


def hour(v):
    return (12.,17.5,2.,(12.+v.age/30.)%24.)[v.time_mode]


def shift(v,who,room=None):
    from pnw.opening_hours import shifts
    if room is None:
        job=v.street.memory.locals[who][0]
        room=next((d for d in getattr(v.neighborhood,'doors',()) if business(d)==job),None)
    return any(a<=hour(v)<b for a,b in shifts(v,who,room))


def keep_customer(v):
    memory=v.street.memory
    request=meal_job(v)
    if request and request.who in memory.locals:memory.locals.move_to_end(request.who)


def settle(v,e,level=None,workplace=None):
    who=address(e,unit(v,e) if level is None else level)
    memory=v.street.memory
    if who not in memory.locals:
        # Keep the current customer even if the player explores a whole
        # district while out shopping. The address book is bounded.
        keep_customer(v)
        v.neighborhood.commutes=None
        used={row[0] for row in memory.locals.values()}
        options=sorted((math.dist((e.x,e.z),(d.x,d.z)),d.name,d.x,d.z,business(d))
                       for d in v.neighborhood.doors if d.name and d.kind!='worship')
        choices=[(key,name[:48]) for distance,name,_,_,key in options if distance<=500 and key not in used]
        job,place=choices[int(who[-2:],16)%min(4,len(choices))] if choices else ('','Home studio')
        if workplace:job,place=business(workplace),workplace.name[:48]
        remember(memory.locals,who,(job,place,0,''))
        memory.dirty=True
    if who not in memory.professions:
        from pnw.professions import profession
        job=memory.locals[who][0]
        room=next((d for d in v.neighborhood.doors if business(d)==job),None) if job else None
        kind=room.kind if room else None
        if kind or not job:
            remember(memory.professions,who,profession(who,kind,getattr(room,'category','')).code)
            memory.dirty=True
    return who


def relation(n):
    return 'Close friend' if n>=5 else 'Friend' if n>=2 else 'Neighbor' if n else 'New face'


def bond(v,who,dish=''):
    memory=v.street.memory
    job,place,n,last=memory.locals[who]
    remember(memory.locals,who,(job,place,min(n+1,255),dish or last))
    memory.dirty=True
    memory.save()


def log_shift(v,room):
    memory=v.street.memory
    key=business(room)
    count=min(255,memory.shifts.get(key,0)+1)
    remember(memory.shifts,key,count)
    memory.dirty=True
    who=staff(v,room)
    if who:bond(v,who)
    else:memory.save()
    return count


def at_work(v,who):
    return bool(v.street.memory.locals[who][0]) and shift(v,who)


def staff(v,room):
    if not getattr(getattr(v,'street',None),'memory',None) or not v.street.memory.locals:return
    key=business(room)
    return next((who for who,row in v.street.memory.locals.items()
                 if row[0]==key and who not in getattr(v,'commuters',()) and shift(v,who,room)),None)


def actor_key(who):
    return OUTDOOR_WALKER | (int(who[:6],16)&32767)


def actor(v,ground,room=None):
    if room:
        who=staff(v,room)
        if not who:return
        from pnw.work_shifts import worker
        pose=worker(room,v.age,ground,actor_key(who)) or room.walker(v.age,ground)
        purpose='work'
    else:
        e=inside(v)
        if not e or not e.wings or v.neighborhood.downstairs:return
        who=settle(v,e)
        if who in getattr(getattr(v,"post",None),"walks",()):return
        if who in getattr(getattr(getattr(v,'post',None),'parcels',None),'receiving',()):return
        if not home_now(v,who):return
        x,z=e.point(-1.58,e.depth-.72)
        pose=0,x,e.main+unit(v,e)*STOREY,z,math.degrees(math.atan2(e.nx,e.nz)),12.5,0
        purpose='home'
    key=actor_key(who)
    v.street.activity[key]=(purpose,0,who)
    return *pose[:6],key


def talk(v,who):
    key=actor_key(who)
    st=v.street
    pos=st.previous.get(key)
    if (not pos or math.dist(v.camera[:2],pos[1:4:2])>3.6 or st.who(key)!=who
            or not v.sound or not st.enabled or not (st.bank or st.narrator)):return False
    st.target=key,st.activity[key][0],who
    return st.begin(v)


def meal_job(v):
    return getattr(getattr(v.career,'mission',None),'dinner',None)


class Dinner:
    """Freeze the request at acceptance, even if the weather changes on the trip."""
    def __init__(self,v,e,who):
        from pnw.domestic import GOODS,RECIPES
        self.who=who
        self.entry=e
        self.level=unit(v,e)
        self.name=resident(who).name
        job,_,n,_=v.street.memory.locals[who]
        self.work=next((d for d in v.neighborhood.doors if business(d)==job),None) if job else None
        self.lunch=at_work(v,who)
        options=((1,5,8,9) if v.weather in (2,5,6) else
                 (2,4,8,10) if 6<=hour(v)<13 else (0,3,6,7,9))
        profile=background(who,e.postcode)
        if profile and profile.budget!=1:
            # Tilt the order pool by one ticket, keeping every meal possible.
            price=lambda i:sum(GOODS[item] for item in RECIPES[i][1])
            options+=((min if profile.budget==0 else max)(options,key=price),)
        self.index=options[(int(who[2:6],16)+n)%len(options)]
        self.dish,self.items=RECIPES[self.index]
        self.pay=Labor('35-2013.00',45,min(2,n//2)).quote(v).pay+sum(GOODS[p] for p in self.items)
        if self.lunch and self.work:self.pay+=Labor('43-5021.00',20).quote(v).pay
        self.store=min((d for d in v.neighborhood.doors if d.kind in ('market','fuel','travel_center')),
                       key=lambda d:math.hypot(d.x-e.x,d.z-e.z),default=None)

    def label(self):
        kind='Lunch run' if self.lunch else 'Supper'
        return f'{kind} · {self.dish}   +${self.pay}'

    def update(self,m,v):
        h=v.career.household
        e=inside(v)
        missing=[p for p in self.items if not h.count(p)]
        ready=h.meal==self.index
        floor=f' F{self.level+1}' if self.entry.floors>1 else ''
        m.target=(self.name+floor,self.entry.x,self.entry.z)
        if h.servings and not ready:m.title='Finish your other dish'
        elif missing and not ready:
            if not self.store:
                self.store=next((d for d in getattr(v.neighborhood,'doors',())
                                 if d.kind in ('market','fuel','travel_center')),None)
            if self.store:m.target=(self.store.name,self.store.x,self.store.z)
            m.title=('Buy ' if self.store else 'Find groceries · ')+', '.join(missing)
        elif ready and at_work(v,self.who) and self.work:
            m.target=(self.work.name,self.work.x,self.work.z)
            m.title=f'Counter · Lunch for {self.name}'
        elif not e or address(e,unit(v,e))!=self.who or v.neighborhood.downstairs:
            m.title='Return to '+self.name+floor+' · '+self.dish
        elif ready:
            m.target=(self.name,*e.point(-1.58,e.depth-.72))
            m.title='Back after shift' if not home_now(v,self.who) else 'Living room · E to share'
        else:
            m.target=('Kitchen',*e.point(e.passage,1.85))
            m.title='Kitchen · E · '+self.dish


def offer(v,e):
    dinner=Dinner(v,e,settle(v,e))
    if not dinner.lunch or dinner.work:return dinner


def start(v):
    from pnw.field_missions import Mission
    if v.career.target or v.sale or v.food_order or v.work_order or v.career.household.order>=0:
        return 'Finish your current job first'
    e=inside(v)
    if not e or not e.wings or v.neighborhood.downstairs:return 'Visit a furnished home'
    dinner=offer(v,e)
    if not dinner:return 'Visit after work'
    m=Mission('Lunch run' if dinner.lunch else 'Neighbor supper',v.camera[:2],dinner.pay)
    m.dinner=dinner
    m.dinner.update(m,v)
    v.career.mission=m
    return ''


def share(v,who,*,counter=None):
    from pnw.domestic import RECIPES
    e=inside(v)
    h=v.career.household
    if counter:
        job=meal_job(v)
        if (not job or not job.work or v.upper_room or not v.on_city_foot()
                or v.neighborhood.room!=counter or business(counter)!=business(job.work)
                or not counter.contains(*v.camera[:2]) or staff(v,counter)!=who):
            return 'Find the right counter during their shift'
    elif (not e or v.neighborhood.downstairs or e.room(*v.camera[:2],False)!='Living room'
            or address(e,unit(v,e))!=who or not home_now(v,who)):return 'Meet in the living room'
    if not h.servings:return 'Prepare a meal first'
    job=meal_job(v)
    if job and (who!=job.who or h.meal!=job.index):return f'{job.name} requested {job.dish}'
    dish=RECIPES[h.meal][0]
    bond(v,who,dish)
    h.servings-=1
    if not h.servings:h.meal=-1
    if job:v.career.mission.finish(v,True)
    else:v.career.save(v)
    return 'Shared '+dish+' with '+resident(who).name


def relative(who,home=None):
    """Stable household composition without generating a family tree per tile."""
    profile=background(who,getattr(home,'postcode',''))
    role=profile.companion if profile else ('', 'Sibling', 'Partner', 'Cousin')[int(who[-1],16)%4]
    if role:
        # Change both the 15-bit appearance key and the first-name index.
        other=int(who,16)^(1<<80)
        return role,f'{other:024x}'


def home_now(v,who):
    from pnw.routines import transit
    return who not in getattr(v,'commuters',()) and not at_work(v,who) and not any(key==who for key,_ in transit(v))
