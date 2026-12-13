"""Interpretations of distinctive public structures at OSM survey locations."""
from functools import lru_cache
import math

from pnw.terrain import location

# A visit point is an outdoor viewpoint, separate from the structure centre.
VISITS={
    'olympia-capitol':('Olympia · Washington State Capitol',47.03674,-122.90487),
    'glass-museum':('Tacoma Museum of Glass',47.24534,-122.43341),
    'aquarium':('Seattle Aquarium · Ocean Pavilion',47.60767,-122.34259),
    'glasshouse':('Chihuly Garden and Glass',47.62034,-122.35002),
    'woodland-zoo':('Woodland Park Zoo · South',47.66594,-122.35050),
    'defiance-zoo':('Point Defiance Zoo & Aquarium',47.30469,-122.52132),
    'capitol-hill':('Capitol Hill · Broadway',47.61979,-122.32091),
}


@lru_cache(maxsize=1)
def sites():
    return {key:location('sound',lat,lon) for key,lat,lon in (
        ('olympia-capitol',47.03576,-122.90485),('glass-museum',47.24554,-122.43402),('aquarium',47.60811,-122.34286),
        ('woodland-zoo',47.66605,-122.35050),('defiance-zoo',47.30479,-122.52137),
        ('glasshouse',47.62062,-122.35002))}


def arrival(key,x,z):
    if key not in sites():return x,z,0.,0.
    a,b=sites()[key]
    return x,z,math.atan2(a-x,b-z),-.26 if key in ('glass-museum','olympia-capitol') else -.11


def cone(x,y,z,face):
    # The hot shop has a sloping cut at the rim and courses of metal shingles.
    def point(i,t):
        angle=i*math.tau/28
        r=15.2-10.7*t
        return x+math.cos(angle)*r,y+t*(26+4.1*math.sin(angle)),z+math.sin(angle)*r
    for i in range(28):
        shade=.56+.16*math.cos(.22*i)+.06*math.sin(.44*i)
        for j in range(9):
            a,b=point(i,j/9),point(i+1,j/9)
            c,d=point(i+1,(j+1)/9),point(i,(j+1)/9)
            v=shade-.04*((j+i)%3)
            face((a,b,c,a,c,d),(v*.93,v,v*1.04),.283)
        face((point(i,1),point(i+1,1),(x,y+25,z)),(.16,.19,.21),0.)


def entrance(x,y,z,face,text):
    from pnw.market_visit import lettering
    def panel(vertices,color):
        a,b,c,d=[(x+u,y+h,z+v) for u,h,v in vertices]
        face((a,b,c,a,c,d),color,0.)
    for u in (-4.8,4.8):
        for a,b in ((-.36,0),(.36,0),(0,.36),(0,-.36)):
            panel(((u+a-b,0,b+a),(u+a+b,0,b-a),(u+a+b,5,b-a),(u+a-b,5,b+a)),(.37,.26,.17))
    panel(((-5.4,3.4,0),(5.4,3.4,0),(5.4,5.2,0),(-5.4,5.2,0)),(.10,.24,.19))
    for sign in (-1,1):
        panel(((-5.9,5,sign),(5.9,5,sign),(5.9,5.65,0),(-5.9,5.65,0)),(.23,.29,.28))
    lettering(text,-4.55,3.92,-.09,.76,panel,(.96,.86,.59),board_width=9.1)


def draw(x,z,ground,face):
    for key,(a,b) in sites().items():
        if math.hypot(x-a,z-b)>650:continue
        y=ground(a,b)
        if key=='glass-museum':cone(a,y,b,face)
        elif key in ('glasshouse','aquarium','olympia-capitol'):continue
        else:entrance(a,y,b,face,'WOODLAND PARK ZOO' if key=='woodland-zoo' else 'POINT DEFIANCE ZOO')


def capitol(x,z,top,face):
    """Washington's legislative building, anchored to its mapped six-floor shell."""
    stone=(.77,.70,.58)
    light=(.90,.84,.72)
    bronze=(.33,.30,.23)
    def quad(a,b,c,d,color):face((a,b,c,a,c,d),color,0.)
    def course(cx,cz,base,r,high,r2,tone,n=32,flutes=False):
        for k in range(n):
            a,b=k*math.tau/n,(k+1)*math.tau/n
            def pt(angle,y,radius):return cx+radius*math.cos(angle),y,cz+radius*math.sin(angle)
            color=tone if not flutes or k%2 else tuple(c*.72 for c in tone)
            quad(pt(a,base,r),pt(b,base,r),pt(b,high,r2),pt(a,high,r2),color)
    # Stepped drum, recessed windows between columns, ribs and lantern.
    y=top-.1
    radius=20.
    for rise,r,tone,fluted in ((6,19,stone,False),(5,15,stone,False),(1,15,light,False),
                                 (14,15,(.30,.28,.25),True),(1,17,stone,False),(2,17,light,False),
                                 (1,15,bronze,False),(5,14.2,stone,True),(5,12.1,stone,True),
                                 (4,9.3,stone,True),(4,4.5,stone,True),(1,3,light,False),
                                 (3,2.6,bronze,True),(2,.8,bronze,False),(4,0,bronze,False)):
        course(x,z,y,radius,y+rise,r,tone,32,fluted)
        radius,y=r,y+rise
    for k in range(24):
        a=k*math.tau/24
        course(x+15.55*math.cos(a),z+15.55*math.sin(a),top+11,.85,top+26,.66,light,6)
    for sign in (-1,1):
        front=z+sign*37
        for k in range(8):
            cx=x+(k-3.5)*4.0
            course(cx,front,top-16.8,1.08,top-1,.88,light,8)
            course(cx,front,top-1,1.23,top,1.23,stone,8)
        for depth,base,peak,half,tone in ((.9,-2.,0.,16.4,stone),(1.,0.,.55,17.,light)):
            plane=front+depth*sign
            quad((x-half,top+base,plane),(x+half,top+base,plane),(x+half,top+peak,plane),
                 (x-half,top+peak,plane),tone)
            quad((x-half,top+peak,plane),(x+half,top+peak,plane),(x+half,top+peak,z+sign*24),
                 (x-half,top+peak,z+sign*24),tone)
        left,right=(x-17,top+.55,plane),(x+17,top+.55,plane)
        tip=(x,top+6.4,plane)
        face((left,right,tip),stone,0.)
        for end in (left,right):
            quad(end,tip,(x,top+6.4,z+sign*18),(end[0],end[1],z+sign*18),bronze)
