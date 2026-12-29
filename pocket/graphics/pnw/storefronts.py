"""Street-level frontages for businesses inside mapped building outlines."""
from collections import defaultdict
import math

from pnw.market_visit import lettering


BRANCH_DEPTHS={'library':(13.,11.,9.),'post_office':(11.,9.),'bank':(9.,7.)}

# Structure-only hints for unmapped tenants. A surveyed business wins.
LOBBIES={
    'commercial':('office','Business centre',''),'office':('office','Business centre',''),
    'mall':('retail','Shopping centre','mall'),
    'retail':('retail','Local goods',''),'supermarket':('market','Supermarket','grocery'),
    'warehouse':('warehouse','Parcel depot',''),'factory':('factory','Factory office',''),
    'farm':('farm','Farm office',''),'school':('school','School',''),
    'college':('school','College',''),'university':('school','University',''),
    'hospital':('health','Hospital','hospital'),'hotel':('lodging','Hotel',''),
    'library':('library','Library',''),
}


def style(category):
    key,_,value=category.partition('=')
    if category=='leisure=amusement_arcade':return 'arcade'
    if key=='motor':return value
    if category=='sport=climbing':return 'climbing'
    if category in ('shop=outdoor','shop=camping'):return 'outdoor'
    if category=='shop=pet':return 'pet'
    if category=='amenity=animal_shelter':return 'shelter'
    if category=='shop=furniture':return 'hardware'
    if category=='shop=car':return 'dealer'
    if category=='amenity=fuel':return 'fuel'
    if category=='amenity=post_depot':return 'warehouse'
    if category=='highway=services':return 'travel_center'
    if category in ('shop=farm','amenity=marketplace'):return 'market'
    if key=='healthcare':return 'health'
    if key=='office' or category in ('telecom=exchange','telecom=central_office','power=plant'):return 'office'
    if key in ('telecom','industrial','building','building:use') and value in ('data_center','data_centre','datacenter','datacentre'):return 'office'
    if key=='amenity':
        if value in ('school','university','college','kindergarten','prep_school'):return 'school'
        if value in ('library','post_office','fire_station','police'):return value
    if category=='amenity=place_of_worship':return 'worship'
    if category=='craft=brewery':return 'brewery'
    if key=='shop':
        if value in ('hardware','doityourself','paint'):return 'hardware'
        if value in ('clothes','fashion','boutique'):return 'clothing'
        if value=='laundry':return 'laundry'
        if value=='dry_cleaning':return 'cleaners'
        if value in ('garden_centre','florist'):return 'garden'
    for kind,values in (('restaurant',('restaurant','fast_food')),('bakery',('bakery','pastry')),
                        ('bar',('bar','pub')),('gallery',('gallery','art')),('museum',('museum',)),
                        ('cinema',('cinema','theatre'))):
        if value in values:return kind
    if value in ('coffee_shop','cafe'):
        return 'cafe'
    if value in ('grocery','supermarket','convenience','greengrocer','grocery_store'):
        return 'market'
    if value in ('pharmacy','chemist','clinic','doctors','dentist','hospital'):
        return 'health'
    if value in ('hotel','motel','hostel'):return 'lodging'
    if value in ('car_repair','tyres','car_parts'):return 'garage'
    if value in ('bank','credit_union'):return 'bank'
    if key=='shop' and value not in ('vacant','no'):return 'retail'
    return ''


