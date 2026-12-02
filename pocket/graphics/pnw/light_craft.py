"""Pilot controls for small craft on the shared Puget Sound terrain."""
import math
from types import SimpleNamespace

from pnw.hiking import HangGlider
from pnw.terrain import location
from pnw.units import mph


class Helicopter(HangGlider):
    def __init__(self,field):
        x,z=location('sound',47.104,-122.287)
        super().__init__(SimpleNamespace(x=x,z=z,heading=0.),field.height,True)
        self.altitude=field.height(x,z)
        self.clearance=self.speed=0.
        self.side_speed=self.strafe=self.collective=0.
        self.look=(0.,0.)
        self.look_yaw=self.look_pitch=0.
        self.external=False
        self.motor=False  # collective climb command starts in hold

    def cancel_input(self):
        super().cancel_input()
        self.strafe=self.collective=0.
        self.look=(0.,0.)

    def toggle_motor(self):
        self.motor=not (self.motor or self.descending)
        self.descending=False

    def advance(self,dt,height,limits,layers=()):
        self.look_yaw=math.remainder(self.look_yaw+self.look[0]*2.4*dt,math.tau)
        self.look_pitch=max(-1.1,min(1.1,self.look_pitch+self.look[1]*1.6*dt))
        if self.collective:
            self.motor=self.descending=False
        lift=self.collective or (-1. if self.descending else float(self.motor))
        turn=self.stick+self.drag[0]+('right' in self.keys)-('left' in self.keys)
        forward=self.pitch_stick+self.drag[1]+('up' in self.keys)-('down' in self.keys)
        response=-math.expm1(-2*dt)
        self.bank+=(max(-1.,min(1.,turn))-self.bank)*response
        self.heading+=1.15*self.bank*dt
        target=max(-.35,min(1.,forward))*(52. if self.fast else 27.)
        if self.clearance<=.01 and lift<=0.:target=0.
        self.speed+=(target-self.speed)*response
        west,east,south,north=limits
        side=max(-1.,min(1.,self.strafe+('d' in self.keys)-('a' in self.keys)))
        if self.clearance<=.01 and lift<=0.:side=0.
        self.side_speed+=(12.*side-self.side_speed)*response
        sn,cs=math.sin(self.heading),math.cos(self.heading)
        dx=(sn*self.speed+cs*self.side_speed)*dt
        dz=(cs*self.speed-sn*self.side_speed)*dt
        steps=max(1,math.ceil(math.hypot(dx,dz)))
        for _ in range(steps):
            x=max(west,min(east,self.x+dx/steps))
            z=max(south,min(north,self.z+dz/steps))
            if any(layer.contact(x,z,self.altitude+1.,.9) for layer in layers):
                self.speed=self.side_speed=0.
                break
            self.x,self.z=x,z
        ground=height(self.x,self.z)
        for layer in layers:
            roof=layer.roof_height(self.x,self.z)
            if roof<=self.altitude+.05:ground=max(ground,roof)
        climb=lift*(6. if lift>0. else 4.)
        self.altitude=max(ground,self.altitude+climb*dt)
        self.clearance=self.altitude-ground
        return self.x,self.z,self.heading,.04

    def controls(self,w,h):
        buttons=super().controls(w,h)
        if not self.menu:buttons.extend((('pause','Pause',(w-11,3,11,3)),('ground-view','View (0)',(w-12,h-5,12,3))))
        return buttons

    def wheel_items(self):
        return [('motor','Hold' if self.motor or self.descending else 'Climb',math.pi),
                ('descend','Level' if self.descending else 'Lower',0.),
                ('fast','Cruise' if self.fast else 'Fast',-math.pi/2),
                ('wheel','Close',math.pi/2)]

    def draw(self,ink,w,h):
        super().draw(ink,w,h)
        ink.label(1,4,'A/D strafe · arrows steer · P climb · Space lower',0xFFF4DC)


class PaddleCraft(HangGlider):
    def __init__(self,kind,field):
        from pnw.outings import BAY
        x,z=location('sound',*BAY)
        super().__init__(SimpleNamespace(x=x,z=z,heading=0.),field.height)
        self.kind=kind
        self.altitude=-.52
        self.speed=self.clearance=self.stroke=0.

    def advance(self,dt,height,limits):
        steer=self.stick+self.drag[0]+('right' in self.keys)-('left' in self.keys)
        effort=self.pitch_stick+self.drag[1]+('up' in self.keys)-('down' in self.keys)
        effort=max(-1.,min(1.,effort))
        self.stroke=(self.stroke+dt*abs(effort)*(6. if self.fast else 4.))%math.tau
        target=effort*(2.7 if self.kind=='canoe' else 3.4)*(1.3 if self.fast else 1.)
        self.speed+=((0 if self.descending else target)-self.speed)*(-math.expm1(-dt*(3 if self.descending else .85)))
        self.heading+=dt*max(-1.,min(1.,steer))*(.65 if self.kind=='canoe' else 1.05)
        west,east,south,north=limits
        x=max(west,min(east,self.x+dt*self.speed*math.sin(self.heading)))
        z=max(south,min(north,self.z+dt*self.speed*math.cos(self.heading)))
        from pnw.inland_water import wet
        inland=getattr(self,'inland',False)
        navigable=wet(x,z) if inland else height(x,z)<=.01
        if navigable:
            self.x,self.z=x,z
        else:self.speed=0.
        return self.x,self.z,self.heading,.055

    def wheel_items(self):
        return [('descend','Release' if self.descending else 'Brake',0.),
                ('wheel','Close',math.pi/2),('fast','Easy' if self.fast else 'Sprint',-math.pi/2)]

    def controls(self,w,h):
        if not self.menu:return [('wheel','Paddle',(w-11,0,11,3))]
        return super().controls(w,h)

    def draw(self,ink,w,h):
        ink.label(1,1,f'{self.kind.title()} · {mph(abs(self.speed))}',0xFFF4DC)
        if self.menu:
            for _,_,angle in self.wheel_items():ink.sector(w/2,h/2,self.radius(w,h),angle)
