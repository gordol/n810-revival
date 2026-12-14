"""One small label atlas shared by all grocery shelves and the checkout catalog."""
from functools import lru_cache
import math


@lru_cache(maxsize=1)
def products():
    from pnw.domestic import AISLES,GROCERY
    return {name:(n,price) for n,(name,price) in enumerate(item for group in GROCERY for item in AISLES[group])}


@lru_cache(maxsize=1)
def artwork():
    from PIL import Image,ImageDraw,ImageFont
    paper='#fff9e9'
    ink='#132831'
    image=Image.new('RGBA',(512,512),paper)
    draw=ImageDraw.Draw(image)
    @lru_cache(None)
    def font(size):
        for path in ('DejaVuSans-Bold.ttf','/System/Library/Fonts/Supplemental/Arial Bold.ttf','/system/fonts/Roboto-Bold.ttf'):
            try:return ImageFont.truetype(path,size)
            except OSError:pass
        return ImageFont.load_default()

    def center(x,y,text,width,height,color):
        for size in range(height,7,-1):
            face=font(size)
            a,b,c,d=draw.textbbox((0,0),text,font=face)
            if c-a<=width:break
        draw.text((round(x-(c+a)/2),round(y-(d+b)/2)),text,fill=color,font=face)

    for name,(n,price) in products().items():
        if n>=32:raise ValueError('Grocery label atlas is full')
        x,y=n%4*128,n//4*64
        color=('#135653','#984023','#1c477a','#743445','#40482a')[n%5]
        draw.rectangle((x+88,y+1,x+126,y+29),fill='#ffd15a')
        center(x+44,y+15,name.upper(),81,17,ink)
        center(x+107,y+15,f'${price}',35,21,ink)
        draw.rectangle((x,y+32,x+127,y+63),fill=color)
        draw.rectangle((x+2,y+34,x+125,y+61),outline='#edbd73',width=1)
        center(x+48,y+48,name.upper(),87,21,paper)
        # Small original package marks share the name strip's atlas row.
        # Use distinct silhouettes so the color isn't the only cue.
        cx,cy=x+110,y+48
        draw.ellipse((cx-14,cy-14,cx+14,cy+14),fill=paper)
        if name in ('Milk','Cream','Butter','Cream cheese'):
            draw.polygon([(cx-13,cy+4),(cx-4,cy-10),(cx+1,cy-3),(cx+6,cy-8),(cx+13,cy+4)],fill='#32609c')
            draw.polygon([(cx-7,cy-5),(cx-4,cy-10),(cx,cy-4),(cx-4,cy-6)],fill='#bfeeff')
            draw.arc((cx-12,cy-1,cx+12,cy+10),0,180,fill='#568435',width=4)
        elif name=='Cereal':
            draw.chord((cx-12,cy-9,cx+12,cy+10),0,180,fill='#27679a')
            for i in range(5):
                a=cx-10+i*4
                b=cy-6+i%2*2
                draw.ellipse((a,b,a+5,b+5),fill='#eea13c',outline='#995012')
        elif name=='Coffee':
            draw.ellipse((cx-7,cy-11,cx+7,cy+11),fill='#6f3617')
            draw.line(((cx+3,cy-10),(cx-1,cy),(cx+2,cy+10)),fill=paper,width=2)
        else:
            draw.line((cx,cy-8,cx,cy+11),fill='#886422',width=2)
            for offset in (-8,-3,2):
                for sign in (-1,1):
                    draw.polygon([(cx,cy+offset+6),(cx+7*sign,cy+offset+2),(cx+7*sign,cy+offset-2),(cx,cy+offset+3)],fill='#d08821')

    return image.tobytes()


def tag(panel,name,u,d,h,side=0,*,package=False,width=.44,mark=False):
    """Face the shopper on either side of a shelf, or toward the entry."""
    n,_=products()[name]
    x,y=n%4*128,n//4*64+32*package
    uv=(x+2,y+2,x+(93 if package else 126),y+29)
    if mark:uv=(x+95,y+1,x+125,y+31)
    def vertex(t,height):
        return u+(0 if side else t),height,d+side*t
    half=width/2
    top=h+width*(1. if mark else .265 if package else .215)
    panel((vertex(-half,h),vertex(half,h),vertex(half,top),vertex(-half,top)),uv,.350)


def item(group,level,section):
    from pnw.domestic import AISLES,GROCERY
    goods=AISLES[GROCERY[group]]
    return goods[(level*2+section)%len(goods)][0]