class Frontages:
    def __init__(self,occupied=None,path=None):
        self.path=path
        self.entrances=[]
        self.aprons=[]
        self.lamps=[]
        self.cells=defaultdict(list)
        self.occupied=occupied

    def accessible(self,x,z,nx,nz):
        return not self.occupied or not any(self.occupied(x+nx*d,z+nz*d) for d in (.45,1.5))

    def add(self,x,z,name,category,cuisine='',brand='',hours=''):
        kind=style(category)
        if not kind:return
        # Service and shelving behavior stays shared. Keep the survey subtype
        # separately so a corner shop doesn't acquire a supermarket entrance.
        subtype=category.partition('=')[2]
        form={'mall':'mall','supermarket':'grocery','grocery_store':'grocery','grocery':'grocery',
              'convenience':'corner','garden_centre':'garden','florist':'flowers',
              'fuel':'corner','services':'corner','hospital':'hospital'}.get(subtype,'')
        tenants=self.cells[math.floor(x/64),math.floor(z/64)]
        for i,(u,v,label,*_) in enumerate(tenants):
            if label==name and math.hypot(u-x,v-z)<2:
                if category.startswith('motor=') and tenants[i][3]!=kind:tenants[i]=(x,z,name,kind,cuisine,brand,form,category,hours)
                return
        tenants.append((x,z,name,kind,cuisine,brand,form,category,hours))

    def draw(self,points,ground,face,detail,doors=None,active=None,airborne=False,use=None,height=0,indoor=(),origin=(0,0),*,doors_only=False):
        walls=list(zip(points,points[1:]+points[:1]))
        xs,zs=zip(*points)
        direction=1 if sum(a*d-c*b for (a,b),(c,d) in walls)>0 else -1
        tenants=defaultdict(set)
        interior=tuple((k,level) for k,level,_,_ in indoor) if doors is not None else ()
        # Use ground-floor boundaries behind this entrance. Ignore remote
        # rooms in the same building and never enlarge beyond the outer shell.
        def room_depth(room):
            limit=math.inf
            for kind,level,ring,_ in indoor:
                if kind not in ('room','corridor') or '0' not in level.split(';'):continue
                local=[room.local(origin[0]+dx/10,origin[1]+dz/10) for dx,dz in ring]
                for (a,b),(c,d) in zip(local,local[1:]+local[:1]):
                    if (a>0)==(c>0):continue
                    crossing=b-a*(d-b)/(c-a)
                    if crossing>=.5:limit=min(limit,crossing)
            return limit
        for i in range(math.floor(min(xs)/64),math.floor(max(xs)/64)+1):
            for j in range(math.floor(min(zs)/64),math.floor(max(zs)/64)+1):
                for x,z,name,kind,cuisine,brand,form,category,hours in self.cells.get((i,j),()):
                    if not sum((a[1]>z)!=(b[1]>z) and x<a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1])
                               for a,b in walls)%2:continue
                    choices=[]
                    for a,b in walls:
                        length=math.dist(a,b)
                        if length<3:continue
                        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                        t=max(0.,min(length,(x-a[0])*dx+(z-a[1])*dz))
                        choices.append((math.hypot(x-a[0]-t*dx,z-a[1]-t*dz),a,b,t))
                    # Survey nodes can also lie on a side wall.
                    mapped=[]
                    if form=='grocery' and use=='retail':
                        for u,v in self.entrances:
                            for _,a,b,_ in choices:
                                length=math.dist(a,b)
                                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                                t=(u-a[0])*dx+(v-a[1])*dz
                                if 2<=t<=length-2 and abs((u-a[0])*dz-(v-a[1])*dx)<.35:
                                    if self.accessible(u,v,direction*dz,-direction*dx):
                                        mapped.append((a,b,t))
                                    break
                    if mapped:
                        accepted=[]
                        for a,b,t in sorted(mapped):
                            f=t/math.dist(a,b)
                            door=(a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]))
                            if any(math.dist(door,other)<10 for other in accepted):continue
                            tenants[a,b].add((t,name,kind,cuisine,brand,form,True,category,hours))
                            accepted.append(door)
                            if len(accepted)==3:break
                        continue
                    for _,a,b,t in sorted(choices):
                        length=math.dist(a,b)
                        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                        margin=min(4.8,length*.46)
                        center=max(margin,min(t,length-margin))
                        if self.accessible(a[0]+dx*center,a[1]+dz*center,direction*dz,-direction*dx):
                            tenants[a,b].add((t,name,kind,cuisine,brand,form,False,category,hours))
                            break
        # Only infer a public lobby when the survey has no named tenant.
        if not tenants and doors is not None and use in LOBBIES:
            from pnw.shop_rooms import Room
            kind,name,form=LOBBIES[use]
            for a,b in sorted(walls,key=lambda edge:-math.dist(*edge)):
                length=math.dist(a,b)
                if length<(10 if use=='warehouse' else 6):break
                nx,nz=direction*(b[1]-a[1])/length,direction*(a[0]-b[0])/length
                x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
                if not self.accessible(x,z,nx,nz):continue
                probe=Room(name,kind,x,z,nx,nz,min(4.8,length*.46),(a,b),length/2)
                if probe.fits(points):
                    tenants[a,b].add((length/2,name,kind,'','',form,False,'',''))
                    break
        specialized=False
        for (a,b),shops in tenants.items():
            length=math.dist(a,b)
            dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
            # Screen-right as seen from the street.
            ux,uz=direction*dx,direction*dz
            nx,nz=direction*dz,-direction*dx
            rows=sorted(shops)
            if len(rows)==1 and length>=34 and rows[0][5]=='grocery' and not rows[0][6]:
                # A wide, otherwise unmarked frontage has two customer bays.
                pair=[(length*f,*rows[0][1:]) for f in (.26,.74)]
                if all(self.accessible(a[0]+dx*t,a[1]+dz*t,nx,nz) for t,*_ in pair):rows=pair
            for index,(t,name,kind,cuisine,brand,form,mapped,category,hours) in enumerate(rows):
                span=length/len(rows)
                width=min(7.2 if form=='mall' or kind in ('market','hardware') else 4.8,span*.46)
                if mapped:
                    width=min(width,t-.1,length-t-.1,*(abs(t-other[0])*.48 for other in rows if other[0]!=t))
                else:t=max(span*index+width,min(t,span*(index+1)-width))
                if width<1.35:continue
                x,z=a[0]+dx*t,a[1]+dz*t
                door_level=ground(x,z)
                def panel(vertices,color,material=0.):
                    pts=[]
                    for offset,h,depth in vertices:
                        u,v=x+ux*offset,z+uz*offset
                        pts.append((u+nx*depth,door_level+h,v+nz*depth))
                    face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),color,material)
                special=form and form not in ('hospital','mall') and width>=2.1
                opened=False
                if doors is not None and width>=1.65 and kind!='worship' and self.accessible(x,z,nx,nz):
                    from pnw.shop_rooms import Room
                    room=Room(name,kind,x,z,nx,nz,width,(a,b),t,cuisine,brand,category=category,hours=hours,
                              interior=interior)
                    if kind=='garage' and category!='shop=car_parts' and width>=4.6:form='bay'
                    depths=BRANCH_DEPTHS.get(kind,()) if not form else ()
                    if form in ('grocery','hospital','mall'):depths=(11.,9.,7.)
                    elif form=='bay':depths=(8.,)
                    elif form=='corner':depths=(8.,7.)
                    if depths and width>=3.65:
                        from dataclasses import replace
                        limit=room_depth(room)
                        for depth in depths:
                            if depth<=limit+.1 and room.fits(points,depth):
                                # A single level slab above the highest terrain sample.
                                level=max(ground(*room.point(width*i/4,depth*j/6))
                                          for i in range(-4,5) for j in range(7))+.12
                                room=replace(room,form=form,depth=depth,level=level)
                                break
                    if room.fits(points):
                        doors.append(room)
                        if room==active:
                            room.render(ground,face,sign=not special)
                            if not special:continue
                            opened=True
                if doors_only:continue
                if special:
                    from pnw.retail import storefront,approach
                    specialized=True
                    storefront(form,name,brand,width,panel,detail and not airborne,opened,
                               height if use=='retail' and height<=8 else 0)
                    depth=1.7 if form=='grocery' else .74
                    for i in (-1,0,1):
                        u=i*width*.64
                        self.lamps.append((x-nz*u+nx*depth,door_level+2.42,z+nx*u+nz*depth,-2.52))
                    if not airborne and self.path and use in ('retail',None,'commercial','yes'):
                        half=min(length/2,42.) if form=='grocery' else min(t,length-t,12.)
                        center=((a[0]+b[0])/2,(a[1]+b[1])/2) if form=='grocery' else (x,z)
                        plan=(center,(nx,nz),half,60 if form=='grocery' else 18)
                        if plan not in self.aprons:self.aprons.append(plan)
                    if detail and not airborne and self.path:
                        approach(x,z,nx,nz,width,ground,face,self.path)
                    continue
                shopfront(kind,name,width,panel,detail,airborne,brand)
        return specialized


