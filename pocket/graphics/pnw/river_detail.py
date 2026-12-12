"""Quality selection and the canopy height map, in scene metres."""
import math
import os


class RiverQuality:
    def __init__(self):
        mode=os.environ.get('POCKET_RIVER_QUALITY','auto').lower()
        self.auto=mode not in ('high','low')
        self.high=mode!='low'
        if self.auto:
            try:
                ram=os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")
                if 0<ram<3*1024**3:self.high=False
            except (OSError,ValueError,AttributeError):pass
        self.slow=0
        self.overloaded=0
        self.last=None
        self.pressure=0
        self.resolution_step=0 if self.high else 2
        self.can_restore=self.high

    def limit_memory(self):
        self.can_restore=self.high=False
        self.resolution_step=2

    def render_step(self,lighting):
        if lighting=='High':return 0
        if lighting=='Low':return 2
        if not self.high:return max(2,self.resolution_step)
        return self.resolution_step

    def frame(self,now,driving=False):
        # Aim for 30 Hz on the move. Preserve hysteresis through single tile loads.
        slow,over,under=(.055,.040,.028) if driving else (.075,.062,.041)
        # The idle walk requests 20 Hz. Ignore suspension and scene preparation.
        # Leave time for the 20 Hz idle animation. Lower the world resolution
        # before losing effects, and require sustained headroom to step back up.
        if self.auto and self.last is not None:
            dt=now-self.last
            # Driving alternates busy and light frames while streaming. Pay
            # back one slow sample per good frame, reset after suspension.
            moving=driving and 0<dt<1.5
            if self.high:
                self.slow=self.slow+1 if slow<dt<1.5 else max(0,self.slow-1) if moving else 0
                if self.slow>=24:
                    self.high=False
                    self.slow=0
            self.overloaded=max(0,min(24,self.overloaded+(1 if dt>.065 else -1))) if moving else 0
            if self.resolution_step==3 and (not driving or dt<.032):
                self.pressure=min(0,self.pressure)-1
                if self.pressure<=-60:
                    self.resolution_step=2
                    self.pressure=0
            elif over < dt < 1.5:
                self.pressure=max(0,self.pressure)+1
                if self.pressure>=8:
                    if self.resolution_step<2:self.resolution_step+=1
                    elif self.overloaded>=24:self.resolution_step=3
                    self.pressure=0
            elif moving and self.pressure>0:
                self.pressure-=1
            elif self.can_restore and 0 < dt < under:
                self.pressure=min(0,self.pressure)-1
                if self.pressure<=-60:
                    if not self.high:self.high=True
                    else:self.resolution_step=max(0,self.resolution_step-1)
                    self.pressure=0
            else:self.pressure=0
        self.last=now


def shade_tree(mask,x,z,height,texel=1):
    """Store the tallest conifer crown in each texel (3 units/m, up to 85 m)."""
    width=math.isqrt(len(mask))
    x=x/texel+width/2
    z=z/texel+width/2
    radius=max(.8,height*.23/texel)
    for j in range(max(0,int(z-radius)),min(width,math.ceil(z+radius))):
        for i in range(max(0,int(x-radius)),min(width,math.ceil(x+radius))):
            r=math.hypot(i+.5-x,j+.5-z)/radius
            if r<1:
                k=j*width+i
                mask[k]=max(mask[k],min(255,round(3*height*(1.-.72*r))))
