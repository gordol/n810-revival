"""Page nearby buildings, trees and places from the offline regional inventory."""
from array import array
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import sqlite3
import zlib
from pnw.terrain import location

ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'

@lru_cache(maxsize=1)
def authored_sites():
    sites=set()
    for _,_,outline,_ in json.loads((ASSETS/'buildings.json').read_text()).values():
        points=[location('sound',lat/1e7,lon/1e7) for lon,lat in outline]
        x,z=map(lambda c:sum(c)/len(c),zip(*points))
        sites.add((round(x/4),round(z/4)))
    return sites

def roof_faces(points):
    # Ear clipping keeps L-shaped roofs out of streets and adjacent courtyards.
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    ring=list(dict.fromkeys(points))
    if sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1]))<0:ring.reverse()
    while len(ring)>=3:
        for i,b in enumerate(ring):
            a,c=ring[i-1],ring[(i+1)%len(ring)]
            if cross(a,b,c)<=0:continue
            if any(p not in (a,b,c) and min(cross(a,b,p),cross(b,c,p),cross(c,a,p))>0 for p in ring):continue
            yield a,b,c
            ring.pop(i);break
        else:return

def database_path():
    configured=os.environ.get('POCKET_REGION_SCENERY')
    folder=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
    full=Path(configured) if configured else folder/'pocket/rainier-walk/puget-sound-scenery.sqlite'
    return full if full.is_file() else ASSETS/'neighborhoods.sqlite'


@lru_cache(maxsize=1)
def airport_road_cells():
    from pnw.seattle_places import street_lines
    cells={}
    for _,kind,points,width,_ in street_lines('airports'):
        for (x,z),(ex,ez) in zip(points,points[1:]):
            length=math.hypot(ex-x,ez-z)
            if length<.1:continue
            side_x=(ez-z)*width/length
            side_z=(x-ex)*width/length
            count=math.ceil(length/16)
            for i in range(count):
                a,b=i/count,(i+1)/count
                ax,az=x+a*(ex-x),z+a*(ez-z)
                bx,bz=x+b*(ex-x),z+b*(ez-z)
                tile=math.floor((ax+bx)/1024),math.floor((az+bz)/1024)
                cells.setdefault(tile,[]).append(((ax-side_x,az-side_z),(bx-side_x,bz-side_z),
                                                   (bx+side_x,bz+side_z),(ax+side_x,az+side_z)))
    return cells