# Authored fascia and canopy paint. Sign lettering comes from the mapped name.
CHAIN_COLORS={
    'starbucks':(.0,.32,.21),"mcdonald's":(.68,.09,.08),'subway':(.0,.39,.24),
    'walgreens':(.64,.11,.15),'whole foods':(.07,.32,.20),'chase bank':(.06,.29,.52),
    'shell':(.98,.72,.04),'chevron':(.05,.29,.53),'76':(.91,.28,.06),
    'marathon':(.08,.23,.52),'bp':(.17,.48,.17),'sunoco':(.09,.24,.52),
    'exxon':(.74,.09,.12),'mobil':(.09,.25,.52),'arco':(.09,.29,.59),
    'circle k':(.73,.12,.11),'7-eleven':(.08,.40,.24),'pilot':(.68,.10,.09),
    "love's":(.98,.74,.06),'flying j':(.66,.13,.08),'dollar general':(.96,.76,.12),
    'publix':(.19,.43,.21),'safeway':(.68,.09,.12),'autozone':(.87,.24,.08),
}


def fascia(kind,name):
    tones={'farm':(.24,.38,.19),'factory':(.39,.28,.17),'warehouse':(.12,.31,.34),'climbing':(.11,.33,.36),'outdoor':(.18,.32,.21),'pet':(.15,.42,.42),'shelter':(.39,.26,.15),'arcade':(.1,.22,.37),'dmv':(.06,.29,.35),'driver':(.11,.27,.41),'dealer':(.55,.11,.08),'fuel':(.19,.35,.44),'travel_center':(.62,.39,.12),'school':(.27,.34,.36),'library':(.20,.35,.37),'post_office':(.13,.23,.43),
           'fire_station':(.52,.13,.10),'police':(.12,.22,.31),'office':(.24,.30,.34),'museum':(.30,.32,.34),'gallery':(.40,.39,.36),'cinema':(.50,.14,.18),'restaurant':(.48,.24,.14),'bar':(.17,.28,.21),'bakery':(.51,.32,.18),'cafe':(.50,.16,.10),'market':(.15,.37,.20),'health':(.08,.40,.39),
           'lodging':(.18,.22,.34),'garage':(.21,.25,.28),'bank':(.24,.31,.38),
           'clothing':(.16,.22,.32),'retail':(.36,.24,.30),'hardware':(.57,.26,.09),'laundry':(.14,.35,.53),
           'worship':(.37,.29,.24),'brewery':(.42,.27,.13),'cleaners':(.27,.35,.44),'garden':(.24,.36,.17)}
    label=' '.join(name.casefold().replace("’","'").split())
    for brand,tone in CHAIN_COLORS.items():
        if label==brand or label.startswith(brand+' ') or label.startswith(brand+"'s "):return tone
    return tones[kind]


