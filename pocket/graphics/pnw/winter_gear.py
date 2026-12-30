"""Free-roaming winter travel on the current terrain, in metres and seconds."""
import math


class WinterGear:
    choices = ('Snowshoes', 'Skis', 'Sled', 'Snowboard')

    def __init__(self, kind):
        self.kind = kind
        self.speed = 0.
        self.braked = True
        self.bearing = None
        self.lift = self.vertical = self.recovery = 0.
        self.landings = 0

    def hop(self):
        if self.kind in ('Skis','Snowboard') and not (self.braked or self.lift or self.recovery):
            self.vertical = 3.8
            self.lift = .01

    def advance(self, start, step, heading, dt, height, snowy):
        x,z = start
        dx,dz = step
        if dt <= 0:
            return start
        sn,cs = math.sin(heading),math.cos(heading)
        if self.kind == 'Snowshoes':
            distance = math.hypot(dx,dz)
            if not distance:
                self.speed = 0.
                return start
            uphill = max(0., (height(x+dx,z+dz)-height(x,z))/distance)
            stride = (.9 if snowy else .7)/(1.+uphill)
            self.speed = distance*stride/dt
            return x+dx*stride,z+dz*stride

        # A forward stride pushes off on level ground. A backstep sets the brake.
        push = (dx*sn+dz*cs)/dt
        if push < -.15:
            self.braked = True
        if self.braked and not self.lift:
            self.speed = self.recovery = 0.
            self.bearing = None
            return start
        if self.bearing is None or self.speed < .2:self.bearing = heading
        board = self.kind == 'Snowboard'
        self.recovery = max(0.,self.recovery-dt)
        if not self.lift:
            # Heading aims the edges. The fall line pulls across them,
            # especially on a board or sled. Grip limits the turn rate.
            gx = (height(x-1,z)-height(x+1,z))*.5
            gz = (height(x,z-1)-height(x,z+1))*.5
            sn,cs = math.sin(self.bearing),math.cos(self.bearing)
            gravity = 9.81/math.sqrt(1.+gx*gx+gz*gz)
            grip = {'Skis':9.,'Snowboard':7.,'Sled':3.5}[self.kind]
            slip = (gx*cs-gz*sn)*gravity/grip
            aim = math.remainder(heading-self.bearing,math.tau)
            limit = dt*grip/max(2.,self.speed)
            turn = max(-limit,min(limit,aim+slip*.25))
            self.bearing += turn
            friction = (.45 if self.kind=='Skis' else .7) if snowy else 4.
            scrub = abs(math.sin(aim))*self.speed*(.36 if board else .22)
            effort = min(2.8,max(0.,push)) if self.speed<3. else 0.
            accel = gravity*(gx*sn+gz*cs)+effort-friction-scrub-.006*self.speed**2
            self.speed = max(0.,min(28.,self.speed+dt*accel))
        u = x+math.sin(self.bearing)*self.speed*dt
        w = z+math.cos(self.bearing)*self.speed*dt
        if self.lift:
            self.lift += height(x,z)-height(u,w)+dt*(self.vertical-4.905*dt)
            self.vertical -= 9.81*dt
            if self.lift<=0:
                impact = max(0.,-self.vertical+(height(u,w)-height(x,z))/dt)
                skid = abs(math.sin(heading-self.bearing))
                self.recovery = min(1.,max(0.,impact-4.)*.09+.4*skid)
                self.speed *= 1.-self.recovery*.65
                self.lift = self.vertical = 0.
                self.landings += 1
        return u,w
