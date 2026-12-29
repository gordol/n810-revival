"""A street landing, two stair runs and stacked rooms on a surveyed lot."""
from dataclasses import dataclass,field
import math

FOYER=1.55
HALF=1.54
DOOR=.66
STOREY=2.64


@dataclass(frozen=True)
class Entry:
    x:float
    z:float
    nx:float
    nz:float
    main:float
    landing:float
    depth:float
    width:float
    drop:float
    rear:tuple=()
    basement:bool=True
    floors:int=1
    number:str=''
    street:str=''
    post:tuple=field(default=(),compare=False)
    bins:tuple=field(default=(),compare=False)
    bed:tuple=field(default=(),compare=False)
    fixtures:tuple=field(default=(),compare=False)
    sides:tuple=field(default=(),compare=False)
    approach:tuple=field(default=(),compare=False)
    stakes:tuple=field(default=(),compare=False)
    curb:tuple=field(default=(),compare=False)
    postcode:str=""

    @property
    def label(self):
        return (self.number+' '+self.street).strip()

    @property
    def wings(self):
        return self.width>=3.55

    @property
    def passage(self):
        return HALF+.83

    def room(self,x,z,down):
        u,d=self.local(x,z)
        if d>=self.end:return 'Den' if down else 'Living room'
        if self.wings and abs(u)>HALF:
            if down:return 'Laundry' if u<0 else 'Bathroom'
            return 'Bedroom' if u<0 else 'Kitchen'
        if not self.basement:return 'Bathroom' if d>=FOYER and u<0 else 'Hall'
        return 'Stairs'

    def distance(self,x,z):
        u,d=self.local(x,z)
        return math.hypot(u,min(abs(d),abs(d-self.depth)) if self.rear else d)

    @property
    def end(self):
        if not self.basement:return 4.15
        return FOYER+(2.24 if self.landing else 3.90)

    def point(self,u,d):
        return self.x-self.nz*u-self.nx*d,self.z+self.nx*u-self.nz*d

    def local(self,x,z):
        x-=self.x
        z-=self.z
        return -self.nz*x+self.nx*z,-self.nx*x-self.nz*z

    def contains(self,x,z):
        u,d=self.local(x,z)
        return (0<=d<=self.depth and abs(u)<=self.width and
                (abs(u)<=HALF or d>=self.end or (self.wings and d>=.1)))

    def lights(self,level):
        # Only the occupied storey owns light slots. Never illuminate a room
        # with the pool from a street lamp or a ceiling on the next floor.
        y=self.main+level*STOREY
        x,z=self.point(0.,(self.end+self.depth)*.5)
        yield x,y+2.05,z
        x,z=self.point(0.,.82)
        landing=self.main-self.landing if self.basement else y
        yield x,landing+1.98,z
        if self.wings:
            for sign in (-1,1):
                x,z=self.point(sign*(HALF+self.width)*.5,2.)
                yield x,y+1.93,z

    def opening(self):
        # The terrain passage shader extends each end by 10 cm. Keep that
        # extension behind the threshold and inside the surveyed footprint.
        return (0.,(*self.point(0,.10),-self.nx,-self.nz),
                (self.depth-.20,STOREY+6,self.main-STOREY-2,0.),(self.width,)*4)

    def height(self,x,z,down):
        u,d=self.local(x,z)
        if d<0:
            if abs(u)>1.15:return None
            steps=math.ceil(self.drop/.18)
            if d < -1.-max(0,steps-1)*.26:return None
            return self.main-self.landing-max(0,math.ceil((-d-1.)/.26))*self.drop/max(1,steps)
        if not self.contains(x,z):return None
        if not self.basement:return self.main
        if d>=self.end or abs(u)>HALF:return self.main-(STOREY if down else 0.)
        # Continuous support on the treads prevents camera bob at every riser.
        t=max(0.,(d-FOYER)/(self.end-FOYER))
        return self.main-self.landing+(self.landing-(STOREY if u<0 else 0.))*t

    def move(self,start,goal,down):
        """Step through the portal and rails without changing floors sideways."""
        if not self.basement:down=False
        u,d=self.local(*start)
        a,b=self.local(*goal)
        n=max(1,math.ceil(math.hypot(a-u,b-d)/.10))
        du,dd=(a-u)/n,(b-d)/n
        for _ in range(n):
            a,b=u+du,d+dd
            if d<0:
                if b>=0 and abs(a)>DOOR-.25:b=-.01
                down=False
            elif d>self.depth:
                if not self.rear or abs(a)>DOOR-.25:return *start,down
                down=True
            elif self.wings and abs(u)>HALF and d<self.end:
                # Follow a side room back through its own doorway. The bed
                # and appliances leave the same clear aisle on both floors.
                span=max(HALF+.28,min(self.width-.28,abs(a)))
                if u>0:
                    b=max(1.10,b)
                    inset,last=(.93,3.01) if down else (.97,3.52)
                elif down:
                    b=max(.42,b)
                    inset,last=1.14,2.18
                else:
                    b=max(.88,b)
                    inset,last=1.56,2.71
                if span>self.width-inset and b<last:
                    if d>=last:b=last
                    else:span=max(self.passage-.34,self.width-inset)
                if abs(span-self.passage)>.35:b=min(b,self.end-.24)
                a=math.copysign(span,u)
            elif d<FOYER:
                a=max(.28-HALF,min(HALF-.28,a))
                if d<.26 and abs(u)<DOOR-.24 and dd<0:
                    a=max(.25-DOOR,min(DOOR-.25,a))
                if abs(a)>DOOR-.25:b=max(.26,b)
                if not self.basement and a<.22:b=min(b,FOYER-.22)
                elif b>=FOYER and abs(a)<.22:b=FOYER-.01
                down=self.basement and a<0 and b>=FOYER
            elif d<self.end:
                if not self.basement and u<0:
                    b=max(FOYER+.89,b)
                    if b<FOYER+1.91:a=max(a,-.65)
                down=self.basement and u<0
                a=math.copysign(min(HALF-.28,max(.22,abs(a))),u)
            else:
                # The other run ends one floor away, behind the guard rail.
                wing=self.wings and abs(abs(a)-self.passage)<=.35
                passage=(-a if down else a) if self.basement else abs(a)
                if not wing and not .22<=passage<=HALF-.28:
                    b=max(b,self.end+.24)
                a=max(.35-self.width,min(self.width-.35,a))
                limit=self.depth-(1.35 if a<0 else .82)
                if abs(a)>self.width-1.25 and b>limit:
                    if d>limit:a=math.copysign(self.width-1.25,a)
                    else:b=limit
                if not (down and self.rear and abs(a)<=DOOR-.25):
                    clearance=.76 if down and not self.rear else .35
                    if not down and self.wings:
                        if d>self.depth-.97 and abs(a)<1.05:a=math.copysign(1.05,u)
                        if abs(a)<1.05:clearance=.97
                    b=min(b,self.depth-clearance)
            u,d=a,b
        return (*self.point(u,d),down and (d>=FOYER or abs(u)>HALF))

    def render(self,face,seed):
        from pnw.home_rooms import furnish
        from dataclasses import replace
        for level in range(self.floors):
            furnish(replace(self,main=self.main+level*STOREY),face,seed+level*271,level)


