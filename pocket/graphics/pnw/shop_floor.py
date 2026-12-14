"""Fitted sales floors. Fixtures, shelf selection and staff share local metres."""
import math
from pnw.market_life import shopper
from pnw.market_visit import lettering

INK=(.10,.16,.17)
CREAM=(.92,.88,.76)
STEEL=(.59,.63,.61)
OAK=(.54,.32,.16)
WHITE=(.98,.98,.93)
APPLE=(.75,.11,.055)
GREEN=(.32,.56,.14)
AMBER=(.95,.60,.09)
BLUE=(.13,.41,.65)


def lanes(room):
    """Positions of staffed belts and self-service kiosks near the exit."""
    side=1 if shopper(room.name,1)&1 else -1
    yield 2.10*side,False
    if room.form=='grocery' and room.width>=5.4:
        yield 4.35*side,False
        for u in (2.12,3.82):yield -side*u,True


def registers(room,hour):
    for i,(u,kiosk) in enumerate(lanes(room)):
        yield u,kiosk,kiosk or i==0 or 9<=hour<20


def register_at(room,x,z,hour):
    if not room.sales_floor:return
    for i,(u,kiosk,opened) in enumerate(registers(room,hour)):
        if math.dist((x,z),room.point(u,1.52))<=1.28:
            if not opened:return 'Lane closed'
            return 'Self checkout' if kiosk else f'Checkout {i+1}'


def employees(room,hour,ground,worker):
    for i,(u,kiosk,opened) in enumerate(registers(room,hour)):
        x,z=room.point(u,1.55)
        yield 76,x,room.floor(ground,x,z)+2.18,z,math.degrees(math.atan2(room.nx,room.nz)),int(opened),0
        if kiosk or not opened:continue
        a,b=room.point(u,2.26)
        identity=worker[6] if worker and i==0 else shopper(room.name,i+31)
        yield 0,a,room.floor(ground,a,b)+.03,b,math.degrees(math.atan2(room.nx,room.nz)),12.5,identity


def rows(room):
    grocery=room.form=='grocery'
    start=4.1 if grocery else 3.52
    for side in (-1,1):
        yield side*1.62,start,room.depth-1.68
        if grocery and room.width>=6.2:yield side*4.46,start+.55,room.depth-1.68


def department(room,x,z):
    u,d=room.local(x,z)
    for center,a,b in rows(room):
        if a-.34<=d<=b+.34 and abs(u-center)<1.25:
            return (0 if center<0 else 2)+int(abs(u)>abs(center))


def clearance(room,x,z):
    u,d=room.local(x,z)
    for center,a,b in rows(room):
        if a-.28<d<b+.28 and abs(u-center)<.66:
            if min(d-a+.28,b+.28-d)<.66-abs(u-center):d=a-.28 if d<(a+b)/2 else b+.28
            else:u=center+math.copysign(.66,u-center)
    for center,kiosk in lanes(room):
        radius=.73 if kiosk else 1.08
        if .88<d<2.13 and abs(u-center)<radius:
            if min(d-.88,2.13-d)<radius-abs(u-center):d=.88 if d<1.5 else 2.13
            else:u=center+math.copysign(radius,u-center)
    return room.point(u,d)


def fixtures(panel):
    def box(u,d,b,w,length,height,color,material=0.):
        ring=((u-w/2,d-length/2),(u+w/2,d-length/2),(u+w/2,d+length/2),(u-w/2,d+length/2))
        top=[(a,b+height,c) for a,c in ring]
        for i,(a,c) in enumerate(ring):
            x,z=ring[i-1]
            panel(((x,b,z),(a,b,c),top[i],top[i-1]),color,material)
        panel(top,color,material)
    def label(text,u,d,h,w,size,tone=WHITE):
        lettering(text,u-w/2,h,d,size,lambda quad,c:panel(quad,c,.247),tone,board_width=w)
    return box,label


def merchandise(panel,box,u,d,y,kind,color):
    """Cross-sections for fruit, loaves, drinks and tins. Only the active shop draws stock."""
    if kind=='carton':
        box(u,d,y,.17,.21,.27,color)
        for s in (-1,1):
            panel(((u+s*.085,y+.27,d-.105),(u+s*.085,y+.27,d+.105),
                   (u,y+.34,d+.105),(u,y+.34,d-.105)),WHITE)
        return
    profiles={'fruit':((0,.05),(.075,.105),(.154,.079),(.18,.008)),
              'loaf':((0,.08),(.08,.094),(.13,.067),(.16,0)),
              'tin':((0,.077),(.16,.077),(.161,0)),
              'bottle':((0,.068),(.17,.068),(.23,.031),(.29,.031),(.29,0))}
    profile=profiles[kind]
    for i in range(6):
        def edge(j,p):
            h,r=p
            return u+r*math.cos(j*math.pi/3),y+h,d+r*math.sin(j*math.pi/3)*(1.55 if kind=='loaf' else 1)
        for n,(a,b) in enumerate(zip(profile,profile[1:])):
            tint=STEEL if kind=='tin' and n else CREAM if kind=='bottle' and n==2 else color
            panel((edge(i,a),edge(i+1,a),edge(i+1,b),edge(i,b)),tint)


