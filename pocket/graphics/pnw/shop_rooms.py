"""Small street-facing rooms, fitted to the mapped footprint at the shop door."""
from dataclasses import dataclass,field
import math


@dataclass(frozen=True)
class Room:
    name: str
    kind: str
    x: float
    z: float
    nx: float
    nz: float
    width: float
    edge: tuple
    along: float
    cuisine: str = ''
    brand: str = ''
    lounge: float|None = field(default=None,compare=False)

    pumps: tuple = ()
    delivery: tuple|None = None
    form: str = ''
    depth: float = 4.2
    level: float|None = field(default=None,compare=False)
    category: str = field(default="",compare=False)

    hours: str = field(default="",compare=False)
    interior: tuple = field(default=(),compare=False)

    @property
    def vertical_access(self):
        return any(k in ('steps','elevator') for k,_ in self.interior)

    @property
    def sales_floor(self):
        return self.form in ('corner','grocery') and self.depth>=7

    def local(self,x,z):
        dx,dz=x-self.x,z-self.z
        return -self.nz*dx+self.nx*dz,-self.nx*dx-self.nz*dz

    def kiosks_online(self,view):
        from pnw import block_power
        return not (block_power.dark(view,self.x,self.z) or block_power.offline(view,self.x,self.z))

    def register(self,view):
        from pnw.shop_floor import register_at
        from pnw.neighbors import hour
        if self.sales_floor and view.camera:
            lane=register_at(self,*view.camera[:2],hour(view))
            if lane=='Self checkout' and not self.kiosks_online(view):return 'Lane closed'
            return lane

    def constrain(self,x,z):
        # Leave standing clearance at the window, walls and bench.
        dx,dz=x-self.x,z-self.z
        u=-self.nz*dx+self.nx*dz
        v=-self.nx*dx-self.nz*dz
        return self.point(max(.38-self.width,min(self.width-.38,u)),max(.48,min(self.depth-1.1,v)))

    def locker(self):
        if self.kind not in ('market','fuel','travel_center') or self.width<2.1:return
        # A fixed subset of fitted stores offers local pickup.
        if self.kind=='travel_center' or (round(self.x*10)*31+round(self.z*10)*71)%3==0:
            return self.point(.65-self.width,1.80)

    def has_aisles(self):
        return self.width>=3.05 and self.kind in ('market','fuel','travel_center','pet','hardware')

    def shelf(self,x,z):
        # Walk up to the inner or outer face of either numbered gondola.
        if not self.has_aisles() or self.kind=='pet':return
        if self.sales_floor:
            from pnw.shop_floor import department
            return department(self,x,z)
        locker=self.locker()
        if locker and math.dist((x,z),locker)<.56:return
        dx,dz=x-self.x,z-self.z
        u=-self.nz*dx+self.nx*dz
        d=-self.nx*dx-self.nz*dz
        if .56<=abs(u)<=2.52 and 1.03<=d<=2.78:
            return (0 if u<0 else 2)+int(abs(u)>1.52)

    @property
    def service_bay(self):
        return self.form=='bay'

    @property
    def front_desk(self):
        # Two side passages connect the till to the workbench and tables.
        return (not self.form and self.width>=3. and self.kind in
                ('cinema','dmv','gallery','museum','retail','clothing','cafe','restaurant','bakery'))

    def aisle_clearance(self,x,z):
        from pnw import workrooms
        if self.front_desk or workrooms.fitted(self):return workrooms.layout.clearance(self,*self.local(x,z))
        if self.form=='mall':
            from pnw.mall import clearance
            return clearance(self,x,z)
        if self.service_bay:
            from pnw.repair_bay import clearance
            return clearance(self,*self.local(x,z))
        if self.sales_floor:
            from pnw.shop_floor import clearance
            return clearance(self,x,z)
        if not self.has_aisles():return x,z
        dx,dz=x-self.x,z-self.z
        u=-self.nz*dx+self.nx*dz
        d=-self.nx*dx-self.nz*dz
        if .95<d<2.86 and .96<abs(u)<2.08:
            step,edge=min((abs(delta),pos) for pos,delta in ((.96,.96-abs(u)),(2.08,2.08-abs(u))))
            if min(d-.95,2.86-d)<step:return self.point(u,.95 if d<1.9 else 2.86)
            return self.point(math.copysign(edge,u),d)
        return x,z

    def gallery(self):
        return self.lounge is not None and self.width>=3.85

    def upper_move(self,x,z,previous,drop):
        if not self.gallery():return *self.constrain(x,z),0.
        # The rear 1.5 m is a stairwell. Access only at the landing on
        # the right upstairs, or the left downstairs. Keep the rail solid.
        dx,dz=x-self.x,z-self.z
        u=max(.38-self.width,min(self.width-.38,-self.nz*dx+self.nx*dz))
        d=max(.48,min(3.86,-self.nx*dx-self.nz*dz))
        was_back=previous and -(previous[0]-self.x)*self.nx-(previous[1]-self.z)*self.nz>=2.6
        if was_back:
            if abs(u)<2.8:d=max(d,2.75)
        elif d>=2.36 and (u<2.8 if drop==0 else u>-2.8):d=2.36
        if d>=2.6:drop=max(0,min(20,math.floor((2.8-u)/.28)))*.18
        return *self.point(u,d),drop

    def render_lounge(self,face):
        w=self.width
        def panel(corners,color,material=0.):
            def local(u,h,d):
                x,z=self.point(u,d)
                return x,self.lounge+h,z
            a,b,c,d=(local(*p) for p in corners)
            face((a,b,c,a,c,d),color,material)
        def across(l,r,y,h,d,tone,mat=0.):
            panel(((l,y,d),(r,y,d),(r,h,d),(l,h,d)),tone,mat)
        def flat(l,r,b,t,h,tone,mat=0.):
            panel(((l,h,b),(r,h,b),(r,h,t),(l,h,t)),tone,mat)
        bronze=(.21,.16,.12)
        stone=(.63,.59,.52)
        for side in (-w,w):
            panel(((side,0,0),(side,0,4.2),(side,3.6,4.2),(side,3.6,0)),stone)
        gallery=self.gallery()
        for j in range(9 if gallery else 14):
            flat(-w,w,.3*j,.3*j+.3,0,(.48+(j%3)*.03,.32,.20))
        if gallery:
            for side in (-w,w):
                panel(((side,-3.6,0),(side,-3.6,4.2),(side,0,4.2),(side,0,0)),stone)
            flat(-w,w,0,4.2,-3.6,(.29,.36,.34))
            flat(2.8,w,2.7,4.2,0,stone)
            flat(-w,-2.8,2.7,4.2,0,stone)
            across(-w,w,-3.6,0,4.2,bronze)
            across(-w,w,-3.6,-2.82,0,stone)
            across(-w,w,-.45,0,0,bronze)
            for u in (-w+.05,-w*.55,0,w*.55,w-.05):
                across(u-.05,u+.05,-2.83,-.43,0,bronze)
            # Treads, risers, edge nosings, sloped handrail and upper balustrade.
            for j in range(20):
                a=-2.8+j*.28
                h=-3.6+(j+1)*.18
                flat(a,a+.28,2.7,4.2,h,stone)
                flat(a,a+.04,2.7,4.2,h+.008,(.96,.76,.38))
                panel(((a,h-.18,2.7),(a,h-.18,4.2),(a,h,4.2),(a,h,2.7)),bronze)
                if j%2==0:
                    across(a,a+.036,h,h+.94,2.71,bronze)
                    across(a,a+.036,0,1.,2.61,bronze)
            panel(((-2.8,-2.56,2.72),(-2.8,-2.48,2.72),(2.8,1.12,2.72),(2.8,1.04,2.72)),bronze)
            across(-w,2.8,.94,1.02,2.61,bronze)
            across(-2.8,w,-3.6,-2.69,2.6,(.31,.23,.17))
            for j in range(5):
                a=-2.45+1.08*j
                across(a,a+.81,-2.6,-1.51,2.61,bronze)
                across(a+.06,a+.75,-2.54,-1.57,2.60,(.16,.29+j*.046,.32))
                across(a+.06,a+.75,-2.54,-2.12+.05*(j%3),2.58,(.39,.55,.45))
                across(a+.1,a+.7,-2.79,-2.71,2.57,(.94,.85,.63))
            flat(-w+.22,w-.22,1.4,1.55,-.05,(.95,.8,.51),.293)
        flat(-w,w,0,4.2,3.55,(.84,.82,.73))
        flat(-w+.25,w-.25,1.7,1.85,3.54,(1.,.83,.54),.293)
        across(-w,w,0,3.6,4.2,bronze)
        if gallery:
            side=-w+.04
            for bottom in (0,-3.6):
                panel(((side,bottom,.74),(side,bottom,2.28),(side,bottom+2.54,2.28),(side,bottom+2.54,.74)),(.48,.46,.41))
                panel(((side+.01,bottom,1.49),(side+.01,bottom,1.53),(side+.01,bottom+2.54,1.53),(side+.01,bottom+2.54,1.49)),bronze)
        else:
            across(-.72,.72,0,2.54,4.18,(.48,.46,.41))
            across(-.032,.032,0,2.54,4.16,bronze)
            across(-.2,.2,2.65,2.79,4.16,(1.,.71,.34),.293)
            for a,b in ((-w,-.88),(.88,w)):
                across(a,b,0,.46,3.5,bronze)
                flat(a,b,3.5,4.2,.46,(.17,.35,.32))
                across(a,b,.46,.91,4.1,(.14,.29,.26))
        across(-w,w,0,.63,0,stone)
        flat(-w,w,0,.21,.63,bronze)
        across(-w,w,3.,3.6,0,bronze)
        for u in (-w+.05,-w*.55,w*.55,w-.05):
            across(u-.05,u+.05,.62,3.,0,bronze)

    def point(self,side,depth):
        return self.x-self.nz*side-self.nx*depth,self.z+self.nx*side-self.nz*depth

    def contains(self,x,z):
        dx,dz=x-self.x,z-self.z
        return (abs(-self.nz*dx+self.nx*dz)<=self.width and
                -.25<=-self.nx*dx-self.nz*dz<=self.depth+.15)

    def fits(self,outline,depth=4.2):
        # Reject a room crossed by any other wall, including concave notches.
        for a,b in zip(outline,outline[1:]+outline[:1]):
            if (a,b)==self.edge:continue
            local=[]
            for x,z in (a,b):
                dx,dz=x-self.x,z-self.z
                local.append((-self.nz*dx+self.nx*dz,-self.nx*dx-self.nz*dz))
            lo,hi=0.,1.
            for axis,l,r in ((0,-self.width,self.width),(1,.02,depth)):
                start,end=local[0][axis],local[1][axis]
                if abs(end-start)<1e-8:
                    if not l<start<r:lo,hi=1.,0.
                else:
                    u,v=sorted(((l-start)/(end-start),(r-start)/(end-start)))
                    lo,hi=max(lo,u),min(hi,v)
            if lo<hi:return False
        return True

    def floor(self,ground,x,z):
        depth=-(x-self.x)*self.nx-(z-self.z)*self.nz
        mix=min(1.,max(0.,depth))
        if self.level is not None:
            # Ramp over the entrance mat. The fixture floor stays level.
            return ground(x,z)*(1-mix)+self.level*mix
        return ground(x,z)*(1-mix)+ground(self.x,self.z)*mix

    def lamp(self,ground):
        x,z=self.point(0.,2.1)
        return x,self.floor(ground,x,z)+3.18,z,3.18

    def render(self,ground,face,*,sign=True):
        w=self.width
        def panel(corners,color,material=0.):
            pts=[]
            for side,h,depth in corners:
                x,z=self.point(side,depth)
                pts.append((x,self.floor(ground,x,z)+h,z))
            a,b,c,d=pts
            if material==.350:
                # Reuse the vertex color channels for atlas UV coordinates.
                l,t,r,bottom=color
                for point,u,v in ((a,l,bottom),(b,r,bottom),(c,r,t),(a,l,bottom),(c,r,t),(d,l,t)):
                    face((point,),(u/512,v/512,0.),material)
            else:face((a,b,c,a,c,d),color,material)
        def wall(l,r,b,t,d,color):
            panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),color)
        if self.service_bay:
            from pnw.repair_bay import render
            render(self,panel)
            return
        seed=round(self.x)*31+round(self.z)*71
        plaster=((.75,.71,.61),(.61,.68,.64),(.72,.64,.55),(.64,.68,.71))[seed%4]
        # Use the home shader's metric texture coordinates, keeping the
        # floor a single quad even at the widest shopfronts.
        style=6 if self.kind in ('library','office','gallery','bar','retail') else 4+seed%2
        if self.level is not None:style=12
        for lo,hi in (((0,1.),(1.,self.depth)) if self.level is not None else ((0,self.depth),)):
            strip=((-w,lo),(w,lo),(w,hi),(-w,hi))
            for i in (0,1,2,0,2,3):
                u,d=strip[i]
                x,z=self.point(u,d)
                face(((x,self.floor(ground,x,z)+.025,z),),(.5+u*.1,.5+d*.1,style/16),.299)
        corners=((-w,0),(w,0),(w,self.depth),(-w,self.depth))
        panel(tuple((u,3.28,d) for u,d in corners),(.80,.79,.71))
        panel(((-.55,3.18,1.94),(.55,3.18,1.94),(.55,3.18,2.26),(-.55,3.18,2.26)),(1.,.92,.72),.247)
        wall(-w,w,0,3.28,self.depth,plaster)
        if self.locker():
            from pnw.postal import lockers
            def bank(corners,tone):
                panel([(.20-w-d,h,1.80+u) for u,h,d in corners],tone)
            lockers(bank,5)
        for s in (-1,1):
            panel(((s*w,0,0),(s*w,0,self.depth),(s*w,3.28,self.depth),(s*w,3.28,0)),plaster)
            l,r=sorted((s*.80,s*w))
            wall(l,r,-.15,.86,0,(.46,.45,.41))
            wall(l,l+.055,.86,2.55,0,(.26,.29,.27))
            wall(r-.055,r,.86,2.55,0,(.26,.29,.27))
        from pnw.storefronts import fascia
        wall(-w,w,2.55,3.28,0,fascia(self.kind,self.brand or self.name))
        from pnw.market_visit import lettering
        if sign:lettering(self.name.upper()[:32],-w+.12,2.71,-.03,.37,panel,(.97,.95,.82),board_width=2*w-.24)
        if self.form=='mall':
            from pnw.mall import render
            render(self,panel)
            return
        if self.form=='hospital':
            from pnw.emergency_room import render
            render(self,panel)
            return
        if self.sales_floor:
            from pnw.shop_floor import render
            render(self,panel)
            return
        from pnw import workrooms
        if workrooms.fitted(self):
            from pnw.workroom_art import render
            render(self,panel)
            return
        oak=(.48,.30,.19)
        slate=(.13,.24,.28)
        wood=self.kind in ('cafe','restaurant','bakery','bar','library','retail','clothing')
        wall(-w+.15,w-.15,0,1.05,3.48,oak if wood else slate)
        if wood:
            for i in range(int((2*w-.36)/.15)):
                a=-w+.19+.15*i
                wall(a,a+.028,.06,1.03,3.47,(.31,.18,.11))
        wall(-w+.15,w-.15,.89,1.04,3.46,(.79,.64,.37) if wood else (.61,.66,.66))
        for side in (-1,1):
            u=side*(w-.7)
            if not wood:continue
            wall(u-.015,u+.015,2.66,3.28,2.97,slate)
            # Scalloped enamel pendant with a luminous diffuser.
            for j in range(10):
                def rim(k,y,r):
                    angle=k*math.tau/10
                    return u+r*math.sin(angle),y,2.97+r*math.cos(angle)
                panel((rim(j,2.7,.065),rim(j+1,2.7,.065),rim(j+1,2.46,.25),rim(j,2.46,.25)),slate)
                panel((rim(j,2.46,.25),rim(j+1,2.46,.25),rim(j+1,2.4,.06),rim(j,2.4,.06)),
                      (1.,.83,.49),.293)
        panel(((-w+.15,1.05,3.48),(w-.15,1.05,3.48),(w-.15,1.05,4.16),(-w+.15,1.05,4.16)),(.65,.64,.58))
        if self.front_desk:
            from pnw.workroom_art import reception
            reception(self,panel)
        if self.kind in ('restaurant','cafe','bakery','clothing','retail'):
            from pnw.shop_floor import fixtures
            box,_=fixtures(panel)
            if not self.front_desk:
                box(0,3.68,1.05,.38,.27,.09,slate)
                box(0,3.71,1.14,.31,.08,.21,slate)
                wall(-.13,.13,1.17,1.33,3.66,(.52,.77,.68))
        if self.kind in ('office','farm','factory'):
            from pnw.shop_floor import fixtures
            box,_=fixtures(panel)
            box(0,3.81,1.05,.54,.41,.28,slate)
            box(0,3.81,1.33,.56,.43,.04,(.69,.73,.76))
            box(0,3.60,1.13,.44,.05,.09,(.09,.12,.14))
            box(0,3.55,1.14,.31,.18,.02,(.89,.88,.85))
            wall(-w,w,1.06,3.24,4.17,(.22,.29,.30))
            for i in range(int(w*4)):
                a=-w+i*.5
                wall(a,a+.04,1.06,3.24,4.15,(.52,.34,.22))
            lettering({'farm':'HARVEST','factory':'PRODUCTION'}.get(self.kind,'RECEPTION'),-w+.24,2.42,4.09,.36,panel,(.98,.86,.62),board_width=2*w-.48)
            for s in (-1,1):
                x=s*w*.44
                wall(x-.11,x+.11,1.06,1.38,3.8,(.39,.43,.41))
                wall(x-.54,x+.54,1.21,1.87,3.75,(.10,.14,.15))
                wall(x-.49,x+.49,1.26,1.82,3.73,(.26,.42,.49))
                for i in range(4):
                    wall(x-.38,x+.32-.12*i,1.66-.08*i,1.69-.08*i,3.72,(.82,.87,.80))
        elif self.kind=='climbing':
            from pnw.bouldering import COLS,holds
            wall(-w,w,1.06,3.23,4.15,(.18,.26,.28))
            for j,row in enumerate(holds(round(self.x+self.z))):
                for i in row:
                    u=w*((2*i+1)/COLS-1)
                    y=1.27+j*.29
                    tone=((.95,.54,.14),(.27,.77,.59),(.86,.33,.24))[(i+j)%3]
                    panel(((u-.1,y,4.14),(u+.095,y-.04,4.14),(u+.07,y+.08,4.),(u-.05,y+.085,4.)),tone)
                    panel(((u-.05,y+.085,4.),(u+.07,y+.08,4.),(u+.08,y+.14,4.14),(u-.09,y+.13,4.14)),tone)
        elif self.kind=='arcade':
            wall(-w,w,1.1,3.2,4.17,(.08,.12,.23))
            lettering('HOOPS',-w+.24,2.65,4.12,.38,panel,(.31,.93,.79),board_width=2*w-.48)
            for i in range(-1,2):
                x=i*w*.61
                wall(x-.49,x+.49,1.1,2.47,4.04,(.11,.34,.39))
                wall(x-.4,x+.4,1.36,2.24,4.,(.07,.12,.19))
                for j in range(3):
                    u=x+(j-1)*.22
                    wall(u-.06,u+.06,1.61,1.79+.1*(j%2),3.95,(.96,.61,.17))
        elif self.kind in ('dmv','driver','garage','dealer'):
            accent=fascia(self.kind,self.name)
            wall(-w,w,1.12,3.2,4.18,accent)
            text={'dmv':'VEHICLE LICENSING','driver':'DRIVER SERVICES','garage':'SERVICE BAYS','dealer':'SHOWROOM'}[self.kind]
            lettering(text,-w+.14,2.61,4.15,.36,panel,(.96,.92,.82),board_width=2*w-.28)
            if self.kind in ('dmv','driver'):
                for i in range(3):
                    x=w*(i-1)*.61
                    wall(x-.38,x+.38,1.65,2.4,4.11,(.84,.85,.81))
                    for j in range(4):
                        wall(x-.29,x+.22,1.79+j*.13,1.82+j*.13,4.09,accent)
                for side in (-1,1):
                    x=side*(w-.42)
                    for d in (1.25,2.08):
                        panel(((x-.30,.45,d),(x+.30,.45,d),(x+.30,.45,d+.48),(x-.30,.45,d+.48)),accent)
                        wall(x-.3,x+.3,.44,.95,d+.48,accent)
                        wall(x-.07,x+.07,0,.44,d+.24,(.32,.34,.36))
            else:
                for i in range(3):
                    x=w*(i-1)*.61
                    l,r=x-w*.26,x+w*.26
                    wall(l,r,1.28,2.34,4.12,(.14,.16,.18))
                    if self.kind=='garage':
                        for j in range(5):wall(l+.03,r-.03,1.36+.19*j,1.50+.19*j,4.10,(.53,.57,.58))
                    else:
                        wall(l+.03,r-.03,1.32,2.28,4.10,(.75,.80,.79))
                        color=((.45,.48,.52),(.12,.3,.21),(.65,.07,.06))[i]
                        wall(l+.1,r-.1,1.65,1.86,4.08,color)
                        wall(x-.19,x+.19,1.86,1.98,4.08,(.13,.21,.24))
                        for offset in (-.18,.18):wall(x+offset-.07,x+offset+.07,1.59,1.73,4.06,(.10,.11,.12))
            wall(-.33,.33,1.05,1.52,3.58,(.12,.14,.17))
            wall(-.28,.28,1.13,1.47,3.56,(.24,.57,.64))
        elif self.kind=='bank':
            # Recessed steel vault, wheel spokes, hinges and teller terminals.
            wall(-1.08,1.08,1.06,3.02,4.17,(.18,.21,.24))
            for radius,d,tone in ((.92,4.13,(.61,.65,.66)),(.81,4.11,(.31,.37,.40)),
                                  (.69,4.09,(.47,.53,.55)),(.28,4.04,(.15,.18,.20))):
                for i in range(24):
                    a,b=i*math.tau/24,(i+1)*math.tau/24
                    hub=(0,2.03,d)
                    panel((hub,(radius*math.cos(a),2.03+radius*math.sin(a),d),
                           (radius*math.cos(b),2.03+radius*math.sin(b),d),hub),tone)
            for i in range(6):
                a=i*math.tau/6
                panel(tuple((r*math.cos(a)-s*math.sin(a),2.03+r*math.sin(a)+s*math.cos(a),4.01)
                            for r,s in ((0,-.03),(.41,-.03),(.41,.03),(0,.03))),(.87,.74,.46))
            for y in (1.5,2.36):wall(.79,1.02,y,y+.2,4.05,(.70,.72,.72))
            for s in (-1,1):
                x=s*(w-.44)
                wall(x-.18,x+.18,1.06,1.45,3.54,(.13,.19,.23))
                wall(x-.14,x+.14,1.15,1.38,3.53,(.42,.69,.67))
        elif self.kind in ('laundry','cleaners'):
            for i in range(max(1,int(2*w)-1)):
                center=-w+1+i
                for k in range(8):
                    a,b=k*math.tau/8,(k+1)*math.tau/8
                    hub=(center,.53,3.46)
                    panel((hub,(center+.31*math.cos(a),.53+.31*math.sin(a),3.46),
                           (center+.31*math.cos(b),.53+.31*math.sin(b),3.46),hub),(.14,.23,.28))
        elif self.kind in ('restaurant','cafe','bakery','bar','brewery'):
            wall(-w+.3,w-.3,1.55,2.65,4.16,(.13,.20,.16))
            from pnw.shop_counter import menu_for
            for i,(meal,price) in enumerate(menu_for(self)):
                lettering(f'{meal.upper()}  {price}',-w+.45,2.28-.33*i,4.14,.18,panel,(.93,.89,.72),board_width=2*w-.9)
            if self.kind in ('restaurant','cafe','bakery'):
                for side,name in ((-1,'PREP'),(1,'PICKUP')):
                    mid=side*(w-.67)
                    lettering(name,mid-.42,1.21,4.13,.15,panel,slate,board_width=.84)
                    box(mid,3.73,1.05,.82,.39,.036,slate)
                    for j in (-1,0,1):
                        box(mid+.20*j,3.74,1.09,.14,.15,.14 if side<0 else .055,(.87,.82,.67))
            for side in (-1,1):
                mid=side*(w-.62)
                panel(((mid-.40,.76,1.5),(mid+.40,.76,1.5),(mid+.40,.76,2.15),(mid-.40,.76,2.15)),(.52,.35,.22))
                wall(mid-.10,mid+.10,0,.76,1.82,(.28,.28,.27))
        elif self.kind=='clothing':
            palette=((.63,.16,.12),(.13,.35,.44),(.91,.74,.46),(.29,.37,.21))
            for s in (-1,1):
                mid=s*(w-.65)
                box(mid,3.96,2.37,1.15,.045,.045,slate)
                for j in range(3):
                    u=mid+(j-1)*.34
                    color=palette[(j+seed+s)%4]
                    wall(u-.012,u+.012,2.23,2.39,3.94,slate)
                    for sign in (-1,1):
                        panel(((u,2.29,3.91),(u+.21*sign,2.13,3.91),
                               (u+.16*sign,2.06,3.91),(u,2.19,3.91)),color)
                    wall(u-.126,u+.126,1.77,2.23,3.90,color)
                    wall(u-.06,u+.06,2.20,2.25,3.89,plaster)
                    for k in range(3):box(u,3.77,1.05+k*.053,.30,.35,.05,palette[(k+j)%4])
        elif self.kind=='library':
            colors=((.32,.42,.34),(.51,.30,.23),(.27,.36,.49),(.67,.54,.35))
            for row in range(3):
                h=1.16+row*.5
                wall(-w+.22,w-.22,h,h+.07,3.97,(.41,.31,.22))
                for i in range(int((2*w-.54)/.18)):
                    left=-w+.27+i*.18
                    wall(left,left+.15,h+.07,h+.35+.03*(i%3),4.03,colors[(i+row)%4])
        elif self.kind=='school':
            from pnw.shop_floor import fixtures
            box,_=fixtures(panel)
            for side in (-1,0,1):
                mid=side*(w-.67)
                box(mid,3.79,1.05,.75,.42,.105,slate)
                for i in range(5):
                    box(mid+.14*(i-2),3.79,1.155,.115,.37,.044,(.64,.67,.66))
                box(mid-.31,3.96,1.20,.105,.09,.1,(.81,.40,.12))
            wall(-w+.30,w-.30,1.38,2.52,4.14,(.20,.32,.29))
            wall(-w+.26,w-.26,1.32,1.38,4.10,(.60,.59,.52))
            for side in (-1,1):
                mid=side*(w-.63)
                panel(((mid-.42,.72,1.7),(mid+.42,.72,1.7),(mid+.42,.72,2.26),(mid-.42,.72,2.26)),(.57,.43,.29))
                for offset in (-.34,.34):wall(mid+offset-.03,mid+offset+.03,0,.72,2.03,(.33,.34,.32))
        elif self.kind in ('post_office','warehouse'):
            wall(-w,w,1.06,3.23,4.18,(.13,.23,.36))
            wall(-w,w,2.41,2.47,4.14,(.74,.23,.16))
            lettering('PARCELS',-w+.12,2.60,4.12,.32,panel,(.97,.93,.83),board_width=2*w-.24)
            # Scale, customer display and packing tape.
            from pnw.shop_floor import fixtures
            box,_=fixtures(panel)
            box(.785,3.77,1.05,.89,.46,.19,(.29,.33,.37))
            box(.785,3.77,1.24,.95,.50,.05,(.70,.72,.71))
            wall(.54,.91,1.11,1.21,3.53,(.29,.70,.59))
            for i in range(3):
                a=-.2+i*.13
                wall(a,a+.11,1.06,1.18,3.59,(.83,.64,.33))
            for row in range(3):
                for i in range(int((2*w-.6)/.45)):
                    left=-w+.3+i*.45
                    wall(left,left+.41,1.22+row*.36,1.54+row*.36,4.12,(.56,.58,.57))
                    wall(left+.26,left+.31,1.36+row*.36,1.39+row*.36,4.10,(.21,.23,.22))
            if self.kind=='warehouse':
                # Powered roller bed with a scanner arch and status display.
                for i in range(-7,8):
                    x=i*.12
                    wall(x,x+.11,1.05,1.23,3.44,(.51,.57,.59) if i%2 else (.35,.43,.46))
                for x in (-.90,.90):wall(x-.055,x+.055,1.06,1.96,3.43,(.96,.57,.13))
                wall(-.96,.96,1.90,2.04,3.42,(.96,.57,.13))
                wall(-.35,.35,1.81,1.91,3.41,(.13,.18,.21))
                wall(w-1.1,w-.23,1.18,1.78,3.49,(.06,.12,.16))
                for i in range(3):
                    wall(w-.98,w-.45+i*.045,1.31+i*.12,1.35+i*.12,3.48,(.34,.76,.64))
        elif self.kind in ('gallery','museum','cinema'):
            for i in range(1 if self.kind=='cinema' else 3):
                mid=0 if self.kind=='cinema' else (i-1)*w*.61
                half=w*.72 if self.kind=='cinema' else w*.22
                wall(mid-half,mid+half,1.24,2.73,4.16,(.23,.21,.19))
                wall(mid-half+.06,mid+half-.06,1.30,2.67,4.13,(.80,.78,.72))
                if self.kind!='cinema':
                    wall(mid-half*.56,mid+half*.54,1.54,2.46,4.10,((.47,.24,.19),(.26,.41,.38),(.48,.38,.19))[i])
            if self.kind=='cinema':
                for row in range(2):
                    d=1.45+row*.90
                    for side in (-1,1):
                        mid=side*(w-.6)
                        wall(mid-.36,mid+.36,.34,.94,d,(.49,.16,.18))
                        panel(((mid-.36,.39,d),(mid+.36,.39,d),(mid+.36,.39,d+.5),(mid-.36,.39,d+.5)),(.42,.13,.15))
            elif self.kind=='museum' and not self.front_desk:
                wall(-.48,.48,0,.96,2.35,(.56,.54,.48))
                wall(-.25,.25,.96,1.68,2.48,(.57,.39,.23))
        elif self.kind in ('pet','shelter','market','outdoor','hardware','retail','health','garden','fuel','travel_center'):
            colors=((.66,.25,.17),(.85,.68,.25),(.36,.49,.28),(.38,.49,.56),(.72,.55,.37))
            def carton(l,r,b,t,d,color):
                wall(l,r,b,t,d,color)
                panel(((l,t,d),(r,t,d),(r,t,d+.18),(l,t,d+.18)),tuple(min(1.,v*1.15) for v in color))
                panel(((r,b,d),(r,b,d+.18),(r,t,d+.18),(r,t,d)),tuple(v*.76 for v in color))
                wall(l+.03,r-.03,b+.06,b+.10,d-.002,(.9,.85,.71))
            for h in (1.45,1.96,2.47):
                wall(-w+.24,w-.24,h,h+.09,4.00,(.45,.32,.23))
                count=max(1,int((2*w-.7)/.34))
                for i in range(count):
                    l=-w+.30+i*.34
                    carton(l,l+.25,h+.09,h+.28+.045*(i%3),3.94,colors[(i//3+round(h*4))%len(colors)])
            if self.kind=='hardware':
                from pnw.decor import COLORS
                for i,color in enumerate(COLORS):
                    l=(i-2)*.32
                    wall(l-.15,l+.15,2.66,3.14,3.87,color)
                for sign,text in ((-1,'PAINT'),(1,'TILE')):
                    if w>=3.05:lettering(text,sign*1.66-.42,2.73,3.84,.19,panel,(1.,.9,.61),board_width=.84)
            if self.has_aisles():
                for sign in (-1,1):
                    u=1.52*sign
                    wall(u-.27,u+.27,.04,1.44,1.23,(.23,.35,.34))
                    wall(u-.27,u+.27,.04,1.44,2.58,(.23,.35,.34))
                    wall(u-.27,u+.27,1.46,1.8,1.23,(.12,.27,.26))
                    lettering('01' if sign<0 else '02',u-.21,1.52,1.21,.21,panel,(1.,.9,.61),board_width=.42)
                    for level in range(5):
                        h=.13+.32*level
                        panel(((u-.27,h,1.22),(u+.27,h,1.22),(u+.27,h,2.59),(u-.27,h,2.59)),(.65,.63,.56))
                        for side in (-1,1):
                            a=u+.265*side
                            panel(((a,h,1.22),(a,h,2.59),(a,h-.045,2.59),(a,h-.045,1.22)),(.82,.78,.67))
                            if level==4:continue
                            for j in range(6):
                                d=1.25+j*.22
                                t=h+.21+.03*((level+j)%3)
                                color=colors[(j//2+level+sign)%5]
                                if self.kind=='hardware' and sign<0:
                                    # Swatch-matched paint tins inside, paper rolls outside.
                                    radius=.09 if side>0 else .071
                                    c=u+.15*side
                                    color=COLORS[(j+level)%len(COLORS)] if side>0 else colors[level]
                                    for k in range(8):
                                        def rim(i,y,r=radius):
                                            return c+r*math.cos(i*math.pi/4),y,d+.10+r*math.sin(i*math.pi/4)
                                        panel((rim(k,h),rim(k+1,h),rim(k+1,t),rim(k,t)),color)
                                        panel((rim(k,t),rim(k+1,t),rim(k+1,t,.02),rim(k,t,.02)),(.89,.83,.73))
                                    continue
                                if self.kind=='hardware' and side<0:
                                    for layer in range(4):
                                        y=h+.052*layer
                                        panel(((a,y,d),(a,y,d+.20),(a,y+.046,d+.20),(a,y+.046,d)),color)
                                    continue
                                panel(((a,h,d),(a,h,d+.19),(a,t,d+.19),(a,t,d)),color)
                                panel(((a,t,d),(a,t,d+.19),(u,t,d+.19),(u,t,d)),color)
                                b=a+.003*side
                                panel(((b,h+.09,d),(b,h+.09,d+.19),(b,h+.13,d+.19),(b,h+.13,d)),(.95,.86,.62))
            if self.kind in ('market','fuel','travel_center'):
                # Register, checkout belt and a lit refrigerated case against
                # the side wall, clear of the central entry and customer path.
                wall(-w+.21,-.58,1.06,1.12,3.46,(.17,.21,.20))
                wall(.58,1.16,1.06,1.46,3.51,(.12,.15,.15))
                wall(.64,1.10,1.16,1.38,3.50,(.42,.69,.67))
                if w>=2.1:
                    for i in range(3):
                        d=1.+.72*i
                        def side(y,h,a,b,color):
                            panel(((w-.28,y,a),(w-.28,y,b),(w-.28,h,b),(w-.28,h,a)),color)
                        side(.12,2.12,d,d+.69,(.13,.23,.27))
                        for j in range(4):
                            y=.27+.41*j
                            panel(((w-.30,y,d+.06),(w-.30,y,d+.62),
                                   (w-.30,y+.26,d+.62),(w-.30,y+.26,d+.06)),colors[(i+j)%5])
            if self.kind=='market':
                for i in range(max(1,int((2*w-.7)/.55))):
                    l=-w+.30+i*.55
                    carton(l,l+.45,1.05,1.21,3.52,colors[(i//2)%len(colors)])

    def walker(self,age,ground,outside=False):
        from pnw.market_life import stroll
        index=int(outside)
        if not outside:
            from pnw.work_shifts import worker
            from pnw.market_life import shopper
            pose=worker(self,age,ground,shopper(self.name,index))
            if pose:return pose
        radius=.42+.08*index
        length=2*max(.16,min(1.25,self.width-.65)-radius)
        offset=(round(self.x)+round(self.z))%97
        depth,side,turn,phase,identity=stroll(self.name,index,age+offset,length)
        if self.has_aisles() and not outside:side=max(-.87,min(.87,side))
        x,z=self.point(side,depth+(-1.65 if outside else 2.45))
        yaw=math.degrees(math.atan2(-self.nz,self.nx)-turn)
        return (0,x,ground(x,z),z,yaw,phase,identity)

    def customer(self,age,ground):
        """One continuous visit through the centre of the open doorway."""
        from pnw.foot_traffic import OUTDOOR_WALKER
        from pnw.market_life import shopper
        identity=shopper(self.name,round(self.x)+round(self.z))|OUTDOOR_WALKER
        # Arrive along the frontage, turn through the open door, wait at
        # the counter and leave along the same protected strip of pavement.
        reach=min(2.8,self.width-.4)
        # Visitors use the public side wall, leaving the cart, scale and
        # dispatch stations accessible even during a long service pause.
        from pnw.workrooms import fitted
        side=(1 if self.kind=='library' else -1) if fitted(self) else 0
        length=reach+(2.42+self.width-.68 if side else 4.)
        if self.front_desk:length=reach+2.18
        if self.sales_floor:length+=1.55
        service=14+identity%13
        clock=(age+identity%71)%(2*length+service+8)
        leaving=clock>=length+service
        elapsed=clock-length-service if leaving else clock
        at=max(0.,length-elapsed) if leaving else min(length,elapsed)
        x,z=self.point(min(0.,at-reach),-1.25+max(0.,at-reach))
        angle=math.atan2(-self.nz,self.nx)-math.pi*.5*max(0.,min(1.,at-reach+.5))
        if side and at>reach+2.42:
            along=at-reach-2.42
            x,z=self.point(side*along,1.17)
            angle+=side*math.pi*.5*min(1.,along/.4)
        if leaving:angle+=math.pi
        turn=(8 if leaving else service)+length-elapsed
        angle+=math.pi*max(0.,1.-turn/1.2)
        pose=elapsed*10%12 if elapsed<length else 12.5
        return (0,x,self.floor(ground,x,z),z,math.degrees(angle),pose,identity)