class Neighborhood:
    def __init__(self):
        self.db=sqlite3.connect(f'{database_path().resolve().as_uri()}?mode=ro',uri=True)
        self.road_styles=self.db.execute("SELECT 1 FROM sqlite_master WHERE name='road_styles'").fetchone()
        self.cell=None
        self.escapes=[]
        self.doors=[]
        from pnw.park_wildlife import Encounters
        self.encounters=Encounters()
        self.wildlife=[]
        self.room=None
        self.places=[]
        self.signals=[]
        self.parking={}

    def close(self):self.db.close()

    def update(self,x,z,ground,airborne=False,field=None,on_foot=False,bridges=None):
        cell=(math.floor(x/512),math.floor(z/512),airborne)
        # Keep the room resident until the walker has left its storefront.
        room=None
        if on_foot:
            if self.room and self.room.contains(x,z):room=self.room
            else:room=min((door for door in self.doors if math.hypot(door.x-x,door.z-z)<7),
                          key=lambda door:math.hypot(door.x-x,door.z-z),default=None)
        if self.cell==cell and room==self.room:return None
        self.room=None
        self.escapes=[]
        self.doors=[]
        self.cell=cell
        mesh=array('f');self.places=[];self.signals=[];self.parking={}
        def face(vertices,color,material):
            for px,py,pz in vertices:mesh.extend((px,py,pz,*color,material))
        if field is not None:
            from pnw import scenic_highways
            scenic_highways.mesh(x,z,field,ground,face)
        if abs(cell[0]-math.floor(-9702/512))<=1 and abs(cell[1]-math.floor(47670/512))<=1:
            from pnw.quad import lawn_mesh
            lawn_mesh(ground,face)
        if not airborne:
            from pnw.street_furniture import mesh as furniture_mesh
            furniture_mesh(x,z,ground,face,field)
        services=service_signs(x,z,ground,face)
        from pnw.regional_roads import tile
        from pnw import carriageways
        from pnw.seattle_places import pavement_faces
        radius=3 if airborne else 1
        cells=sorted(((cell[0]+dx,cell[1]+dz) for dx in range(-radius,radius+1)
                      for dz in range(-radius,radius+1)),
                     key=lambda ij:math.hypot(x-(ij[0]+.5)*512,z-(ij[1]+.5)*512))
        nearby=[ij for ij in cells if max(abs(ij[0]-cell[0]),abs(ij[1]-cell[1]))<=1]
        if bridges:
            from pnw.seattle_places import bridge_mesh
            ids=set().union(*(bridges.regional_tiles.get(key,()) for key in cells))
            def deck_quad(points,color,material=0.):
                a,b,c,d=points
                face((a,b,c,a,c,d),color,material)
            def pier(x,z,y,w,d,h,color,rotation):
                c,s=rotation
                ring=[(x+c*u-s*v,z+s*u+c*v) for u,v in ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
                for (a,b),(e,f) in zip(ring,ring[1:]+ring[:1]):
                    deck_quad(((a,y,b),(e,y,f),(e,y+h,f),(a,y+h,b)),color)
            bridge_mesh(ground,deck_quad,pier,[span for i in sorted(ids) for span in bridges.regional_spans[i]])
        path=database_path().resolve()
        # Give every nearby street priority over buildings and distant pavement.
        for tx,tz in nearby+[ij for ij in cells if ij not in nearby]:
            local=(tx,tz) in nearby
            if not local and len(mesh)//7>=90000:break
            road_quads=list(airport_road_cells().get((tx,tz),()))
            style_row=self.db.execute('SELECT data FROM road_styles WHERE tx=? AND tz=?',(tx,tz)).fetchone() if self.road_styles and local else None
            styles=zlib.decompress(style_row[0]) if style_row else ()
            for index,(ax,az,dx,dz,l2,w) in enumerate(tile(path,tx,tz)):
                length=math.sqrt(l2)
                nx,nz=dz*w/length,-dx*w/length
                bx,bz=ax+dx,az+dz
                if index<len(styles) and len(mesh)//7<88000:
                    lanes=styles[index]&15
                    directed=styles[index]&16
                    for divider in range(1,lanes):
                        offset=-1+2*divider/lanes
                        center=not directed and divider==lanes//2
                        for start in range(0,math.ceil(length),14 if not center else 64):
                            end=min(length,start+(4 if not center else 64))
                            corners=[(ax+dx*d/length+nx*(offset+edge/w),az+dz*d/length+nz*(offset+edge/w))
                                     for d,edge in ((start,-.075),(end,-.075),(end,.075),(start,.075))]
                            for poly in pavement_faces(corners,field):
                                vs=[(u,ground(u,v)+.064,v) for u,v in poly]
                                for k in range(1,len(vs)-1):
                                    face((vs[0],vs[k],vs[k+1]),(.85,.70,.36) if center else (.85,.85,.8),0.)
                road_quads.append(((ax-nx,az-nz),(bx-nx,bz-nz),(bx+nx,bz+nz),(ax+nx,az+nz)))
            for corners in road_quads:
                if len(mesh)//7>=(96000 if local else 90000):break
                for polygon in pavement_faces(corners,field):
                    vertices=[(u,ground(u,v)+.031,v) for u,v in polygon]
                    for i in range(1,len(vertices)-1):
                        face((vertices[0],vertices[i],vertices[i+1]),(.27,.28,.28),.249)
        sidewalk_limit=min(148000,len(mesh)//7+54000)
        for tx,tz in nearby:
            for (blob,) in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='sidewalk'",(tx,tz)):
                for corners in json.loads(zlib.decompress(blob)):
                    if len(mesh)//7>=sidewalk_limit:break
                    if math.hypot(corners[0][0]/10-x,corners[0][1]/10-z)>530:continue
                    pieces=carriageways.sidewalk([(u/10,v/10) for u,v in corners],path)
                    for piece in pieces:
                        for (a,b),(c,d) in zip(piece,piece[1:]+piece[:1]):
                            ya,yb=ground(a,b),ground(c,d)
                            face(((a,ya+.02,b),(c,yb+.02,d),(c,yb+.13,d),(a,ya+.02,b),(c,yb+.13,d),(a,ya+.13,b)),(.48,.47,.44),0.)
                    for polygon in (poly for piece in pieces for poly in pavement_faces(piece,field)):
                        verts=[(u,ground(u,v)+.13,v) for u,v in polygon]
                        for i in range(1,len(verts)-1):
                            face((verts[0],verts[i],verts[i+1]),(.68,.66,.61),.260)
        if not airborne:
            from pnw.foot_traffic import draw_paths
            draw_paths(path,nearby,x,z,ground,face,min(12000,246000-len(mesh)//7))
            street_name_signs(nearby,x,z,ground,face,min(16000,240000-len(mesh)//7))
        if airborne:
            # Low-detail crowns fill the same outer tiles as the aerial streets.
            # Share the allowance across tiles so a dense stand cannot hide its neighbors.
            outer=[ij for ij in cells if ij not in nearby]
            allowance=min(36000,max(0,246000-len(mesh)//7))
            per_tile=allowance//(12*len(outer))
            for tx,tz in outer:
                if not per_tile:break
                rows=self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='woodland'",(tx,tz))
                points=[point for (blob,) in rows for point in json.loads(zlib.decompress(blob))]
                count=min(len(points),per_tile)
                for i in range(count):
                    px,pz=points[i*len(points)//count]
                    seed=(px*73+pz*19)&255
                    y=ground(px,pz)
                    radius=4.+seed/55
                    crown=y+4.+seed/70
                    tip=(px,crown+5.+seed/65,pz)
                    ring=((px-radius,crown,pz),(px,crown,pz+radius),
                          (px+radius,crown,pz),(px,crown,pz-radius))
                    for j,a in enumerate(ring):
                        face((a,ring[(j+1)%4],tip),(.12,.23+seed/2400,.13),.512)
        from pnw.storefronts import Frontages
        frontages=Frontages()
        storefront_vertices=0
        for tx,tz in nearby:
            for (blob,) in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='place'",(tx,tz)):
                px,pz,name,*tags=json.loads(zlib.decompress(blob))
                category=tags[0] if tags else ''
                label=category.partition('=')[2].replace('_',' ')
                display=f'{name} · {label}' if label and label.casefold()!=name.casefold() else name
                self.places.append((px/10,pz/10,display))
                frontages.add(px/10,pz/10,name,category,tags[1] if len(tags)>1 else '')
        woods=[];trees=[];buildings={}
        for tx,tz in nearby:
            for kind,blob in self.db.execute('SELECT model,data FROM features WHERE tx=? AND tz=?',(tx,tz)):
                if kind in ('place','sidewalk'):continue
                row=json.loads(zlib.decompress(blob))
                if kind=='woodland':woods.extend(row)
                elif kind=='tree':trees.append((row[0]/10,row[1]/10))
                elif kind in ('building','garage','house'):
                    _,ring,cx,cz,*_=row
                    if ring:
                        xs,zs=zip(*ring)
                        l,r=(cx+min(xs))/10,(cx+max(xs))/10
                        b,t=(cz+min(zs))/10,(cz+max(zs))/10
                        for i in range(math.floor((l-6)/128),math.floor((r+6)/128)+1):
                            for j in range(math.floor((b-6)/128),math.floor((t+6)/128)+1):
                                buildings.setdefault((i,j),[]).append((l,r,b,t))
                if kind=='signal':
                    self.signals.append((row[0]/10,row[1]/10));continue
                if len(mesh)//7>247000:continue
                if kind=='garden':
                    points=[(u/10,v/10) for u,v in row]
                    for tri in roof_faces(points):
                        face([(u,ground(u,v)+.055,v) for u,v in tri],(.23,.38,.18),.512)
                    continue
                if kind in ('tree','woodland'):
                    positions=[(row[0]/10,row[1]/10)] if kind=='tree' else row
                    from pnw.quad import TREE_KEYS
                    for px,pz in positions:
                        if kind=='tree' and (row[0],row[1]) in TREE_KEYS:continue
                        if len(mesh)//7>246000:break
                        if carriageways.contains(px,pz,path):continue
                        seed=(int(px*10)*73+int(pz*10)*19)&255
                        y=ground(px,pz)
                        r=1.7+seed/110
                        h=5.8+seed/28
                        leaf=row[3] if kind=='tree' and len(row)>3 else ''
                        cycle=row[4] if kind=='tree' and len(row)>4 else ''
                        broad=leaf=='broadleaved' or (not leaf and seed%4!=0 and kind=='tree')
                        deciduous=cycle=='deciduous' or (broad and cycle!='evergreen')
                        green=(.21,.36+seed/1800,.17) if broad else (.14,.25+seed/1800,.16)
                        bark=(.32,.24,.18)
                        if broad:r*=1.25
                        for i in range(6):
                            a=i*math.tau/6;b=(i+1)*math.tau/6
                            e=(px+r*math.cos(a),y+h*.42,pz+r*math.sin(a))
                            f=(px+r*math.cos(b),y+h*.42,pz+r*math.sin(b))
                            low=(px,y+h*.18,pz)
                            if broad:
                                upper=(px+.72*r*math.cos(a),y+h*.79,pz+.72*r*math.sin(a))
                                other=(px+.72*r*math.cos(b),y+h*.79,pz+.72*r*math.sin(b))
                                face((low,e,f,e,f,other,e,other,upper,upper,other,(px,y+h,pz)),
                                     green,.515 if deciduous else .512)
                            else:face((low,e,f,e,f,(px,y+h,pz)),green,.515 if deciduous else .512)
                            if deciduous:
                                branch=(px+r*.85*math.cos(a),y+h*(.68+.035*(i%3)),pz+r*.85*math.sin(a))
                                face(((px-.12,y+h*.31,pz),(px+.12,y+h*.31,pz),branch,
                                      (px,y+h*.31,pz-.12),(px,y+h*.31,pz+.12),branch),bark,0.)
                            base=y-.18
                            e=(px+.27*math.cos(a),base,pz+.27*math.sin(a))
                            f=(px+.27*math.cos(b),base,pz+.27*math.sin(b))
                            top=(px+.12*math.cos(a),y+h*.48,pz+.12*math.sin(a))
                            end=(px+.12*math.cos(b),y+h*.48,pz+.12*math.sin(b))
                            face((e,f,end,e,end,top),bark,0.)
                    continue
                height,ring,cx,cz,roof,*metadata=row
                px,pz=cx/10,cz/10
                if len(ring)>250:continue
                points=[(px+a/10,pz+b/10) for a,b in ring]
                from pnw.pike_market import occupies_arcade
                from pnw.seattle_places import arcade_origin
                if occupies_arcade(points,arcade_origin()):continue
                if kind!='garage':
                    # Preserve room for the ordinary building after adding signs.
                    start=len(mesh)
                    authored=(round(px/4),round(pz/4)) in authored_sites()
                    doors=[] if not authored and roof and height>3.4 else None
                    frontages.draw(points,ground,face,storefront_vertices<18000 and math.hypot(px-x,pz-z)<250,
                                   doors,room)
                    if doors and len(mesh)//7<=246000:
                        self.doors.extend(doors)
                        if room in doors:self.room=room
                    if len(mesh)//7>246000:del mesh[start:]
                    storefront_vertices+=(len(mesh)-start)//7
                    if authored:continue
                if (kind=='house' or metadata and metadata[0].get('home')) and roof and not doors:
                    from pnw.homes import house
                    house(points,roof_faces(points),ground,face,height,cx*73+cz*19,metadata[0] if metadata else {},
                          not airborne and ((tx,tz)==cell[:2] or math.hypot(px-x,pz-z)<400) and len(mesh)//7<240000)
                    continue
                top=ground(px,pz)+height
                if kind=='garage':
                    # Open ground floor with support columns around the perimeter.
                    floor=ground(px,pz)
                    top=floor+max(4.,height)
                    for a,b in zip(points,points[1:]+points[:1]):
                        length=math.dist(a,b)
                        for j in range(max(1,math.ceil(length/9))):
                            f=j/max(1,math.ceil(length/9))
                            u,v=a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])
                            corners=[(u+i,v+k) for i,k in ((0,0),(.5,0),(.5,.5),(0,.5))]
                            for l,r in zip(corners,corners[1:]+corners[:1]):
                                lo=(l[0],ground(*l)-.25,l[1]);ro=(r[0],ground(*r)-.25,r[1])
                                lt=(l[0],top,l[1]);rt=(r[0],top,r[1])
                                face((lo,ro,rt,lo,rt,lt),(.48,.49,.47),0.)
                    for tri in roof_faces(points):
                        face([(u,top,v) for u,v in tri],(.49,.49,.48),0.)
                    # Require all four corners of a stall to lie inside the outline.
                    def inside(u,v):
                        return sum((a[1]>v)!=(b[1]>v) and u<a[0]+(b[0]-a[0])*(v-a[1])/(b[1]-a[1])
                                   for a,b in zip(points,points[1:]+points[:1]))%2
                    for j,(du,dv) in enumerate(((-4,0),(0,0),(4,0),(0,7))):
                        u,v=px+du,pz+dv
                        if all(inside(u+i,v+k) for i in (-1.3,1.3) for k in (-2.8,2.8)):
                            self.parking[cx,cz,j]=(u,v)
                    continue
                palette=((.63,.59,.53),(.49,.51,.53),(.51,.41,.34),(.60,.62,.60))
                tone=palette[(cx+cz)%4]
                for a,b in zip(points,points[1:]+points[:1]):
                    av=(a[0],ground(*a)-1,a[1]);bv=(b[0],ground(*b)-1,b[1])
                    at=(a[0],top,a[1]);bt=(b[0],top,b[1])
                    if not airborne and height>=5 and math.hypot(x-px,z-pz)<360 and len(mesh)//7<224000:
                        for piece in carriageways.frontage_pavement(a,b,path):
                            for polygon in pavement_faces(piece,field):
                                vs=[(u,ground(u,v)+.122,v) for u,v in polygon]
                                for i in range(1,len(vs)-1):face((vs[0],vs[i],vs[i+1]),(.67,.65,.60),.260)
                    material=.229 if height>28 else .228
                    if abs(a[1]-b[1])>abs(a[0]-b[0]):material-=.002
                    if self.room and doors and self.room in doors and self.room.edge==(a,b):
                        length=math.dist(a,b)
                        t=self.room.along
                        l=t-self.room.width;r=t+self.room.width
                        cuts=[a,*(tuple(a[k]+(b[k]-a[k])*d/length for k in (0,1)) for d in (l,r)),b]
                        for i,(u,v) in enumerate(zip(cuts,cuts[1:])):
                            sill=3.28 if i==1 else -1.
                            low=(u[0],ground(*u)+sill,u[1]);end=(v[0],ground(*v)+sill,v[1])
                            hi=(u[0],top,u[1]);far=(v[0],top,v[1])
                            face((low,end,far,low,far,hi),tone,material)
                    else:face((av,bv,bt,av,bt,at),tone,material)
                # Attach the bay to the footprint that actually contains the POI.
                for shop,curb in services:
                    sx,sz=shop
                    if not (min(a for a,_ in points)<=sx<=max(a for a,_ in points)
                            and min(b for _,b in points)<=sz<=max(b for _,b in points)):continue
                    inside=sum((a[1]>sz)!=(b[1]>sz) and sx<a[0]+(b[0]-a[0])*(sz-a[1])/(b[1]-a[1])
                               for a,b in zip(points,points[1:]+points[:1]))%2
                    if inside:service_bay(points,curb,ground,face)
                if roof:
                    if not airborne and kind=='building' and not doors and (cx^cz)%7==0:
                        from pnw.city_climbs import escape
                        ladder=escape(points,ground,top,face)
                        if ladder:self.escapes.append(ladder)
                    for tri in roof_faces(points):face([(u,top,v) for u,v in tri],(.42,.43,.42),0.)
        from pnw.park_wildlife import habitat_sites
        from pnw.seattle_places import nearby_driving_segments
        def blocked(px,pz,radius):
            if any(l-radius<=px<=r+radius and b-radius<=pz<=t+radius for l,r,b,t in
                   buildings.get((math.floor(px/128),math.floor(pz/128)),())):return True
            segments=nearby_driving_segments(math.floor(px/32),math.floor(pz/32),1,False)
            for ax,az,dx,dz,l2,w in segments:
                f=max(0.,min(1.,((px-ax)*dx+(pz-az)*dz)/l2))
                if math.hypot(px-ax-f*dx,pz-az-f*dz)<radius+w:return True
            return False
        self.wildlife=habitat_sites(woods,trees,blocked)
        return mesh

    def nearby(self,x,z):
        distance,name=min(((math.hypot(x-u,z-v),label) for u,v,label in self.places),default=(math.inf,''))
        return name if distance<32 else ''


@lru_cache(maxsize=1)
def named_intersections():
    from pnw.seattle_places import street_lines
    nodes={}
    for city in ('seattle','tacoma'):
        for name,kind,points,width,_ in street_lines(city):
            if not name or kind in ('pedestrian','motorway','motorway_link'):continue
            for a,b in zip(points,points[1:]):
                length=math.dist(a,b)
                if length<.1:continue
                axis=((b[0]-a[0])/length,(b[1]-a[1])/length,width)
                for point in (a,b):nodes.setdefault(point,{})[name]=axis
    tiles={}
    for (x,z),roads in nodes.items():
        if len(roads)<2 or '2nd Avenue' in roads:continue
        first,*others=sorted(roads)
        dx,dz,w=roads[first]
        second=max(others,key=lambda name:abs(dx*roads[name][1]-dz*roads[name][0]))
        ex,ez,v=roads[second]
        det=dx*ez-dz*ex
        if abs(det)<.65:continue
        # Intersect the two curb offsets to place the pole outside both lanes.
        px=x+((v+.7)*dx-(w+.7)*ex)/det
        pz=z+((v+.7)*dz-(w+.7)*ez)/det
        cell=math.floor(px/512),math.floor(pz/512)
        tiles.setdefault(cell,[]).append((px,pz,((first,dx,dz),(second,ex,ez))))
    return tiles


def street_name_signs(cells,viewer_x,viewer_z,ground,face,budget):
    from pnw.market_visit import lettering
    candidates=(site for cell in cells for site in named_intersections().get(cell,()))
    for x,z,blades in sorted(candidates,key=lambda site:math.hypot(site[0]-viewer_x,site[1]-viewer_z)):
        if budget<36:break
        triangles=[]
        base=ground(x,z)
        for level,(name,dx,dz) in enumerate(blades):
            def panel(vertices,color):
                a,b,c,d=[(x+dx*t+dz*n,base+y,z+dz*t-dx*n) for t,y,n in vertices]
                triangles.append(((a,b,c,a,c,d),color))
            panel(((-.035,0,0),(.035,0,0),(.035,3.3,0),(-.035,3.3,0)),(.46,.48,.47))
            bottom=2.55+.38*level
            panel(((-1.05,bottom,0),(1.05,bottom,0),(1.05,bottom+.35,0),(-1.05,bottom+.35,0)),(.04,.24,.16))
            for side in (1,-1):
                def front(vertices,color):
                    panel([(side*t,y,side*n) for t,y,n in vertices],color)
                lettering(name.upper(),-.99,bottom+.07,.012,.22,front,(.96,.96,.90),board_width=1.98)
        cost=6*len(triangles)
        if cost>budget:break
        for vertices,color in triangles:face(vertices,color,0.)
        budget-=cost


def service_signs(x,z,ground,face):
    from pnw.market_visit import lettering
    from pnw.seattle_places import repair_shops,service_frontage
    services=[]
    for name,point in repair_shops():
        if math.dist((x,z),point)>630:continue
        (u,v),(nx,nz)=service_frontage(point)
        services.append((point,(u,v)))
        y=ground(u,v)
        # Place the sign behind the curb; leave the service stop clear.
        def panel(vertices,color):
            pts=[(u+nx*(3+d)+nz*t,y+h,v+nz*(3+d)-nx*t) for t,h,d in vertices]
            face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),color,0.)
        def rect(l,b,r,t,d,color):panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),color)
        rect(-.12,-.35,.12,3.9,0,(.38,.40,.42))
        rect(-2.4,2.0,2.4,4.1,-.02,(.05,.16,.25))
        rect(-2.4,2.0,2.4,2.18,-.04,(.89,.48,.08))
        lettering('AUTO SERVICE',-2.3,3.05,-.05,.65,panel,(.96,.96,.86),board_width=4.6)
        lettering(name.upper()[:32],-2.2,2.38,-.05,.39,panel,(.95,.83,.46),board_width=4.4)
    return services


def service_bay(points,curb,ground,face):
    walls=[(a,b) for a,b in zip(points,points[1:]+points[:1]) if math.dist(a,b)>4.5]
    if not walls:return
    def midpoint(wall):
        a,b=wall
        return (a[0]+b[0])/2,(a[1]+b[1])/2
    a,b=min(walls,key=lambda wall:math.dist(midpoint(wall),curb))
    u,v=midpoint((a,b))
    length=math.dist(a,b)
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    side=math.copysign(1.,(curb[0]-u)*dz-(curb[1]-v)*dx)
    width=min(3.4,length/2-.25)
    def panel(left,bottom,right,top,offset,color):
        pts=[]
        for t,h in ((left,bottom),(right,bottom),(right,top),(left,top)):
            x,z=u+t*dx+side*dz*offset,v+t*dz-side*dx*offset
            pts.append((x,ground(x,z)+h,z))
        face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),color,0.)
    panel(-width-.12,.03,width+.12,3.9,.12,(.13,.19,.22))
    panel(-width,.06,width,3.65,.16,(.58,.62,.62))
    for i in range(1,12):panel(-width,i*.30,width,i*.30+.035,.18,(.33,.37,.38))
    for i in (-.62,0,.62):panel((i-.22)*width,2.63,(i+.22)*width,3.06,.20,(.18,.29,.36))
