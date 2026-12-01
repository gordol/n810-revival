"""Bake a classic rear-engine Beetle in metres, nose toward positive Z."""
from collections import defaultdict
from math import cos, pi, sin, sqrt, tau
from pathlib import Path
from struct import pack
import zlib

parts = defaultdict(bytearray)
PAINT, GLASS, RUBBER, CHROME, HEADLIGHT, TAIL = 10, 1, 0, 15, 14, 13


def patch(surface, nu, nv, material):
    def vertex(u, v):
        p = surface(u, v)
        a, b = surface(u+.0001, v), surface(u, v+.0001)
        ax, ay, az = (x-y for x,y in zip(a,p))
        bx, by, bz = (x-y for x,y in zip(b,p))
        normal = (ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx)
        length = sqrt(sum(x*x for x in normal)) or 1
        return pack('<6f', *p, *(x/length for x in normal))
    rows = [[vertex(i/nu,j/nv) for j in range(nv+1)] for i in range(nu+1)]
    for i in range(nu):
        for j in range(nv):
            m = material((i+.5)/nu,(j+.5)/nv) if callable(material) else material
            a,b,c,d = rows[i][j],rows[i+1][j],rows[i+1][j+1],rows[i][j+1]
            parts[m].extend(a+b+c+a+c+d)


def oval(center, radii, material):
    x,y,z = center
    w,h,l = radii
    patch(lambda u,v:(x+w*cos(tau*u)*sin(pi*v),y+h*cos(pi*v),
                      z+l*sin(tau*u)*sin(pi*v)),24,12,material)


# The continuous roof sweeps down into the rear deck. Glazing follows its curvature.
def cabin(u,v):
    angle=tau*u
    height=v*pi/2
    radius=cos(height)
    # The roof crest sits aft of the windshield. A longer rear slope reaches the engine lid.
    z=cos(angle)*radius*(1.16 if cos(angle)>0 else 1.39)
    return (.70*sin(angle)*radius, .83+.71*sin(height), -.12-.14*v+z)

def glazing(u,v):
    a=min(u,1-u)
    if a<.142 and .14+.035*(a/.142)**2<v<.53-.07*(a/.142)**2:return GLASS
    if .156<a<.355 and .13<v<.50-.12*((a-.25)/.10)**2:
        if abs(a-.26)>.007 and abs(a-.19)>.004:return GLASS
    if a>.394 and .24<v<.47-.05*((.5-a)/.106)**2:return GLASS
    return PAINT

patch(cabin,112,34,glazing)
oval((0,.60,0),(.715,.44,1.96),PAINT)
oval((0,.65,1.18),(.50,.32,.80),PAINT)
oval((0,.59,-1.36),(.48,.36,.61),PAINT)
for side in (-1,1):
    oval((side*.70,.32,0),(.13,.052,.83),RUBBER)
    oval((side*.82,.32,0),(.021,.020,.80),CHROME)
    oval((side*.70,.88,-.22),(.033,.024,.085),CHROME)
    for axle in (-1.19,1.21):
        oval((side*.67,.315,axle),(.125,.315,.315),RUBBER)
        oval((side*.778,.315,axle),(.045,.206,.206),CHROME)
        # Rolled, open-bottom wheel arches wrap the tire and flare into the body.
        def fender(u,v):
            a=(u*1.16-.08)*pi
            width=sin(v*pi)
            return (side*(.50+.325*v),.31+(.354+.13*width)*sin(a),
                    axle+(.52+.14*width)*cos(a))
        patch(fender,28,10,PAINT)
    oval((side*.65,.635,1.61),(.128,.141,.092),CHROME)
    oval((side*.65,.64,1.665),(.106,.113,.052),HEADLIGHT)
    oval((side*.68,.54,-1.67),(.074,.104,.065),TAIL)
for end in (-1,1):
    patch(lambda u,v:((u-.5)*1.54,.38+.055*cos(tau*v),
                      end*(2.02-.14*(2*u-1)**2+.043*sin(tau*v))),32,10,CHROME)
    for side in (-1,1):
        oval((side*.44,.41,end*1.99),(.037,.12,.06),CHROME)
oval((0,.86,1.62),(.019,.025,.12),CHROME)
for n in range(7):
    z=-1.72+n*.044
    h=.59+.36*sqrt(1-((z+1.36)/.61)**2)
    oval((0,h,z),(.215,.012,.011),RUBBER)

output=Path(__file__).resolve().parents[1]/'graphics/assets/seattle/beetle.zlib'
output.write_bytes(zlib.compress(pack('<29I',*(len(parts[i])//24 for i in range(29)))+
                                 b''.join(parts[i] for i in range(29)),9))
