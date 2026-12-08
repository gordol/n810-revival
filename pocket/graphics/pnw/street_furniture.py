"""Stream mapped bicycle facilities, fountains, and yard furniture by city block."""
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path


@lru_cache(maxsize=1)
def inventory():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/street-furniture.json.gz'
    return json.loads(gzip.decompress(path.read_bytes()))


@lru_cache(maxsize=1)
def siding_cells():
    # A long siding can enter the view from several blocks beyond its first node.
    cells={}
    for key,records in inventory().items():
        if key=='yard_outlines':continue
        for record in records:
            if record[0]!='siding':continue
            xs,zs=record[1::2],record[2::2]
            for i in range(math.floor(min(xs)/256),math.floor(max(xs)/256)+1):
                for j in range(math.floor(min(zs)/256),math.floor(max(zs)/256)+1):
                    cells.setdefault((i,j),[]).append(tuple(record))
    return cells


def nearby(x,z,radius):
    cells=inventory()
    sidings=set()
    for i in range(math.floor((x-radius)/256),math.floor((x+radius)/256)+1):
        for j in range(math.floor((z-radius)/256),math.floor((z+radius)/256)+1):
            yield from (r for r in cells.get(f'{i},{j}',()) if r[0]!='siding')
            sidings.update(siding_cells().get((i,j),()))
    yield from sorted(sidings)


def hire_points(x,z,radius):
    from pnw.pike_market import offset
    from pnw.seattle_places import arcade_origin
    for i in range(4):
        u,v=offset(arcade_origin(),3.15+i*.57,-36.9+i*.16)
        if math.hypot(u-x,v-z)<radius:yield ('bicycle' if i<2 else 'scooter'),u,v
    for kind,u,v,*_ in nearby(x,z,radius):
        if kind not in ('bicycle_parking','bicycle_rental','scooter_rental'):continue
        # Only some public racks carry the game's shared fleet.
        if kind=='bicycle_parking' and (round(10*u)^round(10*v))%11:continue
        vehicle='scooter' if kind=='scooter_rental' or kind=='bicycle_parking' and round(u)%2 else 'bicycle'
        if math.hypot(x-u,z-v)<radius:yield vehicle,u,v


@lru_cache(maxsize=1)
def yard_paving():
    from pnw.regional_scenery import roof_faces
    return [tri for ring in inventory().get('yard_outlines',()) for tri in roof_faces(list(map(tuple,ring)))]


def siding_sections(u,v,tail):
    line=list(zip([u,*tail[::2]],[v,*tail[1::2]]))
    # Stable storage tracks and car spacing across ground and flight views.
    occupied=(round(u*10)^round(v*10))%4==0
    for a,b in zip(line,line[1:]):
        length=math.dist(a,b)
        if length>=1:
            yield a,b,length,range(4,int(length)-18,20) if occupied else ()


CONTAINER_COLORS=((.52,.24,.16),(.18,.32,.38),(.41,.43,.33))


