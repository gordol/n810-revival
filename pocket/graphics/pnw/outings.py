"""Regional travel, aircraft, and scenes for Pacific Northwest outings."""
from array import array
from dataclasses import dataclass
from functools import lru_cache
from pnw.weather import SEASONS,TIMES,weather_name,cycle_weather
from pnw.units import mph, feet, road_distance
import math
from collections import deque
import random
from struct import Struct

from pnw import coastal_sites, ferries, market_visit, rail, town_walk
from pnw.terrain import GRIDS,elevations,layout,location,sound_aerial
from pnw.hiking import HangGlider,HikeMenu,pedal_phase,pedal_sway,rider_bank

_VERTEX = Struct('=7f')
_WATER_COLOR = (.11,.32,.37)
_SNOW_COLOR = (.88,.92,.95)
_LAND_COLOR = (.28,.39,.24)

PLACES=(('Thun Field',47.104,-122.287),('Tacoma waterfront',47.266,-122.449),
        ('Tacoma Narrows Airport',47.268,-122.578),('Seattle waterfront',47.604,-122.339),
        ('Rainier',46.852,-121.760),('Sea-Tac Airport',47.4502,-122.3093),
        ('Tacoma Dome',47.2367,-122.4267))
BAY=(47.290,-122.450)
@dataclass(frozen=True)
class Aircraft:
    approach: float  # m/s
    maximum: float
    stall: float
    cruise_power: float
    roll_rate: float  # degrees/second
    pitch_rate: float  # degrees/second
    spool_time: float  # seconds
    brakes: float  # m/s²


TRAINER=Aircraft(32.,150.,25.,48./118.,95.,32.,1.,4.)
RESEARCH_JET=Aircraft(65.,420.,50.,.60,135.,46.,4.,8.)
AIRCRAFT={'seaplane':TRAINER,'plane':TRAINER,'thun':TRAINER,'jet':RESEARCH_JET,'hangar-jet':RESEARCH_JET}


def landing_beam(kind,flight,origin):
    """Use the existing headlight pass for taxi, takeoff and final approach."""
    rotor=kind=='helicopter'
    if not rotor and (kind not in AIRCRAFT or not flight.gear_down):return ()
    if flight.clearance>40:return ()
    pitch=0. if rotor else flight.elevation
    if not rotor and (abs(flight.roll_angle)>.45 or abs(pitch)>.5):return ()
    height,forward,spacing=(.78,1.73,0.) if rotor else (2.9,1.41,2.15)
    sn,cs=math.sin(flight.heading),math.cos(flight.heading)
    reach=forward*math.cos(pitch)-height*math.sin(pitch)
    y=flight.altitude+height*math.cos(pitch)+forward*math.sin(pitch)
    return (flight.x-origin.x+sn*reach,y-origin.y,flight.z-origin.z+cs*reach,
            spacing,sn,cs,math.tan(pitch-(.25 if rotor else .065)),.14)


HANGAR=location('sound',PLACES[0][1],PLACES[0][2])
HANGAR=(HANGAR[0]+70.,HANGAR[1])
BAYS={'thun':(-8.,'Trainer'),'hangar-jet':(8.,'Research jet')}
AIR_SPORTS=('skydive','balloon','scuba')
OUTINGS={'Lake Union floatplane':'seaplane','Agua Verde kayak rental':'agua-kayak','Mary Bridge rooftop approach':'hospital-helicopter','Helicopter at Thun Field':'helicopter','Thun Field hangar':'hangar','Skydive over Rainier':'skydive','Balloon over the Sound':'balloon','Plane from Rainier':'plane','Plane from Thun Field':'thun','Research jet from Rainier':'jet',
         'Canoe on Commencement Bay':'canoe','Kayak on Commencement Bay':'kayak','Boat on Commencement Bay':'boat','Puget Sound kelp dive':'scuba','Hoh Rain Forest walk':'hoh','Bainbridge ferry':'ferry','Seattle Great Wheel':'wheel',
         'Pike Place Market':'market','Fish counter':'fishshop','Space Needle':'needle'}

WATER_RIDES={'Sport runabout on Commencement Bay':'speedboat','Motor yacht on Commencement Bay':'yacht','Sailboat on Commencement Bay':'sailboat',
             'Jet ski on Commencement Bay':'jet-ski'}
OUTINGS.update(WATER_RIDES)

# Manual drive starts in Sound map metres. The second point sets the approach
# heading, and the last point marks the exit on the opposite end of the tunnel.
SR99_DRIVES = {
    'sr99-northbound': ((-11812.0285, 40503.0690), (-11812.1, 40504.1), (-12507.6, 43739.2)),
    'sr99-southbound': ((-12519.7806, 43763.9897), (-12521.5, 43757.8), (-11837.5, 40757.1)),
}

def sr99_autopilot_route(outing):
    """Join the directed traffic paths from the outing spawn to its signed exit."""
    import json
    import sqlite3
    import zlib
    from contextlib import closing
    from pnw.regional_scenery import database_path

    ways = {
        'sr99-northbound': (635718966, 668520065, 548597250),
        'sr99-southbound': (1063049067, 548597251, 1010477876),
    }
    start, _, exit_point = SR99_DRIVES[outing]
    points = [start]
    with closing(sqlite3.connect(database_path().resolve().as_uri() + '?mode=ro', uri=True)) as db:
        for way in ways[outing]:
            row = db.execute('SELECT points FROM traffic_paths WHERE way=?', (way,)).fetchone()
            if row is None:
                raise ValueError('SR 99 autopilot requires the Puget Sound regional scenery')
            path = list(map(tuple, json.loads(zlib.decompress(row[0]))))
            if len(path) < 2 or (len(points) > 1 and points[-1] != path[0]):
                raise ValueError('Disconnected SR 99 traffic path in the installed scenery')
            points.extend(path if len(points) == 1 else path[1:])
    if math.dist(start, points[1]) > 30 or math.dist(exit_point, points[-1]) > 2:
        raise ValueError('SR 99 traffic path does not reach the expected portals')
    return tuple(points)


ROAD_RIDES={'Market delivery car':'car','Market motorcycle':'motorcycle','Market bicycle':'bicycle'}
ROAD_RIDES.update({f'Tacoma {kind}':f'tacoma-{kind}' for kind in ('car','motorcycle','bicycle')})
from pnw.scenic_highways import STARTS as SCENIC_DRIVES
TRAIL_RIDES={**{row[0]:key for key,row in SCENIC_DRIVES.items()},'ATV':'atv','Dirt bike':'dirt-bike','Dune buggy':'dune-buggy','Golf cart':'golf-cart','Moped':'moped'}
OUTINGS.update(TRAIL_RIDES)
ROAD_RIDES.update({'Market rental scooter':'scooter','Pickup':'pickup','Electric':'electric','Motorbike':'motorbike','Sports car to Tacoma':'sports-car'})
OUTINGS.update(ROAD_RIDES)
OUTINGS.update(ferries.TERMINAL_OUTINGS)
OUTINGS.update(rail.RIDES)
OUTINGS.update(market_visit.DESTINATIONS)

WHEEL=(47.6062,-122.3425)
OUTINGS.update({service.label:key for key,service in ferries.SERVICES.items()})
FERRY=ferries.SERVICES['ferry'].path
CROSSING=ferries.SERVICES['ferry'].crossing
DOCK_TIME=ferries.DOCK_TIME

def ferry_stop(elapsed,outing='ferry'):
    sailing=ferries.SERVICES[outing]
    end=sailing.dock(elapsed)
    return sailing.ports[end] if end is not None else None

def runway_geometry():
    # Threshold coordinates and widths from OurAirports runways.csv.
    for a,b,width in (((47.108898,-122.287003),(47.098918,-122.287278),18.29),
                      ((47.2747,-122.577004),(47.261135,-122.579335),30.48),
                      ((47.463799,-122.310997),(47.438,-122.310997),45.72),
                      ((47.463799,-122.307999),(47.431198,-122.307999),45.72),
                      ((47.463799,-122.318001),(47.440498,-122.318001),45.72)):
        x,z=location('sound',*a)
        ex,ez=location('sound',*b)
        yield x,z,math.atan2(ex-x,ez-z),math.hypot(ex-x,ez-z),width

@lru_cache(maxsize=1)
def taxi_path():
    hx,hz=HANGAR
    rx,rz,yaw,_,width=next(runway_geometry())
    tx,tz=rx+45*math.sin(yaw),rz+45*math.cos(yaw)
    return ((hx,hz-12),(hx,hz-34),(hx+25,hz-55),(hx+25,tz-28),
            (hx+13,tz),(tx+width,tz),(tx,tz))

def ride_pose(outing,elapsed):
    if outing in rail.RIDES.values():return rail.sample(outing,elapsed)[0]
    if outing=='wheel':
        x,z=location('sound',*WHEEL)
        phase=elapsed*math.tau/100.
        return x,z+23*math.sin(phase),1.45,-.04,4+23*(1-math.cos(phase))
    return ferries.SERVICES[outing].pose(elapsed)

def dive_world():
    """A small illustrative kelp bed, in local metres below the waterline."""
    from geometry import Vec,HeightField
    origin=Vec(-48,0,-48)
    heights=tuple(-11+1.4*math.sin(i*.42)+2*math.cos(j*.24+i*.13)
                  for j in range(33) for i in range(33))
    field=HeightField(33,33,origin,3.,3.,heights,'meters')
    mesh=array('f')
    def quad(a,b,c,d,color):
        for p in (a,b,c,a,c,d):mesh.extend((*p,*color,0.))
    def ground(i,j):return (-48+3*i,heights[j*33+i],-48+3*j)
    rng=random.Random(403)
    for j in range(32):
        for i in range(32):
            shade=rng.uniform(.85,1.)
            quad(ground(i,j),ground(i,j+1),ground(i+1,j+1),ground(i+1,j),
                 (.31*shade,.33*shade,.25*shade))
    for _ in range(220):
        x,z=rng.uniform(-46,46),rng.uniform(-46,46)
        y=field.height(x,z)
        length=rng.uniform(2,min(8,-y-.5));phase=rng.uniform(0,math.tau)
        for k in range(8):
            bottom=y+length*k/8;top=bottom+length/8
            a=x+.23*math.sin(phase+k*.5);b=x+.23*math.sin(phase+(k+1)*.5)
            quad((a-.035,bottom,z),(a+.035,bottom,z),(b+.035,top,z),(b-.035,top,z),(.29,.33,.12))
            dx=math.cos(phase+k)*.95;dz=math.sin(phase+k)*.95
            quad((b,top,z),(b+dx*.5,top+.23,z+dz*.5),(b+dx,top+.36,z+dz),
                 (b+dx*.5,top-.03,z+dz*.5),(.20,.32+.012*k,.10))
    count=len(mesh)//7
    return field,Vec(0,0,0),mesh,count,array('I',[0]),(),count,None

