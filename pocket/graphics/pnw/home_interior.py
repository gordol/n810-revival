"""A street landing, two stair runs and stacked rooms on a surveyed lot."""
from dataclasses import dataclass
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

    @property
    def end(self):
        return FOYER+(2.24 if self.landing else 3.90)

    def point(self,u,d):
        return self.x-self.nz*u-self.nx*d,self.z+self.nx*u-self.nz*d

    def local(self,x,z):
        x-=self.x
        z-=self.z
        return -self.nz*x+self.nx*z,-self.nx*x-self.nz*z

    def contains(self,x,z):
        u,d=self.local(x,z)
        return 0<=d<=self.depth and abs(u)<=(HALF if d<self.end else self.width)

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
        if d>=self.end:return self.main-(STOREY if down else 0.)
        # Continuous support on the treads prevents camera bob at every riser.
        t=max(0.,(d-FOYER)/(self.end-FOYER))
        return self.main-self.landing+(self.landing-(STOREY if u<0 else 0.))*t

    def move(self,start,goal,down):
        """Step through the portal and rails without changing floors sideways."""
        u,d=self.local(*start)
        a,b=self.local(*goal)
        n=max(1,math.ceil(math.hypot(a-u,b-d)/.10))
        du,dd=(a-u)/n,(b-d)/n
        for _ in range(n):
            a,b=u+du,min(self.depth-.35,d+dd)
            if d<0:
                if b>=0 and abs(a)>DOOR-.25:b=-.01
                down=False
            elif d<FOYER:
                a=max(.28-HALF,min(HALF-.28,a))
                if d<.26 and abs(u)<DOOR-.24 and dd<0:
                    a=max(.25-DOOR,min(DOOR-.25,a))
                if abs(a)>DOOR-.25:b=max(.26,b)
                if b>=FOYER and abs(a)<.22:b=FOYER-.01
                down=a<0 and b>=FOYER
            elif d<self.end:
                down=u<0
                a=math.copysign(min(HALF-.28,max(.22,abs(a))),u)
            else:
                # The other run ends one floor away, behind the guard rail.
                if not .22<=(-a if down else a)<=HALF-.28:
                    b=max(b,self.end+.24)
                a=max(.35-self.width,min(self.width-.35,a))
                limit=self.depth-(1.35 if a<0 else .82)
                if abs(a)>self.width-1.25 and b>limit:
                    if d>limit:a=math.copysign(self.width-1.25,a)
                    else:b=limit
                if down:b=min(b,self.depth-.76)
            u,d=a,b
        return (*self.point(u,d),down and d>=FOYER)

    def render(self,face):
        from pnw.home_rooms import furnish
        furnish(self,face)


def fit(points,a,b,x,z,nx,nz,floor,landing,ground):
    from pnw.shop_rooms import Room
    # Use the shop fitter to keep the entire cut clear of re-entrant walls.
    drop=max(0.,floor-landing-ground(x+nx,z+nz))
    if drop>1.6:return
    for width,depth in ((3.55,7.55),(2.85,6.4 if landing else 7.45)):
        probe=Room('','',x,z,nx,nz,width+.08,(a,b),0.)
        if probe.fits(points,depth+.08):
            return Entry(x,z,nx,nz,floor,landing,depth,width,drop)