def fit(points,a,b,x,z,nx,nz,floor,landing,ground,basement=True):
    from pnw.shop_rooms import Room
    # Use the shop fitter to keep the entire cut clear of re-entrant walls.
    drop=max(0.,floor-landing-ground(x+nx,z+nz))
    if drop>1.6:return
    # A walkout needs a continuous parallel wall, clear jambs and a
    # downhill yard at basement grade on both sides of the threshold.
    rear=()
    for p,q in zip(points,points[1:]+points[:1]) if basement else ():
        l,r=sorted((-(u-x)*nz+(v-z)*nx for u,v in (p,q)))
        if l>-.95 or r<.95:continue
        first,last=(-(u-x)*nx-(v-z)*nz for u,v in (p,q))
        if abs(first-last)>.03:continue
        back=(first+last)*.5
        if not (6.5 if landing else 7.55)<=back<=13:continue
        if all(abs(ground(x-nx*d-nz*u,z-nz*d+nx*u)-(floor-STOREY))<.24
               for d in (back,back+.65) for u in (-.6,0.,.6)):
            rear=(p,q)
            break
    for width in (5.35,4.45,3.55,2.85):
        probe=Room('','',x,z,nx,nz,width+.08,(a,b),0.)
        if rear and probe.fits(points,back-.04):
            return Entry(x,z,nx,nz,floor,landing,back,width,drop,rear)
        if not basement and width<3.55:break
        for depth in (9.,7.55,6.4 if landing or not basement else 7.45):
            if probe.fits(points,depth+.08):
                return Entry(x,z,nx,nz,floor,landing,depth,width,drop,basement=basement)
