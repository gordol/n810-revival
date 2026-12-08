"""Place ordinary passenger cars in mapped ground-level parking, in decimetres."""
from collections import defaultdict
from itertools import chain
import math
from pnw.regional_roads import WIDTHS
from pnw.carriageways import rectangle,overlaps


def allowed(tags):
    return (all(tags.get(k,'yes') in ('yes','public','permissive','customers','designated')
                for k in ('access','motor_vehicle','motorcar','vehicle')) and
            tags.get('kiss_ride','no')=='no' and tags.get('loading_only','no')=='no' and
            tags.get('layer','0')=='0' and tags.get('level','0')=='0' and
            all(tags.get(k,'no')=='no' for k in ('covered','indoor','bridge','tunnel')) and
            not any('conditional' in k or k in ('opening_hours','maxstay') for k in tags))


def curb_slots(points,tags):
    kind=tags.get('highway')
    if kind not in ('residential','living_street','tertiary','secondary','unclassified') or not allowed(tags):
        return
    for side,sign in (('right',1),('left',-1)):
        keys=('parking:'+side,'parking:both','parking:lane:'+side,'parking:lane:both')
        parking=next((tags[k] for k in keys if k in tags),'')
        if parking not in ('lane','street_side','parallel','yes'):continue
        if any(('condition' in k or 'restriction' in k or 'orientation' in k or 'access' in k)
               and v not in ('free','yes','parallel') for k,v in tags.items()
               if k.startswith('parking:') and ('both' in k or side in k or not any(s in k for s in ('left','right')))):continue
        if tags.get('parking:lane:'+side) in ('no_parking','no_stopping','no'):continue
        try:lanes=int(tags.get('lanes',0))
        except ValueError:continue
        offset=10*(max(WIDTHS[kind],lanes*1.8+.55)+1.2)
        for a,b in zip(points,points[1:]):
            length=math.dist(a,b)
            for at in range(115,int(length)-114,72):
                ux,uz=(b[0]-a[0])/length,(b[1]-a[1])/length
                reverse=tags.get('oneway')=='-1' or sign<0 and tags.get('oneway')!='yes'
                yield (round(a[0]+at*ux+sign*offset*uz),round(a[1]+at*uz-sign*offset*ux),
                       math.atan2(ux,uz)+(math.pi if reverse else 0))


