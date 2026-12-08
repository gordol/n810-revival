"""Free-roaming winter travel on the current terrain, in metres and seconds."""
import math


class WinterGear:
    choices = ('Snowshoes', 'Skis', 'Sled')

    def __init__(self, kind):
        self.kind = kind
        self.speed = 0.
        self.braked = True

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
        if self.braked:
            self.speed = 0.
            return start
        grade = (height(x-sn,z-cs)-height(x+sn,z+cs))*.5
        gravity = 9.81*grade/math.hypot(1.,grade)
        resistance = (.45 if self.kind=='Skis' else .7) if snowy else 4.
        effort = min(2.8,max(0.,push)) if self.speed<3. else 0.
        self.speed = max(0.,min(26.,self.speed+dt*(gravity+effort-resistance-.006*self.speed**2)))
        return x+sn*self.speed*dt,z+cs*self.speed*dt