def build_world(outing,*,require_cache=False,prepare=False):
    from geometry import Vec
    from pnw.summit_detail import RegionalTerrain
    if outing in town_walk.TOWNS:return town_walk.world(outing)
    if town_walk.local_visit(outing):return town_walk.local_world(outing)
    if outing=='scuba':return dive_world()
    region='hoh' if outing=='hoh' else 'sound'
    if outing in market_visit.FLOORS:return market_visit.indoor(outing,prepare=prepare)
    raw=elevations(region)
    _,_,_,_,nx,nz=GRIDS[region]
    _,_,d=layout(region)
    field=RegionalTerrain(nx,nz,Vec(-(nx//2)*d,0,-(nz//2)*d),d,d,tuple(max(0,v) for v in raw),'meters')
    import os
    pilot=region=='sound' and os.environ.get('POCKET_UW_TERRAIN_PILOT')=='1'
    if pilot:
        from pnw.survey_ground import attach
        field=attach(field)
    elif region=='sound':
        from pnw.lowland_ground import attach
        field=attach(field)
    aerial=sound_aerial() if region=='sound' else None
    from pnw.river_scene_cache import regional_mesh
    road=getattr(field,'road_surface',None)
    mesh=regional_mesh(region,raw,aerial is not None,lambda:build_mesh(region,field,raw,aerial),
                       require_cache=require_cache,prepare=prepare,pilot=pilot,road_key=road.cache_key if road else b'',
                       ground_key=getattr(getattr(field,'inset',None),'cache_key',b''),
                       overview_key=getattr(field,'overview_key',b''))
    if prepare:return aerial is not None
    count=len(mesh)//7
    from pnw.park_wildlife import attach
    base_count=count
    if region=='sound':
        from pnw.seattle_places import ROAD_PAINT
        while base_count and abs(mesh[base_count*7-1]-ROAD_PAINT)<1e-7:
            base_count-=3
    indices,spans=attach(mesh) if region=='sound' else (array('I',[0]),())
    return field,Vec(0,0,0),mesh,count,indices,spans,base_count,aerial

def build_mesh(region,field,raw,aerial):
    from pnw.river_scene_cache import RegionalMesh
    mesh = terrain_grid_mesh(field, raw, aerial, region,buffer_type=RegionalMesh)
    mesh.anchors=array('f')
    anchor=None
    start=0
    def set_anchor(point=None):
        nonlocal anchor,start
        end=len(mesh)//7
        if anchor is not None and end>start:mesh.anchors.extend((start,end,*anchor))
        anchor,start=point,end
    if region=='sound':
        from pnw.elevation import surface
        from pnw.seattle_places import ROAD_PAINT,HIGHWAY_PAINT
        paint=array('f')
        def quad(points,color,material=0.):
            materials=material if isinstance(material,tuple) else (material,)*4
            colors=color if material==HIGHWAY_PAINT else (color,)*4
            a,b,c,d = (_VERTEX.pack(*point,*rgb,m) for point,rgb,m in zip(points,colors,materials))
            target=paint if material==ROAD_PAINT else mesh
            target.frombytes(a+b+c if c==d else a+b+c+a+c+d)
        def box(x,z,y,width,depth,height,color,material=0.,rotation=None):
            base=[(x+sx*width/2,y,z+sz*depth/2) for sx,sz in ((-1,-1),(1,-1),(1,1),(-1,1))]
            if rotation:
                c,s=rotation
                base=[(x+c*(px-x)-s*(pz-z),y,z+s*(px-x)+c*(pz-z)) for px,_,pz in base]
            top=[(px,y+height,pz) for px,_,pz in base]
            quad(top,color)
            for i in range(4):
                j=(i+1)%4
                shade=(.78,.91,.84,.69)[i]
                quad((base[i],base[j],top[j],top[i]),tuple(c*shade for c in color),material)
        from pnw.inland_water import shore_banks
        shore_banks(lambda x,z:surface(field,x,z),quad)
        hx,hz=HANGAR
        grey=(.54,.58,.58)
        for dx in (-17.,17.):box(hx+dx,hz,surface(field,hx+dx,hz)-1,.3,23,9,grey)
        box(hx,hz+11,surface(field,hx,hz+11)-1,34,.3,9,grey)
        floor=surface(field,hx,hz)
        # An open portal, pitched metal roof and exposed transverse frames.
        for side in (-1,1):
            edge=hx+side*17.5
            quad(((edge,floor+7.8,hz-12),(edge,floor+7.8,hz+12),
                  (hx,floor+10.5,hz+12),(hx,floor+10.5,hz-12)),(.38,.44,.46))
        for dz in (-11.,-4.,4.,11.):
            box(hx,hz+dz,floor+7.5,34,.20,.24,(.38,.27,.18))
            for dx in (-14.,-7.,0.,7.,14.):
                roof=10.4-abs(dx)*.155
                box(hx+dx,hz+dz,floor+7.7,.11,.14,roof-7.7,(.44,.32,.21))
            box(hx,hz+dz,floor+7.4,2.8,.34,.10,(.99,.92,.70))
        for dx in range(-14,16,4):
            box(hx+dx,hz+10.76,floor+3.8,2.9,.1,1.35,(.53,.66,.68))
        quad(tuple((hx+dx,surface(field,hx+dx,hz+dz)+.05,hz+dz)
                   for dx,dz in ((-17,-16),(17,-16),(17,11),(-17,11))),(.43,.44,.43))
        for kind,(dx,_) in BAYS.items():
            parked_start=len(mesh)
            # Parked silhouettes: a swept jet and a straight high-wing trainer.
            x=hx+dx
            y=surface(field,x,hz)+1.3
            jet=kind=='hangar-jet'
            color=(.65,.69,.72) if jet else (.85,.80,.65)
            rings=[]
            for zz,r in ((-5.4,.035),(-2,.67),(0,.8),(2.3,.58),(5.2,.14)):
                rings.append([(x+r*math.cos(k*math.tau/12),y+r*math.sin(k*math.tau/12),hz+zz) for k in range(12)])
            for a,b in zip(rings,rings[1:]):
                for k in range(12):
                    shade=.76+.24*math.sin((k-.5)*math.tau/12)
                    quad((a[k-1],a[k],b[k],b[k-1]),tuple(c*shade for c in color))
            for side in (-1,1):
                tip=side*(5.5 if jet else 6.)
                yy=y+(.1 if jet else .68)
                sweep=2.2 if jet else -.65
                quad(((x,yy,hz-1.6),(x+tip,yy,hz+sweep),(x+tip,yy,hz+sweep+.68),(x,yy,hz+1.6)),color)
                quad(((x,y,hz+3.),(x+side*2.4,y,hz+4.),(x+side*2.2,y,hz+4.65),(x,y,hz+4.6)),color)
                box(x+side,hz+.6,y-1.4,.25,.65,.62,(.09,.10,.11))
            quad(((x,y,hz+2.5),(x,y+2.1,hz+4.3),(x,y+2.0,hz+4.8),(x,y,hz+4.8)),(.21,.37,.47))
            box(x,hz-1.1,y+.45,.97,1.65,.43,(.19,.31,.36))
            if not jet:
                box(x,hz-5.4,y-.95,.13,.12,1.9,(.16,.18,.19))
                box(x,hz-5.42,y-.11,.14,.14,.22,(.91,.59,.21))
            # Tag the parked airframe so the cockpit camera can occupy its bay.
            for vertex in range(parked_start+6,len(mesh),7):mesh[vertex]=.311 if jet else .310
        # Vertical metal siding, sliding door tracks and maintenance benches.
        for side in (-1,1):
            for dz in range(-11,12):
                box(hx+side*16.76,hz+dz,floor,.12,.10,7.7,(.42,.47,.48))
            box(hx+side*13,hz-11.8,floor+7.75,8,.25,.28,(.21,.23,.23))
            box(hx+side*13,hz+8.4,floor,4.,1.1,.93,(.20,.28,.29))
            box(hx+side*13,hz+8.4,floor+.93,4.2,1.25,.09,(.50,.48,.42))
        # Reconstructed apron and taxiway; the runway threshold is georeferenced.
        for (x,z),(ex,ez) in zip(taxi_path(),taxi_path()[1:]):
            length=math.hypot(ex-x,ez-z)
            dx,dz=(ex-x)/length,(ez-z)/length
            for begin in range(0,math.ceil(length),6):
                end=min(begin+6,length)
                for width,offset,color in ((6.,.075,(.32,.33,.32)),(.095,.10,(.91,.73,.18))):
                    corners=[]
                    for t,side in ((begin,-1),(begin,1),(end,1),(end,-1)):
                        px,pz=x+t*dx+side*width*dz,z+t*dz-side*width*dx
                        corners.append((px,surface(field,px,pz)+offset,pz))
                    quad(corners,color)
        # Runway asphalt and paint are projected onto the active terrain in
        # rainier_scene, using the same threshold geometry as aircraft rollout.
        from pnw.seattle_places import sound_landmarks
        sound_landmarks(lambda x,z:surface(field,x,z),quad,box)
        from pnw.freight import track_mesh
        track_mesh(lambda x,z:surface(field,x,z),quad)
        rail.mesh(lambda x,z:surface(field,x,z),quad,box)
        from pnw.seattle_places import waterfront_piers
        waterfront_piers(lambda x,z:surface(field,x,z),quad)
        x,z=location('sound',*WHEEL)
        base=field.height(x,z)+27
        # Two rims, axle braces and radial spokes facing Elliott Bay.
        def beam(a,b,width,color):
            dx,dy,dz=(v-u for u,v in zip(a,b))
            length=math.hypot(dy,dz) or 1.
            uy,uz=width*dz/length,-width*dy/length
            for point,side in ((a,-1),(a,1),(b,-1),(b,-1),(a,1),(b,1)):
                mesh.extend((point[0],point[1]+side*uy,point[2]+side*uz,*color,0.))
        for side in (-1,1):
            xx=x+side*2.
            for j in range(48):
                a=j*math.tau/48;b=(j+1)*math.tau/48
                tip=(xx,base+24*math.cos(a),z+24*math.sin(a))
                beam(tip,(xx,base+24*math.cos(b),z+24*math.sin(b)),.45,(.89,.89,.84))
                if j%2==0:beam((xx,base,z),tip,.13,(.70,.76,.78))
            for foot in (-1,1):beam((xx,base-26,z+foot*10),(xx,base,z),.65,(.42,.48,.51))
        for j in range(32):
            a=j*math.tau/32
            zz=z+24*math.sin(a)
            y=base+24*math.cos(a)-2.4
            box(x,zz,y,3.8,2.3,1.15,(.80,.83,.81))
            box(x,zz,y+1.15,3.5,2.,1.05,(.24,.38,.45))
            box(x,zz,y+2.2,3.8,2.3,.18,(.84,.85,.80))
        from pnw import pike_market
        from pnw.seattle_places import arcade_origin,buildings,roadside_trees,space_needle,streets
        def ground(x,z):return surface(field,x,z)
        pike_market.build(arcade_origin(),ground,quad,set_anchor)
        streets(ground,quad,field)
        from pnw.seattle_places import corridor_path,lamp_verge
        last_lamp=-100.
        for start,x,z,dx,dz,length,_,kind,width in corridor_path()[0]:
            spacing=95. if kind=='freeway' else 43.
            at=max(start,last_lamp+spacing)
            while at<start+length:
                verge=lamp_verge(x+dx*(at-start),z+dz*(at-start),dx,dz,width,freeway=kind=='freeway')
                last_lamp=at;at+=spacing
                if not verge:continue
                px,pz=verge
                py=ground(px,pz)
                box(px,pz,py,.16,.16,7.2,(.38,.41,.42))
                box(px-dz*.65,pz+dx*.65,py+7.15,.13,1.55,.13,(.40,.43,.44),rotation=(dx,-dz))
                box(px-dz*1.35,pz+dx*1.35,py+7.04,.54,.42,.12,(.98,.84,.59),.247)
        roadside_trees(ground,quad)
        buildings(ground,quad,set_anchor)
        space_needle(ground,quad)
        market_visit.outdoor(ground,quad,box)
        mesh.extend(paint)
    else:
        from pnw.forest_floor import broadleaf_clump,nurse_log,fern
        rng=random.Random(47861)
        def face(a,b,c,color,material=0.,*,across=None):
            materials=material if isinstance(material,tuple) else (material,)*3
            r,g,b0=(k/255 for k in color)
            for v,m,u in zip((a,b,c),materials,across if across is not None else (r,r,r)):
                mesh.extend((v.x,v.y,v.z,u,g,b0,m))
        from pnw.river_camp import HOH_PERCH,tree_octopus,rainforest_tree
        from pnw.elevation import surface
        x,z=HOH_PERCH
        y=surface(field,x,z)
        from pnw.rainier_habitat import rain_trees
        from pnw.forest_floor import rain_grove
        def bed(x,z):return surface(field,x,z)
        rain_grove(bed,face,rain_trees())
        rainforest_tree(x,y,z,face)
        tree_octopus(x,y,z,face)
        # Low salal and fern beds break up the forest floor without
        # filling the footpath through the centre of the clearing.
        floor=random.Random(497)
        for _ in range(16):
            side=floor.choice((-1,1))
            z=floor.uniform(-6,39)
            x=1.35*math.sin(z*.132)-.104*z+side*floor.uniform(4.2,12)
            angle=floor.uniform(-.9,.9)
            nurse_log(x,z,math.sin(angle),math.cos(angle),bed,face,floor)
        for _ in range(270):
            z=floor.uniform(-8,40)
            x=1.35*math.sin(z*.132)-.104*z+floor.choice((-1,1))*floor.uniform(1.48,4.8)
            fern(x,z,bed(x,z),floor.uniform(.43,1.2),face,floor,compact=True)
        for _ in range(92):
            x=floor.uniform(-24,24)
            z=floor.uniform(-10,32)
            if abs(x)<2 or math.hypot(x-HOH_PERCH[0],z-HOH_PERCH[1])<1.5:continue
            for _ in range(4):
                px,pz=x+floor.uniform(-1,1),z+floor.uniform(-1,1)
                fern(px,pz,surface(field,px,pz),floor.uniform(.82,1.64),face,floor,compact=True)
        # Layers of salal around established roots, leaving room on the
        # approach side for the path and a clear view of the lower limbs.
        for _ in range(68):
            a=floor.uniform(.35,5.32)
            r=floor.uniform(1.,3.7)
            px=HOH_PERCH[0]+r*math.cos(a)
            pz=HOH_PERCH[1]+1.28+r*math.sin(a)
            py=surface(field,px,pz)
            broadleaf_clump(px,py,pz,floor.uniform(.45,1.25),(71,119,51),face,floor)
            fern(px,pz,py,floor.uniform(.69,1.37),face,floor,compact=True)
        # Clumps within the opening sightline give the rainforest a middle
        # storey. Keep an irregular gap through the centre for the walker.
        for _ in range(85):
            z=rng.uniform(-15,40)
            x=rng.choice((-1,1))*rng.uniform(1.8,18)+1.15*math.sin(z*.22)
            y=field.height(x,z)
            if rng.random()<.67:fern(x,z,y,rng.uniform(.7,1.55),face,rng,compact=True)
            else:broadleaf_clump(x,y,z,rng.uniform(.55,1.1),(73,113,57),face,rng)
        for _ in range(40):
            x,z=rng.uniform(-80,80),rng.uniform(-80,80)
            a=rng.random()*math.tau
            nurse_log(x,z,math.sin(a),math.cos(a),field.height,face,rng)
            for _ in range(3):
                px,pz=x+rng.uniform(-2,2),z+rng.uniform(-2,2)
                fern(px,pz,field.height(px,pz),rng.uniform(.6,1.4),face,rng,compact=True)
    return mesh

def survey_photo_vertices(field, raw, np):
    """Pack a complete indexed photo grid in array operations on the survey worker."""
    heights=np.asarray(field.values,dtype=np.float64).reshape(field.nz,field.nx)
    padded=np.pad(heights,1,mode='edge')
    dx=(padded[1:-1,2:]-padded[1:-1,:-2])/(2*field.dx)
    dz=(padded[2:,1:-1]-padded[:-2,1:-1])/(2*field.dz)
    shade=np.clip(.88+.52*(dx-dz),.45,1.2)
    water=np.asarray(raw).reshape(heights.shape)<=0
    land=np.where(heights[:,:,None]>2400,_SNOW_COLOR,_LAND_COLOR)
    vertices=np.empty((field.nz,field.nx,7),dtype=np.float32)
    vertices[:,:,0]=field.origin.x+np.arange(field.nx,dtype=np.float64)*field.dx
    vertices[:,:,1]=heights
    vertices[:,:,2]=(field.origin.z+np.arange(field.nz,dtype=np.float64)*field.dz)[:,None]
    vertices[:,:,3:6]=np.where(water[:,:,None],_WATER_COLOR,land)*shade[:,:,None]
    vertices[:,:,6]=.219
    mesh=array('f')
    mesh.frombytes(memoryview(vertices).cast('B'))
    return mesh


def terrain_grid_mesh(field, raw, aerial, region, *, photo=False, indexed=False,buffer_type=array):
    from pnw.native_geometry import terrain
    nx,nz=field.nx,field.nz
    child=getattr(field,'survey',None) or (getattr(field,'inset',None) if hasattr(field,'covered') else None)
    land_material = .974 if region=='hoh' else .197
    if indexed or not child:
        land=.219 if photo else .216 if aerial is not None else land_material
        palette=(*_WATER_COLOR,.219 if photo else .20,*_SNOW_COLOR,land,*_LAND_COLOR,land)
        packed=terrain(field,raw,palette,indexed,buffer_type)
        if packed is not None:return packed
    if indexed and photo:
        try:import numpy as np
        except ImportError:pass
        else:return survey_photo_vertices(field,raw,np)
    d=field.dx
    mesh=buffer_type('f')
    if child:left,bottom,right,top=field.covered
    rows=[]
    for j in range(nz):
        row=[]
        for i in range(nx):
            k=j*nx+i
            y=field.values[k]
            dx=(field.values[j*nx+min(nx-1,i+1)]-field.values[j*nx+max(0,i-1)])/(2*d)
            dz=(field.values[min(nz-1,j+1)*nx+i]-field.values[max(0,j-1)*nx+i])/(2*field.dz)
            shade=max(.45,min(1.2,.88+.52*(dx-dz)))
            color=_WATER_COLOR if raw[k]<=0 else _SNOW_COLOR if y>2400 else _LAND_COLOR
            material = .20 if raw[k]<=0 else .216 if aerial is not None else land_material
            if photo:material=.219
            r,g,b = color
            row.append(_VERTEX.pack(field.origin.x+i*d,y,field.origin.z+j*field.dz,
                                    r*shade,g*shade,b*shade,material))
        rows.append(row)
    if indexed:
        for row in rows:mesh.frombytes(b"".join(row))
        return mesh
    # Keep 384-vertex culling batches spatially compact in both dimensions.
    for z0 in range(0,nz-1,8):
        for x0 in range(0,nx-1,8):
            vertices=[]
            for j in range(z0,min(nz-1,z0+8)):
                a,b=rows[j:j+2]
                for i in range(x0,min(nx-1,x0+8)):
                    if child and left<=i<right and bottom<=j<top:continue
                    vertices.extend((a[i],b[i],a[i+1],a[i+1],b[i],b[i+1]))
            mesh.frombytes(b''.join(vertices))
    if child:
        if hasattr(child,'ground'):mesh.extend(child.ground(aerial))
        else:mesh.extend(terrain_grid_mesh(child,child.values,aerial,region,photo=photo))
    return mesh


def is_road_ride(kind):
    return kind in ROAD_RIDES.values() or kind in TRAIL_RIDES.values() or kind in SR99_DRIVES


class StreetRide:
    """First-person street ride with an optional flower delivery at the market."""

    @property
    def door_station(self):
        """Longitudinal position of the front seat relative to the vehicle centre."""
        if getattr(self,"chassis",None):return 1.76
        return {5:1.30,11:4.55,12:4.85,17:.34,62:.34,18:.16}.get(self.actor_kind,.22)

    def strike_walkers(self,previous,elevation,people,on_hit):
        from pnw.traffic import BODY_SIZE
        from pnw.vehicle_impact import Body,contact
        length=BODY_SIZE.get(self.actor_kind,(2.2,1.45))[0]
        car=Body(*previous,self.heading,0.,0.,0.,1500.,length,.36 if self.actor_kind in (13,19,57) else .95)
        dx,dz=self.x-car.x,self.z-car.z
        distance=math.hypot(dx,dz)
        candidates=[p for p in people if abs(p.elevation-elevation)<1.8 and
                    math.hypot(p.x-car.x,p.z-car.z)<length+distance+1.5]
        if not candidates or distance < 1e-6:return
        steps=max(1,math.ceil(distance/.35))
        for step in range(1,steps+1):
            car.x=previous[0]+dx*step/steps
            car.z=previous[1]+dz*step/steps
            hit=[p for p in candidates if contact(car,p)]
            if not hit:continue
            for person in hit:
                on_hit(person,abs(self.speed),math.atan2(dx,dz))
                if abs(self.speed)>=2.:
                    self.speed*=.95 if car.radius>.5 else .74
            candidates=[p for p in candidates if p not in hit]
            if not candidates:return

    def __init__(self,kind,*,planned=False):
        import os
        from pnw.seattle_places import delivery_route,street_lines,tacoma_corridor
        self.overhead=False
        self.rear_view=False
        self.tunnel_drive = kind in SR99_DRIVES
        self.kind = 'car' if self.tunnel_drive else kind.removeprefix('tacoma-')
        fleet={'beetle':61,'pickup':17,'electric':18,'motorbike':19,'atv':39,'dirt-bike':40,'dune-buggy':41,'golf-cart':42,'moped':43}
        self.overhead=kind in TRAIL_RIDES.values() or self.kind in ('bicycle','motorcycle','scooter')
        self.scenic=SCENIC_DRIVES.get(kind)
        if kind in fleet or self.scenic:self.kind='sports-car'
        self.assist=os.environ.get('POCKET_DRIVE_ASSIST')=='1' or os.environ.get('POCKET_KID_MODE')=='1'
        if self.tunnel_drive:
            self.route = SR99_DRIVES[kind]
            self.assist = False
        elif kind.startswith('tacoma-'):
            self.route = next(points for name,_,points,_,_ in street_lines('tacoma') if name=='Dock Street' and len(points)>=30)
        else:
            self.route = delivery_route()
        if self.kind=='sports-car':
            lines=tacoma_corridor()
            self.route=lines[0][2]+tuple(p for line in lines[1:] for p in line[2][1:])
            self.road_names=tuple(name for name,_,points,_,_ in lines for _point in points[1:])
        elif self.kind in ('bicycle','scooter') and not kind.startswith('tacoma-'):
            self.route=self.route[2:]
        if self.scenic:
            from pnw.scenic_highways import start
            self.route=start(kind)
            self.assist=False
        if kind=='golf-cart':
            gx,gz=market_visit.site('golf')
            self.route=((gx-5,gz-10),(gx-5,gz+25))
            self.assist=False
        self.delivery_goal = self.route[-1] if kind.removeprefix('tacoma-') in ('car','motorcycle','bicycle','scooter') else None
        self.parked_motion = None
        self.x,self.z=self.route[0]
        self.leg=1
        self.heading=self.bearing(self.route[1])
        self.chase_heading=self.heading
        self.bridge_roads=None
        self.bore_map=None
        self.speed=self.steer=self.bank=self.fork=self.pedal_phase=self.pedal_sway=0.
        self.suspension=0.
        self.suspension_rate=0.
        self.acceleration=self.engine_load=self.body_roll=0.
        self.loose=False
        self.ice=0.
        self.gear=1
        self.rpm=850.
        self.wetness=0.
        self.braking=False
        self.brake_pressure=0.
        self.brake_hold=False
        self.tyre_squeal=0.
        self.beam_setting=0
        self.slip=self.spin=self.damage=0.
        self.actor_kind=fleet.get(kind,10) if self.kind=="sports-car" else {'motorcycle':19,'bicycle':13,'scooter':57}.get(self.kind,5)
        if self.tunnel_drive:self.actor_kind=14  # passenger sedan on the tunnel outing
        self.paint=0
        self.siren=False
        self.stop_target=None
        self.tuned=False
        self.shop_target=None
        self.shop_route=()
        self.autopilot=None
        self.trip=None
        self.simulation_rate=1.
        self.rate_sample_key=None
        self.rate_wall=self.rate_world=0.
        self.crossing=self.trip_slip=None
        self.effective_rate=None
        self.autopilot_max=False
        self.aggressive=False
        self.taken_paint=None
        self.hidden_time=0.
        self.seen_at_shop=False
        self.can_see_driver=True
        self.fuel_use=False
        self.fuel=1.
        self.poi_target=None
        self.cruise=self.delivered=False
        self.keys=set()
        self.contact=None
        self.drag=(0.,0.)
        self.menu=False
        self.patrol=None
        self.patrol_motion=None
        if self.kind=='sports-car' and not planned and not self.assist and not self.scenic:
            # A fictional encounter at the start of the southbound freeway.
            freeway=next(points for _,kind,points,_,_ in tacoma_corridor() if kind=='freeway')
            x,z=freeway[0]
            self.patrol_heading=math.atan2(freeway[1][0]-x,freeway[1][1]-z)
            self.patrol=(x+5*math.cos(self.patrol_heading),z-5*math.sin(self.patrol_heading))
            self.pursuit='parked'
            self.tracks=deque()

    def alert_patrol(self,traffic=(),incident=False,*,theft=False):
        if self.patrol is None and (incident or theft):
            from pnw.coastal_sites import sites
            here=(self.x,self.z)
            self.patrol=min(((u,v) for kind,_,u,v,_ in sites() if kind=='police' and math.dist((u,v),here)>250),
                            key=lambda p:math.dist(p,here),default=None)
            self.patrol_heading=0.
            self.pursuit='Clear'
            self.tracks=deque()
        if not self.patrol or self.pursuit in ('reported','responding','following'):return
        if incident and self.pursuit=='At collision' and math.dist((self.x,self.z),self.report)<35:return
        self.hidden_time=0.
        self.seen_at_shop=False
        self.collision_report=incident
        # Dispatch to the reported location. Never convert a nearby civilian
        # into a cruiser or move an officer into view at the moment of a theft.
        self.report=(self.x,self.z)
        self.dispatch_delay=6.+abs(round(self.x+self.z))%6
        self.tracks.clear()
        self.pursuit='reported'

    def patrol_body(self,previous,dt,height,reach):
        if not self.patrol or math.dist(self.patrol,(self.x,self.z))>reach:return None
        if self.patrol_motion:return self.patrol_motion
        from pnw.vehicle_impact import Body
        px,pz=self.patrol
        vx,vz=(0.,0.)
        if previous and dt and math.dist(previous,self.patrol)<=34*dt:
            vx,vz=(px-previous[0])/dt,(pz-previous[1])/dt
        return Body(px,pz,self.patrol_heading,vx,vz,0.,1800.,2.33,.98,elevation=height(px,pz))

    def advance_patrol(self,dt):
        if self.patrol is None:return
        if self.patrol_motion:
            body=self.patrol_motion
            body.coast(dt)
            self.patrol=(body.x,body.z)
            self.patrol_heading=body.heading
            if math.hypot(body.vx,body.vz)<.1:
                self.patrol_motion=None
                self.tracks.clear()
                self.pursuit='Clear'
            return
        x,z=self.patrol
        gap=math.hypot(self.x-x,self.z-z)
        if self.pursuit=='reported':
            self.dispatch_delay-=dt
            if self.dispatch_delay>0:return
            from pnw.coastal_sites import sites
            from pnw.street_map import road_route
            local_unit=math.dist(self.patrol,self.report)<750
            start=self.patrol if local_unit else min(
                ((u,v) for kind,_,u,v,_ in sites() if kind=='police' and math.dist((u,v),(self.x,self.z))>250),
                key=lambda p:math.dist(p,self.report),default=self.patrol)
            path=()
            if self.collision_report and not local_unit:
                from pnw.street_rescue import road_approach
                path=road_approach(start,self.report)
            if not path and math.dist(start,self.report)<4000:
                path=road_route(start,self.report)
            if not path or (not self.collision_report and not local_unit and math.dist(path[0],(self.x,self.z))<220):
                self.pursuit='Clear'
                return
            if not local_unit:self.patrol=path[0]
            self.tracks.extend(path)
            self.search_time=12.
            self.pursuit='responding'
            return
        if self.pursuit=='responding':
            if getattr(self,'collision_report',False):
                if math.dist(self.patrol,self.report)<17. or not self.tracks:
                    self.pursuit='At collision'
                    self.tracks.clear()
                else:self.move_patrol(dt*12.)
                return
            if gap<48 and getattr(self,'can_see_driver',True):
                self.tracks.clear()
                self.pursuit='following'
            elif not self.tracks:
                self.search_time-=dt
                if self.search_time<=0:self.pursuit='Clear'
                return
            else:
                self.move_patrol(dt*16.)
                return
        if self.pursuit=='parked':
            if gap>24 or self.speed<24:return
            self.pursuit='following'
        if self.pursuit=='Traffic stop' and abs(self.speed)>1:self.pursuit='following'
        if self.pursuit!='following':return
        if gap>160 or not self.can_see_driver:
            # Search the last visible trail. Never append a hidden player's position.
            self.hidden_time+=dt
            self.move_patrol(dt*16.)
            if self.hidden_time>=12.:
                self.pursuit='Clear'
                self.tracks.clear()
            return
        self.hidden_time=0.
        if gap<6 and abs(self.speed)<1:
            self.pursuit='Traffic stop'
            self.tracks.clear()
            return
        here=(self.x,self.z)
        if not self.tracks or math.dist(self.tracks[-1],here)>3:self.tracks.append(here)
        self.move_patrol(min(dt*33,max(0.,gap-5.7)))

    def move_patrol(self,travel):
        x,z=self.patrol
        while self.tracks and travel>0:
            px,pz=self.tracks[0]
            distance=math.hypot(px-x,pz-z)
            if distance>.01:self.patrol_heading=math.atan2(px-x,pz-z)
            check=getattr(self,'patrol_blocked',None)
            if distance and check:
                t=min(1.,travel/distance)
                if check(x+(px-x)*t,z+(pz-z)*t,self.patrol_heading):break
            if travel<distance:
                x+=(px-x)*travel/distance
                z+=(pz-z)*travel/distance
                break
            travel-=distance
            x,z=self.tracks.popleft()
        self.patrol=(x,z)

    def bearing(self,point):
        return math.atan2(point[0]-self.x,point[1]-self.z)

    def cancel_input(self):
        self.keys.clear()
        self.contact=None
        self.drag=(0.,0.)

    @property
    def disabled(self):
        return self.damage>=.9

    def steering_geometry(self,speed):
        if getattr(self,"chassis",None):return self.chassis.steering(speed)
        two_wheels=self.actor_kind in (13,19,40,43,57)
        wheelbase={'car':2.6,'motorcycle':1.45,'bicycle':1.1,'scooter':1.,'sports-car':2.65}[self.kind]
        wheelbase={61:2.40,19:1.45,39:1.25,40:1.44,41:2.1,42:1.65,43:1.2}.get(self.actor_kind,wheelbase)
        steer_angle=.48/(1.+abs(speed)*.075)
        if self.kind=='car' and not two_wheels:
            # Full lock while parking, bounded lateral acceleration at road speed.
            steer_angle=min(steer_angle,math.atan2(7.5*wheelbase,speed**2))
        if two_wheels:
            # Limit lateral acceleration as speed rises. At walking pace the
            # fork still reaches full lock for tight turns.
            max_bank=.32 if self.actor_kind==57 else .63
            steer_angle=min(.48,math.atan(9.81*math.tan(max_bank)*wheelbase/max(.01,speed**2)))
        return wheelbase,steer_angle

    def toggle_autopilot_speed(self):
        self.autopilot_max=not self.autopilot_max
        if self.autopilot:self.autopilot.vehicle_max=self.autopilot_max
        return 'Autopilot speed · '+('Vehicle max' if self.autopilot_max else 'Route speed')

    def start_trip(self,trip,blocked=None):
        from pnw.road_autopilot import RouteDriver
        self.trip=trip
        self.simulation_rate=trip.rate
        self.shop_route=trip.route
        self.poi_target=trip.name,trip.route[-1]
        self.delivery_goal=None
        self.assist=False
        # An address can snap to a driveway beside or inside a mapped building.
        # Only the initial spawn may move to clear pavement near that address.
        distance=0.
        for leg,(a,b) in enumerate(zip(trip.route,trip.route[1:])):
            length=math.dist(a,b)
            sn,cs=(b[0]-a[0])/length,(b[1]-a[1])/length
            along=0.
            while along<length and distance+along<=25.:
                x=a[0]+sn*along+cs*RouteDriver.home_offset
                z=a[1]+cs*along-sn*RouteDriver.home_offset
                if blocked is None or not blocked(leg,x,z,sn,cs):
                    self.x,self.z=x,z
                    self.heading=self.chase_heading=math.atan2(sn,cs)
                    self.toggle_autopilot()
                    self.autopilot.leg=leg
                    return
                along+=1.
            distance+=length
            if distance>25.:break
        raise ValueError('No clear departure lane near this address. Choose a nearby street.')

    def toggle_autopilot(self):
        if self.crossing:return self.hint()
        from pnw.road_autopilot import RouteDriver,highway_cruise
        if self.disabled:return 'Vehicle disabled · E to exit for a tow'
        if self.autopilot:
            self.autopilot=None
            return 'Autopilot off'
        if self.assist or len(self.shop_route)<2:return 'Choose a mapped destination in Places'
        tunnel_route=self.tunnel_drive and self.shop_route is self.route
        pilot=RouteDriver(self.shop_route,self.x,self.z,self.heading,limit=highway_cruise(45.) if tunnel_route else None,
                          limits=self.trip.limits if self.trip and self.shop_route is self.trip.route else None)
        if pilot.leg is None:return 'Join the marked route facing the destination'
        self.cruise=False
        pilot.steering_geometry=self.steering_geometry
        pilot.vehicle_max=self.autopilot_max
        self.autopilot=pilot
        return 'Autopilot on'

    def toggle_accelerator(self):
        if self.crossing:return self.hint()
        if self.autopilot:self.autopilot=None
        else:self.cruise=not self.cruise

    def maximum_speed(self):
        maximum={'car':12.,'motorcycle':16.,'bicycle':6.,'scooter':5.5,'sports-car':62.}[self.kind]
        maximum={5:33.,61:32.,11:25.,12:29.,17:40.,62:32.,18:51.,19:44.,39:20.,40:31.,41:36.,42:8.,43:14.,9:58.}.get(self.actor_kind,maximum)
        if self.tunnel_drive and self.actor_kind==14:maximum=32.
        if self.kind=='motorcycle':maximum=16.
        if getattr(self,'chassis',None):maximum=self.chassis.limit
        if self.tuned:maximum*=1.12
        return 0. if self.disabled else maximum*(1.-.60*self.damage**2)

    def driveline(self,dt,change,turn):
        """Load transfer and automatic gearbox shared by audio and instruments."""
        if dt<=0 or not self.has_cabin:return
        response=-math.expm1(-8.*dt)
        self.acceleration+=(max(-11.,min(9.,change/dt))-self.acceleration)*response
        lateral=self.speed*math.remainder(turn,math.tau)/dt
        truck=getattr(self,'chassis',None)
        stiffness=.003 if self.actor_kind==10 else .005
        if truck:stiffness=.012 if truck.sweep else .014
        self.body_roll+=(max(-.045,min(.045,lateral*stiffness))-self.body_roll)*response
        speed=abs(self.speed)
        load=max(0.,min(1.,self.acceleration*.17+speed*speed*.00022))
        self.engine_load+=(load-self.engine_load)*response
        if self.actor_kind==18:
            self.gear=-1 if self.speed<-.1 else 1
            self.rpm=speed*260
            return
        # Separate shift points keep a steady cruise from hunting between gears.
        shifts=(3.,5.2,8.,11.8,16.) if truck else (8.,14.,21.,30.,40.)
        if self.speed<-.1:self.gear=-1
        else:
            self.gear=max(1,self.gear)
            while self.gear<6 and speed>shifts[self.gear-1]:self.gear+=1
            while self.gear>1 and speed<shifts[self.gear-2]*.85:self.gear-=1
        ratio=(3.4,2.25,1.6,1.22,.97,.78)[abs(self.gear)-1]
        if truck:
            # Low-range diesel automatic, with a governed hydraulic PTO.
            idle=1350. if self.working else 680.
            self.rpm=max(idle,min(2650.,speed*ratio*147+load*370))
            return
        self.rpm=max(850.,min(6900.,speed*ratio*93+load*550))

    def road_condition(self,weather,winter,covered,exposed,dt):
        self.wetness=0. if covered else {2:.55,5:1.,6:1.32}.get(weather,0.)
        # A snow-covered exposed deck can freeze before the approach.
        # Blend over the axle crossing instead of stepping the tyre forces.
        target=float(weather==6 and winter and exposed and not covered)
        self.ice+=(target-self.ice)*(-math.expm1(-max(0.,dt)*4.))

    def advance(self,dt,sticks,traffic_speed=math.inf):
        steer=max(-1.,min(1.,sticks[0]+self.drag[0]+('right' in self.keys)-('left' in self.keys)))
        pedal=max(-1.,min(1.,-sticks[1]+self.drag[1]+('up' in self.keys)-('down' in self.keys)))
        empty=self.fuel_use and self.fuel<=0.
        if self.disabled or empty:
            self.autopilot=None
            self.cruise=False
            pedal=min(0.,pedal)
        maximum=self.maximum_speed()
        target=(pedal if pedal else float(self.cruise))*maximum
        grip=1.-.32*self.wetness
        if self.loose:grip=min(grip,.72)
        grip=min(grip,1.-.63*self.ice)
        truck=getattr(self,'chassis',None)
        braking_limit=truck.brakes()*grip if truck else {11:6.5,12:6.,13:6.,57:4.5}.get(self.actor_kind,10.5)*grip
        if self.autopilot:
            if abs(steer)>.12 or abs(pedal)>.12 or self.autopilot.route is not self.shop_route:
                self.autopilot=None
            else:
                self.autopilot.advance_lane(dt,self.speed)
                self.autopilot.stop_deceleration=min(2.5,.74*braking_limit)
                command=self.autopilot.controls(self.x,self.z,self.heading,self.speed,traffic_speed)
                if command is None:
                    self.autopilot=None
                    if abs(self.speed)<.35:self.speed=0.
                else:
                    steer,limit=command
                    target=min(maximum,limit)
                    overspeed=self.speed-target
                    # Use ordinary service braking to adjust cruise speed. Keep
                    # full braking available for an unexpectedly close obstacle.
                    # The route planner expects 2.5 m/s² for a scheduled stop.
                    # Command deceleration, allowing for brake ramp-up, then
                    # convert it to pedal travel for this vehicle and surface.
                    service=min(3.36,overspeed*1.8)/braking_limit
                    urgent=max(0.,self.speed-traffic_speed-1.5)*.23
                    pedal=1. if overspeed<=.2 else -min(1.,service+urgent)
        if self.assist:target=max(0.,min(5.,target))
        else:target=max(-2.5,target)
        change=(target-self.speed)*(-math.expm1(-dt*(3 if target==0 else 1.4)))
        if truck:
            limit=truck.acceleration(self.speed)*grip
            change=max(-dt*(limit if self.speed<=0 else braking_limit),min(limit*dt,change))
        elif self.kind=='sports-car' or self.tunnel_drive or self.actor_kind==5:
            acceleration={61:2.4,11:2.,12:1.5,17:4.,62:3.,18:9.}.get(self.actor_kind,3.5 if self.kind=='car' else 7.)
            change=max(-11*dt,min(acceleration*(1.3 if self.tuned else 1.)*dt,change))
        pressure=max(0.,-pedal)
        self.brake_pressure+=(pressure-self.brake_pressure)*(-math.expm1(-dt*(8 if truck else 18)))
        if pressure==0:self.brake_hold=False
        elif self.speed>.2:self.brake_hold=True
        self.braking=self.brake_hold and pressure>0.
        self.tyre_squeal=0.
        if self.braking:
            change=-min(max(0.,self.speed),braking_limit*self.brake_pressure*dt)
            self.tyre_squeal=max(0.,(self.brake_pressure-.72)/.28)*min(1.,self.speed/8)
        elif not pedal and not self.cruise and self.speed>0:
            change=-min(self.speed,(.35+.0009*self.speed**2)*dt)
        if change<0 and self.speed>0 and self.wetness:
            change=max(change,-dt*(11.-4.*self.wetness))
        if self.has_cabin and (self.wetness or self.loose or self.ice):
            change=max(-braking_limit*dt,min(8.5*grip*dt,change))
        if empty:
            # No powered reverse through a brake input at zero fuel.
            change=max(-self.speed,min(0.,change)) if self.speed>=0 else min(-self.speed,2.*dt)
        self.speed+=change
        if self.fuel_use:
            from pnw.fuel import consume
            consume(self,self.speed*dt)
        self.steer+=(steer-self.steer)*(-math.expm1(-dt*(3.7 if truck else 6)))
        distance=self.speed*dt
        two_wheels=self.actor_kind in (13,19,40,43,57)
        previous_heading=self.heading
        if self.assist:
            while distance>0 and self.leg<len(self.route):
                end=self.route[self.leg]
                left=math.dist((self.x,self.z),end)
                self.heading=self.bearing(end)
                if distance<left:
                    self.x+=distance*math.sin(self.heading)
                    self.z+=distance*math.cos(self.heading)
                    break
                self.x,self.z=end
                distance-=left
                self.leg+=1
            if self.leg==len(self.route):self.speed=0.;self.cruise=False
        else:
            wheelbase,steer_angle=self.steering_geometry(self.speed)
            if two_wheels:
                self.fork=steer_angle*self.steer
            slip_loss=max(.22*self.wetness,.48*self.ice,.18 if self.loose else 0.)
            steering=1.-slip_loss*min(1.,abs(self.speed)/16.)
            self.heading+=distance*math.tan(steer_angle*self.steer)*steering/wheelbase+self.spin*dt
            self.spin*=math.exp(-1.8*dt)
            x=self.x+distance*math.sin(self.heading)
            z=self.z+distance*math.cos(self.heading)
            self.x=x+self.slip*dt*math.cos(self.heading)
            self.z=z-self.slip*dt*math.sin(self.heading)
            self.slip*=math.exp(-2.4*grip*dt)
        if self.kind=='sports-car' and not self.trip and not self.assist and not self.scenic:
            from bisect import bisect_right
            from pnw.seattle_places import corridor_position,corridor_path
            position=corridor_position(self.x,self.z)
            if position:
                self.leg=min(len(self.route)-1,1+bisect_right(corridor_path()[1],position[0]+8.))
        if self.patrol and self.has_car_camera and not self.assist and not self.scenic:
            self.advance_patrol(dt)
        if not self.tunnel_drive and abs(self.speed)<.5 and math.dist((self.x,self.z),self.route[-1])<6:self.delivered=True
        if two_wheels and dt>0:
            rate=math.remainder(self.heading-previous_heading,math.tau)/dt
            if self.actor_kind==13 and target>0:
                self.pedal_phase=pedal_phase(self.pedal_phase,self.speed,dt)
            if self.actor_kind==13:
                self.pedal_sway=pedal_sway(self.pedal_sway,self.pedal_phase,self.speed,target/maximum,dt)
            limit=math.radians(8 if self.actor_kind==57 else 15)
            self.bank+=(rider_bank(self.speed,rate,limit)-self.bank)*(-math.expm1(-dt*5))
            if self.assist:
                self.fork=math.atan(rate*1.3/self.speed) if abs(self.speed)>.1 else 0.
        self.driveline(dt,change,self.heading-previous_heading)
        turn=math.remainder(self.heading-self.chase_heading,math.tau)
        self.chase_heading+=turn*(-math.expm1(-dt*6))
        return self.x,self.z,self.heading,.045

    @property
    def has_car_camera(self):
        return self.kind in ('car','sports-car')

    @property
    def has_cabin(self):
        return self.has_car_camera and self.actor_kind not in (19,39,40,41,42,43)

    def cabin_direction(self,side,down):
        """Quarter turns from forward. A held glance overrides the mirror toggle."""
        if down>.45 and down>=abs(side):return 2
        if abs(side)>.12:
            # The platform has already removed hardware drift. Pull diagonally
            # back for a shoulder check beyond the side window.
            return math.copysign(min(1.,(abs(side)-.12)/.76)+max(0.,down-.2)*.70,side)
        return 2 if self.rear_view else 0

    def cabin_camera(self,x,eye,z,yaw,direction=None):
        """Only offset the viewing position. Navigation stays at the axles."""
        from pnw.traffic import BODY_SIZE
        length,roof=BODY_SIZE.get(self.actor_kind,(2.2,1.45))
        sn,cs=math.sin(yaw),math.cos(yaw)
        forward,left=self.door_station,.36
        height={5:1.83,11:2.05,12:2.48}.get(self.actor_kind,roof-.23)
        if getattr(self,"chassis",None):left,height=.49,1.91 if self.chassis.sweep else 2.04
        if direction is None:direction=self.cabin_direction(0.,0.)
        yaw+=direction*math.pi/2
        if direction==2:
            if self.actor_kind in (5,11,12,62):
                # No clear sightline through a cargo body or towing equipment.
                forward,left,height=-length,0.,min(roof-.12,2.35)
        return x+sn*forward-cs*left,eye+height-1.25,z+cs*forward+sn*left,yaw

    def route_to(self,point):
        from pnw.street_map import road_route,route_from_deck
        here=self.x,self.z
        roads=self.bridge_roads
        if roads and roads.deck not in (None,-1):
            return route_from_deck(here,point,roads,self.heading)
        return road_route(here,point)

    def shop_action(self,action):
        here=self.x,self.z
        if action in ('shop','leave-shop'):self.trip=None
        if action=='shop':
            from pnw.seattle_places import service_frontage
            from pnw import town
            site=town.nearest('garage',here)
            if not site:return 'No mapped auto shop nearby'
            name,point=site[0],site[1:]
            curb,_=service_frontage(point)
            self.poi_target=None
            self.shop_target=name,curb
            self.shop_route=self.route_to(curb)
            return self.shop_target[0] if self.shop_route else 'No mapped driving route to '+name
        if action=='leave-shop':
            self.shop_target=None
            self.shop_route=()
            return ''
        if not self.at_shop():return 'Park near the shop to service this vehicle'
        if action=='repair':
            self.spin=self.slip=self.damage=0.
            return 'Repaired'
        if action=='paint':
            self.paint=(self.paint+1)%10
            if self.patrol and self.pursuit=='following':
                if self.hidden_time>0 and not self.seen_at_shop:
                    self.tracks.clear()
                    self.pursuit='Clear'
                    return 'Paint changed · pursuit lost'
                return 'Paint changed · patrol saw you'
            return 'Paint changed'
        if action=='tune':
            self.tuned=not self.tuned
            return 'Street tune installed' if self.tuned else 'Factory tune restored'
        return ''

    def at_shop(self):
        return (self.shop_target and abs(self.speed)<.8 and getattr(self.bridge_roads,'deck',None) in (None,-1)
                and math.dist((self.x,self.z),self.shop_target[1])<=35.)

    def drive_guidance(self):
        if self.scenic and not (self.shop_target or self.poi_target):
            return (self.x,self.z),self.scenic[0],0.
        from pnw.seattle_places import corridor_milestones,corridor_position
        here=(self.x,self.z)
        if self.shop_target or self.poi_target:
            name,point=self.shop_target or self.poi_target
            return point,name,math.dist(here,point)
        if getattr(self,'service',0):
            if not self.service_target:return None
            name,x,z=self.service_target
            return (x,z),name,math.dist(here,(x,z))
        if self.tunnel_drive:
            exit_point = self.route[-1]
            return exit_point, 'SR 99 exit', math.dist(here, exit_point)
        position=corridor_position(*here)
        marks=corridor_milestones()
        if position:
            along=position[0]
            distance,target,label=next((mark for mark in marks if mark[0]>along+1.),marks[-1])
            return target,label,max(0.,distance-along)
        _,target,_=min((marks[0],marks[-2]),key=lambda mark:math.dist(here,mark[1]))
        return target,'I-5 ramp',math.dist(here,target)

    def tunnel_map(self,cx,cz,reach):
        roads=self.bridge_roads
        if not roads or not roads.is_tunnel(roads.deck):return None
        key=(roads,roads.deck,cx,cz,reach)
        if self.bore_map and self.bore_map[0]==key:return self.bore_map[1]
        # A surface street, and the opposite bore directly over this one, can
        # have the same position on the map. Follow actual passage junctions.
        segments=set()
        pending=[roads.deck]
        seen=set(pending)
        west,east=(cx-reach)*32,(cx+reach+1)*32
        south,north=(cz-reach)*32,(cz+reach+1)*32
        while pending:
            deck=pending.pop()
            spans=roads.regional_spans[deck]
            for _,_,_,a,b,*_ in spans:
                if (max(a[0],b[0])<west or min(a[0],b[0])>east or
                    max(a[1],b[1])<south or min(a[1],b[1])>north):continue
                u,v=(tuple(round(n,1) for n in point) for point in (a,b))
                segments.add((u,v) if u<v else (v,u))
            for tip in (spans[0][3],spans[-1][4]):
                if not (west<=tip[0]<=east and south<=tip[1]<=north):continue
                for other in roads.joins.get(tip,()):
                    if other not in seen and roads.regional_spans[other][0][1] in ('cut','tunnel'):
                        seen.add(other)
                        pending.append(other)
        self.bore_map=(key,segments)
        return segments

    def nearby_route_segments(self,x,z,radius):
        # A long itinerary is immutable until navigation supplies a new one.
        # Keep a margin for panning and zoom, then filter to this frame's view.
        cached=getattr(self,'_map_segments',None)
        if (cached is None or cached[0] is not self.shop_route or
                math.hypot(x-cached[1],z-cached[2])+radius>cached[3]):
            reach=radius+160.
            segments=[(i,a,self.shop_route[i+1]) for i,a in enumerate(self.shop_route)
                      if i+1<len(self.shop_route) and math.dist(a,(x,z))<reach]
            self._map_segments=cached=self.shop_route,x,z,reach,segments
        return ((i,a,b) for i,a,b in cached[4] if math.dist(a,(x,z))<radius)

    def draw_minimap(self,ink,width,height,scenery_path=None):
        draw_vehicle_map(ink,width,height,self.x,self.z,self.heading,self.speed,self,scenery_path=scenery_path)

    @property
    def streaming_speed(self):
        """Metres per wall second for scenery workers, independent of wheel speed."""
        if not self.autopilot:return self.speed
        speed=self.speed
        if self.crossing:
            ship=self.crossing.ship
            speed=ship.crossing*ship.speed/self.crossing.duration
        # A stall can briefly lower achieved time below real time. Treating
        # that as braking starts a fine survey rebuild at freeway speed.
        return speed*min(self.simulation_rate,max(1.,self.effective_rate or self.simulation_rate))

    def measure_rate(self,wall,simulated):
        key=(self.autopilot,self.simulation_rate)
        if self.rate_sample_key!=key or wall<=0.:
            self.rate_sample_key=key
            self.rate_wall=self.rate_world=0.
            self.effective_rate=None
        self.rate_wall+=wall
        self.rate_world+=simulated
        if self.rate_wall>=1.:
            self.effective_rate=self.rate_world/self.rate_wall
            self.rate_wall=self.rate_world=0.

    def hint(self):
        if self.disabled:return 'Vehicle disabled · E to exit for a tow'
        if self.crossing:return f'Car ferry · {self.trip.name} · {100*self.crossing.elapsed/self.crossing.duration:.0f}%'
        if self.autopilot and self.simulation_rate!=1.:
            target=f'{self.simulation_rate:g}×'
            rate=f'{target} target' if self.effective_rate is None else f'{self.effective_rate:.1f}× of {target}'
            return f'Autopilot · {rate} · {mph(self.speed)}'
        if self.autopilot and self.autopilot.pickup:return 'Tow autopilot · backing to hook'
        if self.autopilot:return f'Autopilot · {mph(self.speed)}'
        if getattr(self,'service',0):return f'{self.service_name} · {mph(self.speed)}'
        if self.trip:return f'{self.trip.name} · {mph(self.speed)}'
        if self.tunnel_drive:return f'SR 99 · {mph(self.speed)}'
        if self.scenic:return f'{self.scenic[0]} · {mph(self.speed)}'
        if self.kind=='sports-car':
            if self.delivered:return 'Arrived · Dock Street, Tacoma'
            if self.patrol and self.pursuit=='following':
                return f'Pursuit · {road_distance(math.dist(self.patrol,(self.x,self.z)))} · {mph(self.speed)}'
            next_point=self.route[min(self.leg,len(self.route)-1)]
            turn=math.remainder(self.bearing(next_point)-self.heading,math.tau)
            arrow='↑' if abs(turn)<.35 else '↓' if abs(turn)>2.65 else '→' if turn>0 else '←'
            street=self.road_names[min(self.leg-1,len(self.road_names)-1)]
            from pnw.seattle_places import corridor_position
            position=corridor_position(self.x,self.z)
            note=position[1] if position else street
            return f'{arrow} {note} · {mph(self.speed)}'
        if self.delivered:return 'Flowers delivered'
        end=self.route[-1]
        turn=math.remainder(self.bearing(end)-self.heading,math.tau)
        arrow='↑' if abs(turn)<.48 else '↓' if abs(turn)>2.65 else '→' if turn>0 else '←'
        metres=round(math.dist((self.x,self.z),end))
        return f'Flowers {arrow} {road_distance(metres)}' if metres>6 else 'Stop to deliver flowers'


def draw_vehicle_map(ink,width,height,x,z,heading,speed,road=None,target=None,scenery_path=None):
    import ctypes as C
    from pnw.seattle_places import nearby_driving_segments
    size=min(144,width*3,height*5)
    if size<40:return
    x0,y0=ink.x+8,ink.y+height*16-size-6
    radius=145.+min(110.,abs(speed)*2)
    scale=size/(2*radius)
    sin,cos=math.sin(heading),math.cos(heading)
    def project(px,pz):
        dx,dz=px-x,pz-z
        return size*.5+scale*(dx*cos-dz*sin),size*.5-scale*(dx*sin+dz*cos)
    cx,cz=math.floor(x/32),math.floor(z/32)
    reach=math.ceil(radius*1.42/32)
    roads=array('f')
    def add(segments):
        for x,z,dx,dz,_,_ in segments:
            roads.extend((*project(x,z),*project(x+dx,z+dz)))
    bore=road.tunnel_map(cx,cz,reach) if road else None
    if bore is None:add(nearby_driving_segments(cx,cz,reach,False,scenery_path))
    else:
        for a,b in bore:roads.extend((*project(*a),*project(*b)))
    if bore is None and road and road.scenic:
        from pnw.scenic_highways import nearby
        for a,b,u,v,_ in nearby(x,z):roads.extend((*project(a,b),*project(u,v)))
    ordinary=len(roads)//4
    if road and (road.shop_target or road.poi_target or (bore is not None and road.autopilot)):
        for i,a,b in road.nearby_route_segments(x,z,radius*1.65):
            # The first leg of a freshly selected route starts at the car's
            # projection inside the occupied segment.
            if bore is not None and (min(a,b),max(a,b)) not in bore:
                if i or not any(b in edge for edge in bore):continue
            roads.extend((*project(*a),*project(*b)))
    elif road and bore is None:add(nearby_driving_segments(cx,cz,reach,True))
    guidance=road.drive_guidance() if road else target
    access,label,distance=guidance or ((x,z),"",0.)
    ax,ay=project(*access)
    edge=max(1.,abs(ax-size*.5)/(size*.5-5),abs(ay-size*.5)/(size*.5-5))
    draw=ink.ctx.lib.pocket_scene_drive_map
    draw.argtypes=[C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_void_p,C.c_uint,C.c_uint,C.c_float,C.c_float]
    ink.ctx.check(draw(ink.ctx.handle,x0,y0,size,roads.buffer_info()[0],len(roads)//4,ordinary,
                       size*.5+(ax-size*.5)/edge,size*.5+(ay-size*.5)/edge))
    if guidance:ink.label(1,(y0-ink.y)/16-1,label+' · '+road_distance(distance),0xFFCB68)


class ExploreMenu(HikeMenu):
    groups={'Fly':('Thun Field hangar','Lake Union floatplane','Helicopter at Thun Field','Mary Bridge rooftop approach','Skydive over Rainier','Balloon over the Sound','Plane from Rainier','Plane from Thun Field','Research jet from Rainier','Hang glide','Paramotor'),
            'Mountain sports':('Put on skis','Climb summit ice','Mountain bike loop'),
            'Ferries':(*ferries.TERMINAL_OUTINGS,*(service.label for service in ferries.SERVICES.values())),
            'Passenger rail':tuple(rail.RIDES),
            'Departure board':(),
            'City rides':tuple(k for k in ROAD_RIDES if k not in TRAIL_RIDES),
            'Trail and leisure rides':tuple(TRAIL_RIDES),
            'On the water':('Agua Verde kayak rental',*WATER_RIDES,'Kayak on Commencement Bay','Canoe on Commencement Bay','Boat on Commencement Bay','Bainbridge ferry','Puget Sound kelp dive'),
            'Market and waterfront':('Pike Place Market',*(n for n,k in market_visit.DESTINATIONS.items() if k not in market_visit.VISITS)),
            'Neighborhood visits':tuple(row[0] for key,row in market_visit.VISITS.items() if key not in town_walk.TOWNS),
            'Seattle':('Pike Place Market','Fish counter','Seattle Great Wheel','Space Needle'),
            'On foot':(*(area.name for area in town_walk.TOWNS.values()),'Hoh Rain Forest walk','Local trails and activities')}

    def __init__(self,view):
        super().__init__(view)
        self.group=None

    def lines(self,width):
        v=self.view
        if v.travel_job:return ('Preparing terrain…','Opening the offline elevation grid.')
        if self.group=='Departure board':
            from pnw.timetables import board_entries
            self.departures=dict(board_entries())
            return ('Departure board','',*self.departures,'','Back')
        if self.group=='Credits':
            return ('Credits','','Map data','© OpenStreetMap contributors',
                    'Open Database License (ODbL)','openstreetmap.org/copyright','',
                    'Land cover sampled from','ESA WorldCover 2021 © ESA WorldCover project',
                    'CC BY 4.0 · doi.org/10.5281/zenodo.7254221',
                    'Vegetation regions: US EPA Level III (2015)','',
                    'Job activities adapted from O*NET® 31.0',
                    'USDOL/ETA · CC BY 4.0',
                    'onetcenter.org/database.html','Pay bands · BLS OEWS May 2025','','Back')
        if v.party:return ('Explore','Local trails and activities','Credits','Back')
        if self.group:return (self.group,'',*self.groups[self.group],'','Back',v.travel_error[:width])
        return ('Explore','',*self.groups,'Pocket field radio','Ohanapecosh regional trails','Credits','','Return to Ohanapecosh' if v.regional else 'Back',v.travel_error[:width])

    def tap_xy(self,x,y):
        v=self.view
        if v.travel_job:return True
        rows=self.lines(80)
        label=rows[int(y)] if 0<=y<len(rows) else ''
        if label in self.groups or label=='Credits':self.group=label
        elif label in ('Hang glide','Paramotor',*self.groups['Mountain sports']):
            if v.regional and not v.outing:
                return not v.start_mountain_sport(label)
            v.start_region()
            v.pending_sport=label
        elif self.group=='Departure board' and self.departures.get(label):
            from pnw.timetables import boarding_point
            v.start_outing('transit-stop',boarding_point(self.departures[label]))
        elif label in OUTINGS:
            key=OUTINGS[label]
            available=dict(v.dock_services()) if key in ferries.SERVICES else {}
            if key in available:v.select_ferry(key,available[key])
            elif available and v.road and not ferries.SERVICES[key].accepts(v.road):
                v.travel_error='This passenger service accepts walkers and bicycles.'
            else:v.start_outing(key)
        elif label=='Pocket field radio':
            from pnw.field_trips import FieldRadio
            v.notebook=FieldRadio(v)
        elif label=='Ohanapecosh regional trails':v.regional_trails()
        elif label=='Local trails and activities':
            if v.outing:v.return_to_valley()
            v.notebook=HikeMenu(v)
        elif label=='Return to Ohanapecosh':v.return_to_valley();return False
        elif label=='Back':
            if not self.group:return False
            self.group=None
        return True


class PauseMenu:
    """Shared local pause screen, navigable by controller or touch."""
    def __init__(self,view):
        self.view=view
        self.page='Paused'
        self.selected=0
        self.guide_page=0
        self.site=None
        self.mission_page=None
        self.query=''
        self.matches=[]
        self.search_message=''
        self.route_job=None
        self.choices=[]
        from pnw.career import Office
        self.console=self.game=None
        self.phone=None
        self.office=Office(view) if getattr(view,'career',None) else None

    def rows(self):
        if self.office and self.page in self.office.pages:return self.office.rows(self.page)
        if self.page=='Jobs':return (*self.jobs,'Back') if isinstance(self.jobs,dict) else self.jobs
        if self.page=='Scanner':return self.view.scanner.rows(self.site,self.view)
        if self.page=='Winter gear':
            from pnw.winter_gear import WinterGear
            return (*WinterGear.choices,'Walk in boots','Back')
        if self.page=='Controller':
            prefs=self.view.app_context.preferences
            return ('Sticks: '+prefs['stick-layout'],'Look: '+prefs['look-speed'],'Back')
        if self.page=='Flight controls':
            prefs=self.view.app_context.preferences
            rows=('Pitch: '+prefs['flight-pitch'],'Roll: '+prefs['flight-roll'])
            flight=self.view.glider
            if self.view.outing in ('jet','hangar-jet') and flight:
                rows+=('Reduce throttle','Increase throttle',f'Flaps: {flight.flaps*10} deg',
                       'Gear: '+('down' if flight.gear_down else 'up'))
            if flight and self.view.outing in (*AIRCRAFT,'helicopter'):
                rows+=('Radio: request departure','Radio: request landing')
            if self.view.outing=='seaplane':
                rows+=('View · '+('Chase' if flight.external else 'Cockpit'),)
            return (*rows,'Back')
        if self.page=='Coastal navigation':
            return ('Nearest helipad','Nearest hospital','Nearest police station','Nearest marina','Clear waypoint','Back')
        if self.page=='Planning route':return ('Cancel',)
        if self.page=='Choose route':return (*(r['label'] for r in self.choices),'Back')
        if self.page=='Find destination':return ('Search','Back')
        if self.page=='Search results':return (*(name for _,_,name in self.matches),'Edit search','Back')
        if self.page=='Places':
            road=self.view.road
            reroute=('Recalculate current route',) if getattr(road,'poi_target',None) else ()
            if road.at_shop():return ('Repair vehicle','Change paint','Toggle street tune',*reroute,'Find destination','Back')
            return ('Nearest repair shop',*(name for _,_,name in self.destinations),*reroute,'Find destination','Clear destination','Back')
        if self.page=='Driving controls':
            from pnw.traffic import BEAM_PATTERNS
            road=self.view.road
            if road.has_car_camera:
                pilot=(('Disengage autopilot' if road.autopilot else 'Engage autopilot'),) if road.shop_route and not road.assist else ()
                rate=(f'Simulation speed · {road.simulation_rate:g}×',) if pilot else ()
                from pnw.fuel import EXCLUDED,PRICE,at_pump
                from pnw.street_jobs import mayhem_mode
                style=('Driving style · '+('Aggressive' if road.aggressive else 'Normal'),) if mayhem_mode() else ()
                fuel=() if road.actor_kind in EXCLUDED else ('Fuel use · '+('On' if road.fuel_use else 'Off'),)
                if fuel and road.fuel_use and at_pump(self.view):fuel+=(f'Refuel · ${PRICE}/gal',)
                return (*rate,*pilot,'Autopilot speed · '+('Vehicle max' if road.autopilot_max else 'Route speed'),
                        *style,*fuel,'Beam spread: '+BEAM_PATTERNS[road.beam_setting],'Resume','Back')
            return ('Resume','Back')
        if self.page=='Flight guide':
            return ('Next page','Back')
        context=getattr(self.view,'app_context',None)
        quality=getattr(self.view,'lighting_quality','Auto')
        if context:quality=context.preferences.get('lighting-quality',quality)
        sky=('Sandbox','Time of day: '+TIMES[getattr(self.view,'time_mode',0)],
             'Scene lighting: '+quality,'Weather: '+weather_name(self.view),
             'Season: '+SEASONS[getattr(self.view,'season',0)])
        if getattr(self.view,'scanner',None) and (self.view.road or self.view.on_city_foot()):
            sky=('Scanner','Jobs',*(('Missions','Career','Pocket') if self.office else ()),*sky)
        if getattr(self.view,'street',None) and self.view.on_city_foot():
            street=self.view.street
            mode='Off' if not street.enabled else ('Local AI' if street.narrator and street.dialogue.binary else 'On')
            sky+=('Street voices: '+mode,)
            if not getattr(self.view,'can_equip_winter_gear',lambda:False)():return ('Resume',*sky,'Controller')
        if getattr(self.view,'road',None):return ('Resume','Driving controls','Places',*sky,'Vehicle damage: '+('On' if self.view.vehicle_damage else 'Off'),'Controller')
        flight=self.view.outing in AIRCRAFT and self.view.glider
        rows=('Resume','Controller','Flight controls','Flight guide')
        if self.view.outing in (*AIRCRAFT,'helicopter','boat',*coastal_sites.CRAFT):rows+=('Coastal navigation',)
        if getattr(self.view,'can_equip_winter_gear',lambda:False)():
            from pnw.backcountry import trail_options
            return ('Resume',*dict(trail_options(self.view)),'Winter gear','Controller',*sky)
        return rows+(('Leave aircraft',) if flight else ())+sky

    def lines(self,width):
        return ()

    def draw(self,ink,width,height):
        if self.game:return self.game.draw(ink,width,height)
        if self.console:return self.console.draw(ink,width,height)
        if self.phone:return self.phone.draw(ink,width,height)
        career=self.office and self.page in self.office.pages
        searching=self.page in ('Find destination','Search results','Planning route','Choose route')
        panel=min(width,64 if searching else 52 if career else 36)
        ink.fill((0,0,width,height),0x10192378)
        ink.fill((0,0,panel,height),0x122024EF)
        title=self.page if self.page!='Flight guide' else f'Flight guide  {self.guide_page+1}/3'
        if self.page in ('Paused','Jobs'):
            from pnw.street_jobs import mayhem_mode
            if mayhem_mode():title+=' · Mayhem mode'
        if searching:
            if self.page=='Find destination':title=self.query[-(panel-4):]+'_'
            elif self.page=='Search results':title=self.search_message or self.page
            elif self.page=='Choose route' and not self.choices:title='No mapped driving route'
        ink.label(1,.4,title,0xF6EFCE)
        rows=self.rows()
        room=height-(8 if career else 2)
        self.mission_page=None
        first=0
        if self.page=='Missions' and len(rows)*1.5>room:
            count=max(1,int(room/2))
            first=self.selected//count*count
            self.mission_page=first,count,panel,len(rows)
            ink.label(panel-23,.4,f'< Prev  {first//count+1}/{math.ceil(len(rows)/count)}  Next >',0xF0CC78)
            rows=rows[first:first+count]
        self.spacing=min(2.,room/len(rows))
        for i,label in enumerate(rows,first):
            y=2+(i-first)*self.spacing
            if i==self.selected:
                ink.fill((.5,y,panel-1,self.spacing-.1),0x3E6159FF)
                ink.fill((.5,y,.3,self.spacing-.1),0xF0CC78FF)
            if self.page=='Missions':
                # Keep distinct occupation codes in the selection keys only.
                job=self.office.missions.get(label)
                if getattr(job,'occupation',None):
                    label=f'{job.name} · {job.employer.name}   +${job.pay}'
                    if hasattr(job,'activities'):label='Desk · '+label
                if len(label)>panel-3:
                    name,sep,pay=label.rpartition('   +$')
                    if sep and len(pay)<panel-10:label=name[:panel-8-len(pay)]+'…  +$'+pay
            ink.label(1.6,y+(self.spacing-1)/2,label[:panel-2],0xFFF6DA)
        hints=(('Left stick: roll / pitch','Right stick: look','A/D or LB/RB: rudder'),
               ('LT / RT: throttle','D-pad down/up: flaps out/in','D-pad left/right: glance'),
               ('A: takeoff / approach','X: waypoint   Y: cruise','Stall: nose down, add power'))
        if self.view.outing=='helicopter':
            hints=(('Left stick: forward / strafe','Right stick: look around','LB / RB: yaw'),
                   ('RT / LT: climb / descend','Release triggers to hover','L3: cruise speed   R3: view'),
                   ('Top face: exit after landing','Top face near cabin: board','Start: pause / navigation'))
        footer=hints[self.guide_page] if self.page=='Flight guide' else ('A: select   B: back',)
        if career:footer=self.office.footer(self.page,self.selected)
        if self.page=='Jobs':
            footer=(f'Wallet ${self.view.wallet}', 'Enter the shop and use Counter' if self.jobs else 'Try a busier shopping district')
            if mayhem_mode():footer+=('Chop shop · bring a taken car','Repaint bonus +$750','Exit at buyer, return to Jobs')
        if self.page=='Scanner':
            footer=('01   Wrecks, tows and power calls','02   Find the distress beacon','03   Face the sound for 3 seconds',
                    'Return within 30 m of your start','with clear reception to report.')
        if self.page=='Find destination':footer=('Type a place, city or street address','Enter to search')
        if self.page=='Controller':
            footer=('Hold RB + tap Back: UI pointer','Left stick: move   A: click/drag','D-pad up/down: scroll','Repeat RB + Back to resume')
        if self.page=='Places' and self.office and self.view.road.at_shop():
            c=self.view.career
            footer=(*[label for _,label in c.service_options(self.view.road)],self.office.note)
        if self.page=='Driving controls':
            footer=('W/S or up/down: gas / brake','A/D or left/right: steer','Space or Go: hold accelerator')
            if self.view.road.has_car_camera:footer+=('H / L3: horn',)
            if self.view.road.actor_kind==9:footer+=('J / X: lights and siren','K / RB: stop or release car ahead')
            if self.view.road.has_cabin:footer+=('R / LB / tap mirror to look back',)
            if self.view.road.has_car_camera:footer+=('0 or View: switch camera','E / top face: enter or exit',)
        y=2+self.spacing*len(rows)
        for i,line in enumerate(footer):
            if y+i<height:ink.label(1,y+i,line[:panel-1],0xC3D2CA)

    def tap_xy(self,x,y):
        if self.game:
            self.game.tap(self,x+.5,y+.5)
            return self.view.notebook is self
        if self.console:
            self.console.tap(x+.5,y+.5)
            return self.view.notebook is self
        if self.phone:
            self.phone.tap(x+.5,y+.5)
            return True
        index=math.floor((y-2)/getattr(self,"spacing",2))
        panel=64 if self.page in ('Find destination','Search results','Planning route','Choose route') else 36
        if self.office and self.page in self.office.pages:panel=52
        rows=self.rows()
        if self.page=='Missions' and self.mission_page:
            first,count,panel,total=self.mission_page
            if total!=len(rows):return True
            if panel-24<=x<panel and 0<=y<2:
                pages=math.ceil(total/count)
                step=-1 if x<panel-12 else 1
                self.selected=(first//count+step)%pages*count
                return True
            if not 0<=index<count:return True
            index+=first
        if 0<=x<panel and 0<=index<len(rows):
            self.selected=index
            self.activate()
        return self.view.notebook is self

    def activate(self,direction=1):
        label=self.rows()[self.selected]
        if self.page=='Paused' and label in ('Hike trail','Ride trail'):
            from pnw.backcountry import trail_options,follow
            from pnw.hiking import TrailBike
            v=self.view
            points=dict(trail_options(v))[label]
            v.equip_winter_gear(None)
            if label=='Hike trail':follow(v,points,'Trail')
            else:
                v.parked_bike=None
                v.bike=TrailBike((v.camera[:2],*points[1:]))
                v.third_person=True
            v.resume_game()
            return
        if self.page=='Paused' and label=='Sandbox':
            from pnw.sandbox import Console
            self.console=Console(self)
            return
        if self.page=='Paused' and label=='Pocket':
            from pnw.pocket_phone import Handset
            self.phone=Handset(self)
            return
        if self.office and (self.page in self.office.pages or self.page=='Paused' and label in ('Career','Missions')):
            self.office.activate(self,label)
            return
        if self.page=='Flight controls' and label.startswith('View ·'):
            self.view.toggle_ground_view()
            return
        if label=='Jobs':
            from pnw.street_jobs import offers
            self.jobs=offers(self.view)
            self.selected=0
            self.page='Jobs'
        elif self.page=='Jobs' and label!='Back':
            from pnw.street_jobs import accept
            self.view.photo_hint=accept(self.view,label,self.jobs)
            self.view.hint_until=self.view.age+4
            self.view.resume_game()
        elif label=='Scanner':
            from pnw.field_radio import search_site
            v=self.view
            self.page='Scanner'
            self.selected=0
            if not v.scanner.link:
                routes=getattr(v.neighborhood,'foot_routes',())
                self.site=search_site(v.camera[:2],routes,v.scanner.completed)
        elif self.page=='Scanner' and label!='Back':
            v=self.view
            if label.startswith('Move closer'):return
            if not label.startswith('Track '):
                channel=int(label[:2]) if label[:2].isdigit() else 0
                v.scanner.tune(channel,v.camera[:2],self.site,v)
            v.resume_game()
        elif label.startswith('Street voices:'):
            self.view.street.enabled=not self.view.street.enabled
        elif self.page=='Winter gear' and label!='Back':
            self.view.equip_winter_gear(label)
            self.view.resume_game()
        elif self.page=='Choose route' and self.selected<len(self.choices):
            choice=self.choices[self.selected]
            from pnw.planned_trip import PlannedTrip
            trip=PlannedTrip(self.requested_destination[2],choice['points'],self.view.road.simulation_rate,choice.get('crossings',()))
            self.set_destination(self.requested_destination,trip.route,trip)
        elif self.page=='Planning route':
            self.route_job.cancel()
            self.route_job=None
            self.page='Places'
            self.selected=0
        elif self.page=='Search results' and self.selected<len(self.matches):
            self.choose_destination(self.matches[self.selected])
        elif label in ('Find destination','Edit search'):
            if label=='Find destination':self.query=''
            self.page='Find destination'
            self.selected=0
        elif self.page=='Find destination' and label=='Search':
            if not self.query.strip():return
            from pnw.destination_search import search,search_index
            import sqlite3
            road=self.view.road
            try:
                self.matches=search(self.query,(road.x,road.z),self.destinations)
                self.search_message='' if self.matches else ('No matches' if search_index().is_file()
                                     else 'No matches · run make places-index for more')
            except (OSError,sqlite3.Error):
                self.matches=[]
                self.search_message='Places index unavailable · run make places-index'
            self.page='Search results'
            self.selected=0
        elif label=='Places' or (self.page in ('Find destination','Search results','Planning route','Choose route') and label=='Back'):
            road=self.view.road
            places=self.view.neighborhood.places if self.view.neighborhood else ()
            self.destinations=sorted(places,key=lambda p:math.hypot(p[0]-road.x,p[1]-road.z))[:6]
            self.page='Places'
            self.selected=0
        elif self.page=='Places' and label!='Back':
            road=self.view.road
            actions={'Nearest repair shop':'shop','Repair vehicle':'repair','Change paint':'paint','Toggle street tune':'tune'}
            if label=='Clear destination':
                road.poi_target=None
                road.shop_action('leave-shop')
            elif label=='Recalculate current route':
                name,point=road.poi_target
                self.choose_destination((*point,name))
                return
            elif label in actions:
                if self.office:
                    self.office.note=self.view.career.service(self.view,actions[label])
                    self.view.photo_hint=self.office.note
                else:self.view.photo_hint=road.shop_action(actions[label])
                self.view.hint_until=self.view.age+3.
            else:
                self.choose_destination(self.destinations[self.selected-1])
                return
            if label not in ('Repair vehicle','Change paint','Toggle street tune'):
                if (road.shop_target or road.poi_target) and not road.shop_route:
                    self.view.photo_hint='No mapped driving route to this destination'
                    self.view.hint_until=self.view.age+3.
                self.view.resume_game()
        elif self.page=='Controller' and label!='Back':
            key,choices=(('stick-layout',('Standard','Southpaw')) if self.selected==0
                         else ('look-speed',('Gentle','Standard','Quick')))
            context=self.view.app_context
            context.registry.set_setting(context.identifier,key,choices[(choices.index(context.preferences[key])+direction)%len(choices)])
        elif self.page=='Coastal navigation' and label!='Back':
            flight=self.view.glider
            kind=label.split()[-1]
            flight.coastal_target=None if label=='Clear waypoint' else coastal_sites.nearest(
                'police' if kind=='station' else kind,flight.x,flight.z)
            self.view.resume_game()
        elif label.startswith('Radio:'):
            v=self.view
            v.photo_hint=v.airport_traffic.request(v.glider.x,v.glider.z,v.age,label.endswith('landing'))
            v.hint_until=v.age+10.
            v.resume_game()
        elif self.page=='Flight controls' and label in ('Reduce throttle','Increase throttle'):
            flight=self.view.glider
            flight.throttle=max(0.,min(1.,flight.throttle+(.1 if label=='Increase throttle' else -.1)))
            flight.fast=flight.throttle>=.99
        elif self.page=='Flight controls' and label.startswith('Flaps:'):
            self.view.glider.flaps=(self.view.glider.flaps+direction)%3
        elif self.page=='Flight controls' and label.startswith('Gear:'):
            self.view.glider.toggle_gear()
        elif self.page=='Flight controls' and label!='Back':
            key,choices=(('flight-pitch',('Pull to climb','Push to climb')) if self.selected==0
                         else ('flight-roll',('Gentle','Standard','Quick')))
            context=self.view.app_context
            value=choices[(choices.index(context.preferences[key])+direction)%len(choices)]
            context.registry.set_setting(context.identifier,key,value)
        elif label in ('Engage autopilot','Disengage autopilot'):
            self.view.photo_hint=self.view.road.toggle_autopilot()
            self.view.hint_until=self.view.age+3.
            self.view.resume_game()
        elif label.startswith('Simulation speed ·'):
            from pnw.planned_trip import TRIP_RATES
            road=self.view.road
            rates=sorted({*TRIP_RATES,road.simulation_rate})
            road.simulation_rate=rates[(rates.index(road.simulation_rate)+direction)%len(rates)]
        elif label.startswith('Autopilot speed ·'):
            self.view.road.toggle_autopilot_speed()
        elif label.startswith('Fuel use ·'):
            self.view.road.fuel_use=not self.view.road.fuel_use
        elif label.startswith('Refuel ·'):
            from pnw.fuel import refuel
            self.view.photo_hint=refuel(self.view)
            self.view.hint_until=self.view.age+4
            self.view.resume_game()
        elif label.startswith('Driving style ·'):
            road=self.view.road
            road.aggressive=not road.aggressive
            if road.autopilot:road.autopilot.lane_check=0.
        elif label.startswith('Beam spread:'):
            from pnw.traffic import BEAM_PATTERNS
            self.view.road.beam_setting=(self.view.road.beam_setting+direction)%len(BEAM_PATTERNS)
        elif label.startswith('Vehicle damage:'):
            self.view.vehicle_damage=not self.view.vehicle_damage
        elif label.startswith('Scene lighting:'):
            context=getattr(self.view,'app_context',None)
            choices=('Auto','Low','High')
            value=choices[(choices.index(label.split(': ')[1])+direction)%len(choices)]
            if context and 'lighting-quality' in context.preferences:
                context.registry.set_setting(context.identifier,'lighting-quality',value)
            else:self.view.lighting_quality=value
        elif label.startswith('Time of day:'):
            self.view.time_mode=(getattr(self.view,'time_mode',0)+direction)%len(TIMES)
        elif label.startswith('Weather:'):
            cycle_weather(self.view,direction)
        elif label.startswith('Season:'):
            self.view.season=(self.view.season+direction)%len(SEASONS)
        elif label=='Next page':self.guide_page=(self.guide_page+1)%3
        elif label=='Resume':self.view.resume_game()
        elif label=='Leave aircraft':
            self.view.resume_game()
            if self.view.outing=='helicopter':self.view.leave_helicopter()
            else:self.view.end_flight()
        else:
            self.page='Paused' if label=='Back' else label
            self.selected=0

    def choose_destination(self,destination):
        x,z,name=destination
        road=self.view.road
        from pnw.destination_search import router_available,route_choices
        deck=getattr(getattr(road,'bridge_roads',None),'deck',None)
        if deck in (None,-1) and router_available():
            self.requested_destination=destination
            self.route_job=self.view.submit_asset(route_choices,(road.x,road.z),(x,z),road.heading)
            self.page='Planning route'
            self.selected=0
            return
        self.set_destination(destination,road.route_to((x,z)))

    def poll_route(self):
        if self.page!='Planning route' or not self.route_job or not self.route_job.done():return
        try:self.choices=self.route_job.result()
        except (OSError,ValueError,RuntimeError):self.choices=[]
        self.route_job=None
        if not self.choices:
            destination=self.requested_destination
            self.set_destination(destination,self.view.road.route_to(destination[:2]))
            return
        self.page='Choose route'
        self.selected=0
        self.view.pixel_dirty=True

    def set_destination(self,destination,route,trip=None):
        x,z,name=destination
        road=self.view.road
        if road.crossing:
            self.view.photo_hint=road.hint()
            self.view.resume_game()
            return
        if len(route)<2 and road.shop_route and road.poi_target==(name,(x,z)):
            self.view.photo_hint='Could not recalculate · current route kept'
            self.view.hint_until=self.view.age+4.
            self.view.resume_game()
            return
        road.shop_target=None
        road.poi_target=name,(x,z)
        road.autopilot=None
        road.trip=trip
        if trip is not None:self.view.trip_roaming=True
        road.shop_route=route
        if len(route)<2:
            self.view.photo_hint='No mapped driving route to this destination'
        else:
            self.view.photo_hint='Route set · '+name+(' · P for autopilot' if road.has_car_camera and not road.assist else '')
        self.view.hint_until=self.view.age+4.
        self.view.resume_game()

    def edit_query(self,key):
        if key in ('backspace','\b','\x7f'):
            self.query=self.query[:-1]
        elif key=='space' or (len(key)==1 and key.isprintable()):
            self.query=(self.query+(' ' if key=='space' else key))[:120]
        else:
            return False
        self.selected=0
        return True

    def button(self,button):
        if self.game:return self.game.button(self,button)
        if self.console:return self.console.button(button)
        if self.phone:
            self.phone.button(button)
            return
        if button in (1,13) and self.office and self.page in self.office.pages:
            self.office.activate(self,'Back')
            return
        if button in (11,12):
            self.selected=(self.selected+(1 if button==12 else -1))%len(self.rows())
        elif button==0:self.activate()
        elif button in (13,14) and ((self.page in ('Controller','Flight controls') and self.selected<2)
                or self.rows()[self.selected].startswith(('Scene lighting:', 'Weather:', 'Season:', 'Time of day:'))):
            self.activate(1 if button==14 else -1)
        elif button==14:self.activate()
        elif button==13:self.button(1)
        elif button==6 or (button==1 and self.page=='Paused'):self.view.resume_game()
        elif button==1:
            if self.route_job:
                self.route_job.cancel()
                self.route_job=None
            self.page='Places' if self.page in ('Find destination','Search results','Planning route','Choose route') else 'Paused'
            self.selected=0


class Scuba(HangGlider):
    def __init__(self,field):
        from types import SimpleNamespace
        super().__init__(SimpleNamespace(x=0.,z=0.,heading=0.),field.height)
        self.altitude=-6.
        self.swimming=False

    def action(self):self.swimming=not self.swimming

    def advance(self,dt,height,limits):
        steer=max(-1.,min(1.,self.stick+self.drag[0]+('right' in self.keys)-('left' in self.keys)))
        vertical=max(-1.,min(1.,self.pitch_stick+self.drag[1]+('up' in self.keys)-('down' in self.keys)))
        self.heading+=steer*dt
        self.speed=1.8 if self.swimming else 0.
        west,east,south,north=limits
        self.x=max(west+1,min(east-1,self.x+self.speed*dt*math.sin(self.heading)))
        self.z=max(south+1,min(north-1,self.z+self.speed*dt*math.cos(self.heading)))
        self.altitude=max(height(self.x,self.z)+.25,min(-1.8,self.altitude+vertical*1.2*dt))
        return self.x,self.z,self.heading,.08-.35*vertical

    def controls(self,w,h):
        return [('air-action','Float' if self.swimming else 'Swim',(0,0,9,2)),
                ('surface','Surface',(w-10,0,10,2))]

    def draw(self,ink,w,h):
        ink.label(1,h-2,f'{-self.altitude-1.25:.1f} m deep',0xE5F7F2)

def start_sport(kind,field):
    return Scuba(field) if kind=='scuba' else AirSport(kind,field)

class AirSport(HangGlider):
    def __init__(self,kind,field):
        from types import SimpleNamespace
        self.balloon=kind=='balloon'
        x,z=location('sound',*(BAY if self.balloon else PLACES[-1][1:]))
        super().__init__(SimpleNamespace(x=x,z=z,heading=-math.pi),field.height)
        self.altitude=field.height(x,z)+(120. if self.balloon else 1800.)
        self.clearance=self.altitude-field.height(self.x,self.z)
        self.vertical=0.
        self.open=False

    def action(self):
        if self.balloon:self.motor=not self.motor
        else:self.open=True

    def advance(self,dt,height,limits):
        steering=max(-1.,min(1.,self.stick+self.drag[0]+('right' in self.keys)-('left' in self.keys)))
        self.heading+=steering*dt
        self.speed=5. if self.balloon else 10. if self.open else 17.
        if not self.balloon and self.clearance<120.:self.open=True
        target=(4. if self.motor else -2.) if self.balloon else -4.5 if self.open else -50.
        self.vertical+=(target-self.vertical)*(-math.expm1(-dt))
        course=.8+.18*math.sin(self.altitude*.002) if self.balloon else self.heading
        west,east,south,north=limits
        self.x=max(west,min(east,self.x+dt*self.speed*math.sin(course)))
        self.z=max(south,min(north,self.z+dt*self.speed*math.cos(course)))
        ground=height(self.x,self.z)
        self.clearance=max(0.,self.altitude+self.vertical*dt-ground)
        self.altitude=ground+self.clearance
        self.landed=self.clearance==0
        return self.x,self.z,self.heading,.25+self.pitch_stick*.5

    def controls(self,w,h):
        label=('Burner off' if self.motor else 'Burner on') if self.balloon else ('Chute open' if self.open else 'Open chute')
        return [('air-action',label,(w-14,0,14,3)),('pause','Pause',(w-14,3,14,3))]

    def draw(self,ink,w,h):
        ink.label(1,1,f'{feet(self.clearance)} AGL',0xFFF6DA)


class SoundVehicle(HangGlider):
    def __init__(self,kind,field):
        from types import SimpleNamespace
        self.kind=kind
        self.boat=kind in ('boat',*coastal_sites.CRAFT)
        self.aircraft=AIRCRAFT.get(kind)
        self.stops=[(name,*location('sound',lat,lon)) for name,lat,lon in PLACES]
        from pnw.seattle_places import places
        self.stops.append(('Space Needle',*places()['Space Needle']))
        self.stops.append(('Jimothy mural · Ballard Clay',*places()['Ballard Clay']))
        self.target_index=3 if self.boat else 1 if kind=='thun' else 0
        x,z=location('sound',*BAY) if self.boat else self.stops[0 if kind=='thun' else 4][1:]
        super().__init__(SimpleNamespace(x=x,z=z,heading=0),field.height,True)
        self.altitude=0. if self.boat else field.height(x,z)+(1200. if self.aircraft is RESEARCH_JET else 350.)
        self.throttle=self.aircraft.cruise_power if self.aircraft else 0.
        self.speed=(self.aircraft.approach+(self.aircraft.maximum-self.aircraft.approach)*self.throttle
                    if self.aircraft else 0.)
        _,tx,tz=self.stops[self.target_index]
        self.heading=math.atan2(tx-x,tz-z)

        self.runways=tuple(runway_geometry())
        self.rudder=self.throttle_rate=0.
        self.gear_down=kind!='jet'
        self.flaps=0
        self.stalled=False
        self.roll_angle=self.roll_rate=self.elevation=0.
        self.look=(0.,0.)
        self.look_yaw=self.look_pitch=0.
        self.roll_gain=1.
        self.roll_state=None
        if kind in ('thun','hangar-jet'):
            rx,rz,self.heading,_,_=self.runways[0]
            self.x=rx+18*math.sin(self.heading)
            self.z=rz+18*math.cos(self.heading)
            self.altitude=field.height(self.x,self.z)+.3
            self.speed=0.
            self.roll_state='parked'
            self.target_index=2

        if kind=='seaplane':
            self.external=True
            self.x,self.z=location('sound',47.6294,-122.3387)
            self.heading=.02
            self.altitude=field.height(self.x,self.z)+.3
            self.speed=0.
            self.roll_state='parked'
            self.target_index=3

        self.launch=self.x,self.z,self.altitude,self.heading,self.speed,self.throttle,self.roll_state
        self.crash_time=0.

    def board(self,pose):
        dx,_=BAYS[self.kind]
        self.x,self.z=HANGAR[0]+dx,HANGAR[1]
        self.heading=math.pi
        self.entry=pose
        self.board_time=0.
        self.taxi_waypoint=1
        self.speed=self.throttle=0.
        self.roll_state='boarding'

    def cancel_input(self):
        super().cancel_input()
        self.rudder=self.throttle_rate=0.
        self.look=(0.,0.)

    def toggle_speed(self):
        super().toggle_speed()
        self.throttle=1. if self.fast else self.aircraft.cruise_power if self.aircraft else 0.

    def toggle_gear(self):
        if self.aircraft is RESEARCH_JET and self.roll_state not in ('boarding','taxi','parked','takeoff','rollout'):
            self.gear_down=not self.gear_down

    def runway_at(self,x,z):
        for rx,rz,yaw,length,width in self.runways:
            dx,dz=x-rx,z-rz
            along=dx*math.sin(yaw)+dz*math.cos(yaw)
            across=dx*math.cos(yaw)-dz*math.sin(yaw)
            if 0<=along<=length and abs(across)<=width/2:
                return yaw,along,length
        return None

    def toggle_motor(self):
        self.target_index=(self.target_index+1)%len(self.stops)

    def rudder_input(self):
        return max(-1.,min(1.,self.rudder+('d' in self.keys)-('a' in self.keys)))

    def turn_aircraft(self,dt):
        """Rotate the nose and canopy together about the aircraft's local axes."""
        from geometry import Vec,add,mul,dot
        pitch_rate=-self.pitch*math.radians(self.aircraft.pitch_rate)
        yaw_rate=.14*self.rudder_input()
        rate=math.hypot(pitch_rate,yaw_rate)
        if not rate:return
        # Work in the current heading frame: +x right, +y up, +z ahead.
        se,ce=math.sin(self.elevation),math.cos(self.elevation)
        sb,cb=math.sin(self.roll_angle),math.cos(self.roll_angle)
        nose=Vec(0.,se,ce)
        canopy=Vec(sb,cb*ce,-cb*se)
        right=Vec(cb,-sb*ce,sb*se)
        tangent=add(mul(canopy,pitch_rate/rate),mul(right,yaw_rate/rate))
        sn,cs=math.sin(rate*dt),math.cos(rate*dt)
        forward=add(mul(nose,cs),mul(tangent,sn))
        # Only the component of the canopy in the turn plane rotates.
        canopy=add(canopy,mul(add(mul(tangent,cs-1),mul(nose,-sn)),pitch_rate/rate))
        horizontal=math.hypot(forward.x,forward.z)
        yaw=math.atan2(forward.x,forward.z) if horizontal>1e-10 else 0.
        self.heading+=yaw
        self.elevation=math.atan2(forward.y,horizontal)
        sy,cy=math.sin(yaw),math.cos(yaw)
        level_right=Vec(cy,0.,-sy)
        level_up=Vec(-sy*forward.y,horizontal,-cy*forward.y)
        self.roll_angle=math.atan2(dot(canopy,level_right),dot(canopy,level_up))

    def advance(self,dt,height,limits,layers=()):
        if self.crash_time:
            self.crash_time=max(0.,self.crash_time-dt)
            if not self.crash_time:
                (self.x,self.z,self.altitude,self.heading,self.speed,self.throttle,self.roll_state)=self.launch
                self.roll_angle=self.roll_rate=self.pitch=self.elevation=self.bank=0.
                self.flaps=0
                self.motor=True
                self.gear_down=self.kind!='jet'
                self.stalled=self.fast=self.descending=False
                self.clearance=self.altitude-height(self.x,self.z)
            return self.x,self.z,self.heading,0.
        start=self.x,self.z,self.altitude
        state=self.roll_state
        pose=self.move(dt,height,limits)
        if self.aircraft and layers and state not in ('boarding','parked') and (self.x,self.z,self.altitude)!=start:
            from pnw.vehicle_impact import flight_contact
            hit=flight_contact(start,(self.x,self.z,self.altitude),self.heading,self.roll_angle,
                               height,layers,5. if self.aircraft is TRAINER else 4.)
            if hit:
                self.x,self.z,self.altitude=hit
                self.speed=self.throttle=0.
                self.motor=False
                self.cancel_input()
                self.crash_time=3.
                self.menu=False
                return self.x,self.z,self.heading,0.
        return pose

    def move(self,dt,height,limits):
        blend=-math.expm1(-8*dt)
        self.look_yaw+=(1.40*self.look[0]-self.look_yaw)*blend
        self.look_pitch+=(.68*self.look[1]-self.look_pitch)*blend
        if self.throttle_rate:
            self.throttle=max(0.,min(1.,self.throttle+self.throttle_rate*dt*.35))
            self.fast=self.throttle>=.99
        if self.roll_state=='boarding':
            self.board_time+=dt
            t=min(1.,self.board_time/1.4)
            u=t*t*(3-2*t)
            ox,oz,yaw,pitch=self.entry
            x,z=ox+(self.x-ox)*u,oz+(self.z-oz)*u
            self.altitude=height(x,z)+.15+u*.58+.32*math.sin(t*math.pi)
            if t==1:self.roll_state='taxi'
            return x,z,yaw+math.remainder(self.heading-yaw,math.tau)*u,pitch*(1-u)+.03*u
        if self.roll_state=='taxi':
            if self.descending and math.dist((self.x,self.z),HANGAR)>22.:
                self.throttle=max(.85,self.throttle)
                self.roll_state='parked'
            else:
                self.descending=False
                drive=self.throttle+self.drag[1]+('up' in self.keys)-('down' in self.keys)
                target=8*max(0.,min(1.,drive))
                self.speed+=(target-self.speed)*(-math.expm1(-dt*(2 if not target else .9)))
                steer=self.stick+self.rudder_input()+self.drag[0]+('right' in self.keys)-('left' in self.keys)
                self.heading+=max(-1.,min(1.,steer))*dt*min(1.,self.speed*.26)
                self.x+=self.speed*dt*math.sin(self.heading)
                self.z+=self.speed*dt*math.cos(self.heading)
                self.altitude=height(self.x,self.z)+.73
                way=taxi_path()
                if math.dist((self.x,self.z),way[self.taxi_waypoint])<10:
                    self.taxi_waypoint=min(len(way)-1,self.taxi_waypoint+1)
                return self.x,self.z,self.heading+self.look_yaw,.03+self.look_pitch
        if self.roll_state in ('parked','takeoff','rollout'):
            if self.roll_state=='parked' and self.descending:
                self.descending=False
                strip=self.runway_at(self.x,self.z)
                if strip:
                    yaw,along,length=strip
                    self.heading=yaw if along<length/2 else yaw+math.pi
                self.roll_state='takeoff'
            if self.roll_state=='takeoff':self.speed+=3.8*dt
            elif self.roll_state=='rollout':self.speed=max(0.,self.speed-self.aircraft.brakes*dt)
            self.x+=math.sin(self.heading)*self.speed*dt
            self.z+=math.cos(self.heading)*self.speed*dt
            self.altitude=height(self.x,self.z)+.3
            self.clearance=.3
            if self.roll_state=='takeoff' and self.speed>=self.aircraft.approach:self.roll_state='climbout'
            elif self.roll_state=='rollout' and self.speed==0:self.roll_state='parked'
            return self.x,self.z,self.heading+self.look_yaw,.03+self.look_pitch
        roll=self.stick+self.drag[0]+('right' in self.keys)-('left' in self.keys)
        pitch=self.pitch_stick+self.drag[1]+('up' in self.keys)-('down' in self.keys)
        smooth=-math.expm1(-3*dt)
        roll=max(-1.,min(1.,roll))
        if self.boat:
            self.bank+=(roll-self.bank)*smooth
        else:
            self.roll_rate+=(roll*self.roll_gain*math.radians(self.aircraft.roll_rate)-self.roll_rate)*smooth
            self.roll_angle=math.remainder(self.roll_angle+self.roll_rate*dt,math.tau)
        self.pitch+=(max(-1.,min(1.,pitch))-self.pitch)*smooth
        cruise=({'sailboat':5.,'yacht':12.,'speedboat':14.,'jet-ski':17.}.get(self.kind,10.)*(2.2 if self.fast else 1.)) if self.boat else self.aircraft.approach+(self.aircraft.maximum-self.aircraft.approach)*self.throttle
        if self.kind=='sailboat':
            # Sheltered bay breeze from the southwest; tacking makes headway upwind.
            wind_angle=math.remainder(self.heading-math.radians(225),math.tau)
            cruise*=min(1.,.06+1.55*math.sin(wind_angle*.5)**2+abs(math.sin(wind_angle))*.45)
        if self.descending and self.aircraft:self.gear_down=True
        if self.descending:cruise=0. if self.boat else self.aircraft.approach
        if not self.boat and not self.descending:
            cruise=max(12.,cruise-8.*(1.-self.throttle)-40.*math.sin(self.elevation)-3.*self.flaps)
        if self.aircraft is RESEARCH_JET and self.gear_down and not self.descending:cruise*=.88
        self.speed+=(cruise-self.speed)*(-math.expm1(-dt/(self.aircraft.spool_time if self.aircraft else 1.)))
        if self.boat:self.heading+=self.bank*dt*{'yacht':.31,'speedboat':.85,'jet-ski':1.15,'sailboat':.40}.get(self.kind,.64)
        else:
            self.turn_aircraft(dt)
            self.bank=self.roll_angle/math.radians(55)
            self.heading+=dt*9.81*math.sin(self.roll_angle)*math.cos(self.elevation)/max(20.,self.speed)
            stall_speed=self.aircraft.stall-2.*self.flaps+6.*max(0.,-self.pitch)
            self.stalled=self.roll_state is None and self.speed<stall_speed+(3. if self.stalled else 0.)
        west,east,south,north=limits
        ground_speed=self.speed*math.cos(self.elevation)
        x=self.x+ground_speed*dt*math.sin(self.heading)
        z=self.z+ground_speed*dt*math.cos(self.heading)
        if self.boat:x,z=max(west,min(east,x)),max(south,min(north,z))
        ground=height(x,z)
        if self.boat and ground>.01:self.speed=0.
        else:self.x,self.z=x,z
        if not self.boat:
            lift=math.cos(self.roll_angle)
            next_alt=self.altitude+dt*(self.speed*math.sin(self.elevation)-9.*(1.-lift)-12*self.descending)
            if self.stalled:next_alt=min(next_alt,self.altitude-8.*dt)
            if self.roll_state=='climbout':
                next_alt=self.altitude+dt*9.
                if next_alt-ground>=30 or self.descending:self.roll_state=None
            manual_approach=self.roll_state is None and self.speed<self.aircraft.approach+7. and abs(self.bank)<.18 and -.15<=self.elevation<=.01
            strip=self.runway_at(x,z) if self.descending or manual_approach else None
            on_approach=False
            if not strip and (self.descending or manual_approach) and self.gear_down and abs(self.bank)<.18 and self.speed<self.aircraft.approach+7.:
                on_approach=True
                if next_alt<=ground+.3:
                    self.descending=False
                    self.roll_state='rollout'
                    self.elevation=self.roll_angle=self.roll_rate=self.bank=0.
            if strip and self.gear_down and self.speed<self.aircraft.approach+7.:
                yaw,along,length=strip
                aligned=math.cos(self.heading-yaw)
                remaining=length-along if aligned>0 else along
                on_approach=abs(aligned)>.97 and remaining>self.speed**2/(2.*self.aircraft.brakes)+3.
                if on_approach and next_alt<=ground+.3:
                    self.heading=yaw if aligned>0 else yaw+math.pi
                    self.descending=False;self.roll_state='rollout'
                    self.elevation=self.roll_angle=self.roll_rate=self.bank=0.
            self.altitude=max(ground+(.3 if self.roll_state or on_approach else 6.),next_alt)
        self.clearance=max(0.,self.altitude-ground)
        camera_pitch=.06+.08*self.pitch if self.boat else -self.elevation
        return self.x,self.z,self.heading+self.look_yaw,camera_pitch+self.look_pitch

    def wheel_items(self):
        items=super().wheel_items()
        descent='Go' if self.descending else 'Stop'
        if not self.boat:
            descent='Take off' if self.roll_state in ('taxi','parked') else 'Go around' if self.descending else 'Approach'
        return [(action,'Waypoint' if action=='motor' else descent if action=='descend' else label,angle)
                for action,label,angle in items]

    def controls(self,w,h):
        if not self.menu and self.roll_state=='taxi' and self.runway_at(self.x,self.z):
            return [('descend','Take off',(w-12,0,12,2)),('pause','Pause',(w-11,3,11,3))]
        if not self.menu and self.boat:return [('wheel','Helm',(w-11,0,11,3)),('pause','Navigation',(w-12,3,12,3))]
        if not self.menu and self.aircraft is RESEARCH_JET:
            return []
        if not self.menu:return [('wheel','Flight',(w-11,0,11,3)),('pause','Pause',(w-11,3,11,3))]
        return super().controls(w,h)

    def draw(self,ink,w,h):
        name,x,z=self.stops[self.target_index]
        bearing=round(math.degrees(math.atan2(x-self.x,z-self.z)))%360
        distance=math.hypot(x-self.x,z-self.z)/1852
        if self.boat:
            ink.fill((.5,.6,15,3.4),0x203837DC)
            ink.label(1,1,f'{self.speed/.514444:.1f} kt',0xFFF4DC)
            ink.label(1,2,f'HDG {round(math.degrees(self.heading))%360:03d}°',0xFFF4DC)
            if self.kind=='sailboat':ink.label(1,3,'Wind from SW',0xFFF4DC)
            if self.menu:
                for _,_,angle in self.wheel_items():ink.sector(w/2,h/2,self.radius(w,h),angle)
            if getattr(self,'coastal_target',None):return
            ink.label(1,h-3,name,0xFFF4DC)
            ink.label(1,h-2,f'{distance:.1f} NM  {bearing:03d} deg',0xFFF4DC)
            return
        if self.crash_time:
            ink.fill((w/2-20,h/2-1,40,3),0x231A1BEF)
            ink.label(w/2-18,h/2,f'Aircraft impact · restarting in {math.ceil(self.crash_time)} s',0xFFE1B1)
            return
        if self.menu:
            for _,_,angle in self.wheel_items():
                ink.sector(w/2,h/2,self.radius(w,h),angle)
        if self.roll_state in ('boarding','taxi'):
            if self.roll_state=='boarding':label='Boarding'
            elif self.runway_at(self.x,self.z):label='Runway · A to take off'
            else:
                px,pz=taxi_path()[self.taxi_waypoint]
                bearing=round(math.degrees(math.atan2(px-self.x,pz-self.z)))%360
                label=f'Taxi {bearing:03d}° · {feet(math.hypot(px-self.x,pz-self.z))}'
            ink.label(1,1,label,0xFFEDBF)
            return
        power='APPR' if self.descending else f'THR {round(100*self.throttle)}%'
        if self.aircraft is RESEARCH_JET:
            if self.stalled:ink.label(w/2-2,h*.58,'STALL',0xFFCD79)
            return
        lines=(name,f'{distance:.1f} NM  BRG {bearing:03d}',
               f'HDG {round(math.degrees(self.heading))%360:03d}  {power}',
               f'{feet(self.clearance)} AGL  {self.speed/.514444:.0f} kt')
        status='STALL: nose down + power' if self.stalled else f'Flaps {self.flaps*10} deg'
        lines+=(status,)
        lines+=('Start: pause   View: wheel',)
        ink.fill((.5,.6,min(w,max(map(len,lines))+1),len(lines)+.6),0x14231FE8)
        for i,line in enumerate(lines):ink.label(1,1+i,line,0xEEE8CC)


def regional_vehicle(kind,field):
    if kind in ('canoe','kayak'):
        from pnw.light_craft import PaddleCraft
        return PaddleCraft(kind,field)
    if kind=='helicopter':
        from pnw.light_craft import Helicopter
        return Helicopter(field)
    return SoundVehicle(kind,field)