def shopfront(kind,name,w,panel,detail,airborne=False,brand=''):
    tone=fascia(kind,brand or name)
    def rect(l,b,r,t,d,color,material=0.):
        panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),color,material)
    rect(-w,.12,w,3.25,.08,(.73,.70,.63))
    # The opening stays opaque until its walkable interior is streamed.
    glass=.294 if kind in ('restaurant','cafe','bakery','bar','brewery','lodging') else .295
    rect(-w+.12,.4,w-.12,2.38,.11,(.18,.29,.32),glass)
    if airborne:
        rect(-w,2.52,w,3.25,.18,tone)
        return
    if detail and kind in ('office','library','school','post_office','bank','health','hotel','lodging','museum','gallery'):
        # A shallow cantilever with a recessed soffit, return faces and
        # paired door reveals. Keep the pedestrian opening clear.
        span=min(w-.09,2.3 if kind in ('school','library','museum') else 1.68)
        metal=tuple(.09+.4*c for c in tone)
        cap=(.65,.62,.55) if kind in ('library','museum','bank') else tone
        for side in (-1,1):
            u=span*side
            panel(((u,2.39,.12),(u,2.39,1.15),(u,2.54,1.15),(u,2.54,.12)),metal)
            mid=(span-.09)*side
            rect(mid-.075,.10,mid+.075,2.39,.22,metal)
            rect(mid-.10,.09,mid+.10,.42,.24,(.44,.43,.39))
        panel(((-span,2.54,.12),(span,2.54,.12),(span,2.54,1.15),(-span,2.54,1.15)),cap)
        panel(((-span,2.39,1.15),(span,2.39,1.15),(span,2.39,.12),(-span,2.39,.12)),metal)
        rect(-span,2.39,span,2.54,1.15,cap)
        rect(-span,2.40,span,2.43,1.165,metal)
    if kind!='garage':
        for side in (-1,1):
            l,r=(-w+.15,-.5) if side<0 else (.5,w-.15)
            rect(l,1.92,r,2.30,.125,(.30,.44,.47))
            mid=(l+r)/2
            rect(mid-.035,.4,mid+.035,2.38,.135,(.12,.17,.18))
            rect(l,.34,r,.43,.16,(.47,.48,.44))
    rect(-.46,.12,.46,2.38,.14,(.12,.19,.21))
    rect(-.37,.47,.37,2.23,.15,(.25,.38,.40),glass)
    rect(.26,.94,.30,1.3,.18,(.75,.75,.67))
    rect(-w,2.52,w,3.25,.18,tone)
    if kind in ('cafe','market','bakery','restaurant'):
        for i in range(8):
            l=-w+i*w/4;r=l+w/4
            panel(((l,2.55,.17),(r,2.55,.17),(r,2.28,.98),(l,2.28,.98)),
                  tone if i%2 else (.84,.78,.63))
        if kind=='market':
            for i,color in enumerate(((.65,.20,.10),(.43,.60,.18),(.80,.56,.13))):
                l=-w+.16+i*(w-.72)/3
                r=l+(w-.72)/3-.03
                rect(l,.42,r,.80,.24,(.47,.32,.17))
                rect(l+.02,.79,r-.02,.91,.23,color)
    elif kind in ('gallery','museum','cinema'):
        for side in (-1,1):
            mid=side*(w+.5)/2
            rect(mid-.42,.78,mid+.42,1.90,.16,(.83,.78,.66))
            rect(mid-.36,.84,mid+.36,1.84,.17,tone)
            rect(mid-.27,1.12,mid+.20,1.64,.18,(.59,.40,.22))
        if kind=='cinema':rect(-w,2.35,w,2.54,.45,(.90,.72,.42))
    elif kind=='fire_station':
        rect(-w+.12,.15,-.53,2.38,.17,(.56,.16,.13))
        for i in range(5):rect(-w+.12,.52+i*.38,-.53,.56+i*.38,.18,(.32,.21,.19))
    elif kind in ('library','school','post_office','police','office'):
        # A public notice case or tenant directory beside the entrance.
        rect(.56,.85,min(w-.10,1.34),1.72,.18,(.26,.29,.27))
        rect(.61,.90,min(w-.15,1.29),1.67,.19,(.81,.79,.70))
        for i in range(3):rect(.66,1.05+i*.19,min(w-.20,1.24),1.08+i*.19,.20,tone)
    elif kind=='worship':
        for side in (-1,1):
            mid=side*(w+.5)/2
            for i in range(3):
                left=mid-.29+i*.19
                rect(left,.72,left+.15,1.85,.17,((.36,.42,.54),(.54,.39,.29),(.33,.47,.38))[i])
    elif kind=='brewery':
        for side in (-1,1):
            mid=side*(w+.5)/2
            rect(mid-.32,.45,mid+.32,1.76,.17,(.62,.60,.52))
            rect(mid-.32,1.57,mid+.32,1.64,.18,(.30,.31,.28))
    elif kind=='hardware':
        for side in (-1,1):
            center=side*(w+.5)/2
            half=(w-.72)/2
            for i in range(4):
                bottom=.54+i*.25
                rect(center-half,bottom,center+half,bottom+.12,.21,(.65,.47,.27))
            for offset in (-.7,.7):
                post=center+offset*half
                rect(post-.025,.40,post+.025,1.55,.23,tone)
    elif kind=='laundry':
        for side in (-1,1):
            center=side*(w+.5)/2
            r=min(.33,(w-.75)*.42)
            rect(center-r-.05,.42,center+r+.05,1.38,.19,(.83,.84,.80))
            rect(center-r,1.20,center+r,1.30,.20,(.39,.46,.49))
            for i in range(8):
                a,b=i*math.tau/8,(i+1)*math.tau/8
                hub=(center,.85,.21)
                panel((hub,(center+r*math.cos(a),.85+r*math.sin(a),.21),
                       (center+r*math.cos(b),.85+r*math.sin(b),.21),hub),(.15,.25,.31))
    elif kind=='cleaners':
        rect(-w+.14,1.75,-.51,1.80,.19,(.67,.70,.68))
        for i in range(4):
            l=-w+.18+i*(w-.72)/4
            rect(l,.73,l+(w-.72)/5,1.69,.20,(.66,.72-i*.08,.63))
    elif kind=='garden':
        for side in (-1,1):
            center=side*(w+.5)/2
            rect(center-.20,.15,center+.20,.54,.34,(.58,.32,.20))
            panel(((center-.30,.54,.32),(center-.17,1.11,.32),
                   (center+.21,1.25,.32),(center+.30,.54,.32)),(.26,.48,.19))
    elif kind=='garage':
        rect(-w+.18,.1,-.58,2.40,.18,(.51,.54,.53))
        for i in range(1,9):rect(-w+.18,.27*i,-.58,.27*i+.04,.20,tone)
    elif kind=='health':
        rect(-w+.22,1.24,-w+.95,1.45,.18,(.85,.95,.88))
        rect(-w+.48,.98,-w+.69,1.72,.19,(.85,.95,.88))
    elif kind=='lodging':
        rect(-w*.60,2.36,w*.60,2.52,1.1,tone)
        for s in (-1,1):rect(s*w*.55-.05,.10,s*w*.55+.05,2.36,1.,tone)
    elif kind=='bank':
        for s in (-1,1):rect(s*w*.8-.12,.1,s*w*.8+.12,2.5,.19,(.78,.75,.69))
    if detail:
        lettering(name.upper()[:32],-w+.14,2.68,.21,.38,panel,(.98,.94,.83),board_width=2*w-.28)
