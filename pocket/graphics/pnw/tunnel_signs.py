"""Ceiling-mounted guide boards at the SR 99 northbound Republican Street exit."""
from functools import lru_cache
import json
import sqlite3

from pnw.market_visit import lettering
from pnw.regional_scenery import database_path


@lru_cache(maxsize=1)
def guide_sites():
    # Distances along the mapped one-way passages. Negative stations are
    # measured back from the fork. Confirm the destination beyond the divider.
    through=('SR 99 North','ahead')
    exit_ramp=('Republican St','right')
    ways={635718965:((-100.,(through,exit_ramp)),(-14.,(through,exit_ramp))),
          548597250:((95.,(through,)),),
          548597249:((95.,(('Republican St','ahead'),)),)}
    path=database_path().resolve()
    if not path.is_file():return {}
    sites={}
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='passages'").fetchone():return {}
        for way,blob in db.execute('SELECT way,points FROM passages WHERE way IN (?,?,?)',tuple(ways)):
            points=json.loads(blob)
            sites[tuple(points[0]),tuple(points[-1])]=ways[way]
    return sites


def guide_boards(quad,x,y,z,dx,dz,half,panels):
    # Attach to the lining above traffic. The text faces approaching drivers.
    def face(points,color):
        quad([(x+u*dz+d*dx,y+h,z-u*dx+d*dz) for u,h,d in points],color,0.)
    width=min(4.2,(2*half-.6)/len(panels)-.10)
    for i,(label,direction) in enumerate(panels):
        u=(i+.5-len(panels)/2)*(width+.10)
        left,right=u-width/2,u+width/2
        def panel(x0,x1,h0,h1,depth,color):
            face([(x0,h0,depth),(x1,h0,depth),(x1,h1,depth),(x0,h1,depth)],color)
        ink=(.98,.98,.91)
        panel(left,right,4.36,5.10,0.,ink)
        panel(left+.035,right-.035,4.395,5.065,-.012,(.025,.25,.15))
        lettering(label,left+.10,4.50,-.035,.51,face,ink,board_width=width-.64)
        # Place the arrow alongside the destination to preserve letter height.
        sn,cs=(.7071,.7071) if direction=='right' else (0.,1.)
        def arrow(points):
            face([(right-.30+a*cs+b*sn,4.72-a*sn+b*cs,-.035) for a,b in points],ink)
        arrow(((-.038,-.19),(.038,-.19),(.038,.045),(-.038,.045)))
        arrow(((-.14,.04),(.14,.04),(0.,.22),(0.,.22)))