def lot_slots(rings,capacity=None):
    # Scan parking rows parallel to the longest boundary. Intersect bands at
    # both bumpers and all intervening polygon vertices, including hole edges.
    edges=[(a,b) for ring in rings for a,b in zip(ring,ring[1:])]
    if not edges:return
    a,b=max(edges,key=lambda e:math.dist(*e))
    length=math.dist(a,b)
    if length<28:return
    ux,uz=(b[0]-a[0])/length,(b[1]-a[1])/length
    local=[tuple(((x-a[0])*ux+(z-a[1])*uz,(x-a[0])*uz-(z-a[1])*ux) for x,z in ring) for ring in rings]
    lo,hi=min(v for u,v in local[0]),max(v for u,v in local[0])
    heading=math.atan2(uz,-ux)
    def intervals(v):
        cuts=sorted(x+(y-x)*(v-z)/(w-z) for ring in local
                    for (x,z),(y,w) in zip(ring,ring[1:]) if (z>v)!=(w>v))
        return list(zip(cuts[::2],cuts[1::2]))
    spacing=max(16,int((hi-lo)/200))
    rows=[]
    for v in range(math.ceil(lo)+30,math.floor(hi)-28,spacing*10):
        spans=intervals(v)
        levels={v-26,v+26}
        for ring in local:
            for _,w in ring:
                if v-26<w<v+26:levels.update((w-.001,w+.001))
        for level in levels:
            other=intervals(level)
            spans=[(max(l,p),min(r,q)) for l,r in spans for p,q in other if min(r,q)-max(l,p)>=28]
        for left,right in spans:
            for u in range(math.ceil(left)+16,math.floor(right)-14,35):
                rows.append((round(a[0]+ux*u+uz*v),round(a[1]+uz*u-ux*v),heading))
    count=min(32,len(rows),max(1,(capacity if capacity is not None else len(rows))*2//3))
    for i in range(count):yield rows[(2*i+1)*len(rows)//(2*count)]


class Parking:
    def __init__(self,inventory=None):
        self.inventory=inventory
        self.municipal={}
        self.curb_obstacles=defaultdict(list)
        self.blocks=defaultdict(list)
        self.spaces=defaultdict(list)
        self.restricted=defaultdict(list)
        self.slots=[]
        self.lots=[]

    def protect_curb(self,polygon):
        # Only retain obstacles near surveyed curb candidates. Temporary geometry
        # is discarded after the bake. The render loop reads finished slots.
        if not self.inventory:return
        if polygon[0]==polygon[-1]:polygon=polygon[:-1]
        xs,zs=zip(*polygon)
        for i in range((min(xs)-30)//640,(max(xs)+30)//640+1):
            for j in range((min(zs)-30)//640,(max(zs)+30)//640+1):
                if self.inventory.near_cell(i,j):self.curb_obstacles[i,j].append(polygon)

    def municipal_curbs(self,points,tags):
        kind=tags.get('highway')
        if not self.inventory or kind not in ('residential','living_street','tertiary','secondary','unclassified'):return
        if not allowed(tags) or tags.get('junction') or tags.get('area')=='yes':return
        # Explicit OSM controls win, including conditional and one-sided bans.
        if any(k=='parking' or k.startswith('parking:') for k in tags):return
        try:lanes=int(tags.get('lanes',0))
        except ValueError:return
        offset=10*(max(WIDTHS[kind],lanes*1.8+.55)+1.3)
        for a,b in zip(points,points[1:]):
            for x,z,along,across,ux,uz in self.inventory.matches(a,b):
                delta=abs(abs(across)-offset)
                if delta>32:continue
                sign=math.copysign(1,across)
                px=round(a[0]+along*ux+sign*offset*uz)
                pz=round(a[1]+along*uz-sign*offset*ux)
                reverse=tags.get('oneway')=='-1' or sign<0 and tags.get('oneway') not in ('1','yes','true')
                slot=(px,pz,math.atan2(ux,uz)+(math.pi if reverse else 0),'city_curb')
                key=(x,z)
                if key not in self.municipal or delta<self.municipal[key][0]:
                    self.municipal[key]=(delta,slot)

    def observe(self,tags,kind,coordinates,project):
        amenity=tags.get('amenity')
        if kind=='LineString' and tags.get('highway'):
            points=[project(*p[:2]) for p in coordinates]
            self.municipal_curbs(points,tags)
            self.slots.extend((*s,'curb') for s in curb_slots(points,tags))
            if tags.get('highway')=='service' or tags.get('footway')=='crossing':
                for a,b in zip(points,points[1:]):self.block(a,b,45)
        elif kind=='Point' and (tags.get('highway') in ('bus_stop','crossing') or tags.get('emergency')=='fire_hydrant'):
            p=project(*coordinates[:2])
            self.block(p,p,160 if tags.get('highway')=='bus_stop' else 70)
        elif amenity in ('parking_space','parking') and kind in ('Polygon','MultiPolygon','Point'):
            for polygon in (coordinates if kind=='MultiPolygon' else [coordinates]):
                rings=[] if kind=='Point' else [[project(*p[:2]) for p in ring] for ring in polygon]
                if amenity=='parking_space':
                    p=project(*coordinates[:2]) if not rings else tuple(round(sum(v)/len(v)) for v in zip(*rings[0][:-1]))
                    self.spaces[p[0]//640,p[1]//640].append(p)
                    if allowed(tags) and tags.get('parking_space','normal') in ('normal','standard') and rings:
                        a,b=max(zip(rings[0],rings[0][1:]),key=lambda e:math.dist(*e))
                        if 32<=math.dist(a,b)<=95:self.slots.append((*p,math.atan2(b[0]-a[0],b[1]-a[1]),'stall'))
                elif amenity=='parking' and rings and tags.get('parking','surface') in ('surface','street_side') and 'building' not in tags:
                    if not allowed(tags):
                        # An individually marked stall can inherit access or pickup
                        # restrictions from the containing lot.
                        if tags.get('layer','0')=='0' and tags.get('level','0')=='0':
                            xs,zs=zip(*rings[0])
                            for i in range(min(xs)//640,max(xs)//640+1):
                                for j in range(min(zs)//640,max(zs)//640+1):
                                    self.restricted[i,j].append(rings)
                        continue
                    capacity=tags.get('capacity','')
                    if capacity!='0':self.lots.append((rings,int(capacity) if capacity.isdecimal() else None))

    def block(self,a,b,width):
        for i in range((min(a[0],b[0])-width)//640,(max(a[0],b[0])+width)//640+1):
            for j in range((min(a[1],b[1])-width)//640,(max(a[1],b[1])+width)//640+1):
                self.blocks[i,j].append((a,b,width))

    def finish(self,store):
        used=defaultdict(list)
        for rings,capacity in self.lots:
            for x,z,h in lot_slots(rings,capacity):
                if any(math.hypot(x-u,z-v)<60 for u,v in self.around(self.spaces,x,z)):continue
                self.slots.append((x,z,h,'lot'))
        slots=(slot for _,slot in self.municipal.values())
        for x,z,heading,source in chain(self.slots,slots):
            if any(sum((a[1]>z)!=(b[1]>z) and x<a[0]+(z-a[1])*(b[0]-a[0])/(b[1]-a[1])
                       for ring in rings for a,b in zip(ring,ring[1:]))%2
                   for rings in self.restricted.get((x//640,z//640),())):continue
            dx,dz=27*math.sin(heading),27*math.cos(heading)
            car=rectangle(x-dx,z-dz,2*dx,2*dz,12)
            if source=='city_curb' and any(overlaps(car,poly) for poly in self.curb_obstacles.get((x//640,z//640),())):continue
            if any(overlaps(car,other) for other in self.around(used,x,z)):continue
            for a,b,width in self.blocks.get((x//640,z//640),()):
                dx,dz=b[0]-a[0],b[1]-a[1]
                f=max(0,min(1,((x-a[0])*dx+(z-a[1])*dz)/max(1,dx*dx+dz*dz)))
                if math.hypot(x-a[0]-dx*f,z-a[1]-dz*f)<width:break
            else:
                store(x,z,'parking_slot',[x,z,round(heading,4),'curb' if source=='city_curb' else source])
                used[x//640,z//640].append(car)

    @staticmethod
    def around(cells,x,z):
        for i in range(x//640-1,x//640+2):
            for j in range(z//640-1,z//640+2):yield from cells.get((i,j),())