def cooler(room,u):
    bays=int(room.width)
    span=(2*room.width-.32)/bays
    return max(0,min(bays-1,int((u+room.width-.16)/span)))


def cooler_item(bay,level):
    return ('Milk','Cream','Cheddar','Butter','Cream cheese','Eggs')[(bay+level)%6]


ENDS=(('Lemon','Apple','Tomato'),('Cream','Milk','Milk'))


DISPLAY=('Greens','Lemon','Apple')


def focus(room,camera):
    """Intersect the walking camera ray with the item and price rail in reach."""
    from pnw.shop_floor import rows
    x,z,yaw,pitch=camera
    u,d=room.local(x,z)
    du=-room.nz*math.sin(yaw)+room.nx*math.cos(yaw)
    dd=-room.nx*math.sin(yaw)-room.nz*math.cos(yaw)
    if room.form=='grocery' and room.width>=4.6 and abs(du)>.35:
        distance=(math.copysign(room.width-.92,du)-u)/du
        if 0<distance<1.28 and .6<1.275-distance*math.tan(pitch)<1.4:
            n=round((d+distance*dd-3.65)/.93)
            if 0<=n<len(DISPLAY) and abs(d+distance*dd-3.65-n*.93)<.465:
                name=DISPLAY[n]
                return name,products()[name][1]
    if dd>.35:
        distance=(room.depth-.75-d)/dd
        if 0<distance<1.4:
            h=1.275-distance*math.tan(pitch)
            if .26<h<2.06:
                name=cooler_item(cooler(room,u+distance*du),min(3,int((h-.26)/.43)))
                return name,products()[name][1]
    for mid,a,b in rows(room):
        if dd>.35:
            distance=(a-.32-d)/dd
            if 0<distance<1.75 and abs(u+distance*du-mid)<.36:
                h=1.275-distance*math.tan(pitch)
                if .2<h<1.36:
                    name=ENDS[int(mid>0)][min(2,int((h-.2)/.38))]
                    return name,products()[name][1]
        if abs(du)<.35:continue
        side=1 if u>mid else -1
        distance=(mid+side*.37-u)/du
        at=d+distance*dd
        if not (0<distance<2 and a<=at<=b):continue
        h=1.275-distance*math.tan(pitch)
        if not .07<=h<1.56:continue
        group=(0 if mid<0 else 2)+int(side*mid>0)
        name=item(group,max(0,min(3,int((h-.08)/.355))),int(at>(a+b)/2))
        return name,products()[name][1]


@lru_cache(maxsize=1)
def carried_mesh(carrier,names):
    """Pack the shelf models in carrier space, with one separate pass for prints."""
    from array import array
    from pnw.shop_floor import fixtures,stock
    # Slots fit inside the rims. Fill from the far side toward the handle.
    columns,spacing,depth,base,scale={
        'Cart':(3,.14,.154,.57,.49),
        'Basket':(2,.124,.12,.615,.42),
        'Hands':(2,.37,0.,.88,.73),
    }[carrier]
    rows={'Cart':4,'Basket':3,'Hands':1}[carrier]
    solids,prints=array('f'),array('f')

    def panel(corners,color,material=0.):
        if material==.350:
            l,t,r,b=color
            for (u,h,d),(s,v) in zip(corners,((l,b),(r,b),(r,t),(l,t))):
                prints.extend((x+scale*d,base+scale*h,z-scale*u,1.,1.,1.,s/512,v/512))
        else:
            # The moving carrier uses the actor pass. Bake a soft overhead
            # key and rim into its vertex colors so curved stock stays legible.
            a,b,_,_=corners
            du,dd=b[0]-a[0],b[2]-a[2]
            top=all(pt[1]==a[1] for pt in corners)
            light=1. if top else .74+.17*abs(dd)/max(.001,math.hypot(du,dd))
            for u,h,d in corners:
                shade=light*min(1.,.69+2.5*h)
                solids.extend((x+scale*d,base+scale*h,z-scale*u,
                               color[0]*shade,color[1]*shade,color[2]*shade,0.,0.))

    box,_=fixtures(panel)
    for i,name in enumerate(names):
        x=(i%columns-(columns-1)/2)*spacing
        z=((rows-1)/2-i//columns)*depth
        if name in products():stock(panel,box,name,0.,0.,0.,1)
        else:box(0.,0.,0.,.2,.23,.26,(.68,.49,.27))
    return (solids+prints).tobytes(),len(solids)//8