def render(room,panel):
    box,label=fixtures(panel)
    w,depth=room.width,room.depth
    grocery=room.form=='grocery'
    accent=(.06,.29,.23) if grocery else (.55,.18,.09)
    # Suspended continuous light runs, ceiling joints and warm timber trim.
    for i in range(-2,3):
        u=i*w*.39
        box(u,depth/2,3.17,.24,depth-.9,.075,WHITE,.247)
        box(u+.23,depth/2,3.26,.018,depth,.02,STEEL)
    for d in range(1,int(depth),2):box(0,d,3.26,2*w,.025,.02,STEEL)
    for i,(u,kiosk) in enumerate(lanes(room)):
        belt=.82 if kiosk else 1.54
        box(u,1.52,.03,belt,.68,.83,accent)
        box(u,1.52,.13,belt+.015,.69,.54,OAK)
        box(u,1.52,.86,belt+.08,.76,.09,STEEL)
        box(u,1.52,.95,belt-.09,.59,.025,INK)
        x=u if kiosk else u+.40
        box(x,1.5,.98,.08,.10,.33,INK)
        box(x,1.46,1.17,.47,.105,.34,INK)
        box(x,1.40,1.20,.40,.02,.27,(.16,.46,.51),.247)
        for j in range(3):box(x-.04,1.38,1.25+.063*j,.20+.025*j,.01,.022,WHITE,.247)
        box(x-.24,1.22,.97,.15,.2,.125,INK)
        box(x-.24,1.20,1.098,.12,.11,.01,(.26,.76,.52),.247)
        box(u,1.55,2.67,.02,.02,.61,STEEL)
        box(u,1.55,2.22,1.45,.10,.46,accent)
        label('SELF' if kiosk else f'0{i+1}',u,1.485,2.32,1.24,.24)
    # Rear coolers and bakery shelves, separated by uprights and lit headers.
    bays=int(w)
    for j in range(bays):
        span=(2*w-.32)/bays
        u=-w+.16+span*(j+.5)
        box(u,depth-.22,.04,span-.04,.4,2.28,INK)
        box(u,depth-.44,.24,span-.15,.06,1.91,(.26,.36,.38))
        box(u,depth-.5,2.07,span-.14,.09,.06,WHITE,.247)
        for k in range(4):
            h=.33+.43*k
            box(u,depth-.56,h,span-.12,.35,.045,STEEL)
            for n in range(5):
                x=u+(n-2)*.295
                box(x,depth-.54,h+.05,.24,.19,.28,(BLUE,CREAM,GREEN,APPLE)[(j+k+n//3)%4])
                box(x,depth-.645,h+.17,.235,.024,.08,CREAM)
        box(u+span*.38,depth-.73,.95,.047,.06,.52,STEEL)
    box(0,depth-.38,2.35,2*w,.35,.79,accent)
    label('DAIRY' if grocery else 'COLD',0,depth-.57,2.59,3.2,.32)
    for u,a,b in rows(room):
        length=b-a
        box(u,(a+b)/2,.08,.085,length,1.44,INK)
        for d in (a,b):box(u,d,.05,.72,.06,1.49,OAK)
        box(u,a,1.52,.75,.08,.4,accent)
        number=(1 if u<0 else 2)+(2 if abs(u)>3 else 0)
        label(f'{number:02}',u,a-.048,1.60,.62,.23)
        # Merchandise on the end caps faces the entry.
        for k in range(3):
            y=.27+k*.38
            box(u,a-.17,y,.71,.29,.043,STEEL)
            for j in (-1,0,1):
                product=('fruit' if grocery else 'tin') if u<0 else 'bottle'
                merchandise(panel,box,u+j*.215,a-.16,y+.05,product,(APPLE,AMBER,GREEN,BLUE)[(k+number)%4])
        for level in range(5):
            h=.14+level*.355
            box(u,(a+b)/2,h,.72,length,.042,STEEL)
            if level==4:break
            for side in (-1,1):
                inner=side*u<0
                kind=('fruit','tin','fruit','tin') if u<0 else ('bottle','carton','tin','bottle')
                if not inner:kind=('loaf','tin','loaf','carton') if u>0 else ('tin','bottle','tin','bottle')
                for j in range(min(7,int(length/.31))):
                    d=a+.22+.31*j
                    color=(APPLE,AMBER,GREEN,APPLE)[(level+j//3)%4] if kind[level]=='fruit' else (
                        (.81,.49,.21) if kind[level]=='loaf' else (BLUE,CREAM,APPLE,AMBER,GREEN)[(j//2+level)%5])
                    merchandise(panel,box,u+side*.21,d,h+.045,kind[level],color)
                if length>2.5:
                    x=u+side*.19
                    for j in range(int((length-2.4)/.34)):
                        d=a+2.4+j*.34
                        box(x,d,h+.04,.24,.3,.26,(BLUE,CREAM,GREEN,APPLE)[(j//3+level)%4])
                        box(x+.13*side,d,h+.14,.025,.26,.06,CREAM)
                for j in range(math.ceil(length)):
                    box(u+side*.366,a+j+.12,h-.009,.015,.16,.055,CREAM)
    # Perimeter fixtures leave a continuous path to the coolers.
    if w>=4.6:
        for sign in (-1,1):
            box(sign*(w-.08),depth/2,2.35,.18,depth-.2,.64,accent)
            for n in range(3):
                u=sign*(w-.49)
                d=3.65+n*.93
                box(u,d,.03,.84,.91,.87,OAK)
                box(u,d,.9,.94,.93,.08,STEEL)
                if grocery:
                    for k in range(3):
                        for j in range(3):
                            merchandise(panel,box,u+.23*(k-1),d+.24*(j-1),.98,'fruit',(GREEN,AMBER,APPLE)[n])
                else:
                    box(u,d,.98,.48,.74,.67,INK)
                    box(u-sign*.25,d,1.37,.08,.66,.2,(APPLE,BLUE,AMBER)[n])
                    for j in (-1,1):
                        box(u-sign*.28,d+j*.17,1.24,.12,.06,.14,STEEL)
                        merchandise(panel,box,u-sign*.33,d+j*.17,.99,'tin',CREAM)
    # Entrance mat, kept inside the open door.
    box(0,.64,.028,1.96,1.16,.01,(.15,.20,.20))


def visits(view,room,age,ground):
    """Link a shopping party to a nearby parked car when the front walk is clear."""
    from pnw.foot_traffic import OUTDOOR_WALKER
    spaces=customers(view,room)
    if not spaces:
        yield room.customer(age,ground)
        return
    _,slot,car=spaces[0]
    u,d=room.local(car.x,car.z)
    # Walk around the end of the vehicle and along the sidewalk.
    start=(u,d+2.85)
    path=[start,(u,-1.45),(0.,-1.45),(0.,3.15),(-.72,4.05)]
    lengths=[math.dist(a,b) for a,b in zip(path,path[1:])]
    total=sum(lengths)
    number=shopper(room.name,slot[1]*31+slot[2])
    for index in range(1+int(number%3==0)):
        clock=(age+number%31-index*.85)%(2*total+21)
        returning=clock>total+15
        at=max(0.,2*total+15-clock) if returning else min(clock,total)
        for a,b,length in zip(path,path[1:],lengths):
            if at>length+.0001:
                at-=length
                continue
            dx,dz=b[0]-a[0],b[1]-a[1]
            t=min(1.,at/max(.01,length))
            x,z=room.point(a[0]+dx*t+index*.69,a[1]+dz*t)
            angle=math.atan2(-room.nz*dx-room.nx*dz,room.nx*dx-room.nz*dz)
            if returning:angle+=math.pi
            phase=clock*10%12 if clock<total or total+15<clock<2*total+15 else 12.5
            yield 0,x,room.floor(ground,x,z),z,math.degrees(angle),phase,(number+2*index)&32767|OUTDOOR_WALKER
            break


def customers(view,room):
    spaces=[]
    for car in getattr(view,'parked_cars',()):
        slot=getattr(car,'garage_slot',None)
        if not slot or slot[0]!='surface' or getattr(car,'parked_at',None) is not None:continue
        u,d=room.local(car.x,car.z)
        if not (-26<d<-5 and abs(u)<room.width+6):continue
        if getattr(view.neighborhood,'parking',{}).get(slot,(None,)*4)[-1] not in ('stall','lot'):continue
        spaces.append((math.hypot(u,d),slot,car))
    return sorted(spaces,key=lambda item:item[:2])
