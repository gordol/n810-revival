"""Small paid jobs in currently mapped houses. Never accept a room by XZ alone."""
from pnw.professions import Labor
import math

from pnw.home_interior import FOYER,HALF
from pnw.residents import resident

LABOR={'Moving day':Labor('53-7062.00',90),'Home inspection':Labor('47-4011.00',120)}
PAY={name:job.pay for name,job in LABOR.items()}
# Name, floor, wing, task. Each supply run starts at the same porch.
CHECKS=(('Kitchen',False,1,'Test faucet'),('Bedroom',False,-1,'Check lamp'),
        ('Laundry',True,-1,'Check washer'),('Bathroom',True,1,'Test tub'))
PARCELS=(('Kitchen',False,1,'Dishes'),('Bedroom',False,-1,'Bedding'),
         ('Bathroom',True,1,'Towels'))
PORCH=('Porch',None,0,'')


def nearby(view):
    here=view.camera[:2]
    entries=getattr(view.neighborhood,'entries',())
    return min((e for e in entries if e.wings and e.basement and e.distance(*here)<100),
               key=lambda e:e.distance(*here),default=None)


class HouseJob:
    def __init__(self,mission,entry,client):
        self.entry=entry
        self.client=client
        self.stack=None
        self.label=resident(client).name if client else mission.name
        # Rotate the checklist per property. Moving jobs require a return
        # to the porch for every carton, even if two rooms share a floor.
        offset=round(entry.x+entry.z)%len(CHECKS)
        self.tasks=(CHECKS[offset:]+CHECKS[:offset] if mission.name=='Home inspection'
                    else tuple(step for parcel in PARCELS for step in (PORCH,parcel)))
        mission.target=self.label,entry.x,entry.z
        mission.title='Walk to the front door'

    def update(self,m,v,dt):
        if v.career.mission is not m:return
        x,z,yaw=v.camera[:3]
        hood=v.neighborhood
        e=self.entry
        if hood.home and (hood.home.x,hood.home.z)==(e.x,e.z):e=self.entry=hood.home
        inside=hood.home is e and e.contains(x,z)
        room,down,side,action=self.tasks[m.stage]
        u,d=e.local(x,z)
        goal=(0,-.68)
        ready=False
        title='Walk to the front door'
        if not v.on_city_foot():
            title='Continue on foot'
        elif down is None:
            ready=not inside and -.99<=d<0 and abs(u)<1.
            title='Pick up '+self.tasks[m.stage+1][3].lower()+' on porch'
            if inside and hood.downstairs and d>=e.end:
                title='Return via left stair'
                goal=(-.77,.85)
            elif inside and d<e.end and abs(u)>HALF:
                title='Back through the doorway'
                goal=(math.copysign(e.passage,u),e.end+.52)
            elif inside and d>FOYER:
                goal=(-.77 if hood.downstairs else .77,.85)
        elif inside:
            level=hood.downstairs
            floor='Down' if down else 'Main'
            name=e.room(x,z,level)
            if name=='Stairs' or level!=down:
                if level!=down and name!='Stairs':
                    goal=(e.passage*(-1 if u<0 else 1),e.end+.48) if d<e.end else (-.77 if level else .77,.85)
                    title='Return to the landing'
                elif d>FOYER and level!=down:
                    goal=(u,.85)
                    title='Return to the landing'
                else:
                    goal=(-.77 if down else .77,e.end+.52)
                    title='Left stair down' if down else 'Right to main floor'
            elif name!=room and d<e.end:
                goal=(e.passage*(-1 if u<0 else 1),e.end+.48)
                title='Back through the doorway'
            else:
                goal=(side*e.passage,1.65)
                title=f'{floor} · {room}'
                ready=name==room and d<2.65
                if ready and m.name=='Home inspection':
                    fixture={'Kitchen':(2.22,.4),'Bedroom':(min(-1.99,1.54-e.width),.35),
                             'Bathroom':(e.width-1.,.52),'Laundry':(.79-e.width,.76)}
                    goal=fixture[room]
                    a,b=e.point(*goal)
                    ready=math.cos(math.atan2(a-x,b-z)-yaw)>.68
                    title=action if ready else 'Face '+action.split()[-1]
                elif ready:title='Unpack '+action.lower()
                elif m.name=='Moving day':title=action+' to '+room
        m.target=(f'{self.label} · {room}',*e.point(*goal))
        m.hold=m.hold+dt if ready else 0.
        m.title=f'{m.stage+1}/{len(self.tasks)} {title}'+(f' {m.hold:.1f}/1.5s' if ready else '')
        if m.hold<1.5:return
        m.hold=0.
        m.stage+=1
        if m.stage==len(self.tasks):
            if self.client:v.street.memory.helped(self.client,m.name)
            m.finish(v,True)

    def boxes(self,m):
        """Only re-upload the porch stack after a pickup or elevation change."""
        from array import array
        from pnw.regional_scenery import FlightTile,mesh_writer
        e=self.entry
        count=len(PARCELS)-(m.stage+1)//2
        if not count:return
        if self.stack and self.stack[:2]==(count,e):return self.stack[2]
        data=array('f')
        face=mesh_writer(data)
        def panel(corners,tone):
            a,b,c,d=corners
            face((a,b,c,a,c,d),tone,0.)
        for i in range(count):
            h=e.main-e.landing+i*.34
            def corner(u,d,y):
                x,z=e.point(u,d)
                return x,h+y,z
            for l,r,b,t,y,color in ((.68,1.11,-.77,-.29,.34,(.76,.53,.32)),
                                    (.86,.93,-.77,-.29,.346,(.92,.76,.56))):
                top=[corner(u,d,y) for u,d in ((l,b),(r,b),(r,t),(l,t))]
                panel(top,color)
                if y==.34:
                    for a,c in zip(top,top[1:]+top[:1]):
                        panel((a,c,(c[0],h,c[2]),(a[0],h,a[2])),(.55,.34,.16))
            panel([corner(u,-.78,k) for u,k in ((.72,.12),(.91,.12),(.91,.23),(.72,.23))],
                  (.93,.91,.81))
        tile=FlightTile(memoryview(data))
        self.stack=count,e,tile
        return tile