@lru_cache(maxsize=1)
def flight_yard_cells():
    """Index short lengths of ballast and parked containers by owning flight tile."""
    cells={}
    for key,records in inventory().items():
        if key=='yard_outlines':continue
        for kind,u,v,*tail in records:
            if kind!='siding':continue
            for a,b,length,cars in siding_sections(u,v,tail):
                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                def store(start,end,color):
                    mid=(start+end)*.5
                    tile=math.floor((a[0]+dx*mid)/512),math.floor((a[1]+dz*mid)/512)
                    cells.setdefault(tile,[]).append((a[0]+dx*start,a[1]+dz*start,
                                                      dx,dz,end-start,color))
                for start in range(0,math.ceil(length),32):
                    store(start,min(length,start+32),None)
                for start in cars:
                    store(start+2.904,start+15.096,CONTAINER_COLORS[(start//20)%3])
    return cells


def flight_yard(tx,tz,ground,face):
    for x,z,dx,dz,length,color in flight_yard_cells().get((tx,tz),()):
        width=1.22 if color else 1.7
        corners=[(x+dx*at+dz*w,z+dz*at-dx*w)
                 for at,w in ((0,-width),(length,-width),(length,width),(0,width))]
        base=[(u,ground(u,v)+.09,v) for u,v in corners]
        if color:
            top=[(u,h+3.42,v) for u,h,v in base]
            shade=tuple(c*.82 for c in color)
            for i in range(4):
                face((base[i-1],base[i],top[i],base[i-1],top[i],top[i-1]),shade,.283)
        else:
            top=base
        face((top[0],top[1],top[2],top[0],top[2],top[3]),color or (.38,.36,.33),0.)


def mesh(x,z,ground,face,field=None):
    from pnw.seattle_places import pavement_faces
    from pnw.terrain import location
    yard_x,yard_z=location('sound',47.5815,-122.3385)
    for tri in yard_paving():
        xs,zs=zip(*tri)
        if max(xs)<x-760 or min(xs)>x+760 or max(zs)<z-760 or min(zs)>z+760:continue
        for poly in pavement_faces(tri,field):
            vs=[(u,ground(u,v)+.018,v) for u,v in poly]
            # Large slab aprons in the intermodal terminal; other yards keep ballast.
            apron=min(xs)<yard_x+500 and max(xs)>yard_x-500 and min(zs)<yard_z+870 and max(zs)>yard_z-870
            for i in range(1,len(vs)-1):face((vs[0],vs[i],vs[i+1]),(.46,.45,.42),.246 if apron else .249)

    def panel(points,color,material=0.):
        face(points[:3],color,material)
        face((points[0],points[2],points[3]),color,material)
    def box(u,v,width,depth,y,height,color):
        base=ground(u,v)+y
        ring=[(u+a*width/2,base,v+b*depth/2) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        top=[(a,h+height,b) for a,h,b in ring]
        panel(top,color)
        for i in range(4):panel((ring[i-1],ring[i],top[i],top[i-1]),tuple(c*.82 for c in color))
    steel=(.38,.44,.44)
    for kind,u,v,*tail in nearby(x,z,550):
        if kind=='siding':
            for a,b,length,cars in siding_sections(u,v,tail):
                dx,dz=b[0]-a[0],b[1]-a[1]
                t=max(0.,min(1.,((x-a[0])*dx+(z-a[1])*dz)/(length*length)))
                distance=math.hypot(a[0]+t*dx-x,a[1]+t*dz-z)
                if distance>420:continue
                nx,nz=dz/length,-dx/length
                def vertex(at,side,rise):
                    px,pz=a[0]+dx*at/length+nx*side,a[1]+dz*at/length+nz*side
                    return px,ground(px,pz)+rise,pz
                for start in range(0,math.ceil(length),12):
                    end=min(length,start+12)
                    for left,right,h,tone in ((-1.7,1.7,.09,(.38,.36,.33)),(-.77,-.66,.18,steel),(.66,.77,.18,steel)):
                        panel([vertex(at,side,h) for at,side in ((start,left),(end,left),(end,right),(start,right))],tone)
                if distance<110:
                    for at in range(1,int(length),1):
                        if math.hypot(a[0]+dx*at/length-x,a[1]+dz*at/length-z)>110:continue
                        panel([vertex(at+k,w,.13) for k,w in ((0,-1.18),(.21,-1.18),(.21,1.18),(0,1.18))],(.31,.27,.23))
                for start in cars:
                    tone=CONTAINER_COLORS[(start//20)%3]
                    for left,right,low,high,offset,end,color in ((-.92,.92,.17,.53,start+1.3,start+3.5,(.18,.18,.17)),
                            (-.92,.92,.17,.53,start+14.5,start+16.7,(.18,.18,.17)),(-1.48,1.48,.45,.92,start,start+18,steel),
                            (-1.22,1.22,.92,3.51,start+2.904,start+15.096,tone)):
                        ring=[(offset,left),(end,left),(end,right),(offset,right)]
                        top=[vertex(at,w,high) for at,w in ring]
                        base=[vertex(at,w,low) for at,w in ring]
                        panel(top,color)
                        for i in range(4):
                            panel((base[i-1],base[i],top[i],top[i-1]),tuple(c*.82 for c in color),
                                  .283 if low==.92 else 0.)
                    if math.hypot(a[0]+dx*(start+15)/length-x,a[1]+dz*(start+15)/length-z)<95:
                        at=start+15.11
                        # Four upright lock rods and a gasket between the paired doors.
                        for side,w,tone in ((-.86,.024,steel),(-.25,.024,steel),(0,.018,(.14,.14,.13)),
                                            (.25,.024,steel),(.86,.024,steel)):
                            panel([vertex(at,side+offset,h) for offset,h in
                                   ((-w,1.07),(w,1.07),(w,3.38),(-w,3.38))],tone)
        elif kind in ('pole','street_lamp','switch','bollard'):
            if math.hypot(u-x,v-z)>380:continue
            if kind=='pole':
                box(u,v,.30,.30,0,10.2,(.34,.28,.22))
                box(u,v,2.15,.15,9.3,.16,(.36,.30,.25))
                for du in (-.84,0,.84):box(u+du,v,.12,.12,9.46,.23,(.54,.59,.58))
            elif kind=='street_lamp':
                box(u,v,.16,.16,0,7.8,steel)
                box(u+.49,v,1.12,.12,7.72,.12,steel)
                box(u+1.02,v,.56,.28,7.60,.15,(.62,.65,.58))
            elif kind=='bollard':
                box(u,v,.19,.19,0,.88,(.77,.59,.19))
                box(u,v,.20,.20,.63,.10,(.89,.85,.66))
            # A switch node lies between the rails. Keep its hardware low.
            else:
                box(u,v,.85,.15,.12,.07,(.26,.25,.22))
        elif kind=='fence':
            for a,b in zip(zip([u,*tail[::2]],[v,*tail[1::2]]),zip(tail[::2],tail[1::2])):
                length=math.dist(a,b)
                n=max(1,math.ceil(length/3.))
                for i in range(n):
                    ax,az=a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n
                    bx,bz=ax+(b[0]-a[0])/n,az+(b[1]-a[1])/n
                    box(ax,az,.10,.10,0,2.,steel)
                    for h in (.32,1.78):
                        panel(((ax,ground(ax,az)+h,az),(bx,ground(bx,bz)+h,bz),
                               (bx,ground(bx,bz)+h+.12,bz),(ax,ground(ax,az)+h+.12,az)),steel)
        elif kind in ('drinking_water','fountain'):
            size=.42 if kind=='drinking_water' else 2.6
            box(u,v,size,size,0,.64,steel)
            box(u,v,size*1.15,size*1.15,.64,.12,(.52,.60,.61))
            box(u,v,size*.9,size*.9,.76,.025,(.29,.58,.65))
        elif kind.startswith('bicycle') or kind=='scooter_rental':
            for dx in (-.38,.38):box(u+dx,v+.32,.06,.06,0,.73,steel)
            box(u,v+.32,.82,.065,.71,.07,steel)


def fence_colliders(x,z,ground,obstacles):
    for kind,u,v,*tail in nearby(x,z,550):
        if kind!='fence':continue
        line=list(zip([u,*tail[::2]],[v,*tail[1::2]]))
        for a,b in zip(line,line[1:]):
            n=max(1,math.ceil(math.dist(a,b)/3.))
            for i in range(n):
                start=tuple(a[k]+(b[k]-a[k])*i/n for k in (0,1))
                end=tuple(a[k]+(b[k]-a[k])*(i+1)/n for k in (0,1))
                lo,hi=sorted((ground(*start),ground(*end)))
                obstacles.add_wall(*start,*end,lo,hi+2.)
