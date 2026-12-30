"""Perspective terrain for the graphical Rainier walk. World coordinates are metres."""
from array import array
from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache
import ctypes as C
import gc
import os
import math
import random
import struct
import time
import zlib

from geometry import Vec, cross, sub, unit
from pnw.elevation import Elevation,surface
from pnw import fremont_lookout as lookout
from pnw import paradise_meadow as paradise
from pnw.river_channel import TROUT_POOL
from pnw import homestead
from pnw.park_wildlife import trail_world,SPECIES as PARK_SPECIES
from pnw.river_camp import CAMP, OVERLOOK, SUPPLIES, camp_materials, campsite, river_stones
from pnw.river_detail import RiverQuality, shade_tree
from pnw.forest_floor import blade, broadleaf_clump, fern, nurse_log, snag, spruce_sprays, trail_cover
from pnw.rainier_habitat import forest_sites,regional_stand,ridge_grass,understory
from pnw import municipal, local_drives, fremont_troll, market_visit, town_walk
from pnw.traffic import BODY_SIZE,PARKED_CYCLE_MASS,VEHICLE_MASS,MAX_DRIVE_STEP,traffic_step,vehicle_type,vehicle_paint,mirror_alerts,spray_flags
from pnw.locomotion import FootGait
from pnw.foot_traffic import RAINCOAT,rainwear
from pnw.street_life import StreetLife
from pnw.winter_gear import WinterGear
from pnw import coastal_sites, ferries, rail
from pnw.outings import AIRCRAFT,AIR_SPORTS,start_sport,HANGAR,BAYS,ExploreMenu,PauseMenu,regional_vehicle
from pnw.hiking import HikeMenu, ReliefMap, bounds, region_field, summit_start
from pnw.valley_map import ValleyMap
from pnw.river_fishing import Fishing,vibration,watch_rod
from pnw.river_party import PartyMenu
from pnw.river_overlay import Ink, album_tools, draw_book, hit, tools as river_tools
from pnw.river_notebook import DiscoveryBook
from pnw.river_explore import DIPPER_ROCK, OTTER_POOL, bank_sign, ground_target, project_subject, read_photo, save_photo, sighting, walk_to
from pnw.species import PERCH_FLIGHT, REGIONAL, group
from pnw.river_walk import BERRY_BLUFF, BUSHES, FOX, BerryTrail, blueberry_patch, centerline_distances_sq, channel, nearby_calls, river_gain, site, wet
from pnw.river_walk import hiking_paths, hiking_segments, trail_surface
from vegetation import ground_color, noise

GROUND_ROLL=('boarding','taxi','parked','takeoff','rollout')

def prepare_outing(outing,ground_source,autopilot=False,pack=None,trip=None,rate=1.):
    if outing=="terrain-pack":
        from pnw.pack_outing import pack_world
        return trail_world(pack_world,pack),None,None,None,None
    from pnw.outings import StreetRide,build_world,is_road_ride
    from pnw import town_walk
    extra=outing=='hoh' or outing in town_walk.TOWNS or town_walk.local_visit(outing)
    world=trail_world(build_world,outing) if extra else build_world(outing)
    if outing in ('hoh','scuba',*market_visit.FLOORS):return world,None,None,None,None
    from pnw.seattle_places import BridgeRoads
    from pnw.vehicle_impact import StreetObstacles
    field,_,mesh=world[:3]
    if trip and hasattr(field,'route_relief'):
        from dataclasses import replace
        from pnw.stream_ground import route_relief
        relief=route_relief(os.environ.get('TERRAIN_MEDIUM_DEM'),trip.route,field)
        if relief:
            field=replace(field,route_relief=relief)
            world=(field,*world[1:])
    solid_vertices=world[6]
    @lru_cache(maxsize=32768)
    def ground(x,z):return surface(field,x,z)
    horizon=neighborhood=None
    terminal=ferries.STARTS.get(outing)
    kind=terminal[0] if terminal else outing
    street=is_road_ride(kind)
    vehicle=StreetRide(kind,planned=trip is not None) if street else None
    if autopilot:
        from pnw.outings import sr99_autopilot_route
        vehicle.shop_route=vehicle.route=sr99_autopilot_route(outing)
        vehicle.simulation_rate=rate
        vehicle.autopilot_max=True
        message=vehicle.toggle_autopilot()
        if not vehicle.autopilot:raise ValueError(message)
    if street:
        x,z=ferries.SERVICES[terminal[1]].road_exit(0)[:2] if terminal else (vehicle.x,vehicle.z)
        if trip:x,z=trip.route[0]
    bridges=BridgeRoads(ground)
    from pnw.stream_ground import passage_anchor_samples
    bed=getattr(field,'road_surface',None)
    nodes={p for p in bridges.grade_anchors if bed is None or not bed.contains(*p)}
    # Include cover inside long bores in the same offline survey query.
    for spans in bridges.regional_spans.values():
        if spans[0][1]=='tunnel':
            nodes.update(row[3] for row in spans[1:] if row[3] not in bridges.grade_anchors)
    dem=os.environ.get('TERRAIN_FINE_DEM') or os.environ.get('TERRAIN_MEDIUM_DEM')
    bridges.fix_passage_profiles(passage_anchor_samples(dem,tuple(sorted(nodes))))
    if ((outing in AIRCRAFT or street) and ground_source=='Aerial'
            and os.environ.get('POCKET_TERRAIN_STREAM')=='1' and os.environ.get('TERRAIN_MEDIUM_DEM')
            and not getattr(field,'survey',None)):
        from pnw.terrain import FlightHorizon,offline
        if offline() or os.environ.get('TERRAIN_AERIAL'):
            horizon=FlightHorizon()
            horizon.bridges=bridges
            if outing in AIRCRAFT:
                vehicle=regional_vehicle(outing,Elevation(field))
                agl=vehicle.altitude-ground(vehicle.x,vehicle.z)
                if agl<600:
                    horizon.prime_departure(vehicle.x,vehicle.z,field,vehicle.speed,agl=agl,ground_roll=vehicle.roll_state in GROUND_ROLL)
            else:
                horizon.prime_departure(x,z,field,vehicle.speed,street=True)
    elif street and ground_source=='Aerial' and os.environ.get('POCKET_TERRAIN_STREAM')!='1':
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        horizon.bridges=bridges
        horizon.prime_street_photo(x,z,field)
    if street:
        from pnw.regional_scenery import Neighborhood
        # The first traffic update visits these citywide indexes even
        # outside downtown. Build them once on the outing loader.
        from pnw.crosswalks import marked_crossings,junction_cells
        marked_crossings()
        junction_cells()
        survey=horizon.departure_surface(field) if horizon else Elevation(field)
        neighborhood=Neighborhood.prepare_drive(x,z,survey,field,bridges)
    elif outing in market_visit.DESTINATIONS.values():
        # Build the pedestrian mesh and obstacle index on the outing loader.
        # The render thread checks the actual arrival cell and survey at handoff.
        from pnw.regional_scenery import Neighborhood,database_path
        source=getattr(field,'scenery_path',None) or database_path()
        x,z=market_visit.arrival(outing,source)[:2]
        cell=math.floor(x/512),math.floor(z/512),False
        neighborhood=Neighborhood.prepare_drive(x,z,Elevation(field),field,bridges,walk=(source,cell,None))
    walls=StreetObstacles(mesh,solid_vertices)
    if trip:
        from pnw.vehicle_impact import vehicle_wall_contacts
        layers=[walls,neighborhood[1]] if neighborhood else [walls]
        walls.height_offset=survey.baked_offset
        from copy import copy
        deck_tracker=copy(bridges)
        deck_tracker.live_height=survey
        @lru_cache(maxsize=1)
        def route_deck(leg):
            return bridges.departure_deck(*trip.route[leg:leg+2])
        def blocked(leg,u,v,sn,cs):
            deck=route_deck(leg)
            height=survey(u,v)
            if deck is not None:
                height=deck_tracker.lane_height(u,v,math.atan2(sn,cs),height,deck)
            if any(vehicle_wall_contacts(vehicle.actor_kind,u,v,height+.75,sn,cs,layers)):return True
            deck_tracker.deck=deck
            deck_tracker.last_position=(u,v)
            deck_tracker.last_height=height
            vehicle.bridge_roads=deck_tracker
            return False
        try:vehicle.start_trip(trip,blocked)
        except ValueError:
            if horizon:horizon.close()
            raise
    # Building the street network can leave a major collection due just as
    # the first streamed tiles arrive. Pay that cost on the loading screen.
    # Leave automatic collection and the process-wide thresholds alone.
    if street and gc.isenabled() and 0<gc.get_threshold()[2]<gc.get_count()[2]:
        gc.collect()
    departure=(vehicle,horizon) if vehicle else None
    return world,bridges,walls,neighborhood,departure

@lru_cache(maxsize=1)
def valley_floor():
    from pnw.river_channel import RiverFloor
    river=channel()
    bed=river.bed_field(site()[0])
    return bed,RiverFloor(river,lambda x,z:surface(bed,x,z))


# Illustrative encounters around the starting meadow (east, north, model scale).
ENCOUNTERS=(('marmot',-95.,153.,.78),('eagle',1.,17.,1.),
            ('chipmunk',BUSHES[1][0]+1.,BUSHES[1][1]-.6,.30),('squirrel',BUSHES[0][0]+1.,BUSHES[0][1]-.7,.45),
            ('pika',-82.,126.,.38),('goat',-117.,187.,1.45),('fox',*FOX,.86),('bear',40.,28.,1.4),('trout',*TROUT_POOL,.65))


def regional_encounters():
    _,segments=site()
    # Distribute encounters back along the mapped watercourse and its banks.
    reach=[seg for seg in segments if all(abs(v)<550 for v in seg[:2])]
    sites=[]
    for i,(key,spec) in enumerate(REGIONAL.items()):
        if spec.form=='salmon':continue  # Slippery Falls lies below the playable reach.
        a,b,u,v,length=reach[(i*7)%len(reach)]
        along=length*((i%5+1)/7)
        kind=group(spec.form)
        across=0 if kind=='Fish' else (12+i%23)*(1 if i%2 else -1)
        x=a+along*u+across*v;z=b+along*v-across*u
        if key=='american_dipper':x,z=DIPPER_ROCK
        if key=='north_american_river_otter':x,z=OTTER_POOL
        if key=='american_crow':x,z=BUSHES[2][0]+1.4,BUSHES[2][1]-.3
        if key=='barred_owl':x,z=-4.,24.
        if key=='western_tiger_swallowtail':x,z=1.2,9.
        sites.append((key,x,z,spec.length))
    return tuple(sites)


ENCOUNTERS+=regional_encounters()
# Additional individuals share their species' mesh and animation buffers.
def populate(homes):
    rng=random.Random(881)
    extras=[]
    for key,x,z,size in homes:
        form=REGIONAL[key].form if key in REGIONAL else key
        if form=='trout':
            offsets=[(-2.,-1.),(-1.,2.5),(1.8,3.6),(.5,-3.)]
        elif form in ('finch','tit','crested','crow','elk','deer','butterfly','swallowtail','bee','chipmunk','squirrel'):
            offsets=[(rng.uniform(-13,13),rng.uniform(-13,13)) for _ in range(4)]
        else:continue
        if form in ('tit','finch','crested'):
            # Additional flocks along the mapped trails, away from the riverbank homes.
            path=rng.choice(hiking_paths())['xz']
            tx,tz=rng.choice(path)
            offsets.extend((tx-x+rng.uniform(-7,7),tz-z+rng.uniform(-7,7)) for _ in range(3))
        for j,(dx,dz) in enumerate(offsets,1):
            px,pz=x+dx,z+dz
            if (channel().water_height(px,pz) is not None)==(form=='trout'):
                extras.append((f'{key}#{j}',px,pz,size))
    return tuple(extras)

ENCOUNTERS+=populate(ENCOUNTERS)
ENCOUNTERS+=(('brook_trout#1',TROUT_POOL[0]+.65,TROUT_POOL[1]+.5,REGIONAL['brook_trout'].length),)
PERCHES={'owl','tufted owl','crested','climber','woodpecker','kingfisher','tit','wren','finch','songbird'}



class PhotoSlice(C.Structure):
    _fields_=[('level',C.c_uint),('side',C.c_uint),('first',C.c_uint),('rows',C.c_uint),('rgb',C.c_char_p)]


class AnimalDraw(C.Structure):
    _fields_=[('first',C.c_uint),('second',C.c_uint),('index',C.c_uint),
              ('count',C.c_uint),('stride',C.c_uint),('blend',C.c_float),('x',C.c_float),
              ('y',C.c_float),('z',C.c_float),('heading',C.c_float),('shadow',C.c_float),('slope_x',C.c_float),('slope_z',C.c_float)]


SUMMIT_DANCERS=(('fox',0.,0.,1.),('marmot',0.,0.,.9))


def append_animals(vertices,high=False,animals=ENCOUNTERS):
    """Store each (vertex, material) once per pose, sharing indices across poses."""
    from pnw.wildlife_models import FOX_ASSETS, FOX_FRAMES, pose
    indices=array('I')
    spans=[]
    models={}
    for key,x,z,scale in animals:
        species=key.split('#')[0]
        if species in models:
            spans.append(models[species])
            continue
        low_mesh=species in REGIONAL and not (high and (math.hypot(x,z)<30 or REGIONAL[species].form=='otter'))
        frames=FOX_FRAMES if species in FOX_ASSETS else 3
        first=len(vertices)//7
        offset=len(indices)
        _,faces=pose(species,0,False,low_mesh)
        palette={}
        for i in range(0,len(faces),4):
            a,b,c,color=faces[i:i+4]
            for j in (a,b,c):
                key=(j,color)
                indices.append(palette.setdefault(key,len(palette)))
        for frame in range(frames):
            points,_=pose(species,frame,False,low_mesh)
            for j,color in palette:
                x,y,z,light=points[j*4:j*4+4]
                vertices.extend((x*scale,y*scale,z*scale,((color>>16)&255)*light/255,
                                 ((color>>8)&255)*light/255,(color&255)*light/255,0.))
        models[species]=(first,len(palette),frames,offset,len(indices)-offset)
        spans.append(models[species])
    return indices,spans


def summit_dancers(climb,field,origin,spans):
    if not climb or not climb.dancing:return (AnimalDraw*0)()
    yaw=climb.heading+math.pi
    dx,dz=math.sin(yaw),math.cos(yaw)
    dancers=[]
    for i,(first,stride,frames,index,count) in enumerate(spans):
        beat=climb.wave*math.tau*.92+i*math.pi
        side=(i-.5)*1.36+.17*math.sin(beat)
        depth=3.8+.12*math.cos(beat)
        x,z=climb.x+dx*depth+dz*side,climb.z+dz*depth-dx*side
        hop=max(0.,math.sin(beat))**2*.22
        cycle=climb.wave*1.3*frames+i
        frame=int(cycle)%frames
        turn=math.degrees(yaw)+24*math.sin(beat)+(165 if i else 12)
        dancers.append(AnimalDraw(first+frame*stride,first+(frame+1)%frames*stride,
            index,count,stride,cycle%1,x,surface(field,x,z)-origin.y+hop,z,turn,0,0,0))
    return (AnimalDraw*len(dancers))(*dancers)


def trout_rise(age,hatch):
    # A short surface take once per feeding interval.
    phase=age%17.
    return math.sin(math.pi*phase/1.6)**2 if hatch and phase<1.6 else 0.


# Local offsets from each animal's home. Time along each leg is proportional
# to its length, so a long traverse has the same gait as a short one.
GAME_TRAIL=((0,0),(-5,8),(-11,12),(-16,5),(-10,-3),(-3,-5))
TRAIL_LEGS=tuple((x,z,ex-x,ez-z,math.hypot(ex-x,ez-z))
    for (x,z),(ex,ez) in zip(GAME_TRAIL,GAME_TRAIL[1:]+GAME_TRAIL[:1]))
TRAIL_LENGTH=sum(leg[-1] for leg in TRAIL_LEGS)
GRAZERS={'fox':(1.,1.8),'bear':(.9,1.),'goat':(.72,.95),'marmot':(.22,.52),
         'squirrel':(.18,1.2),'chipmunk':(.12,1.1),'pika':(.13,.8)}

def forage(age,scale,speed):
    pause=2.8
    t=age%(TRAIL_LENGTH*scale/speed+len(TRAIL_LEGS)*pause)
    for x,z,dx,dz,length in TRAIL_LEGS:
        duration=length*scale/speed
        if t<=pause+duration:
            along=max(0.,t-pause)/duration
            return (x+dx*along)*scale,(z+dz*along)*scale,-math.degrees(math.atan2(dz,dx)),t>pause
        t-=pause+duration
    return 0.,0.,0.,False

def bird_excursion(age,index):
    """Fly out from the home perch, bank around and settle back onto it."""
    flight=9.+index%7
    elapsed=(age+index*3.7)%(flight+5.+index%5)
    if elapsed>=flight:return 0.,0.,0.,0.,False
    angle=math.tau*elapsed/flight
    reach=6.+index%10
    side=1 if index%2 else -1
    dx=reach*math.sin(angle)
    dz=side*.65*reach*(1-math.cos(angle))
    heading=-math.degrees(math.atan2(side*.65*math.sin(angle),math.cos(angle)))
    return dx,dz,(3.+index%4)*math.sin(angle/2)**2,heading,True


def encounters(field,origin,spans,age,fed=False,observer=(0.,0.),subjects=None,optics=None,hatch=False,fly=None,fish_key='trout',kept_brook=False,reactions=None):
    draws=[]
    for i,((key,x,z,_),(first,stride,frames,index,count)) in enumerate(zip(ENCOUNTERS,spans)):
        if kept_brook and key=='brook_trout#1':continue
        species,_,individual=key.partition('#')
        local_age=age+2.9*int(individual or 0)
        heading=altitude=0.
        seconds=2.5
        moving=True
        flight=False
        if species in GRAZERS:
            dx,dz,heading,moving=forage(age+i*3.1,*GRAZERS[species])
            if species=='fox':
                # Come to meet the berry picker as they approach the den.
                approach=min(1.,math.hypot(x-observer[0],z-observer[1])/14.)
                dx*=approach
                dz*=approach
            if reactions and key in reactions.responses:
                dx,dz,heading,moving=reactions.pose(key,x,z,dx,dz,heading,moving,observer)
            x+=dx
            z+=dz
            seconds=(17/24)/frames if species=='fox' else .38
        elif species=='eagle':
            angle=age*.15
            x+=26*math.sin(angle)
            z+=15*(1-math.cos(angle))
            heading=-math.degrees(math.atan2(15*math.sin(angle),26*math.cos(angle)))
            altitude=9.+3.*math.sin(angle)
            seconds=1.8
        if species=='fox' and fed:
            x,z=FOX
            heading=30.
            altitude=.15*abs(math.sin(age*4))
        if species=='trout':
            z+=1.6*math.sin(local_age*.8)
            x+=.3*math.cos(local_age*.8)
            heading=-90 if math.cos(local_age*.8)>0 else 90
            altitude=0.
        if species in REGIONAL:
            spec=REGIONAL[species]
            heading=(i*137)%360
            if species=='american_dipper':altitude=.50+.025*math.sin(age*3.)
            if species=='north_american_river_otter':
                x+=1.8*math.sin(age*.38);z+=.6*math.cos(age*.38)
                heading=math.degrees(math.atan2(.6*math.sin(age*.38),1.8*math.cos(age*.38)))
                altitude=-.209+.013*math.cos(age*2.)-(reactions.dive if reactions else 0.)
            if spec.form in PERCHES:altitude=1.6
            if spec.form in PERCH_FLIGHT:
                dx,dz,lift,orientation,flight=bird_excursion(age,i)
                x+=dx
                z+=dz
                altitude+=lift
                moving=flight
                if flight:heading=orientation
            if spec.form in ('butterfly','swallowtail','bee','dragonfly','moth','bat','hummer'):
                altitude=.68+.18*math.sin(age*2+i)
                x+=.55*math.cos(age+i);z+=.35*math.sin(age+i)
        if fly and key==fish_key:
            fx,fz,t=fly
            approach=min(1.,t/2.)
            heading=-math.degrees(math.atan2(fz-z,fx-x))
            x+=(fx-x)*approach
            z+=(fz-z)*approach
        distance=math.hypot(x-observer[0],z-observer[1])
        if distance>230*(optics[2] if optics else 1.):continue
        phase=(age/seconds)%frames if moving else 0.
        frame=int(phase);blend=phase-frame
        if flight:
            frame=1
            blend=.5+.5*math.sin(age*(9+i%7))

        if species!='fox':blend=blend*blend*(3-2*blend)
        level=None
        if species=='trout' or (species in REGIONAL and group(REGIONAL[species].form)=='Fish'):
            level=channel().water_height(x,z)
            if level is None:continue
        bed=surface(field,origin.x+x,origin.z+z)
        if species=='north_american_river_otter':
            stage=channel().water_height(x,z)
            if stage is None:continue
            y=stage-origin.y+altitude
        elif level is None:y=bed-origin.y+altitude
        else:
            hold=max(bed+.025,level-.53)
            rise=trout_rise(local_age,hatch) if species=='trout' else 0.
            if fly and key==fish_key:
                rise=0.
                hold+=(level-.16-hold)*min(1.,fly[2]/2.)
            y=hold+(level+.20-hold)*rise-origin.y
        shadow=0. if species=='north_american_river_otter' or altitude>.05 or distance>38 else ENCOUNTERS[i][3]
        slope_x=surface(field,origin.x+x+1,origin.z+z)-origin.y-y if shadow else 0.
        slope_z=surface(field,origin.x+x,origin.z+z+1)-origin.y-y if shadow else 0.
        draw=AnimalDraw(first+frame*stride,first+((frame+1)%frames)*stride,
                               index,count,stride,blend,x,y,z,heading,shadow,slope_x,slope_z)
        priority=1
        if optics:
            camera,aspect,zoom=optics
            point=project_subject(camera,aspect,zoom,(species,x,y+.23*ENCOUNTERS[i][3],z,ENCOUNTERS[i][3]))
            if point and -.1<point[0]<1.1 and -.1<point[1]<1.1:priority=0
            elif distance>230:continue
        draws.append(((priority,distance),draw,key,ENCOUNTERS[i][3]))
    draws.sort(key=lambda item:item[0])
    visible=[entry[1] for entry in draws[:48]]
    if subjects is not None:
        subjects.extend((key,d.x,d.y+.23*size,d.z,size) for _,d,key,size in draws[:48])
    return (AnimalDraw*len(visible))(*visible)


def build_world(high=True,plant_sites=None,regional=False,*,field=None):
    field,segments=(field if field is not None else region_field(),()) if regional else (valley_floor()[0],site()[1])
    origin=Vec(0,surface(field,0,0),0)
    triangles=array('f')
    detail=array('f')
    target=triangles
    shadows=None if regional else bytearray(1024*1024)

    def vertex(p,color,ground=0.):
        return (p.x-origin.x,p.y-origin.y,p.z-origin.z,*(max(0,min(255,c))/255 for c in color),ground)

    def face(a,b,c,color,material=0.,*,across=None):
        materials=material if isinstance(material,tuple) else (material,material,material)
        if across is not None:
            for p,m,r in zip((a,b,c),materials,across):
                target.extend((p.x-origin.x,p.y-origin.y,p.z-origin.z,r,color[1]/255,color[2]/255,m))
            return
        n=unit(cross(sub(b,a),sub(c,a)))
        light=.74+.26*(n.y*.78-n.x*.52-n.z*.35)
        rgb=tuple(max(0,min(255,v*light))/255 for v in color)
        for p,m in zip((a,b,c),materials):target.extend((p.x-origin.x,p.y-origin.y,p.z-origin.z,*rgb,m))

    patch=getattr(getattr(field,'inset',None),'inset',None) if regional else None
    distant_patch=array('f')

    def terrain(field):
        child=getattr(field,'inset',None)
        if child:
            west=round((child.origin.x-field.origin.x)/field.dx)
            south=round((child.origin.z-field.origin.z)/field.dz)
            east=west+round((child.nx-1)*child.dx/field.dx)
            north=south+round((child.nz-1)*child.dz/field.dz)
        mesh=None if regional else field.mesh()
        colors=[]
        previous=[]
        for iz in range(field.nz):
            if regional:colors=[]
            for ix in range(field.nx):
                k=iz*field.nx+ix
                ax,bx=max(0,ix-1),min(field.nx-1,ix+1)
                az,bz=max(0,iz-1),min(field.nz-1,iz+1)
                sx=(field.values[iz*field.nx+bx]-field.values[iz*field.nx+ax])/((bx-ax)*field.dx)
                sz=(field.values[bz*field.nx+ix]-field.values[az*field.nx+ix])/((bz-az)*field.dz)
                n=unit(Vec(-sx,1,-sz))
                point=(Vec(field.origin.x+ix*field.dx,field.values[k],field.origin.z+iz*field.dz)
                       if regional else mesh.vertices[k])
                # Reserve .98–1.0 for regional ground. The shader interpolates
                # the DEM normal's vertical component across triangle edges.
                material=.98+.02*n.y if regional else 1.
                rgb=ground_color(point,n)
                if not regional and channel().water_height(point.x,point.z) is not None:
                    rgb=(95,108,101)
                    material=.94
                light=.55+.45*max(0,n.y*.75-n.x*.51-n.z*.42)
                colors.append(vertex(point,tuple(c*light for c in rgb),material))
            if regional:
                # The regional field is a regular grid. Only two shaded rows
                # are needed to emit its triangles, including the summit inset.
                if previous:
                    for ix in range(field.nx-1):
                        output=triangles
                        if child and west<=ix<east and south<=iz-1<north:
                            if child is not patch:continue
                            output=distant_patch
                        a,b=previous[ix],previous[ix+1]
                        c,d=colors[ix],colors[ix+1]
                        for v in (a,c,b,b,c,d):output.extend(v)
                previous=colors
        if regional:
            if child and child is not patch:terrain(child)
            return
        for a,b,c,material,_ in mesh.triangles:
            if material=='terrain':
                for i in (a,b,c):triangles.extend(colors[i])
            else:face(mesh.vertices[a],mesh.vertices[b],mesh.vertices[c],(46,80,62))
    terrain(field)

    if regional:
        position=lookout.location(field)
        if position:
            def ridge_height(x,z):return surface(field,x,z)
            lookout.build(ridge_height,face,*position)
            ridge_grass(ridge_height,face,random.Random(1934),*position)
        clearing=lookout.location(field,paradise.LATITUDE,paradise.LONGITUDE)
        if clearing:
            def meadow_height(x,z):return surface(field,x,z)
            paradise.meadow(meadow_height,face,*clearing)
            paradise.groundcover(meadow_height,face,*clearing)
            if getattr(field,'inset',None):
                from pnw.hiking import BikeLoop
                BikeLoop(clearing).build_track(meadow_height,face)
        if getattr(field,'inset',None):
            import subprocess
            from dataclasses import replace
            from pnw import summit_horizon
            try:horizon=summit_horizon.samples()
            except (OSError,ValueError,ImportError,zlib.error,subprocess.SubprocessError) as error:
                print(f'Using local Rainier horizon: {error}')
            else:
                summit_horizon.append_mesh(triangles,field,origin.y,*horizon)
                field=replace(field,panorama=True)
            from pnw.summit_ski import COURSES,RAMP_LENGTH,LIP_HEIGHT,HALF_WIDTH
            for course in COURSES[1:]:
                for gate,lane in (*course.gates,(course.length,0.)):
                    for offset in (-2.7,2.7):
                        x,z=course.location(gate,lane+offset)
                        y=surface(field,x,z)
                        face(Vec(x-.11,y-.1,z),Vec(x+.11,y-.1,z),Vec(x,y+2.,z),(200,112,35))
                        face(Vec(x,y+2.,z),Vec(x,y+1.3,z),Vec(x+.85,y+1.7,z-.65),
                             (236,116,51) if gate<course.length else (65,172,135))
                for lip,lane in course.jumps:
                    previous=None
                    for j in range(9):
                        edge=[]
                        for offset in (-HALF_WIDTH,HALF_WIDTH):
                            x,z=course.location(lip-RAMP_LENGTH+j,lane+offset)
                            edge.append(Vec(x,surface(field,x,z)+.025+j*LIP_HEIGHT/RAMP_LENGTH,z))
                        if previous:
                            color=(101,188,206) if j==8 else (201,224,232)
                            face(previous[0],previous[1],edge[0],color)
                            face(edge[0],previous[1],edge[1],color)
                        previous=edge
                    feet=[Vec(v.x,surface(field,v.x,v.z),v.z) for v in edge]
                    face(edge[0],edge[1],feet[0],(124,174,191))
                    face(feet[0],edge[1],feet[1],(124,174,191))
        triangles.extend(distant_patch)
        base_count=len(triangles)//7
        if patch:
            terrain(patch)
            from pnw.summit_ski import GATES,location
            for gate,lane in (*GATES,(150.,0.)):
                for offset in (-2.7,2.7):
                    x,z=location(gate,lane+offset)
                    y=surface(patch,x,z)
                    for dx,dz in ((.08,0),(0,.08)):
                        face(Vec(x-dx,y-.1,z-dz),Vec(x+dx,y-.1,z+dz),Vec(x,y+1.8,z),(238,170,65))
                    face(Vec(x,y+1.8,z),Vec(x,y+1.23,z),Vec(x+.65,y+1.57,z-.65),
                         (228,119,54) if gate<150 else (63,176,144))
            # Blue ice outcrops mark the game's uphill traverse.
            for step in range(1,16):
                d=150.-step*10.
                x,z=location(d,9.*math.sin(d*math.pi/150))
                for side in (-1,1):
                    px=x+side*1.25
                    pz=z-side*.48
                    ring=[]
                    for i in range(6):
                        a=i*math.tau/6
                        sx,sz=px+2.1*math.cos(a),pz+1.2*math.sin(a)
                        ring.append(Vec(sx,surface(patch,sx,sz)-.06,sz))
                    tip=Vec(px,surface(patch,px,pz)+.26,pz)
                    for i,v in enumerate(ring):
                        face(v,tip,ring[i-1],(149,202,219))
            # Low fragments lie along the slope, with open snow between outcrops.
            rng=random.Random(3299)
            for _ in range(1300):
                x=patch.origin.x+rng.uniform(1,(patch.nx-1)*patch.dx-1)
                z=patch.origin.z+rng.uniform(1,(patch.nz-1)*patch.dz-1)
                y=surface(patch,x,z)
                if noise(x,z,24)<.50 or math.hypot(surface(patch,x+1,z)-y,surface(patch,x,z+1)-y)<.48:continue
                r=rng.uniform(.13,.66)
                tip=Vec(x+.16*r,y+.43*r,z-.12*r)
                ring=[]
                for j in range(5):
                    a=(j+rng.uniform(-.19,.19))*math.tau/5
                    px,pz=x+r*math.cos(a),z+.73*r*math.sin(a)
                    ring.append(Vec(px,surface(patch,px,pz)-.04,pz))
                for j,v in enumerate(ring):face(v,tip,ring[j-1],(107,101,102))
        count=len(triangles)//7
        indices,spans=append_animals(triangles,animals=SUMMIT_DANCERS) if getattr(field,'inset',None) else (array('I',[0]),())
        return field,origin,triangles,count,indices,spans,base_count,None

    rng=random.Random(3918)
    branch_rng=random.Random(911)
    def pine(x,z,h,near,hemlock):
        nonlocal target
        y=surface(field,x,z)-.14
        def ring(height,radius,angle,count):
            return [Vec(x+math.cos(angle+i*math.tau/count)*radius,y+height,
                        z+math.sin(angle+i*math.tau/count)*radius) for i in range(count)]
        sides=(12 if high else 5) if near else 3
        shade=rng.uniform(.82,1.13)
        layers=rng.choice((5,7)) if near else 0
        needles=rng.choice(((37,75,58),(52,91,66),(64,98,76),(48,82,76)))
        breadth=rng.uniform(.8,1.24)*(.70 if h>=25 else 1.)
        crown_base=.33 if h>=25 else .16
        if hemlock:
            needles=(46,81,65)
            breadth*=.91
            crown_base*=.78
        else:
            crown_base+=.12
            needles=(67,96,74)
        tips=20 if high else 10
        lean_x,lean_z=(rng.uniform(-.085,.085)*h for _ in range(2))
        # Tree height is in metres. Vary slenderness independently of the
        # crown RNG so a change in bark detail doesn't move the next tree.
        radius=h*(.009 if hemlock else .011)*(1.+.18*math.sin(x*5.+z*7.))
        bark=(93,80,66) if hemlock else (125,86,61)
        close=near and high and math.hypot(x,z)<65
        levels=[(-.25,1.34)]
        if close:levels.append((.53,1.16))
        if near:levels.append((min(2.,h*.13),1.))
        levels.append((h,.052))
        lower=None
        for rise,width in levels:
            row=ring(rise,radius*width,0,sides)
            t=max(0.,rise/h)
            for i,p in enumerate(row):
                flute=1.+(.23 if rise<.6 else .048)*math.sin(i*2.4+x)
                row[i]=Vec(x+lean_x*t+(p.x-x)*flute,p.y,z+lean_z*t+(p.z-z)*flute)
            if lower:
                for i in range(sides):
                    j=(i+1)%sides
                    face(lower[i],row[i],lower[j],bark,.112 if close else .48)
                    face(lower[j],row[i],row[j],bark,.112 if close else .48)
            lower=row
        if not near:
            # Crossed crowns keep an irregular silhouette even when each
            # individual branch would be smaller than a screen pixel.
            angle=rng.random()*math.pi
            for heading in (angle,angle+math.pi/2):
                dx=breadth*h*.245*math.cos(heading)
                dz=breadth*h*.245*math.sin(heading)
                for side,level in ((-1,0),(1,0),(-1,1),(-1,1),(1,0),(1,1)):
                    cy=crown_base+level*(1-crown_base)
                    target.extend((x+side*dx+lean_x*cy-origin.x,y+h*cy-origin.y,
                                   z+side*dz+lean_z*cy-origin.z,(side+1)*.5,
                                   needles[1]*shade/255,needles[2]*shade/255,.640+.009*level))
            return
        if hemlock:
            # The last shoot bends out past the crown and hangs below its elbow.
            ax,az=x+lean_x,z+lean_z
            direction=rng.uniform(0,math.tau)
            ux,uz=math.cos(direction),math.sin(direction)
            root=Vec(ax,y+.89*h,az)
            elbow=Vec(ax+ux*.054*h,y+1.025*h,az+uz*.054*h)
            end=Vec(ax+ux*.117*h,y+.952*h,az+uz*.117*h)
            for side in (-1,1):
                tuft=Vec(elbow.x-side*uz*.012*h,elbow.y-.026*h,elbow.z+side*ux*.012*h)
                face(root,tuft,elbow,needles)
                face(elbow,tuft,end,needles)
        for layer in range(layers):
            t=layer/layers;angle=rng.random()*math.tau
            rise=.58+.42*layer/(layers-1)
            apex=Vec(x+lean_x*rise,y+h*rise,z+lean_z*rise)
            level=crown_base+(.92-crown_base)*t
            crown=ring(h*level,breadth*h*(.23-.18*t),angle,tips)
            for i,p in enumerate(crown):
                spread=rng.uniform(.60,.80) if i%2 else rng.uniform(1,1.18)
                crown[i]=Vec(x+lean_x*level+(p.x-x)*spread,p.y+h*rng.uniform(-.048,.04),z+lean_z*level+(p.z-z)*spread)
            if high and math.hypot(x,z)<55:
                target=detail
                joint=crown_base+.10+(.86-crown_base)*t
                spruce_sprays(x+lean_x*joint,y,z+lean_z*joint,h,t,angle,needles,face,branch_rng,crown_base,breadth)
                target=triangles
            tone=tuple(v*shade*(.78+.23*t) for v in needles)
            # Fold each bough along its own ridge and leave sky between tips.
            for i in range(0,tips,2):
                if not hemlock and layer<layers//2 and (i//2+layer)%4==0:continue
                tip=crown[i]
                left,right=crown[i-1],crown[(i+1)%tips]
                # Separate flanking boughs toward their outer ends.
                left=Vec(.56*left.x+.44*tip.x,left.y,.56*left.z+.44*tip.z)
                right=Vec(.56*right.x+.44*tip.x,right.y,.56*right.z+.44*tip.z)
                ridge=Vec(.38*apex.x+.62*tip.x,.52*apex.y+.48*tip.y,.38*apex.z+.62*tip.z)
                face(apex,ridge,left,tone,(.113,.116,.116),across=(.5,.5,0))
                face(ridge,tip,left,tone,(.116,.118,.116),across=(.5,.5,0))
                face(apex,right,ridge,tone,(.113,.116,.116),across=(.5,1,.5))
                face(ridge,right,tip,tone,(.116,.116,.118),across=(.5,1,.5))
    if plant_sites is not None:
        plant_sites.clear()
        plant_sites.extend(('blueberry',x,z) for x,z in BUSHES)
    route=((0.,0.),*BUSHES,FOX)
    corridors=[]
    for (x,z),(ex,ez) in zip(route,route[1:]):
        length=math.hypot(ex-x,ez-z)
        corridors.append((x,z,(ex-x)/length,(ez-z)/length,length))
    for key,x,z,_ in ENCOUNTERS:
        if key in ('fox','bear','goat'):
            scale=GRAZERS[key][0]
            for ox,oz,dx,dz,length in TRAIL_LEGS:
                corridors.append((x+ox*scale,z+oz*scale,dx/length,dz/length,length*scale))
    corridors.extend(hiking_segments())
    # Leave narrow gaps in the illustrative canopy where the bluff sees the trail.
    bx,bz=BERRY_BLUFF
    eye=surface(field,bx,bz)+1.25
    sightlines=[]
    for tx,tz in (*BUSHES,FOX):
        length=math.hypot(tx-bx,tz-bz)
        sightlines.append(((tx-bx)/length,(tz-bz)/length,length,(surface(field,tx,tz)+.5-eye)/length))
    floor_rng=random.Random(3152)
    for dx,dz,h,near in forest_sites(random.Random(3918)):
        if wet(dx,dz,segments,2) or min(centerline_distances_sq(dx,dz,corridors))<(1.5+.09*h)**2:continue
        if math.hypot(dx-bx,dz-bz)<130:
            ground=surface(field,dx,dz)
            blocked=False
            for ux,uz,length,grade in sightlines:
                along=(dx-bx)*ux+(dz-bz)*uz
                across=abs((dx-bx)*uz-(dz-bz)*ux)
                if -3<along<length+3 and across<2.4+.30*h and ground+h>eye+along*grade-.8:
                    blocked=True
                    break
            if blocked:continue
        hemlock=math.sin(dx*7.13+dz*17.61)>.05
        if plant_sites is not None and math.hypot(dx,dz)<70:
            plant_sites.append(('western_hemlock' if hemlock else 'douglas_fir',dx,dz))
        shade_tree(shadows,dx,dz,h,texel=2)
        pine(origin.x+dx,origin.z+dz,h,near,hemlock)
        if near and h>30 and floor_rng.random()<(.50 if high else .16):
            # Fern colonies under older trees leave open ground between clumps.
            angle=floor_rng.uniform(0,math.tau)
            for _ in range(3):
                angle+=floor_rng.uniform(.24,.91)
                reach=floor_rng.uniform(2.,4.5)
                px,pz=dx+reach*math.cos(angle),dz+reach*math.sin(angle)
                if wet(px,pz,segments) or min(centerline_distances_sq(px,pz,corridors))<1.8**2:continue
                fern(px,pz,surface(field,px,pz),floor_rng.uniform(.95,1.55),face,floor_rng,compact=True)
                if plant_sites is not None:plant_sites.append(('fern',px,pz))
    def height(x,z):return surface(field,x,z)
    from pnw.river_camp import octopus_perch,tree_octopus
    perch=octopus_perch(plant_sites or ())
    if perch:tree_octopus(perch[0],height(*perch),perch[1],face)
    # Place deadfall on the dry shoulder, parallel to the path.
    logs=[]
    log_rng=random.Random(217)
    for x,z,u,v,length in hiking_segments():
        px=x+.5*length*u+3.4*v
        pz=z+.5*length*v-3.4*u
        if any(math.hypot(px-lx,pz-lz)<37 for lx,lz in logs):continue
        if any(wet(px+d*u,pz+d*v,segments,1) or
               min(centerline_distances_sq(px+d*u,pz+d*v,corridors))<1.6 for d in (-3,0,3)):continue
        nurse_log(px,pz,u,v,height,face,log_rng)
        logs.append((px,pz))
        if plant_sites is not None:plant_sites.append(('nurse_log',px,pz))
    water=array('f')
    def water_vertex(p,side,station):
        # The water shader takes cross-stream and downstream metres from RG.
        water.extend((p.x-origin.x,p.y-origin.y,p.z-origin.z,(side+6)/12,station/4096,0.,.35))
    channel().mesh(height,face,water_vertex)
    trail_surface(height,face)
    camp_materials(height,face)
    trail_rng=random.Random(840)
    for i,(x,z,u,v,length) in enumerate(hiking_segments()):
        if i%3:continue
        offset=trail_rng.choice((-1,1))*trail_rng.uniform(1.6,3.3)
        px,pz=x+.5*length*u+offset*v,z+.5*length*v-offset*u
        if not wet(px,pz,segments):
            fern(px,pz,height(px,pz),trail_rng.uniform(.95,1.6),face,trail_rng,compact=True)
            if plant_sites is not None:plant_sites.append(('fern',px,pz))
    if high:
        # Anchor fern colonies along shaded margins, outside the walking line.
        verge=random.Random(571)
        for x,z,u,v,length in corridors[:len(route)-1]:
            for _ in range(round(length*1.85)):
                t=verge.random()*length
                side=verge.choice((-1,1))*verge.uniform(1.8,6.)
                px,pz=x+t*u-side*v,z+t*v+side*u
                if not wet(px,pz,segments) and math.hypot(px,pz)>3.:
                    fern(px,pz,height(px,pz),verge.uniform(.54,1.24),face,verge,compact=True)
    campsite(height,face)
    river_stones(channel(),face,height)
    bank_sign(height,face)
    for key,x,z,_ in ENCOUNTERS:
        key=key.split('#')[0]
        if key in REGIONAL and REGIONAL[key].form in PERCHES:snag(x,height(x,z),z,1.6,face)
    for i,(x,z) in enumerate(BUSHES):
        blueberry_patch(x,z,height,face,rng,.08+i*.05,high)

    trail_cover(route,height,lambda x,z:wet(x,z,segments,.5),face)
    grass_rng=random.Random(8451)
    fern_count=0
    for i,(x,z,size,color) in enumerate(understory(random.Random(927),route)):
        if wet(x,z,segments,.5):continue
        y=surface(field,x,z)
        radius=math.hypot(x,z)
        if i%5==0 and fern_count<190:
            fern(x,z,y,min(.68+size*1.56,radius*.33),face,grass_rng,compact=not high or radius>24)
            if plant_sites is not None:plant_sites.append(("fern",x,z))
            fern_count+=1
            target=triangles
            continue
        if i%12==1:
            broadleaf_clump(x,y,z,.45+size*2.3,color,face,grass_rng)
        elif i%9==0:
            sides=11 if high else 6
            outline=[(size*math.cos(t*math.tau/sides),.7*size*math.sin(t*math.tau/sides)) for t in range(sides)]
            foot=[Vec(x+dx,y-.05,z+dz) for dx,dz in outline]
            ridge=[Vec(x+dx*.79,y+size*(.23+.07*math.sin(j*2.1)),z+dz*.79) for j,(dx,dz) in enumerate(outline)]
            top=Vec(x-.13*size,y+size*.42,z+.07*size)
            for j,p in enumerate(ridge):
                k=(j+1)%sides
                for tri in ((p,top,ridge[k]),(foot[j],p,foot[k]),(p,ridge[k],foot[k])):
                    face(*tri,(122,118,103))
        elif high and radius<19:
            target=detail
            for j in range(6):
                a=grass_rng.random()*math.tau
                blade(Vec(x,y,z),a,size*.56,size*.043,size*(.48+.45*grass_rng.random()),color,face)
            target=triangles
        else:
            for j in range(grass_rng.randint(3,7)):
                t=grass_rng.uniform(0,math.tau);dx,dz=math.cos(t)*size*.28,math.sin(t)*size*.28
                face(Vec(x-.24*dz,y,z+.24*dx),Vec(x+dx*2,y+size*rng.uniform(.65,1),z+dz*2),
                     Vec(x+.24*dz,y,z-.24*dx),color)
    triangles[:0]=water
    base_count=len(triangles)//7
    triangles.extend(detail)
    del detail
    terrain_count=len(triangles)//7
    indices,spans=append_animals(triangles,high)
    return field,origin,triangles,terrain_count,indices,spans,base_count,shadows


def load_person_mesh(slot):
    from pathlib import Path
    name=('sam','maya')[slot]
    path=Path(__file__).resolve().parents[1]/f'assets/people/{name}.zlib'
    return zlib.decompress(path.read_bytes())


PARKED_CAR_LIMIT=48
TRIP_COLLISION_STEP=.05
MAX_TRIP_FRAME_SECONDS=3.


class RainierView:
    radio_ride=None
    field_tile=edit_tile=edit_key=edit_walls=None
    upper_room=None
    upper_drop=0.
    freight_decks=()
    riding=ride_level=None
    god_mode=False
    outing=pending_outing=stair_goal=None
    ride_time=0.
    vehicle_slip=None
    cabin_walk=None
    ferry_vehicle=None
    arriving_vehicle=None
    needle_deck=False
    road=bike=glider=climb=scout=None
    pad_sticks=(0.,0.,0.,0.)
    ground_source='Aerial'
    horizon_range='Auto'
    _elevation=None
    look_gain=1.
    name='Rainier walk'
    paces=(('Walk',.52),('Brisk',.75),('Explore',8.))

    @property
    def wall_layers(self):
        return self.street_walls,self.nearby_walls,self.edit_walls

    @property
    def pace_name(self):return self.paces[self.pace_index][0]

    @property
    def pace(self):
        sprint=(1.1 if self.wind_down else 2.0) if self.run_toggle or self.shift_keys else 0.
        speed=max(self.paces[self.pace_index][1],sprint)
        if homestead.carrying(self):speed=min(.65,speed)
        watch=self.career.journal.watch
        return speed*watch.pace if watch and not self.regional else speed

    def toggle_snow_brake(self):
        self.winter_gear.braked=not self.winter_gear.braked
        self.pixel_dirty=True

    def jump(self):
        gear=getattr(self,'winter_gear',None)
        if gear and gear.kind!='Snowshoes':
            self.toggle_snow_brake()
            return
        if self.upper_room or self.climb_trip or self.age-self.jump_at<.7:return
        if self.on_city_foot() and self.camera:
            if self.riding:
                self.leave_freight()
                return
            if self.freight_decks and self.board_freight():return
            target=self.climb_target(jumping=True)
            if target:
                self.start_city_climb(target)
                return
        self.jump_at=self.age

    def freight_pose(self,deck,age):
        return deck.pose(age,self.terrain_height,lambda x,z:surface(self.world[0],x,z))

    def board_freight(self,craft=None):
        if self.scout or self.roof_level is not None or self.door_transition or self.climb_trip:return False
        x,z=(craft.x,craft.z) if craft else self.camera[:2]
        y=craft.altitude if craft else self.walk_height(x,z)
        for deck in self.freight_decks:
            pose=self.freight_pose(deck,self.age)
            if deck.contact(pose,x,z,y,craft):
                self.riding=deck
                self.ride_level=pose[3]
                self.cruise=False
                self.destination=None
                self.photo_hint='Freight · climb to lift off' if craft else 'Freight · jump again to get off'
                self.hint_until=self.age+4
                return True
        return False

    def leave_freight(self):
        from pnw.inland_water import wet
        pose=self.freight_pose(self.riding,self.age)
        if pose:
            x,z,yaw,top=pose
            for side in (3.,-3.,4.5,-4.5):
                u,v=x+side*math.cos(yaw),z-side*math.sin(yaw)
                y=self.terrain_height(u,v)
                if wet(u,v) or abs(y-(top-self.riding.height))>1.3:continue
                if any(w and w.contact(u,v,y+.8,.55) for w in self.wall_layers):continue
                self.map_position=u,v
                self.riding=self.ride_level=None
                self.jump_at=self.age
                return
        self.photo_hint='Waiting for clear ground · try again'
        self.hint_until=self.age+2.

    def jump_height(self):
        t=self.age-self.jump_at
        return max(0.,3.3*t-4.9*t*t) if 0<=t<.7 else 0.

    def __init__(self,host):
        self.host=host
        self.ski=self.climb=None
        self.winter_gear=None
        self.quality=RiverQuality()
        self.lighting_quality="Auto"
        self.stamina=1.
        self.wind_down=False
        self.jump_at=-1.
        self.run_toggle=False
        self.shift_keys=set()
        self.pace_index=0
        self.regional=False
        self.valley_pose=self.map_position=None
        self._elevation=None
        self.pending_relief=None
        self.photo_transfer=None
        self.flight_imagery=None
        self.flight_horizon=None
        self.travel_job=self.travel_pool=None
        self.trail_exit=None
        self.meadow_site=None
        self.flower_sites=[]
        self.meadow_arrival=False
        self.lookout_arrival=False
        self.lookout_site=None
        self.travel_error=''
        self.debug_overlay=False
        self.supplies=0
        self.fly_start=None
        self.path_search=None
        self.path_steps=[]
        self.camp_built=False
        self.gathering=False
        self.fishing=Fishing()
        self.hoops=None
        self.porch_motion={}
        self.trail=BerryTrail()
        self.cruise=False
        self.cruise_heading=None
        self.sound=True
        self.street=StreetLife()
        self.landing_sound=False
        from pnw.traffic import Traffic
        self.asset_pool=None
        self.dispatch=None
        self.person_jobs={}
        self.vehicle_jobs={}
        self.traffic=Traffic(self.submit_asset)
        from pnw.foot_contacts import FootContacts
        self.foot_contacts=FootContacts()
        from pnw.airport_traffic import RunwayTraffic
        self.airport_traffic=RunwayTraffic()
        self.upper_room=self.roof_level=self.climb_trip=None
        self.city_tools_open=False
        self.newspaper=False
        from pnw.field_radio import Scanner
        self.scanner=Scanner()
        from pnw.career import Career
        self.career=Career()
        self.wallet=20
        self.completed_work=set()
        self.work_order=None
        self.sale=None
        self.food_order=None
        self.delivery_pay=0
        self.navigation_car=None
        self.trip_roaming=False
        self.parked_cars=[]
        self.municipal={}
        from pnw.mail_service import Post
        self.post=Post()
        self.next_dispatch=0.
        self.commuters={}
        self.next_commute=0.
        self.parking_cell=None
        self.winch=None
        self.hook_retry=0.
        self.parked_helicopter=None
        self.door_transition=None
        self.garage_taken=set()
        self.street_walls=self.nearby_walls=None
        self.wheel_surface=None
        self.wheel_poses={}
        self.wheel_travel={}
        self.traffic_bridges=None
        self.walk_bridges=None
        self.opening_key=None
        self.vehicle_damage=True
        self.patrol_owner=None
        self.gait=FootGait()
        self.parked_bike=None
        self.third_person=False
        self.city_tile_slots={}
        self.city_districts={}
        self.optic_tiles_visible=False
        self.city_tile_buffers={}
        self.neighborhood=None
        self.signal_surface=self.signal_path=self.signal_mount=None
        self.lane_surface=self.lane_bridges=self.lane_sample=None
        self.notebook=None
        self.lens=self.binoculars=False
        self.zoom=1.
        self.focus_key=None
        self.bluff_target=None
        self.tent=self.story=False
        from pnw.trail_animals import Reactions
        self.reactions=Reactions()
        self.weather=0
        self.auto_weather=False
        self.time_mode=0
        self.train_trip=None
        self.golf=None
        self.season=0
        self.trip_pose=None
        self.album=[]
        self.album_book=None
        self.album_index=0
        self.album_loaded=None
        self.destination=None
        self.shutter=None
        self.subjects=[]
        self.last_caller=''
        self.frame_camera=None
        self.review_key=None
        self.photo_hint=''
        self.hint_until=0.
        self.party=None
        self.plant_sites=[]
        self.perch=None
        self.found_plants=set()
        self.solo=None
        self.hearts=self.cue=0
        self.last_tick=None
        self.closed=False
        self.pixel_dirty=True
        self.pixel_jobs=self.pixel_frames=0
        self.pool=self.job=self.world=self.camera=None
        self.age=0.
        self.storm_start=self.restored=None
        self.faults=()
        self.crew_runs={}
        self.world_time_offset=0.
        self.trip_traffic=None
        self.trip_backlog=None
        self.wet_walk_time=0.
        self.next_call=0.
        self.stand_center=None
        self.stand_count=0
        self.person_slots=set()
        self.cockpit_kind=None
        self.upload=True
        self.context=None
        self.error=''

    @property
    def streaming_scene(self):
        return (self.regional and self.world is not None and not self.error and
                not self.notebook and not self.album and not self.travel_job)

    def lines(self):
        if self.error:return ('Rainier terrain could not open.',self.error)
        if self.world is None and self.pending_outing:return ('Preparing '+self.pending_outing.replace('-',' ')+'…',)
        if self.world is None:return ('Opening Ohanapecosh River…',)
        if isinstance(self.notebook,HikeMenu):return self.notebook.menu_lines(self.host.window(self.name).w-2)
        if self.notebook:return self.notebook.lines(self.host.window(self.name).w-2)
        if self.album:
            from pnw.wildlife_models import NAMES
            key=self.album[self.album_index].stem.rsplit('-',1)[0]
            footer=f'{NAMES.get(key,key)}   {self.album_index+1}/{len(self.album)}'
            return ('',)*max(0,self.host.window(self.name).h-3)+(footer,)
        trail=self.trail
        if trail.fed:hint=f'Again ({self.hearts})'
        elif len(trail.picked)==3:hint='3/3 | Feed fox'
        else:hint=f'Berries {len(trail.picked)}/3'
        family='Family'
        if self.party:family=f'{len(self.party.roster)} here' if self.party.roster else 'Finding'
        labels=('Stop' if self.cruise else 'Walk',hint,'Explore',family,'Mute' if self.sound else 'Sound')
        if self.regional:
            field=self.world[0]
            elevation=round(self.walk_height(*self.camera[:2])) if self.camera else 0
            labels=(labels[0],f'{elevation} m','Explore','Mute' if self.sound else 'Sound','Map')
            if self.outing in ('wheel',*rail.RIDES.values()):
                labels=('Exit','Restart','Explore',labels[3],'Map')
            if self.outing in ferries.SERVICES:
                sailing=ferries.SERVICES[self.outing]
                dock=sailing.dock(self.ride_time)
                labels=('Ashore' if dock is not None else 'At sea','Next dock','Explore',labels[3],'Walk')
            if self.glider:labels=('Stop' if self.outing else 'Land','Restart','Explore',labels[3],'Map')
        if self.glider and self.outing in ('jet','hangar-jet'):labels=('Stop','Flight','Explore','Pause','Map')
        if self.outing=='scuba':labels=('Surface','Restart','Explore','Mute' if self.sound else 'Sound','Pause')
        if self.outing in rail.RIDES.values():labels=('Exit','Next stop','Explore','Mute' if self.sound else 'Sound','Pause')
        if self.glider and self.outing=='helicopter':labels=('Exit',*labels[1:])
        if self.road:labels=('Exit','Stop' if self.road.cruise or self.road.autopilot else 'Go','Explore','Pause','View (0)')
        if self.on_city_foot():
            from pnw import block_power
            from pnw import classifieds
            label='Action'
            climb=self.climb_target()
            rental=self.near_rental()
            if self.upper_room:label='Lift down'
            elif self.riding:label='Hop off'
            elif self.hoops:label=self.hoops.name if self.hoops.turn else 'Shoot'
            elif self.near_cabinet():label='Shoot hoops'
            elif classifieds.nearby(self):label='Newspaper'
            elif self.visiting():
                e=self.neighborhood.home
                label='Lift' if e.floors>1 and e.local(*self.camera[:2])[1]<1.55 else e.room(*self.camera[:2],False)
            elif self.home_site():label='Home'
            elif self.camp_site(3.6):label='Camp'
            elif self.near_helicopter():label='Board helicopter'
            elif climb:label=climb[2]
            elif block_power.nearby(self):label='Power relay'
            elif self.shop_counter():
                shop=self.shop_counter()
                from pnw.opening_hours import interruption
                if interruption(self,shop):
                    label='Drop off' if self.food_order and self.food_order[1:]==(shop.x,shop.z) else 'Closed'
                elif shop.form=='hospital':
                    from pnw.emergency_room import action
                    label=action(self,shop)
                else:
                    label=self.shelf_department() or shop.register(self) or 'Counter'
                    if shop.sales_floor:
                        from pnw.shop_goods import focus
                        product=focus(shop,self.camera)
                        if product:label=f'{product[0]} ${product[1]}'
            elif rental:label='Rent bike' if rental.kind=='bicycle' else 'Rent scooter'
            elif self.street.target:label='Talk'
            if self.street.partner:label='Leave'
            labels=(label,*labels[1:])
        if self.scout:labels=('Recall','Down','Up','Pause','Mute' if self.sound else 'Sound')
        if self.radio_ride:
            labels=(self.radio_ride.button,'View (0)' if self.glider else '',self.radio_ride.title,'Pause','Mute' if self.sound else 'Sound')
        width=self.host.window(self.name).w-2
        bounds=[0,width//6,width*3//7,width*4//7,width*3//4,width]
        footer=''.join(label.center(b-a)[:b-a] for label,a,b in zip(labels,bounds,bounds[1:]))
        return ('',)*max(0,self.host.window(self.name).h-3)+(footer,)

    def toggle_ground_view(self):
        if self.glider and self.outing in ('helicopter','seaplane'):
            self.glider.external=not self.glider.external
            self.pixel_dirty=True
            return True
        if self.glider or self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()):return False
        if self.road:
            self.road.rear_view=False
            self.road.overhead=not self.road.overhead
        else:self.third_person=not self.third_person
        self.pixel_dirty=True
        return True

    def toggle_rear_view(self):
        if not self.road or not self.road.has_cabin:return False
        self.road.overhead=False
        self.road.rear_view=not self.road.rear_view
        self.pixel_dirty=True
        return True

    def dismount_bike(self):
        if not self.bike:return
        bike=self.bike
        bike.pedaling=False
        bike.speed=0.
        self.parked_bike=bike
        x,z,heading,_=bike.advance(0.,self.walk_height)
        self.trip_pose=(x+1.1*math.cos(heading),z-1.1*math.sin(heading),heading,.08)
        self.bike=None
        self.cruise=False

    def near_bike(self):
        return (self.parked_bike is not None and self.regional and self.outing in (None,"terrain-pack") and self.camera
                and math.dist(self.camera[:2],self.parked_bike.position(self.parked_bike.angle))<3.)

    def remount_bike(self):
        if not self.near_bike():return False
        self.bike=self.parked_bike
        self.parked_bike=None
        self.bike.pedaling=True
        self.destination=None
        self.cruise=False
        return True

    def movement_bounds(self):
        if self.trip_roaming or (self.glider and self.outing in AIRCRAFT):
            return -math.inf,math.inf,-math.inf,math.inf
        west,east,south,north=bounds(self.world[0])
        if self.world[0].nx==241 and self.world[0].nz==289:
            from pnw.scenic_highways import connection,LIMITS
            if connection():
                west,east=min(west,LIMITS[0]),max(east,LIMITS[1])
                south,north=min(south,LIMITS[2]),max(north,LIMITS[3])
        return west,east,south,north

    def on_city_foot(self):
        return (getattr(self,"regional",False) and self.outing and not (self.road or self.glider or self.ski or self.bike or self.climb)
                and self.outing not in ('terrain-pack','hoh','wheel',*ferries.SERVICES,'scuba',*rail.RIDES.values(),*market_visit.FLOORS))

    def vehicle_signal(self,key):
        road=self.road
        if not road or not road.has_car_camera:return False
        if key=='h':
            self.traffic.horn=True
            elevation=self.walk_height(road.x,road.z)
            self.traffic.horn_target=self.traffic.car_ahead(road,elevation)
            self.traffic.horn_until=self.age+3.
            self.foot_contacts.horn(road.x,road.z,road.heading,elevation,self.age)
        elif road.actor_kind!=9:return False
        elif key=='j':
            road.siren=not road.siren
            if not road.siren:road.stop_target=None
        elif key=='k':
            if road.stop_target is not None:road.stop_target=None
            else:
                road.stop_target=self.traffic.car_ahead(road,self.walk_height(road.x,road.z))
                if road.stop_target is not None:road.siren=True
        else:return False
        self.pixel_dirty=True
        return True

    def climb_target(self,jumping=False):
        if self.upper_room or not self.camera:return None
        x,z,yaw=self.camera[:3]
        for base,top in self.neighborhood.escapes if self.neighborhood else ():
            start,end=(top,base) if self.roof_level is not None else (base,top)
            if math.dist((x,z),start[:2])<1.6:
                level=self.walk_height(x,z) if self.roof_level is None else self.roof_level
                if abs(level-start[2])<.85:return start,end,'Ladder',max(start[2],end[2])
        if self.roof_level is not None:return None
        from pnw.city_climbs import vault,obstacle_vault
        if not jumping and (not self.neighborhood or not vault(x,z,yaw,self.terrain_height)):return None
        vehicles=[]
        for car,b in self.service_bodies(x,z,6.):
            kind=car.actor_kind if car else 62
            height=BODY_SIZE.get(kind,(2.2,1.45))[1]
            still=car and not getattr(car,'recovery',None) and not getattr(car,'tow_job',None)
            vehicles.append((b.x,b.z,b.heading,b.length,b.radius,b.elevation,height,still))
        for pool in (self.traffic.bodies,self.traffic.wrecks):
            for key,b in pool.items():
                if math.hypot(x-b.x,z-b.z)>b.length+6.:continue
                kind=vehicle_type(key[0]+key[2])
                height=BODY_SIZE.get(kind,(2.2,1.45))[1]
                vehicles.append((b.x,b.z,b.heading,b.length,b.radius,b.elevation,height,
                                 math.hypot(b.vx,b.vz)<.2 and key not in self.traffic.tows))
        layers=tuple(w for w in self.wall_layers if w)
        return obstacle_vault(x,z,yaw,self.walk_height,layers,vehicles)

    def start_city_climb(self,target):
        self.climb_trip=(self.age,*target)
        self.destination=None
        self.cruise=False
        self.pixel_dirty=True

    def shopping_room(self):
        room=getattr(self.neighborhood,'room',None)
        if (room and room.sales_floor and self.camera and self.on_city_foot()
                and not (self.notebook or self.album or self.lens or self.binoculars or self.upper_room
                         or self.street.partner or self.radio_ride or self.scout)
                and room.contains(*self.camera[:2])):
            return room

    def take_product(self):
        from pnw.shop_goods import focus
        room=self.shopping_room()
        product=room and focus(room,self.camera)
        if not product:return False
        name,price=product
        h=self.career.household
        h.visit(room)
        self.photo_hint=h.take(name) or f'{name} +${price} · Pay by the entrance'
        self.hint_until=self.age+2.
        self.pixel_dirty=True
        return True

    def shelf_department(self):
        room=self.neighborhood.room if self.neighborhood else None
        if room and self.camera:
            from pnw.domestic import GROCERY
            from pnw.decor import HARDWARE
            if room.sales_floor:
                from pnw.shop_goods import focus
                from pnw.domestic import AISLES
                product=focus(room,self.camera)
                if product:return next(group for group in GROCERY if product in AISLES[group])
            index=room.shelf(*self.camera[:2])
            if index is not None:return (HARDWARE if room.kind=='hardware' else GROCERY)[index]

    def shop_counter(self):
        room=self.neighborhood.room if self.neighborhood else None
        if not self.camera:return None
        if room and room.contains(*self.camera[:2]):return room
        x,z=self.camera[:2]
        return next((site for site in getattr(self.neighborhood,'counters',())
                     if abs(site.x-x)<4 and abs(site.z-z)<4 and math.hypot(site.x-x,site.z-z)<4),None)

    def refresh_parked_cars(self,x,z):
        from pnw.outings import StreetRide
        from pnw.street_furniture import hire_points
        from pnw import town
        from pnw.garage import STOCK
        dealers=[(a,b) for role,_,a,b in town.nearby(x,z,400) if role=='dealer']
        slots={slot:value for slot,value in self.neighborhood.parking.items() if slot[0]!='surface'}
        surface=((slot,value) for slot,value in self.neighborhood.parking.items()
                 if slot[0]=='surface' and abs(value[0]-x)<350 and abs(value[1]-z)<350)
        import heapq
        slots.update(heapq.nsmallest(PARKED_CAR_LIMIT,surface,key=lambda pair:math.dist(pair[1][:2],(x,z))))
        bx,bz,heading=fremont_troll.beetle_pose()
        if max(abs(x-bx),abs(z-bz))<800:
            slots[fremont_troll.BEETLE_SLOT]=bx,bz
        for vehicle,u,v in hire_points(x,z,800):slots[vehicle,u,v]=u,v
        self.parked_cars[:]=[car for car in self.parked_cars if getattr(car,'garage_slot',None) is None
                             or car.garage_slot in slots]
        occupied={getattr(car,'garage_slot',None) for car in self.parked_cars}
        for slot,value in slots.items():
            u,v=value[:2]
            if slot in occupied or slot in self.garage_taken:continue
            rental=slot[0] in ('bicycle','scooter')
            bike=slot[0]=='surface' and len(value)>3 and value[3]=='bike'
            held_beetle=slot==fremont_troll.BEETLE_SLOT
            car=StreetRide('beetle' if held_beetle else 'bicycle' if bike else slot[0] if rental else 'car')
            car.x,car.z=u,v
            car.heading=car.chase_heading=value[2] if len(value)>2 else 0.
            if held_beetle:
                car.heading=car.chase_heading=heading
                car.paint=9
            elif not rental and not bike:
                identity=(slot[1]*73856093 ^ slot[2]*19349663 if slot[0]=='surface' else
                          slot[0]*73856093 ^ slot[1]*19349663 ^ slot[2])
                car.actor_kind=vehicle_type(identity,household=True)
                car.paint=vehicle_paint(identity)
                if (slot[0]=='surface' and len(value)>3 and value[3] in ('lot','stall')
                        and any(math.hypot(a-u,b-v)<35 for a,b in dealers)):
                    car.actor_kind,car.paint,_=STOCK[identity%len(STOCK)]
            car.garage_slot=slot
            self.parked_cars.append(car)

    def patrol_blocked(self,x,z,heading):
        from pnw.vehicle_impact import Body,contact
        y=self.terrain_height(x,z)
        probe=Body(x,z,heading,0,0,0,1800,2.8,1.,elevation=y)
        others=(*self.traffic.bodies.values(),*self.traffic.wrecks.values(),
                *(b for tow in self.traffic.tows.values() for b in (tow.truck,tow.winch_anchor) if b))
        if any(abs(y-b.elevation)<2.7 and contact(probe,b) for b in others):return True
        if self.road and math.hypot(x-self.road.x,z-self.road.z)<6.:
            return abs(y-self.walk_height(self.road.x,self.road.z))<2.7
        return False

    def parked_level(self,car):
        ground=self.terrain_height(car.x,car.z)
        if car.bridge_roads:return car.bridge_roads.sample(car.x,car.z,ground)
        slot=getattr(car,'garage_slot',None)
        if slot==fremont_troll.BEETLE_SLOT or slot and slot[0]=='surface':return ground
        return self.walk_height(car.x,car.z) if slot else ground

    def near_rental(self):
        if not self.camera:return None
        return min((c for c in self.parked_cars if c.kind in ('bicycle','scooter')
                    and not (getattr(c,'garage_slot',None) and c.garage_slot[0]=='surface')
                    and math.dist(self.camera[:2],(c.x,c.z))<2. and abs(self.parked_level(c)-self.walk_height(*self.camera[:2]))<1.5),
                   key=lambda c:math.dist(self.camera[:2],(c.x,c.z)),default=None)

    def near_helicopter(self):
        craft=self.parked_helicopter
        if not craft or not self.camera or not self.on_city_foot():return False
        x,z=self.camera[:2]
        if math.hypot(x-craft.x,z-craft.z)>4.:return False
        level=self.roof_level if self.roof_level is not None else self.walk_height(x,z)
        return abs(level-craft.altitude)<1.

    def can_drop(self):
        craft=self.glider
        if not (self.outing=='helicopter' and craft and not self.radio_ride and not self.riding
                and .15<craft.clearance<=4. and math.hypot(craft.speed,craft.side_speed)<5.):return False
        bed=self.terrain_height(craft.x,craft.z)
        return (bed>0 and (self.season==2 or self.weather==6 or bed>=2700)
                and abs(craft.altitude-craft.clearance-bed)<.2)

    def snow_drop(self,kind):
        if not self.can_drop():return
        craft=self.glider
        craft.cancel_input()
        self.glider=None
        self.third_person=True
        self.equip_winter_gear(kind)
        gear=self.winter_gear
        gear.braked=False
        gear.lift=craft.clearance
        gear.speed=math.hypot(craft.speed,craft.side_speed)
        gear.bearing=craft.heading+math.atan2(craft.side_speed,craft.speed)

    def leave_helicopter(self):
        craft=self.glider
        if craft.clearance>.15 or math.hypot(craft.speed,craft.side_speed)>1.:
            self.photo_hint='Land and stop to exit'
        else:
            layers=[w for w in self.wall_layers if w]
            for side in (2.1,-2.1):
                x=craft.x+side*math.cos(craft.heading)
                z=craft.z-side*math.sin(craft.heading)
                bed=self.terrain_height(x,z)
                top=max((w.roof_height(x,z,craft.altitude+.65) for w in layers),default=-math.inf)
                on_roof=abs(top-craft.altitude)<.65 and top>bed+.65
                if not on_roof and abs(bed-craft.altitude)>.65:continue
                if any(w.contact(x,z,craft.altitude+.8,.32) for w in layers):continue
                craft.cancel_input()
                craft.speed=craft.side_speed=0.
                craft.motor=craft.descending=False
                self.parked_helicopter,self.glider=craft,None
                self.roof_level=top if on_roof else None
                self.trip_pose=(x,z,math.atan2(craft.x-x,craft.z-z),.08)
                self.destination=None
                self.cruise=False
                self.third_person=True
                self.photo_hint='E to board helicopter'
                break
            else:self.photo_hint='Cabin exits obstructed'
        self.hint_until=self.age+2.5
        self.pixel_dirty=True
        return True

    def recovery_trucks(self):
        for key,tow in self.traffic.tows.items():
            yield tow,self.traffic.wrecks[key],key
        for car in self.parked_cars:
            if getattr(car,'tow_job',None):
                yield car.tow_job,car,None

    def parked_body(self,car):
        from pnw.vehicle_impact import Body
        body=car.parked_motion
        if body is None:
            cycle=car.actor_kind in PARKED_CYCLE_MASS
            length=BODY_SIZE.get(car.actor_kind,(2.2,1.45))[0]
            body=Body(car.x,car.z,car.heading,0.,0.,0.,car.chassis.mass if getattr(car,"chassis",None) else PARKED_CYCLE_MASS.get(car.actor_kind,VEHICLE_MASS.get(car.actor_kind,1500.)),length,.36 if cycle else 1.)
        body.elevation=self.parked_level(car)
        return body

    def service_bodies(self,x,z,reach):
        for trip in self.commuters.values():
            b=trip.body
            if math.hypot(b.x-x,b.z-z)<=reach+b.length:yield None,b
        for run in self.crew_runs.values():
            b=run.truck
            if b and math.hypot(x-b.x,z-b.z)<=reach+b.length:yield None,b
        for car in self.parked_cars:
            length=BODY_SIZE.get(car.actor_kind,(2.2,1.45))[0]
            if math.hypot(x-car.x,z-car.z)<=reach+length:
                yield car,self.parked_body(car)
        cruiser=self.traffic.control.cruiser
        if cruiser and math.hypot(x-cruiser.x,z-cruiser.z)<=reach+cruiser.length:
            yield None,cruiser
        for tow,_,_ in self.recovery_trucks():
            for b in (tow.truck,tow.winch_anchor):
                if b and math.hypot(x-b.x,z-b.z)<=reach+b.length:yield None,b

    def winch_truck(self):
        if self.road:return self.road if self.road.actor_kind==62 else None
        if not self.camera or not self.on_city_foot():return None
        if self.winch and self.winch.carrying:return self.winch.truck
        from pnw.player_winch import end_point
        x,z=self.camera[:2]
        return min((c for c in self.parked_cars if c.actor_kind==62 and math.dist(end_point(c,-2.75),(x,z))<2.5
                    and abs(self.parked_level(c)-self.walk_height(x,z))<1.5),
                   key=lambda c:math.dist(end_point(c,-2.75),(x,z)),default=None)

    def winch_action(self,release=False,automatic=False):
        from pnw.player_winch import PlayerWinch
        truck=self.winch_truck()
        if truck is None:return False
        if self.winch and self.winch.truck is not truck and (self.winch.load or self.winch.carrying):
            return False
        if not self.winch or self.winch.truck is not truck:self.winch=PlayerWinch(truck)
        winch=self.winch
        job=next(((w,key) for t,w,key in self.recovery_trucks() if t.driver is truck),None)
        if release:
            if job:self.release_recovery(*job)
            winch.release(self.age)
            self.hook_retry=self.age+2.
            hint='Hook released'
        elif job:
            if automatic:return False
            hint='Already towing · release hook first'
        elif winch.load:
            winch.reeling=not winch.reeling
            hint='Reeling in' if winch.reeling else 'Winch stopped'
        elif not self.road and not winch.carrying:
            winch.carrying=True
            hint='Carry hook to a stopped vehicle'
        else:
            point=winch.lift if self.road else self.camera[:2]
            if self.road and abs(truck.speed)>2.:hint='Slow down to hook'
            elif winch.attach(self,*point,self.walk_height(*point),bool(self.road),
                              target=truck.autopilot.pickup if automatic and truck.autopilot else None):
                hint='Hook attached' if self.road else 'Hook attached · return to truck to reel in'
            elif automatic:return False
            else:hint='Move the hook close to either end of a stopped vehicle'
        self.photo_hint=hint
        self.hint_until=self.age+3.
        self.pixel_dirty=True
        return True

    def release_recovery(self,wreck,key):
        wreck.parked_at=self.age
        if key is None:wreck.tow_job=None
        else:
            tow=self.traffic.tows.pop(key)
            wreck.dropped_by_driver=tow.driver is not None

    def visiting(self):
        from pnw.neighbors import inside
        e=inside(self)
        if e and e.wings and not self.neighborhood.downstairs:return e

    def home_site(self):
        if self.edit_tile and self.camera and self.on_city_foot():
            from pnw.world_edits import inside
            lot=inside(self.edit_tile.lots,*self.camera[:2])
            if lot and lot.stage==6:return lot

    def camp_site(self,radius=6.):
        from pnw.sandbox import outside
        from pnw.world_edits import closest
        if self.regional and self.career.edits and outside(self):
            return closest(self.career.edits,*self.camera[:2],('camp',),radius)

    def near_cabinet(self):
        if not self.edit_tile or not self.camera:return False
        from pnw.sandbox import outside
        from pnw.world_edits import closest
        return outside(self) and closest(self.edit_tile.items,*self.camera[:2],('arcade',),2.8)

    def use_lift(self,room,gallery=False):
        up=self.upper_room is None
        self.upper_room=room if up else None
        self.upper_drop=3.6 if up and gallery else 0.
        self.trip_pose=(*room.point(0.,2.),math.atan2(room.nx,room.nz),.06)
        self.cruise=False
        self.destination=None
        name='Gallery' if gallery else 'Sky lounge'
        self.photo_hint=name+' · E for the lift down' if up else 'Ground floor'
        self.hint_until=self.age+4
        self.pixel_dirty=True

    def change_car(self):
        if self.upper_room:
            self.use_lift(self.upper_room)
            return True
        if self.riding:
            if self.glider:
                self.photo_hint='Lift off before leaving the helicopter'
                self.hint_until=self.age+2
            else:self.leave_freight()
            return True
        if self.street.partner:
            self.street.stop()
            self.pixel_dirty=True
            return True
        if self.winch and self.winch.carrying and not self.road:
            self.winch_action(release=True)
        if self.glider and self.outing=='helicopter':return self.leave_helicopter()
        if self.hoops:
            self.hoops.action(self)
            return True
        cabinet=self.near_cabinet()
        if cabinet:
            from pnw.hoops import Hoops
            self.hoops=Hoops(self,cabinet)
            return True
        relief=municipal.near(self) if self.on_city_foot() and self.camera else None
        moving=relief and not relief.claimed and relief.truck.speed>.3
        if relief and not relief.claimed:
            from pnw import field_missions
            message=field_missions.start(self,relief)
            if message:
                self.photo_hint=message
                self.hint_until=self.age+3
                return True
        if not relief and self.on_city_foot() and self.camera:
            from pnw import block_jobs
            m=self.career.mission
            if m and m.route and m.route.work(m,self):
                self.pixel_dirty=True
                return True
            from pnw import block_power
            relay=block_power.nearby(self)
            if relay:
                if block_power.dark(self,relay.x,relay.z):
                    block_power.restore_at(self,relay.x,relay.z)
                    self.photo_hint='Another outage remains' if block_power.dark(self,relay.x,relay.z) else 'Power restored'
                else:
                    fault=block_power.trip(self,relay.x,relay.z)
                    self.photo_hint='Local blackout' if fault else 'Dispatch full'
                self.hint_until=self.age+4
                self.pixel_dirty=True
                return True
            from pnw import classifieds
            seller=classifieds.nearby(self)
            if seller:
                self.notebook=classifieds.Classifieds(self,seller=None if self.newspaper else seller)
                self.pixel_dirty=True
                return True
            box=block_jobs.near_box(self)
            if box:
                from pnw.domestic import LifeMenu
                self.notebook=LifeMenu(self,mailbox=box)
                self.pixel_dirty=True
                return True
        if self.visiting():
            from pnw.domestic import LifeMenu
            self.notebook=LifeMenu(self,visit=self.neighborhood.home)
            self.pixel_dirty=True
            return True
        tent=self.camp_site(3.6)
        if tent or self.home_site():
            from pnw.domestic import LifeMenu
            self.notebook=LifeMenu(self,camp=bool(tent))
            self.pixel_dirty=True
            return True
        if self.near_helicopter():
            self.glider,self.parked_helicopter=self.parked_helicopter,None
            self.outing='helicopter'
            self.roof_level=self.destination=None
            self.trip_pose=(self.glider.x,self.glider.z,self.glider.heading,.04)
            self.cruise=False
            self.pixel_dirty=True
            return True
        if self.climb_trip:return True
        if not self.road and self.on_city_foot():
            target=self.climb_target()
            if target:
                self.start_city_climb(target)
                return True
        if self.roof_level is not None:return False
        if not self.road and self.on_city_foot() and self.shop_counter():
            from pnw.shop_counter import CounterMenu
            department=self.shelf_department()
            shop=self.shop_counter()
            if shop.form=='hospital':
                from pnw.emergency_room import action
                self.photo_hint=action(self,shop,True)
                self.hint_until=self.age+4
                self.pixel_dirty=True
                return True
            from pnw.opening_hours import interruption
            notice=interruption(self,shop)
            if notice:
                if self.food_order and self.food_order[1:]==(shop.x,shop.z):
                    self.notebook=CounterMenu(self,shop)
                else:
                    self.photo_hint=notice
                    self.hint_until=self.age+5
                self.pixel_dirty=True
                return True
            if shop.kind=='library':
                from pnw import workrooms
                if workrooms.catalog_at(shop,self.camera):
                    self.photo_hint=workrooms.catalog_lookup(self,shop)
                    self.hint_until=self.age+5
                    self.pixel_dirty=True
                    return True
            lane=shop.register(self)
            if lane=='Lane closed':
                self.photo_hint='Lane closed · use another checkout'
                self.hint_until=self.age+3
            elif department or (lane and self.career.household.basket):
                from pnw.domestic import LifeMenu
                self.notebook=LifeMenu(self,self.shop_counter())
                self.notebook.page=department or 'Cart'
                if shop.sales_floor and department:
                    from pnw.shop_goods import focus
                    from pnw.domestic import AISLES
                    product=focus(shop,self.camera)
                    if product in AISLES[department]:self.notebook.selected_row=AISLES[department].index(product)+1
            else:self.notebook=CounterMenu(self,self.shop_counter())
            self.pixel_dirty=True
            return True
        if self.door_transition and self.age-self.door_transition[0]<.85:return True
        if self.road:
            road=self.road
            if road.crossing:
                self.photo_hint='Stay aboard until the ferry docks'
                self.hint_until=self.age+3.
                return True
            if road.has_car_camera or road.kind in ('motorcycle','bicycle','scooter'):
                from copy import copy
                sn,cs=math.sin(road.heading),math.cos(road.heading)
                length=BODY_SIZE.get(road.actor_kind,(2.2,1.45))[0]
                for side,along in ((-1.7,road.door_station),(1.7,road.door_station),(0,-length-.8),(0,length+.8),(0,0)):
                    u,v=road.x+cs*side+sn*along,road.z-sn*side+cs*along
                    probe=copy(road.bridge_roads)
                    if probe and probe.deck is not None:
                        level=probe.sample(u,v,self.terrain_height(u,v),True)
                        if probe.deck is None:continue
                    else:level=self.walk_height(u,v)
                    if (u,v)!=(road.x,road.z) and any(w and w.contact(u,v,level+.65,.32)
                                                     for w in self.wall_layers):continue
                    self.walk_bridges=probe
                    self.trip_pose=(u,v,math.atan2(road.x-u,road.z-v),.08)
                    self.door_transition=(self.age,road,(u,v),False)
                    break
                else:
                    self.photo_hint='No supported exit beside vehicle'
                    self.hint_until=self.age+2.
                    self.pixel_dirty=True
                    return True
                self.navigation_car=road if road.poi_target or road.shop_target else None
                road.cancel_input()
                road.autopilot=None
                road.cruise=road.siren=False
                road.stop_target=None
                road.speed=road.spin=road.slip=0.
                road.recovery=road.tow_job=None
                road.recovered=False
                road.tow_retry=0.
                road.needs_tow=False
                road.parking_watch=None
                road.parked_at=self.age
                self.parked_cars.append(road)
                self.patrol_owner=road if road.patrol else None
                self.third_person=road.overhead
                for tow,wreck,key in list(self.recovery_trucks()):
                    if tow.driver is road:self.release_recovery(wreck,key)
            self.road=None
        elif self.camera and self.on_city_foot():
            if not relief and self.sound and self.street.target and not self.near_rental() and self.street.begin(self):
                if getattr(self,'pause_owner',None):self.pause_owner.cancel_keys()
                self.cruise=self.trail.guiding=False
                self.destination=None
                self.pixel_dirty=True
                return True
            from pnw.outings import StreetRide
            x,z=self.camera[:2]
            from pnw.street_jobs import mayhem_mode
            mayhem=mayhem_mode()
            new_theft=False
            level=self.walk_height(x,z)
            parked=min((car for car in self.parked_cars if (not self.winch or car is not self.winch.load) and abs(self.parked_level(car)-level)<1.5),key=lambda r:math.hypot(x-r.x,z-r.z),default=None)
            # Keep the roadside loaner available when a trip car breaks down.
            recovery=self.navigation_car and self.navigation_car.disabled
            distance,key,body=self.traffic.nearest_car(x,z,level) if mayhem or recovery else (math.inf,None,None)
            if not mayhem and body and (math.hypot(body.vx,body.vz)>.1 or key in self.traffic.wrecks):
                distance=math.inf
            parked_dist=math.inf if parked is None else math.hypot(x-parked.x,z-parked.z)
            patrol=self.patrol_owner
            patrol_dist=math.dist((x,z),patrol.patrol) if patrol and patrol.patrol else math.inf
            if patrol_dist<math.inf and abs(self.terrain_height(*patrol.patrol)-level)>=1.5:patrol_dist=math.inf
            trucks=((min(math.hypot(u-x,v-z) for u,v in tow.truck.discs())-tow.truck.radius,tow,wreck,job_key)
                    for tow,wreck,job_key in self.recovery_trucks() if tow.truck and abs(level-tow.truck.elevation)<1.5)
            truck_dist,tow,wreck,job_key=min(trucks,key=lambda row:row[0],default=(math.inf,None,None,None))
            if not relief and parked and getattr(parked,'service',0) and any(
                    j.truck is parked and not j.finished for j in self.municipal.values()):
                parked_dist=math.inf
            if relief:
                self.road=relief.truck
                if moving and mayhem:
                    new_theft=True
                    self.road.taken_paint=self.road.paint
                self.parked_cars.remove(self.road)
                self.road.parked_motion=None
            elif truck_dist<=min(5.,parked_dist,distance,patrol_dist):
                truck=tow.truck
                road=StreetRide('sports-car')
                road.actor_kind,road.paint=62,2
                road.patrol=None
                road.x,road.z=truck.x,truck.z
                road.heading=road.chase_heading=truck.heading
                if tow.hauling:
                    tow.winch_anchor=tow.winch_goal=None
                    tow.driver=road
                    tow.last_lift=(truck.x-2.75*math.sin(truck.heading),truck.z-2.75*math.cos(truck.heading))
                    tow.truck=None
                else:self.release_recovery(wreck,job_key)
                self.road=road
            elif mayhem and patrol_dist<=min(5.,parked_dist,distance):
                road=StreetRide('sports-car')
                road.x,road.z=patrol.patrol
                road.heading=road.chase_heading=patrol.patrol_heading
                road.actor_kind=9
                road.patrol=patrol.patrol=None
                self.patrol_owner=None
                self.road=road
            elif min(distance,parked_dist)>5.:
                self.photo_hint='Move closer to a vehicle' if mayhem else 'Move closer to a parked vehicle'
                self.hint_until=self.age+2.
            elif parked_dist<=distance or self.near_rental():
                parked=self.near_rental() or parked
                slot=getattr(parked,'garage_slot',None)
                if slot is not None:
                    new_theft=mayhem and parked.has_car_camera
                    if new_theft:parked.taken_paint=parked.paint
                    self.garage_taken.add(slot)
                    parked.garage_slot=None
                parked.recovery=parked.tow_job=None
                parked.parked_motion=None
                self.road=parked
                self.parked_cars.remove(parked)
            else:
                road=StreetRide('sports-car')
                self.traffic.take(key,body)
                road.x,road.z,road.heading=body.x,body.z,body.heading
                road.chase_heading=body.heading
                road.speed=body.vx*math.sin(body.heading)+body.vz*math.cos(body.heading)
                road.spin,road.damage=body.spin,body.damage
                road.actor_kind=vehicle_type(key[0]+key[2])
                road.paint=vehicle_paint(key[0]+key[2])
                self.road=road
                new_theft=mayhem
                if new_theft:road.taken_paint=road.paint
            if self.road:
                previous=self.navigation_car
                if previous and previous is not self.road:
                    # Keep the itinerary and its timed legs. Starting the trip
                    # again would move the replacement car back to departure.
                    road=self.road
                    road.trip,road.shop_route=previous.trip,previous.shop_route
                    road.poi_target,road.shop_target=previous.poi_target,previous.shop_target
                    road.aggressive=previous.aggressive
                    road.simulation_rate,road.autopilot_max=previous.simulation_rate,previous.autopilot_max
                    if road.trip:
                        road.assist=False
                        road.delivery_goal=None
                    previous.poi_target=previous.shop_target=previous.trip=None
                    previous.shop_route=()
                    self.photo_hint='Route kept · '+(road.poi_target or road.shop_target)[0]+' · P for autopilot'
                    self.hint_until=self.age+4.
                self.navigation_car=None
                self.road.overhead=self.third_person
                self.road.rear_view=False
                if self.road.bridge_roads is None and self.walk_bridges:
                    from copy import copy
                    self.road.bridge_roads=copy(self.walk_bridges)
                    self.road.bridge_roads.allow_paths=self.road.kind in ('bicycle','scooter')
                self.door_transition=(self.age,self.road,(x,z),True)
                self.road.speed=self.road.spin=self.road.slip=0.
            if self.road and patrol and patrol is not self.road and patrol.patrol:
                self.road.patrol,self.road.patrol_heading=patrol.patrol,patrol.patrol_heading
                self.road.pursuit=patrol.pursuit
                self.road.patrol_motion=patrol.patrol_motion
                self.road.tracks=patrol.tracks
                for field in ('report','dispatch_delay','search_time','collision_report','hidden_time','seen_at_shop','can_see_driver'):
                    if hasattr(patrol,field):setattr(self.road,field,getattr(patrol,field))
                patrol.patrol=None
            if self.road and new_theft:
                self.road.alert_patrol(self.traffic.bodies.values(),theft=True)
            self.destination=None
            self.cruise=False
        else:return False
        self.pixel_dirty=True
        return True

    def ferry_seat(self):
        walk=self.cabin_walk
        if self.outing not in ferries.SERVICES or not walk:return False
        if not walk.standing_spot and not walk.nearby_seat():return False
        angle=walk.toggle_seat()
        sailing=ferries.SERVICES[self.outing]
        hull=sailing.pose(self.ride_time)
        self.trip_pose=(*sailing.deck_position((0.,0.,0.),hull,(walk.x,walk.z)),
                        self.camera[2] if angle is None else hull[2]+angle,self.camera[3])
        self.cruise=False
        self.destination=None
        self.pixel_dirty=True
        return True

    def dock_services(self):
        if not self.camera or not (self.road or self.on_city_foot()):return ()
        position=(self.road.x,self.road.z) if self.road else self.camera[:2]
        return tuple(ferries.nearby(position,self.road))

    def select_ferry(self,key,end):
        if (key,end) not in self.dock_services():return False
        if self.road and not ferries.SERVICES[key].fast and self.road.kind!='bicycle':
            self.vehicle_slip=ferries.VehicleSlip.at(key,end,self.terrain_height)
            self.road.cruise=False
            self.road.assist=False
            self.notebook=None
            return True
        return self.board_ferry(key,end)

    def board_ferry(self,key,end):
        slip=self.vehicle_slip
        if not (slip and not slip.unloading and (slip.service,slip.end)==(key,end)):
            if (key,end) not in self.dock_services():return False
        road=self.road
        self.start_outing(key)
        self.boarding_time=end*(ferries.SERVICES[key].crossing+ferries.DOCK_TIME)
        if road:
            road.cancel_input()
            road.speed=road.slip=road.spin=0.
            road.cruise=False
        self.ferry_vehicle=road
        return True

    def leave_ferry(self):
        sailing=ferries.SERVICES[self.outing]
        end=sailing.dock(self.ride_time)
        if end is None:return
        key=self.outing
        vehicle=self.ferry_vehicle
        landing=sailing.road_exit(end) if vehicle else sailing.landside(end)
        self.start_outing('market',landing)
        self.arriving_vehicle=vehicle
        if vehicle and not sailing.fast and vehicle.kind!='bicycle':
            self.vehicle_slip=ferries.VehicleSlip.at(
                key,end,self.terrain_height,unloading=True)
            slip=self.vehicle_slip
            self.stair_landing=(*slip.position(slip.length+21.),slip.heading+math.pi,.04)

    def footer(self,x,width):
        if self.radio_ride:
            if x<width//6:self.radio_ride.action(self)
            elif x<width*3//7 and self.glider:self.toggle_ground_view()
            elif x>=width*3//4:self.sound=not self.sound
            elif x>=width*4//7 and not self.travel_job:self.pause_game()
            return True
        if self.scout:
            if x>=width*3//4:self.sound=not self.sound
            else:self.scout.action(self,'recall' if x<width//6 else 'drop' if x<width*3//7 else
                                   'rise' if x<width*4//7 else 'pause')
            return True
        if self.outing in ferries.SERVICES:
            if self.travel_job:return True
            sailing=ferries.SERVICES[self.outing]
            if x<width//6:self.leave_ferry()
            elif x<width*3//7:
                half=sailing.crossing+ferries.DOCK_TIME
                previous=sailing.pose(self.ride_time)
                self.ride_time=half if self.ride_time%(2*half)<half else 0.
                current=sailing.pose(self.ride_time)
                self.trip_pose=(*sailing.deck_position(previous,current,self.camera[:2]),
                                self.camera[2]+current[2]-previous[2],self.camera[3])
            elif x<width*4//7:self.notebook=ExploreMenu(self)
            elif x<width*3//4:self.sound=not self.sound
            else:
                self.cruise=not self.cruise
                self.cruise_heading=self.camera[2]
            self.pixel_dirty=True
            return True
        if self.outing in rail.RIDES.values():
            if x<width//6:self.outing='station'
            elif x<width*3//7:
                self.ride_time=rail.sample(self.outing,self.ride_time)[2]
                if self.train_trip:
                    stops,_=self.train_trip
                    index=next(i for i,station in enumerate(rail.routes()[self.outing][2]) if station[0]==self.ride_time)
                    self.train_trip=stops,stops[index]
            elif x<width*4//7:self.notebook=ExploreMenu(self)
            elif x<width*3//4:self.sound=not self.sound
            else:self.pause_game()
            self.pixel_dirty=True
            return True
        if self.outing=='scuba':
            if x<width//6:self.start_outing('boat')
            elif x<width*3//7:self.start_outing('scuba')
            elif x<width*4//7:self.notebook=ExploreMenu(self)
            elif x<width*3//4:self.sound=not self.sound
            else:self.pause_game()
            self.pixel_dirty=True
            return True
        if self.on_city_foot() and x<width//6:
            return self.change_car()
        if self.road:
            if x<width//6:self.change_car()
            elif x<width*3//7:self.road.toggle_accelerator()
            elif x<width*4//7:self.notebook=ExploreMenu(self)
            elif x<width*3//4:self.pause_game()
            else:self.toggle_ground_view()
            self.pixel_dirty=True
            return True
        if self.glider and self.outing in ('jet','hangar-jet'):
            if width//6<=x<width*3//7:
                self.glider.menu=not self.glider.menu
                self.pixel_dirty=True
                return True
            if width*4//7<=x<width*3//4:
                self.pause_game()
                return True
        if x>=width*3//4 and not self.album and self.outing in (
                'market','fishshop','needle','wheel','ferry',*market_visit.DESTINATIONS.values()):
            self.cruise=False;self.destination=None
            self.notebook=market_visit.DistrictMap(self)
            self.pixel_dirty=True
            return True
        if self.regional and not self.album and width*4//7<=x<width*3//4:
            self.sound=not self.sound
            self.landing_sound=False
            self.pixel_dirty=True
            return True
        if self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()):
            if width//6<=x<width*3//7:self.ride_time=0.
            elif x<width*4//7:
                if self.outing=='wheel' and x<width//6:self.outing='waterfront'
                self.cruise=False
                self.destination=None
                self.notebook=ExploreMenu(self)
            return True
        if self.glider:
            if x<width//6 and self.outing=='helicopter':return self.leave_helicopter()
            if x<width//6:self.end_flight()
            elif x<width*3//7:
                powered=self.glider.powered
                self.end_flight()
                if self.outing in AIR_SPORTS:self.glider=start_sport(self.outing,self.elevation)
                elif self.outing:self.glider=regional_vehicle(self.outing,self.elevation)
                else:self.start_glide(powered)
            else:
                if self.outing!='helicopter':self.end_flight()
                if x>=width*3//4:
                    self.notebook=ReliefMap(self)
                    self.album_loaded=None
                else:self.notebook=ExploreMenu(self)
            return True
        if self.bike and width*3//7<=x<width*4//7:
            self.notebook=ExploreMenu(self)
            return True
        if self.ski:self.stop_ski()
        if self.album:
            if x<width*.22:self.album_index=(self.album_index-1)%len(self.album)
            elif x>width*.82:self.album_index=(self.album_index+1)%len(self.album)
            else:
                self.album=[]
                self.notebook=self.album_book
                self.album_book=None
            self.pixel_dirty=True
            return True
        if x<width//6:
            self.destination=None
            self.cruise=not self.cruise
            self.cruise_heading=None
            self.trail.guiding=False
        elif self.regional and x>=width*3//4:
            self.cruise=False
            self.destination=None
            self.notebook=ReliefMap(self)
            self.album_loaded=None
        elif width*3//7<=x<width*4//7 or self.regional:
            self.destination=None
            self.cruise=self.trail.guiding=False
            self.notebook=ExploreMenu(self)
        elif x>=width*3//4:self.sound=not self.sound
        elif x>=width*4//7:
            self.destination=None
            self.notebook=PartyMenu(self)
            self.trail.guiding=self.cruise=False
        else:return self.guide()
        return True

    def field_action(self,action):
        if action=='book':
            self.destination=None
            self.cruise=self.trail.guiding=False
            self.notebook=DiscoveryBook(self)
        elif action=='fish':self.fish()
        elif action=='keep':
            self.fishing.keep()
            self.photo_hint=self.fishing.note
            self.hint_until=self.age+2.
        elif action=='zoom':
            self.zoom=next((level for level in (2.,4.,8.) if level>self.zoom+.01),1.)
        elif action in ('camera','binoculars'):
            self.lens=action=='camera' and not self.lens
            self.binoculars=action=='binoculars' and not self.binoculars
            self.zoom=4. if self.binoculars else 1.
            self.focus_key=None
            self.review_key=self.destination=None
            self.hint_until=0.
            self.trail.guiding=self.cruise=False
        elif action=='shutter' and self.frame_camera:
            self.shutter=self.focus_key
            if not self.shutter:self.photo_hint='Aim at wildlife';self.hint_until=self.age+2.
        self.pixel_dirty=True

    def camp_action(self,index):
        from pnw.field_trips import CAMPING
        if index is not None:
            self.supplies|=1<<index
            self.photo_hint='Camp supplies '+str(self.supplies.bit_count())+'/3'
        else:
            self.gathering=False
            self.camp_built=self.tent=True
            self.photo_hint='Camp is ready'
            if self.career.circle.remember(CAMPING):
                from pnw.domestic import INDEX,RECIPES
                stock=self.career.household.stock
                for item in RECIPES[2][1]:
                    stock[INDEX[item]]=min(99,stock[INDEX[item]]+1)
                self.career.save(self)
                self.photo_hint='Pancake supplies · Field radio → Camp kitchen'
        self.hint_until=self.age+3.

    def scene_tap(self,x,y,width,height):
        if self.radio_ride:
            for action,label,box in self.walk_tools(width,height):
                if hit(box,x,y):
                    if action=='ride-view':self.toggle_ground_view()
                    else:self.radio_ride.action(self)
            return True
        if self.album:
            action=next((a for a,_,box in album_tools(width,height) if hit(box,x,y)),None)
            if action=='back':
                self.album=[]
                self.notebook=self.album_book or DiscoveryBook(self)
                self.album_book=None
                self.pixel_dirty=True
                return True
            step=-1 if action=='prev' or (action is None and x<width/2) else 1
            self.album_index=(self.album_index+step)%len(self.album)
            self.pixel_dirty=True
            return True
        for action,_,box in self.walk_tools(width,height):
            if self.glider and self.glider.menu:
                if self.glider.wheel_choice(x,y,width,height)!=action:continue
            elif not hit(box,x,y):continue
            if action.startswith('speak'):
                self.street.selected=int(action[-1])
                self.street.button(0,self)
            elif action=='paper':
                from pnw.classifieds import Classifieds
                self.notebook=Classifieds(self)
                self.city_tools_open=False
            elif action=='take-item':self.take_product()
            elif action=='review-cart':
                from pnw.domestic import LifeMenu
                self.notebook=LifeMenu(self,self.shopping_room())
                self.notebook.page='Cart'
            elif action=='city-tools':self.city_tools_open=not self.city_tools_open
            elif action.startswith('board:'):
                _,key,end=action.split(':')
                self.select_ferry(key,int(end))
            elif action=='ferry-seat':self.ferry_seat()
            elif action=='sail-now':
                slip=self.vehicle_slip
                self.board_ferry(slip.service,slip.end)
            elif action in ('stairs-up','stairs-down','stairs-market'):
                if action=='stairs-market':
                    from pnw.seattle_places import arcade_origin
                    from pnw.pike_market import offset
                    self.destination=offset(arcade_origin(),-8,5.5)
                else:
                    lane=-1. if action=='stairs-up' else 1.
                    self.destination=(lane,-4.6)
                    self.stair_goal=(lane,-12.)
                self.trail.guiding=self.trail.free_look=self.cruise=False
            elif action=='board-train':
                from pnw.timetables import next_train
                trip=next_train(*self.camera[:2])
                if trip:
                    _,key,k,stops=trip
                    self.start_outing(key)
                    self.train_trip=(stops,stops[k])
            elif action=='start-golf':
                from pnw.practice_golf import Round
                self.golf=Round(market_visit.site('golf'))
            elif action=='golf-club' and self.golf:self.golf.club=1-self.golf.club
            elif action=='golf-swing' and self.golf:self.golf.swing(self.age,self.camera[2])
            elif action=='agua-rental':self.start_outing('agua-kayak')
            elif action=='needle_lift':
                from pnw.seattle_places import places
                nx,nz=places()['Space Needle']
                self.outing='needle'
                self.needle_deck=not self.needle_deck
                self.destination=None
                self.cruise=False
                self.trip_pose=(nx+12,nz-16,2.50,.13) if self.needle_deck else (nx,nz-215,0.,-.38)
            elif action in ('winch','unhook'):self.winch_action(release=action=='unhook')
            elif action=='mirror':self.toggle_rear_view()
            elif action in ('horn','siren','stop-car'):
                self.vehicle_signal({'horn':'h','siren':'j','stop-car':'k'}[action])
            elif action=='refuel':
                from pnw.fuel import refuel
                self.photo_hint=refuel(self)
                self.hint_until=self.age+4
            elif action=='navigate':self.open_places(search=True)
            elif action in ('shop','repair','paint','tune','leave-shop'):
                self.photo_hint=self.career.service(self,action)
                self.hint_until=self.age+2
            elif action in ('Skis','Snowboard'):self.snow_drop(action)
            elif action=='hop':self.winter_gear.hop()
            elif action=='pedal':self.bike.pedaling=not self.bike.pedaling
            elif action=='dismount':self.dismount_bike()
            elif action=='remount':self.remount_bike()
            elif action=='jump':self.jump()
            elif action=='snow-brake':self.toggle_snow_brake()
            elif action=='run':self.run_toggle=not self.run_toggle
            elif action=='ground-view':self.toggle_ground_view()
            elif self.ski:
                if action=='leave':self.stop_ski()
                elif action=='family':self.notebook=PartyMenu(self,ski=True)
                else:self.ski.action(action)
            elif action=='launch':self.start_glide()
            elif action in BAYS:self.start_outing(action,self.camera)
            elif action=='surface':self.start_outing('boat')
            elif action=='air-action':self.glider.action()
            elif action=='pause':self.pause_game()
            elif self.glider:
                flight=self.glider
                if action=='motor':flight.toggle_motor()
                elif action=='fast':flight.toggle_speed()
                elif action=='descend':flight.descending=not flight.descending
                flight.menu=action=='wheel' and not flight.menu
            elif action=='encore':self.climb.wave=0.
            elif action=='vista':self.climb.next_vista()
            elif action=='exit_climb':self.climb=None
            elif action=='reach' and self.climb:self.climb.reach()
            elif action=='berry_view':
                bx,bz=BERRY_BLUFF
                stops=[p for p in BUSHES if p not in self.trail.picked]+[FOX]
                at_bluff=self.camera and math.hypot(self.camera[0]-bx,self.camera[1]-bz)<1
                index=(stops.index(self.bluff_target)+1)%len(stops) if at_bluff and self.bluff_target in stops else 0
                self.bluff_target=tx,tz=stops[index]
                self.focus_key=None
                yaw=math.atan2(tx-bx,tz-bz)
                pitch=math.atan2(self.elevation(bx,bz)+1.25-self.elevation(tx,tz)-.48,math.hypot(tx-bx,tz-bz))
                self.trip_pose=(bx,bz,yaw,pitch)
                self.cruise=self.trail.guiding=False
                self.destination=None
                self.zoom=8.
            elif action in ('camera','binoculars','zoom','shutter','fish','keep','book'):self.field_action(action)
            elif action.startswith('gather'):self.camp_action(int(action[-1]))
            elif action=='build':self.camp_action(None)
            elif action in ('deck','ground'):self.visit_lookout(deck=action=='deck')
            elif action=='map':
                self.notebook=ValleyMap(self)
                self.destination=None
                self.cruise=self.trail.guiding=False
                self.album_loaded=None
            self.pixel_dirty=True
            return True
        if self.ski:
            self.ski.tap_slope((x+.5)/width,(y+.5)/height)
            self.pixel_dirty=True
            return True
        if self.glider:
            self.glider.menu=False
            return True
        if self.climb or self.bike or self.road:return True
        if self.frame_camera is None:return False
        self.stair_goal=None
        u,v=(x+.5)/width,(y+.5)/height
        camera,aspect=self.frame_camera
        field,origin=self.world[:2]
        def ground(px,pz):return self.walk_height(px+origin.x,pz+origin.z)-origin.y
        if self.binoculars:return True
        if self.lens:
            if self.review_key and self.age<self.hint_until:return True
            self.shutter=sighting(camera,u,v,aspect,self.subjects,
                lambda px,pz:self.terrain_height(px+origin.x,pz+origin.z)-origin.y,zoom=self.zoom)
            if not self.shutter:
                self.photo_hint='Look closer';self.hint_until=self.age+1.2
        else:
            held=getattr(self,'market_snack',None)
            if held and u>.61 and v>.66:
                self.photo_hint={'coffee':'Took a sip','piroshky':'Ate the piroshky',
                                 'flowers':'Put away the bouquet','honey':'Put away the honey'}[held]
                self.market_snack=None
                self.hint_until=self.age+2;self.pixel_dirty=True
                return True
            if self.outing in market_visit.STREETS:
                from pnw.seattle_places import MarketDirectory,arcade_origin
                from pnw.pike_market import offset
                center=arcade_origin()
                # Dimensions in metres keep touch areas attached to the fixtures.
                fixtures=(('directory',*offset(center,-3,-1.95),1.50,.82,.61),
                          ('fish',*offset(center,2.78,4.42),1.,1.9,.75),
                          ('flowers',*offset(center,-4,4.85),1.35,1.55,.60),
                          ('honey',*offset(center,8,4.85),1.15,1.55,.54),
                          ('piroshky',*market_visit.storefront_point(4,-1.95),1.,2.1,.70),
                          ('coffee',*market_visit.storefront_point(-6.6,-1.95),1.,2.1,.70))
                hits=[]
                for item,px,pz,dy,half_w,half_h in fixtures:
                    if math.hypot(px-camera[0],pz-camera[2])>7.:continue
                    base=ground(px,pz) if item in ('coffee','piroshky') else self.terrain_height(*center)-origin.y
                    projected=project_subject(camera,aspect,1.,(item,px,base+dy,pz,1.))
                    if projected:
                        sx,sy,depth=projected
                        if abs(u-sx)*aspect*depth<half_w and abs(v-sy)*depth<half_h:
                            hits.append((depth,item))
                if hits:
                    _,item=min(hits)
                    if item=='directory':
                        self.notebook=MarketDirectory(self)
                    elif item=='fish':
                        if self.age>=self.fish_counter.player_ready:
                            self.fish_counter.order(self.age)
                            self.photo_hint='Fish on its way!'
                    else:
                        self.market_snack=item
                        self.photo_hint={'coffee':'Fresh coffee','piroshky':'Warm piroshky',
                                         'flowers':'Fresh bouquet','honey':'Jar of honey'}[item]
                    self.hint_until=self.age+2
                    self.destination=None;self.cruise=False
                    self.pixel_dirty=True
                    return True
            # The compass still provides the child's one-tap berry route.
            radius=min(1.,aspect)*.044
            if not self.regional and math.hypot((1-u)*aspect-1.7*radius,1-v-1.8*radius)<1.65*radius:
                return self.guide()
            self.trail.free_look=False
            if self.outing in ferries.SERVICES:
                sailing=ferries.SERVICES[self.outing]
                hull=sailing.pose(self.ride_time)
                target=ground_target(camera,u,v,aspect,lambda px,pz:hull[4]+(self.cabin_walk.rise if self.cabin_walk else 0.)-origin.y,
                                     bounds=bounds(field),regional=True)
                self.destination=sailing.deck_position(hull,hull,target) if target else None
                self.cruise=False
                return True
            self.destination=ground_target(camera,u,v,aspect,ground,
                                           bounds=bounds(field),regional=self.regional)
            self.cruise=self.trail.guiding=False
        self.pixel_dirty=True
        return True

    def enter_party(self,party):
        self.solo=(self.trail,self.hearts)
        self.party=party
        self.trail=BerryTrail()
        self.hearts=0

    def leave_party(self):
        if self.party:
            self.party.close()
            self.party=None
            self.trail,self.hearts=self.solo
            self.solo=None

    def guide(self):
        if self.world is None or self.regional:return False
        self.destination=None
        self.lens=self.binoculars=False
        self.zoom=1.
        if self.trail.fed:
            if self.party:self.party.restart=True;return True
            self.trail=BerryTrail()
        self.trail.free_look=False
        self.cruise=False
        self.trail.guiding=True
        return True

    def open_places(self,search=False):
        self.pause_game()
        menu = self.notebook
        menu.selected = menu.rows().index('Places')
        menu.activate()
        if search:
            rows=menu.rows()
            if 'Recalculate current route' in rows:
                menu.selected=rows.index('Recalculate current route')
            else:
                menu.selected=rows.index('Find destination')
                menu.activate()

    def pedestrian_hit(self,body,speed,heading):
        if self.foot_contacts.hit(body,speed,heading):
            self.road.alert_patrol(incident=True)
            self.photo_hint = 'Pedestrian hit · medical assistance requested'
            self.hint_until = self.age + 4.

    def toggle_scout(self):
        from pnw.scout import Scout
        if self.scout:
            self.scout.action(self,'recall')
            return 'Scout recalled'
        room=getattr(self.neighborhood,'room',None)
        if (not self.on_city_foot() or not self.camera or self.door_transition or self.climb_trip
                or self.travel_job or self.lens or self.binoculars or (room and room.contains(*self.camera[:2]))):
            return 'Launch outside on foot with optics closed'
        self.destination=None
        self.cruise=self.trail.guiding=False
        if self.street.partner:self.street.stop()
        self.scout=Scout(self)
        self.career.active.add('Scout drone')
        return 'Scout ready · resume to fly'

    def pause_game(self):
        self.pause_previous=self.notebook
        if self.glider:self.glider.menu=False
        self.notebook=PauseMenu(self)
        self.pause_owner.cancel_keys()
        self.pause_started=self.pause_owner.clock()-self.pause_owner.paused_total
        self.pixel_dirty=True

    def resume_game(self):
        owner=self.pause_owner
        owner.paused_total+=max(0.,owner.clock()-owner.paused_total-self.pause_started)
        self.last_tick=owner.clock()
        self.trip_backlog=None
        self.notebook=self.pause_previous
        self.pixel_dirty=True

    def controller_button(self,button):
        if isinstance(self.notebook,PauseMenu):
            self.notebook.button(button)
            self.pixel_dirty=True
            return
        if self.radio_ride and not self.notebook and button!=6:
            if button==1:self.radio_ride.action(self)
            elif button==0 and self.glider:self.toggle_ground_view()
            return
        if self.scout:
            self.scout.action(self,{1:'recall',6:'pause',11:'rise',12:'drop'}.get(button))
            return
        if self.street.partner and self.street.button(button,self):
            self.pixel_dirty=True
            return
        if button==6 and self.world and not self.travel_job:
            self.pause_game()
            return
        if self.notebook:
            if isinstance(self.notebook,HikeMenu):
                self.notebook.menu_button(button)
                self.pixel_dirty=True
            elif isinstance(self.notebook,DiscoveryBook):
                if button==1:self.notebook=None
                elif button in (13,14):self.notebook.turn_page(-1 if button==13 else 1)
                self.pixel_dirty=True
            return
        if button==0 and self.winter_gear and self.winter_gear.kind!='Snowshoes':
            self.toggle_snow_brake()
            return
        if button==0 and self.ferry_seat():return
        if self.road:
            if button==9:self.toggle_rear_view()
            if button in (7,2,10):self.vehicle_signal({7:'h',2:'j',10:'k'}[button])
            if button==0:self.road.toggle_accelerator()
            if button==8:self.toggle_ground_view()
            if button in (1,3):self.change_car()
            self.pixel_dirty=True
            return
        if self.bike:
            if button==0:self.bike.pedaling=not self.bike.pedaling
            if button in (1,3):self.dismount_bike()
            if button==8:self.toggle_ground_view()
            return
        if self.glider:
            if self.outing in AIR_SPORTS:
                if button==0:self.glider.action()
                elif button==1:
                    if self.outing=='scuba':self.start_outing('boat')
                    else:self.end_flight()
                return
            if self.outing=='helicopter' and button==8:self.toggle_ground_view()
            elif self.outing in AIRCRAFT and button==8:self.glider.toggle_gear()
            elif self.outing in AIRCRAFT and button==4:
                self.glider.menu=not self.glider.menu
                self.glider.cancel_input()
            elif self.outing in AIRCRAFT and self.glider.menu:
                if button==11:self.glider.toggle_speed()
                elif button==13:self.glider.toggle_motor()
                elif button==14:self.glider.descending=not self.glider.descending
                self.glider.menu=False
            elif self.outing in AIRCRAFT and button in (11,12):
                self.glider.flaps=max(0,min(2,self.glider.flaps+(1 if button==12 else -1)))
            elif self.outing=='helicopter' and button in (1,3):self.leave_helicopter()
            elif self.outing=='helicopter' and button==7:self.glider.toggle_speed()
            elif button==1:self.end_flight()
            elif button==3:self.glider.toggle_speed()
            elif button==2 and self.glider.powered:self.glider.toggle_motor()
            elif button==0:self.glider.descending=not self.glider.descending
        elif self.climb:
            if button==0:
                if self.climb.raised:self.start_glide()
                else:self.climb.reach()
            elif button==14 and self.climb.raised and self.climb.panorama:self.climb.next_vista()
            elif button==1 and self.climb.raised:self.climb.wave=0.

        elif self.world and not self.ski and not self.album and not self.notebook:
            if button==7:
                self.run_toggle=not self.run_toggle
                self.pixel_dirty=True
                return
            if button==8:
                self.toggle_ground_view()
                return
            if self.outing=='hangar' and button==0:
                bay=self.hangar_bay()
                if bay:self.start_outing(bay,self.camera)
                return
            if button==3 and self.on_city_foot() and not self.lens:
                if not self.take_product():self.change_car()
                return
            if button==0 and self.on_city_foot() and not self.lens:
                from pnw import classifieds
                if (classifieds.nearby(self) or self.hoops or self.upper_room or self.riding or self.visiting() or self.home_site() or self.camp_site(3.6) or self.near_cabinet() or self.near_helicopter()
                        or self.near_rental() or self.shop_counter() or self.climb_target()):self.change_car()
                else:self.jump()
                return
            if button==0:action='shutter' if self.lens else 'fish'
            elif button==1:action='book'
            else:action={2:'camera',3:'binoculars',9:'binoculars',10:'zoom'}.get(button)
            if not action:return
            window=self.host.window(self.name)
            available={tool for tool,_,_ in self.walk_tools(window.w-2,window.h-3,True)}
            if button==1 and 'keep' in available:action='keep'
            if action in available:
                self.field_action(action)

    def walk_with_controller(self,owner,dt):
        sideways,back,turn,look=self.pad_sticks
        if turn or look:
            self.trail.free_look=True
            owner.yaw+=turn*dt*1.6*self.look_gain/self.zoom
            owner.pitch=max(-1.,min(1.,owner.pitch+look*dt*self.look_gain/self.zoom))
        if sideways or back:
            self.destination=None
            self.cruise=self.trail.guiding=False
            scale=3.2*dt/max(1.,math.hypot(sideways,back))
            owner._translate(-back,sideways,scale)

    def can_equip_winter_gear(self):
        if not self.world or self.travel_job or self.road or self.bike or self.glider or self.climb or self.ski:
            return False
        if self.outing in ('scuba','wheel','hangar',*market_visit.FLOORS,*rail.RIDES.values(),*ferries.SERVICES):
            return False
        room=self.neighborhood.room if self.neighborhood else None
        return not (room and self.camera and room.contains(*self.camera[:2]))

    def equip_winter_gear(self,kind):
        self.winter_gear=WinterGear(kind) if kind in WinterGear.choices else None
        self.path_search=None
        self.path_steps=[]
        self.destination=None
        self.trail.guiding=self.cruise=False
        self.pixel_dirty=True

    def start_mountain_sport(self,label):
        if not getattr(self.world[0],'inset',None):
            self.travel_error='This activity needs the Rainier summit terrain.'
            return False
        if label=='Mountain bike loop':
            if not self.meadow_site:
                self.travel_error='Meadow terrain unavailable.'
                return False
            self.start_bike()
        elif label=='Put on skis':self.start_ski()
        elif label=='Climb summit ice':self.start_climb()
        else:self.start_glide(powered=label=='Paramotor')
        return True

    def start_bike(self):
        from pnw.hiking import BikeLoop
        self.parked_bike=None
        self.bike=BikeLoop(self.meadow_site)
        self.destination=self.trip_pose=self.map_position=None
        self.lens=self.binoculars=self.cruise=self.trail.guiding=False
        self.zoom=1.

    def end_flight(self):
        flight=self.glider
        flight.cancel_input()
        self.trip_pose=(flight.x,flight.z,flight.heading,-.12)
        self.glider=None
        self.photo_hint='Back on the trail'
        self.hint_until=self.age+3.
        self.pixel_dirty=True

    def start_glide(self,powered=False):
        from pnw.hiking import HangGlider
        if not self.climb:self.start_climb()
        self.glider=HangGlider(self.climb,self.walk_height,powered)
        self.photo_hint='Drag to turn • Up to dive • Flight for speed'
        self.hint_until=self.age+7.
        self.climb=None
        self.cruise=False
        self.destination=None

    def start_climb(self):
        from pnw.hiking import SummitClimb
        self.stop_ski()
        self.climb=SummitClimb(self.world[0].inset,panorama=self.world[0].panorama)
        self.destination=self.trip_pose=self.map_position=None
        self.cruise=self.binoculars=self.lens=False
        self.zoom=1.

    def start_ski(self):
        from pnw.summit_ski import COURSES,SkiRun,start_tilt
        self.ski=SkiRun(COURSES if getattr(self.world[0].inset,"inset",None) else COURSES[1:])
        self.ski.tilt=start_tilt()
        self.cruise=self.binoculars=self.lens=False
        self.destination=self.trip_pose=None
        self.zoom=1.

    def stop_ski(self):
        self.landing_sound=False
        if self.ski and self.ski.room:self.ski.leave_room()
        if self.ski and self.ski.tilt:self.ski.tilt.stop.set()
        self.ski=None

    def submit_asset(self,fn,*args):
        if self.asset_pool is None:
            self.asset_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="regional-assets")
        return self.asset_pool.submit(fn,*args)

    def release(self):
        self.winter_gear=None
        self.trail_exit=None
        self.career.household.visit(None)
        self.career.household.trail=self.career.circle.last=None
        self.path_search=None
        self.path_steps=[]
        if self.dispatch:
            self.dispatch.close()
            self.dispatch=None
        if self.asset_pool:
            self.asset_pool.shutdown(wait=False,cancel_futures=True)
            self.asset_pool=None
        if self.scout:self.scout.action(self,'recall')
        self.career.save(self)
        self.career.bays.out.clear()
        self.career.mission=None
        self.street.memory.save()
        self.street.memory.forget_news()
        self.scanner.tune(0,None)
        self.sale=None
        self.work_order=None
        self.street.hunt=None
        self.street.result=False
        self.street.notice=''
        self.street.reset()
        self.person_jobs.clear()
        self.vehicle_jobs.clear()
        # The loaded road IDs, queued vehicles and recovery jobs belong to
        # this world. A new pack can reuse the same IDs in a different city.
        from pnw.traffic import Traffic
        self.traffic=Traffic(self.submit_asset)
        self.street_walls=self.nearby_walls=self.traffic_bridges=None
        self.signal_surface=self.signal_path=self.signal_mount=None
        self.lane_surface=self.lane_bridges=self.lane_sample=None
        self.wheel_surface=None
        self.wheel_poses={}
        self.wheel_travel={}
        if self.neighborhood:self.neighborhood.close();self.neighborhood=None
        self._elevation=None
        self.pending_relief=None
        self.photo_transfer=None
        if self.flight_imagery:self.flight_imagery.close();self.flight_imagery=None
        if self.flight_horizon:self.flight_horizon.close();self.flight_horizon=None
        self.road=self.bike=self.glider=self.climb=None
        self.navigation_car=None
        self.trip_roaming=False
        self.stop_ski()
        if self.context and self.context.handle:
            release=self.context.lib.pocket_scene_rainier_release
            release.argtypes=[C.c_void_p];release.restype=None
            release(self.context.handle)
        self.upper_room=None
        self.freight_decks=()
        self.riding=self.ride_level=None
        self.city_tile_slots.clear()
        self.city_districts.clear()
        self.edit_tile=self.edit_key=self.edit_walls=self.porch_boxes=None
        self.city_tile_buffers.clear()
        self.context=None
        self.album=[]
        self.album_book=None
        self.album_loaded=None
        self.frame_camera=self.destination=self.shutter=None
        self.fishing=Fishing()
        self.hoops=None
        self.porch_motion={}
        self.age=0.
        self.commuters.clear()
        from pnw.mail_service import Post
        self.post=Post()
        for job in self.municipal.values():job.idle=0.
        self.next_commute=self.next_dispatch=0.
        self.storm_start=self.restored=None
        self.faults=()
        self.crew_runs={}
        self.trip_traffic=None
        self.trip_backlog=None
        self.wet_walk_time=0.
        self.next_call=0.
        self.stand_center=None
        self.stand_count=0
        self.person_slots=set()
        self.cockpit_kind=None
        self.upload=True
        self.camera=None
        self.error=''
        if self.pool:self.pool.shutdown(wait=False,cancel_futures=True)
        self.world=self.job=self.pool=None

    def move_to_view(self,camp=False,pool=False):
        x,z,tx,tz=(CAMP[0]+3.,CAMP[1]-7.,*CAMP) if camp else OVERLOOK
        if pool:x,z,tx,tz=9.,7.,*TROUT_POOL
        aim_y=channel().water_height(tx,tz)-.3 if pool else self.elevation(tx,tz)
        yaw=math.atan2(tx-x,tz-z)
        pitch=math.atan2(self.walk_height(x,z)+1.25-aim_y,math.hypot(tx-x,tz-z))
        self.trip_pose=(x,z,yaw,pitch)
        self.destination=self.review_key=None
        self.lens=self.binoculars=self.cruise=self.trail.guiding=False
        self.zoom=1.

    def visit_trail(self,name):
        path=next(p['xz'] for p in hiking_paths() if p['name']==name)
        x,z=min(path[:-1],key=lambda p:math.hypot(*p))
        tx,tz=path[path.index([x,z])+1]
        self.trip_pose=(x,z,math.atan2(tx-x,tz-z),.13)
        self.destination=self.review_key=None
        self.lens=self.binoculars=self.cruise=self.trail.guiding=False

    def update_fishing(self,age):
        previous=self.fishing.state
        pulse=self.fishing.update(age)
        if self.fishing.state=='bite':
            if previous!='bite':self.fishing.lift=watch_rod()
            elif self.fishing.lift and self.fishing.lift.is_set():
                pulse=self.fishing.tap(age,self.camera[:2])
        if pulse:vibration(pulse)
        if previous!=self.fishing.state:
            self.photo_hint=self.fishing.note
            self.hint_until=age+2.
            if self.fishing.state=='landed':
                from pnw.river_notebook import record_catch
                try:record_catch(self.fishing.target)
                except OSError:self.photo_hint+=' - guidebook save failed'
                else:self.photo_hint+=' - in guidebook'
                self.hint_until=age+4.

    def fish(self):
        pulse=self.fishing.tap(self.age,self.camera[:2])
        if pulse:vibration(pulse)
        self.photo_hint=self.fishing.note
        self.hint_until=self.age+2.

    def hangar_bay(self):
        if self.camera:
            x,z=self.camera[:2]
            for kind,(dx,_) in BAYS.items():
                if math.hypot(x-HANGAR[0]-dx,z-HANGAR[1])<8:return kind
        return None

    def walk_tools(self,width,height,all_controls=False):
        if getattr(self,"radio_ride",None):
            tools=[('ride-end',self.radio_ride.button,(width-14,0,14,3))]
            if self.glider:tools.append(('ride-view','View (0)',(width-14,3,14,3)))
            return tools
        if getattr(self,'scout',None):return self.scout.tools(width,height)
        if getattr(self,"street",None) and self.street.partner:return self.street.tools(width,height)
        sail_buttons=[]
        for index,(key,end) in enumerate(self.dock_services()):
            sailing=ferries.SERVICES[key]
            label=('Fast' if sailing.fast else 'Ferry')+' to '+ferries.PORTS[sailing.ports[1-end]].removesuffix(' Fast Ferry Dock')
            sail_buttons.append((f'board:{key}:{end}',label,(0,3+3*index,min(width,28),3)))
        if self.vehicle_slip:
            sail_buttons=[] if self.vehicle_slip.unloading else [('sail-now','Board now',(0,4,13,3))]
        if self.road:
            if self.road.kind in ('bicycle','scooter'):return sail_buttons
            if self.road.at_shop():
                options=(*self.career.service_options(self.road),('leave-shop','Done'))
            else:options=(('leave-shop','Cancel shop'),) if self.road.shop_target else (('shop','Auto shop'),)
            options = (('navigate','Navigate'), *options)
            if self.road.fuel_use:
                from pnw.fuel import at_pump
                if at_pump(self):options+=(('refuel','Refuel'),)
            buttons=[(action,label,(width-15,3*i,15,3)) for i,(action,label) in enumerate(options)]
            if self.road.has_car_camera:
                buttons.append(('horn','Horn',(width-15,height-4,15,3)))
            if self.road.has_cabin and not self.road.overhead:
                buttons.append(('mirror','Front' if self.road.rear_view else '',
                                (round(width*.45),0,round(width*.21),max(3,round(height*.125)))))
            if self.road.actor_kind==62:
                loaded=self.winch and self.winch.truck is self.road and self.winch.load
                label=('Stop winch' if self.winch.reeling else 'Reel in') if loaded else 'Hook vehicle'
                buttons.extend((('winch',label,(width-16,height-10,16,3)),('unhook','Release hook',(width-16,height-7,16,3))))
            if self.road.actor_kind==9:
                buttons.extend((('siren','Siren',(width-15,height-10,15,3)),
                                ('stop-car','Stop / release',(width-15,height-7,15,3))))
            return sail_buttons+buttons
        if self.outing=='hangar':
            kind=self.hangar_bay()
            return [(kind,'Board '+BAYS[kind][1],(1,height-4,19,3))] if kind else []
        if self.outing in ferries.SERVICES and self.cabin_walk:
            walk=self.cabin_walk
            if walk.standing_spot or walk.nearby_seat():
                return [('ferry-seat','Stand up' if walk.standing_spot else 'Sit down',(width-14,height-4,14,3))]
        if self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()):return []
        if self.glider:
            controls=self.glider.controls(width,height)
            if not self.glider.menu and self.can_drop():
                controls.extend([('Skis','Drop skis',(0,height-9,13,3)),
                                 ('Snowboard','Drop board',(0,height-5,13,3))])
            return controls
        if self.bike:return [('dismount','Dismount',(0,0,11,3)),
                            ('ground-view','View (0)',(width-12,height-4,12,3)),
                            ('pedal','Brake' if self.bike.pedaling else 'Pedal',(width//2-6,height-4,12,4))]
        if self.ski:return self.ski.controls(width,height)
        if self.climb:return self.climb.controls(width,height)
        buttons=sail_buttons+river_tools(width,height,self.lens,self.binoculars,self.zoom,self.regional)
        if self.winter_gear and self.winter_gear.kind!='Snowshoes':
            if self.winter_gear.kind in ('Skis','Snowboard'):
                buttons.append(('hop','Jump',(0,height-9,10,3)))
            buttons.append(('snow-brake','Glide' if self.winter_gear.braked else 'Brake',(0,height-5,10,3)))
        elif self.on_city_foot():buttons.append(('jump','Jump',(width-12,height-13,12,3)))
        buttons.append(('run','Walk' if self.run_toggle else 'Run',(width-12,height-10,12,3)))
        buttons.append(('ground-view','View (0)',(width-12,height-7,12,3)))
        if self.on_city_foot() and not (self.lens or self.binoculars):
            if not (all_controls or self.city_tools_open):
                buttons=[b for b in buttons if b[0] not in ('book','binoculars','ground-view','jump')]
            if all_controls or self.city_tools_open:buttons.append(('pause','Pause',(width-13,5,13,2)))
            buttons.append(('city-tools','Close tools' if self.city_tools_open else 'Tools',(width-13,0,13,2)))
            if self.city_tools_open and self.newspaper:buttons.append(('paper','Local paper',(1,3,14,3)))
            room=self.shopping_room()
            if room and not (self.city_tools_open or all_controls):
                from pnw.shop_goods import focus
                from pnw.domestic import CAPACITY
                product=focus(room,self.camera)
                h=self.career.household
                if product:
                    buttons.append(('take-item',f'G · Take {product[0]} ${product[1]}',(width-26,2,26,3)))
                if h.basket and h.store==(room.x,room.z,room.kind):
                    label=f'{h.carrier} {len(h.basket)}/{CAPACITY[h.carrier]} · ${h.total()}'
                    buttons.append(('review-cart',label,(width-20,5,20,3)))
        if self.winch_truck():
            current=self.winch
            label='Attach hook' if current and current.carrying else ('Stop winch' if current.reeling else 'Reel in') if current and current.load else 'Take hook'
            buttons.append(('winch',label,(1,height-7,14,3)))
            if current and (current.load or current.carrying):buttons.append(('unhook','Release hook',(1,height-4,14,3)))
        if self.near_bike():buttons.append(('remount','Mount bike',(1,height-4,14,3)))
        if self.outing in market_visit.FLOORS:
            level=int(self.outing[-1])
            if self.camera and self.camera[1]<2:
                label='Up to Market' if level==5 else f'Up to level {level+1}'
                buttons.append(('stairs-up',label,(1,height-4,15,3)))
                if level>3:buttons.append(('stairs-down',f'Down to level {level-1}',(width-18,height-4,17,3)))
            return buttons
        if self.on_city_foot() and self.camera:
            from pnw.timetables import next_train,clock
            service=next_train(*self.camera[:2])
            if service:
                departure,key,_,_=service
                buttons.append(('board-train',f'{key.title()} {clock(departure)}',(1,height-10,19,3)))
        if self.outing in market_visit.STREETS and self.camera:
            from pnw.seattle_places import places
            if not (self.lens or self.binoculars):
                from pnw.pike_market import offset
                from pnw.seattle_places import arcade_origin
                if math.dist(self.camera[:2],offset(arcade_origin(),-8,5.5))<7:
                    buttons.append(('stairs-market','DownUnder stairs',(1,height-4,18,3)))
                if math.dist(self.camera[:2],market_visit.site('golf'))<85:
                    if not self.golf or self.golf.finished:
                        buttons.append(('start-golf','Tee off',(1,height-4,12,3)))
                    elif self.golf.flight is None and math.dist(self.camera[:2],self.golf.ball)<12:
                        buttons.extend((('golf-club','Wedge' if not self.golf.club else 'Putter',(1,height-7,12,3)),
                                        ('golf-swing','Backswing' if self.golf.charge is None else 'Strike',(1,height-4,12,3))))
                if math.dist(self.camera[:2],market_visit.site('agua'))<35:
                    buttons.append(('agua-rental','Rent kayak',(1,height-4,14,3)))
            nx,nz=places()['Space Needle']
            near_needle=math.hypot(self.camera[0]-nx,self.camera[1]-nz)<35
        else:near_needle=False
        if self.outing=='needle' or near_needle:buttons.append(('needle_lift','Ground' if self.needle_deck else 'Visit deck',(1,height-6,13,4)))
        if not self.regional and self.camera and not (self.lens or self.binoculars):
            position=self.camera[:2]
            if math.dist(position,TROUT_POOL)<=12:
                buttons.append(('fish',self.fishing.label(self.age),(width-15,height-4,14,3)))
            nearby=[(math.dist(position,(x,z)),i,name) for i,(name,x,z) in enumerate(SUPPLIES)
                    if not self.supplies & (1<<i) and math.dist(position,(x,z))<=4.5]
            if self.fishing.state=='landed' and self.fishing.target=='brook_trout#1':
                buttons.append(('keep','Keep brook',(1,height-4,14,3)))
            elif nearby:
                _,i,name=min(nearby)
                buttons.append((f'gather{i}','Gather '+name,(1,height-4,15,3)))
            elif self.supplies==7 and not self.camp_built and math.dist(position,CAMP)<6:
                buttons.append(('build','Build camp',(1,height-4,15,3)))
        if self.binoculars and not self.regional:
            buttons.append(('berry_view','Berry view',(1,height-3,11,2)))
        if self.regional and self.lookout_site and self.camera:
            x,z=self.camera[:2]
            cx,cz,_=self.lookout_site
            if math.hypot(x-cx,z-cz)<35:
                on_deck=max(abs(x-cx),abs(z-cz))<=3.2
                buttons.append(('ground' if on_deck else 'deck','Step down' if on_deck else 'Up to deck',(1,3,12,2)))
        return buttons

    def visit_lookout(self,deck=False):
        if not self.lookout_site:return
        x,z,_=self.lookout_site
        if deck:
            px,pz=x,z-2.7
            peak=max(range(len(self.world[0].values)),key=self.world[0].values.__getitem__)
            field=self.world[0]
            tx=field.origin.x+(peak%field.nx)*field.dx
            tz=field.origin.z+(peak//field.nx)*field.dz
            yaw,pitch=math.atan2(tx-px,tz-pz),-.12
        else:
            px,pz=x+9,z-16
            yaw=math.atan2(x-px,z-pz)
            pitch=math.atan2(self.elevation(px,pz)+1.25-self.lookout_site[2]-3.,math.hypot(x-px,z-pz))
        self.trip_pose=(px,pz,yaw,pitch)
        self.destination=None
        self.cruise=self.binoculars=False
        self.zoom=1.

    def visit_meadow(self):
        if self.meadow_site:
            x,z=self.meadow_site
            self.trip_pose=(x,z,-.30,-.035)
            self.destination=None
            self.cruise=self.binoculars=self.lens=False
            self.zoom=1.

    def start_outing(self,outing,landing=None,*,autopilot=False,tow_test=False,pack=None,trip=None,rate=1.):
        self.radio_ride=None
        if self.career.circle.offer:self.career.circle.defer()
        if self.scout:self.scout.action(self,'recall')
        if self.winch:self.winch.release(self.age)
        self.winch=None
        self.upper_room=self.roof_level=self.climb_trip=None
        self.door_transition=None
        if outing=="uw":self.season=3
        self.stair_goal=None
        if outing in ('olympic-drive','mountain-drive','oyster-saloon'):
            from pnw.scenic_highways import connection
            if not connection():
                self.travel_error='Install the drive pack with make scenic-highways'
                return
        self.train_trip=None
        self.stair_landing=landing
        self.vehicle_slip=None
        self.ferry_vehicle=self.arriving_vehicle=None
        self.boarding_time=0.
        self.pending_outing=outing
        self.pending_tow_test=tow_test
        self.travel_error=''
        separate_worlds=('hoh','scuba','terrain-pack',*town_walk.TOWNS,*market_visit.FLOORS)
        if (not trip and not autopilot and self.world and self.outing
                and self.outing not in separate_worlds and outing not in separate_worlds
                and not town_walk.local_visit(self.outing) and not town_walk.local_visit(outing)):
            self.travel_job=Future()
            self.travel_job.set_result((self.world,self.traffic_bridges,self.street_walls,None,None))
            return
        if outing=='transit-stop' and self.trail_exit and not self.regional:
            self.travel_job,self.trail_exit=self.trail_exit,None
            return
        self.travel_pool=ThreadPoolExecutor(max_workers=1)
        self.travel_job=self.travel_pool.submit(prepare_outing,outing,self.ground_source,autopilot,pack,trip,rate)

    def start_region(self,lookout_arrival=False,meadow_arrival=False):
        self.radio_ride=None
        if self.career.circle.offer:self.career.circle.defer()
        self.pending_outing=self.pending_sport=None
        self.meadow_arrival=meadow_arrival
        self.lookout_arrival=lookout_arrival
        self.travel_error=''
        self.travel_pool=ThreadPoolExecutor(max_workers=1)
        from pnw.river_scene_cache import summit_world
        self.travel_job=self.travel_pool.submit(trail_world,summit_world)

    def check_trail_edge(self,owner):
        if self.party or self.notebook or self.travel_job or self.travel_error or not self.camera:return
        edge=max(abs(owner.x),abs(owner.z))
        if edge>=1016:
            self.regional_trails((owner.x,owner.z,owner.yaw,owner.pitch))
            self.notebook=ExploreMenu(self)
        elif edge>=916 and self.trail_exit is None:
            self.trail_exit=self.submit_asset(prepare_outing,'transit-stop',self.ground_source)
        elif edge<800 and self.trail_exit:
            self.trail_exit.cancel()
            self.trail_exit=None

    def regional_trails(self,at=None):
        from pnw.valley_link import pose
        here=(0.,0.,0.,.04) if self.regional or not self.camera else self.camera
        self.start_outing('transit-stop',pose(*(at or here)))

    def return_to_valley(self):
        if self.camera and self.on_city_foot():
            from pnw.valley_link import pose
            landing=pose(*self.camera,inverse=True)
            if max(map(abs,landing[:2]))<=1024:self.valley_pose=landing
        if self.valley_pose:
            x,z,yaw,pitch=self.valley_pose
            # Step back inside the transfer band on re-entry.
            self.valley_pose=(min(1012,max(-1012,x)),min(1012,max(-1012,z)),yaw,pitch)
        self.release()
        self.regional=False
        self.outing=None
        self.lookout_site=self.trip_pose=None
        self.notebook=None
        self.pixel_dirty=True

    def reset_hike(self):
        if self.travel_pool:self.travel_pool.shutdown(wait=False,cancel_futures=True)
        self.travel_pool=self.travel_job=None
        self.regional=False
        self.outing=self.pending_outing=None
        self.map_position=self.valley_pose=self.notebook=None

    def close(self):
        self.reset_hike()
        self.leave_party()
        self.release()
        self.closed=True

    def advance_driver(self,owner,dt):
        road=self.road
        old=(road.x,road.z)
        covered=road.bridge_roads and road.bridge_roads.is_tunnel(road.bridge_roads.deck)
        spans=road.bridge_roads.regional_spans.get(road.bridge_roads.deck) if self.weather==6 and road.bridge_roads else None
        exposed=bool(spans and spans[0][1] not in ('cut','tunnel','footway'))
        road.road_condition(self.weather,self.season==2,covered,exposed,dt)
        if road.patrol and road.pursuit in ('responding','following','Traffic stop'):
            from pnw.street_games import obstructed
            gap=math.dist(road.patrol,old)
            walls=tuple(w for w in self.wall_layers if w)
            road.can_see_driver=(gap<=(48 if road.pursuit=='responding' else 160)
                                 and not obstructed(old,road.patrol,gap,self.walk_height,walls))
            if not road.shop_target or math.dist(old,road.shop_target[1])>35:road.seen_at_shop=False
            elif road.can_see_driver:road.seen_at_shop=True
        previous_damage=road.damage
        entering=self.door_transition and self.door_transition[3] and self.age-self.door_transition[0]<.85
        patrol_before=road.patrol
        walls=[wall for wall in self.wall_layers if wall]
        # Only infer a loose verge next to known pavement. Missing map cells
        # and bridges must never turn a motorway into a gravel road.
        road.loose=False
        if road.has_cabin and not road.autopilot and (not road.bridge_roads or road.bridge_roads.deck in (None,-1)):
            cell=(math.floor(road.x/32),math.floor(road.z/32))
            if any(cell in wall.pavement for wall in walls):
                road.loose=not any(wall.top_surface(wall.pavement,*old)>-math.inf for wall in walls)
        traffic_speed=math.inf
        if road.autopilot:
            load=self.winch.load if self.winch and self.winch.truck is road else None
            parked=(b for car,b in self.service_bodies(*old,max(65.,road.speed**2/5.+15.))
                    if load is None or car is not load)
            traffic_speed=self.traffic.driving_speed_limit(road,self.walk_height(*old),parked,load,walls,self.walk_height,
                                                            self.foot_contacts.people.values())
        sticks=(0.,0.) if self.radio_ride else self.pad_sticks
        owner.x,owner.z,owner.yaw,owner.pitch=road.advance(0. if entering else dt,sticks,traffic_speed)
        if (road.actor_kind==62 and -2.<=road.speed<-.05 and self.age>=self.hook_retry
                and not (self.winch and self.winch.load)):
            self.hook_retry=self.age+.25
            if self.winch_action(automatic=True) and road.autopilot and self.winch.load is road.autopilot.pickup:
                road.autopilot.pickup=None
        if not road.assist:
            stationary=[]
            movable=[]
            responders=[]
            reach=BODY_SIZE.get(road.actor_kind,(2.2,))[0]+abs(road.speed)*dt+3.
            unit=road.patrol_body(patrol_before,dt,self.terrain_height,reach)
            if unit:responders.append((None,unit))
            for parked,body in self.service_bodies(*old,reach):
                if body is self.traffic.control.cruiser:
                    responders.append((None,body))
                    continue
                if (parked and not getattr(parked,'tow_job',None)
                        and not (self.winch and self.winch.load is parked)):
                    movable.append((parked,body))
                else:stationary.append(body)
            self.traffic.strike(road,old,self.walk_height(*old),self.vehicle_damage and not self.god_mode,stationary,movable,responders)
            if unit and getattr(unit,'displaced',False):
                road.patrol_motion=unit
                road.patrol=(unit.x,unit.z)
            if self.traffic.impact>.65:road.alert_patrol(incident=True)
            owner.x,owner.z=road.x,road.z
        if self.foot_contacts.people:
            road.strike_walkers(old,self.walk_height(*old),tuple(self.foot_contacts.people.values()),self.pedestrian_hit)
            owner.x,owner.z=road.x,road.z
        from pnw.vehicle_impact import strike_scenery
        # The terminal apron is a raised drivable surface. Its mapped
        # quay walls lie below vehicles already on the loading bridge.
        slip=self.vehicle_slip or road.trip_slip
        on_slip=slip and slip.floor(road.x,road.z) is not None
        if walls and not road.assist and not on_slip:
            hit=strike_scenery(road,old,self.walk_height,walls)
            if hit and self.vehicle_damage and not self.god_mode and getattr(road.bridge_roads,'deck',None) in (None,-1):
                from pnw.world_edits import impact
                impact(self,hit)
            owner.x,owner.z=road.x,road.z
        if self.god_mode or not self.vehicle_damage:road.damage=previous_damage
        field=self.world[0]
        if self.road.bridge_roads is None:
            from pnw.seattle_places import BridgeRoads
            from copy import copy
            self.road.bridge_roads=copy(self.traffic_bridges) if self.traffic_bridges else BridgeRoads(lambda x,z:surface(field,x,z),self.terrain_height)
            self.road.bridge_roads.allow_paths=self.road.kind in ('bicycle','scooter')
        from pnw.inland_water import shore_stop
        deck=road.bridge_roads
        pilot=road.autopilot
        preferred=pilot.mapped_deck(deck) if pilot else None
        def supported(u,v):
            if slip and slip.floor(u,v) is not None:return True
            bed=self.terrain_height(u,v)
            if deck.reachable_deck(u,v,bed,preferred) is not None:return True
            # The 32 m shoreline mask can overlap mapped quay roads and bridge approaches.
            from pnw.carriageways import contains
            from pnw.regional_scenery import database_path
            return contains(u,v,database_path().resolve())
        shore=shore_stop(old,(owner.x,owner.z),supported)
        if shore is not None:
            road.x,road.z=owner.x,owner.z=shore
            road.speed=road.slip=road.spin=0.
            road.cruise=False
        if on_slip:
            # The slip floor already supplies the car's height and support.
            # An overlapping approach deck must release it at the apron.
            deck.deck=None
            deck.last_height=slip.floor(road.x,road.z)
            deck.last_position=road.x,road.z
        elif not deck.move_supported(owner.x,owner.z,self.terrain_height(owner.x,owner.z),1.,preferred):
            road.x,road.z=owner.x,owner.z=old
            road.speed=road.slip=road.spin=0.
            road.cruise=False
        axle=BODY_SIZE.get(road.actor_kind,(2.2,1.45))[0]*.71
        sn,cs=math.sin(road.heading),math.cos(road.heading)
        front=road.bridge_roads.joint_offset(road.x+axle*sn,road.z+axle*cs)
        rear=road.bridge_roads.joint_offset(road.x-axle*sn,road.z-axle*cs)
        target=(front-rear)/(2*axle)+.003*road.acceleration
        # Exact critically damped spring, stable across long mobile frames.
        spring=15. if road.actor_kind==10 else 9. if road.actor_kind in (5,11,12,62) else 13.
        decay=math.exp(-spring*dt)
        delta=road.suspension-target
        rate=road.suspension_rate+spring*delta
        road.suspension=target+(delta+rate*dt)*decay
        road.suspension_rate=(road.suspension_rate-spring*rate*dt)*decay
        owner.pitch-=road.suspension

    def traffic_sampler(self,terrain):
        # The previous tick's final lane pose is this tick's first sample.
        # Keep exact positions and deck IDs, and expire with either survey.
        bridges=self.traffic_bridges
        heights=getattr(terrain,'height',terrain)
        if self.lane_sample is None or heights is not self.lane_surface or bridges is not self.lane_bridges:
            self.lane_surface,self.lane_bridges=heights,bridges
            self.lane_sample=lru_cache(maxsize=512)(
                lambda u,v,heading,deck=None:bridges.lane_height(u,v,heading,None,deck,survey=terrain))
        return self.lane_sample

    def step_traffic(self,x,z,yaw,age,radius,terrain,altitude,deep,viewer_deck):
        poses=[]
        vehicle_decks={}
        wheel_owners={}
        crossing_walkers=[]
        lane_height=self.traffic_sampler(terrain)
        bridges=self.traffic_bridges
        from pnw.vehicle_impact import Body
        # Traffic and pavement must use the same loaded survey snapshot.
        stationary=list(self.foot_contacts.people.values())
        from pnw.road_recovery import blocking_lane,clear_lane,recover_parked
        walls=[w for w in self.wall_layers if w]
        elapsed=traffic_step(age,self.traffic.last,self.road)
        pedestrian=Body(x,z,yaw,0,0,0,75,.32,.32,elevation=self.walk_height(x,z)) if self.on_city_foot() else None
        player=self.road
        observer=(Body(x,z,player.heading,0,0,0,1500,BODY_SIZE.get(player.actor_kind,(2.2,1.45))[0],
                       .95,elevation=self.walk_height(x,z)) if player else pedestrian)
        patrol=self.road or self.patrol_owner
        if patrol and patrol.patrol and math.dist(patrol.patrol,(x,z))<radius:
            px,pz=patrol.patrol
            stationary.append(Body(px,pz,patrol.patrol_heading,0,0,0,1800,2.3,.98,elevation=terrain(px,pz)))
        local_parked=[]
        for parked in self.parked_cars:
            if math.hypot(parked.x-x,parked.z-z)>radius:continue
            if deep and getattr(parked.bridge_roads,'deck',None)!=viewer_deck:continue
            body=self.parked_body(parked)
            local_parked.append((parked,body))
            stationary.append(body)
        for parked,body in local_parked:
            if player and player.autopilot and parked is player.autopilot.pickup:continue
            if self.winch and (parked is self.winch.load or parked is self.winch.truck and
                               (self.winch.load or self.winch.carrying)):continue
            if getattr(parked,'service',0) and any(j.truck is parked and not j.finished for j in self.municipal.values()):continue
            if not hasattr(parked,'parked_at') or getattr(parked,'recovered',False):continue
            job=getattr(parked,'recovery',None)
            dispatch=parked.disabled or getattr(parked,'needs_tow',False) or getattr(parked,'tow_job',None)
            if not dispatch and not job:
                if not blocking_lane(parked,body,self.traffic,age,lane_height):continue
                dispatch=parked.damage>.15
            if dispatch or job and age-job[0]>20.:
                truck=recover_parked(parked,body,self.traffic,age,elapsed,lane_height,
                                     terrain,walls,stationary,observer)
                if truck and (not deep or truck.deck==viewer_deck):
                    vehicle_decks[truck.x,truck.z]=truck.deck
                    stationary.append(truck)
                    wheel_owners[62,truck.x,truck.z]=('recovery',id(parked))
                    poses.append((62,truck.x,truck.elevation+.06,truck.z,math.degrees(truck.heading),0.,2))
            else:
                attendant=clear_lane(parked,body.length,age,elapsed,terrain,self.traffic.bodies.values(),walls,elevation=body.elevation)
                if attendant:crossing_walkers.append(attendant)
                body.x,body.z,body.heading=parked.x,parked.z,parked.heading
        signals=[]
        meters=[]
        from pnw.road_signals import GREEN,RED,junction_phase,mount
        path=getattr(self.neighborhood,'scenery_path',None)
        if self.neighborhood and not deep:
            heights=getattr(terrain,'height',terrain)
            if heights is not self.signal_surface or path!=self.signal_path:
                self.signal_surface,self.signal_path=heights,path
                self.signal_mount=lru_cache(maxsize=512)(
                    lambda lx,lz,meter:mount(path,lx,lz,meter,terrain))
            for lx,lz,meter in sorted(self.neighborhood.signals,key=lambda p:math.hypot(x-p[0],z-p[1]))[:16]:
                if math.hypot(lx-x,lz-z)>230:break
                px,py,pz,bearing,reach,portal=self.signal_mount(lx,lz,meter)
                clock=age+int(lx/90)+int(lz/90)
                level=terrain(lx,lz)
                if meter:
                    lamp=GREEN if portal or clock%6<2 else RED
                    if lamp==RED:meters.append((lx,lz,bearing,'meter',level))
                else:
                    phase=junction_phase(clock)
                    signals.append((lx,lz,bearing,(*phase,abs(reach)),level))
                    lamp=phase[0]+3*phase[1]
                poses.append((64 if portal else 63 if meter else 16,px,py,pz,
                              math.degrees(bearing),float(lamp),reach))
        if altitude<80 and not deep:
            from pnw.crosswalks import nearby_crossings,pedestrian_trip
            stops=[]
            for crossing in nearby_crossings(x,z):
                u,v=crossing[:2]
                if self.traffic_bridges.on_passage_roadway(u,terrain(u,v),v,terrain):continue
                walker,stop=pedestrian_trip(crossing,age,signals,terrain,crossing_walkers,self.weather in (2,5))
                if walker:crossing_walkers.append(walker)
                if stop:
                    stops.append(stop)
                    # Cover outer lanes on a wide street while the walker
                    # clears them, including after the car signal changes.
                    if walker:stops.append((walker[1],walker[3],stop[2],None,stop[4]))
            signals.extend(stops)
        signals.extend(meters)
        if (self.faults or self.crew_runs) and not deep and altitude<80:
            from pnw.line_crew import advance
            advance(self,age,elapsed,terrain,walls,stationary,observer,signals)
        if altitude<35 and (player or pedestrian) and self.neighborhood:
            self.post.update(self,x,z,age)
            if deep:municipal.advance(self,x,z,age,elapsed,terrain,walls,stationary,observer,signals,indoors=True)
        if not deep and altitude<35 and (player or pedestrian):
            from pnw import district_drives,city_shifts
            municipal.advance(self,x,z,age,elapsed,terrain,walls,stationary,observer,signals)
            district_drives.prepare(self,x,z)
            local_drives.advance(self,x,z,age,elapsed,terrain,walls,stationary,observer,signals)
            city_shifts.advance(self,x,z,age,terrain,walls,stationary,observer)
        if self.dispatch and self.traffic.curb:
            self.traffic.curb.begin(self.dispatch.work,age)
        cars=self.traffic.update(x,z,age,radius,self.road,lane_height,stationary,pedestrian,signals,observer.elevation if player else None,
                                 (12.,17.5,2.,(12.+age/30.)%24.)[self.time_mode],self.traffic_bridges,walls,scenery_path=path)
        return cars,lane_height,poses,vehicle_decks,wheel_owners,crossing_walkers

    def advance_parked(self,dt):
        for car in self.parked_cars:
            motion=car.parked_motion
            if motion is None:continue
            if (self.winch and self.winch.load is car) or getattr(car,'tow_job',None):
                car.parked_motion=None
                continue
            from pnw.vehicle_impact import walk_past_obstacles
            motion.coast(dt)
            walls=[wall for wall in self.wall_layers if wall]
            x,z=walk_past_obstacles((car.x,car.z),(motion.x,motion.z),lambda u,v:motion.elevation,walls)
            car.x,car.z,car.heading=x,z,motion.heading
            if math.hypot(motion.vx,motion.vz)<.1 or math.hypot(x-motion.x,z-motion.z)>.001:
                car.parked_motion=None
        if self.winch:self.winch.advance(self,dt)

    def advance_ferry(self,owner,seconds):
        road=self.road
        crossing=road.crossing
        dt=min(seconds,crossing.duration-crossing.elapsed)
        owner.x,owner.z,owner.yaw,owner.pitch=crossing.advance(road,dt)
        if not road.crossing:
            if crossing.last==len(road.trip.route)-1:
                road.autopilot=None
                self.photo_hint='Arrived · '+road.trip.name
                self.hint_until=self.age+4.
            elif crossing.last in road.trip.slips:
                road.trip_slip=road.trip.loading_bridge(crossing.last,self.terrain_height)
        return dt

    def advance_trip(self,owner,elapsed,start_age):
        # Advance the whole driving simulation before presenting one frame.
        # Bound work after a hitch and keep every collision sweep short.
        road=self.road
        # Allow 30x even at ten frames per second. Extra fast-forward work
        # yields to input and rendering when the simulation is expensive.
        clock=(road.autopilot,road.simulation_rate)
        owed=0.
        if self.trip_backlog and self.trip_backlog[0]==clock and elapsed>0.:
            owed=self.trip_backlog[1]
        requested=min(MAX_TRIP_FRAME_SECONDS,elapsed*road.simulation_rate)
        # A parked car is carried by the ship. Do not spend the road physics
        # budget checking the sea floor or sweeping traffic across open water.
        if road.crossing:
            self.trip_backlog=None
            return self.advance_ferry(owner,requested)
        if road.simulation_rate>1. and self.neighborhood:
            rate=self.neighborhood.street_rate(road.x,road.z,road.simulation_rate,road.speed)
            if rate<road.simulation_rate:
                requested=min(requested,elapsed*rate)
                owed=0.
        # Repay a hitch one collision step at a time as spare capacity returns.
        duration=min(MAX_TRIP_FRAME_SECONDS,requested+min(owed,requested,TRIP_COLLISION_STEP))
        # Under load yield accelerated playback to rendering and input
        # sooner. Keep the same substeps, queue, and real-time catch-up.
        minimum_steps=2 if road.simulation_rate>1. else 8
        deadline=time.monotonic()+.03
        steps=max(1,math.ceil(duration/TRIP_COLLISION_STEP))
        dt=duration/steps
        previous_age=self.age
        driven=0.
        for step in range(steps):
            if step>=minimum_steps and time.monotonic()>=deadline:break
            driven+=dt
            self.age=start_age+driven
            x,z=road.x,road.z
            if road.trip and road.trip.crossings and road.autopilot.route is road.trip.route:
                leg=road.autopilot.leg
                if leg not in road.trip.slips:
                    road.trip_slip=None
                elif not road.trip_slip or road.trip_slip.shore!=road.trip.slips[leg][0]:
                    road.trip_slip=road.trip.loading_bridge(leg,self.terrain_height)
                if leg in road.trip.crossings:
                    from pnw.planned_trip import CarFerry
                    road.crossing=CarFerry(road.trip,leg)
                    self.trip_traffic=None
                    driven+=self.advance_ferry(owner,dt)-dt
                    break
            deck=getattr(road.bridge_roads,'deck',None)
            bridges=self.traffic_bridges
            if bridges:
                from pnw.regional_scenery import BORE_PORTAL_RANGE
                deep=bridges.is_tunnel(deck) and bridges.end_distance(deck,x,z)>=BORE_PORTAL_RANGE/2
                frame=self.step_traffic(x,z,road.heading,self.age,400.,self.elevation,0.,deep,deck)
                self.trip_traffic=frame
            pilot=road.autopilot
            self.advance_driver(owner,dt)
            self.advance_parked(dt)
            if road.autopilot is None:
                if road.trip and pilot and pilot.route is road.trip.route and pilot.arrived and not road.disabled:
                    self.photo_hint='Arrived · '+road.trip.name
                else:self.photo_hint='Autopilot disengaged'
                self.hint_until=self.age+4.
                break
        remaining=min(MAX_TRIP_FRAME_SECONDS,owed+requested-driven)
        self.trip_backlog=(clock,remaining) if remaining>1e-9 and road.autopilot is clock[0] else None
        self.age=previous_age
        return driven

    def poll(self,owner):
        arrived=False
        if self.travel_job and self.travel_job.done() and not (self.radio_ride and self.radio_ride.waiting()):
            try:
                prepared=self.travel_job.result()
                if self.pending_outing:world,bridges,walls,first_drive,departure=prepared
                else:world=prepared
            except Exception as error:
                self.travel_error=str(error)
                if self.radio_ride:
                    self.radio_ride=None
                    self.photo_hint='Pickup failed · retry in field radio'
                    self.hint_until=self.age+6.
                if self.world is None:self.error=self.travel_error
            else:
                if not self.regional:self.valley_pose=(owner.x,owner.z,owner.yaw,owner.pitch)
                if self.world is world:
                    self.bike=self.glider=self.climb=self.destination=None
                    self.stop_ski()
                else:self.release()
                self.photo_hint=''
                self.world=world
                from pnw.river_camp import HOH_PERCH
                self.perch=HOH_PERCH if self.pending_outing=='hoh' else None
                if self.pending_outing:
                    self.traffic_bridges,self.street_walls=bridges,walls
                    if first_drive:
                        from pnw.regional_scenery import Neighborhood
                        self.neighborhood=Neighborhood(first_drive,source=getattr(world[0],'scenery_path',None))
                    if bridges:bridges.live_height=self.terrain_height
                    if walls:walls.height_offset=self.baked_offset
                arrived=True
                self.winter_gear=None
                self.walk_bridges=None
                self.regional=True
                self.lens=self.binoculars=False
                self.zoom=1.
                self.review_key=self.notebook=None
                owner.cancel_keys()
                self.needle_deck=False
                from pnw.outings import StreetRide,is_road_ride
                terminal=ferries.STARTS.get(self.pending_outing)
                kind=terminal[0] if terminal else self.pending_outing
                self.road=self.navigation_car=None
                self.trip_roaming=False
                if is_road_ride(kind):
                    if departure:self.road,self.flight_horizon=departure
                    else:self.road=StreetRide(kind)
                    if not self.radio_ride:self.career.restore(self.road)
                    self.trip_roaming=self.road.trip is not None
                    if self.road.bridge_roads:
                        if self.road.trip and self.flight_horizon:
                            self._elevation=self.flight_horizon.departure_surface(world[0])
                        self.road.bridge_roads.live_height=self.terrain_height
                    if getattr(self,'pending_tow_test',False):
                        from pnw.road_recovery import stage_test_car
                        self.road.actor_kind=62
                        self.road.paint=2
                        self.road.overhead=True
                        target=stage_test_car(self.road,bridges,self.age)
                        self.parked_cars.append(target)
                        self.road.autopilot.pickup=target
                        self.pending_tow_test=False
                self.outing=('tacoma' if self.pending_outing.startswith('tacoma-') else 'market') if self.road else self.pending_outing
                self.lookout_site=self.meadow_site=None
                self.flower_sites=[]
                self.trip_pose=self.map_position=None
                self.cruise=self.trail.guiding=self.lens=self.binoculars=False
                if self.outing:
                    from pnw.outings import ride_pose
                    owner.x=owner.z=owner.yaw=0.
                    owner.pitch=-.08
                    if self.outing=='terrain-pack' and world[0].track:
                        first,second=world[0].track[:2]
                        owner.x,owner.z=first
                        owner.yaw=math.atan2(second[0]-first[0],second[1]-first[1])
                    self.ride_time=getattr(self,'boarding_time',0.) if self.outing in ferries.SERVICES else 0.
                    if self.train_trip and self.outing in rail.RIDES.values():
                        from pnw.timetables import scheduled_ride_time
                        self.ride_time=scheduled_ride_time(rail.routes()[self.outing][2],*self.train_trip)
                    self.boarding_time=0.
                    if self.outing!='terrain-pack' and self.outing not in market_visit.FLOORS:
                        from pnw.market_life import Delivery,FishCounter
                        self.shop_target=None
                        self.delivery=Delivery()
                        self.fish_counter=FishCounter()
                    if self.outing=='agua-kayak':self.outing='kayak'
                    if self.outing=='hospital-helicopter':
                        self.outing='helicopter'
                    if self.outing in AIRCRAFT or self.outing in ('canoe','kayak','boat','helicopter',*coastal_sites.CRAFT):
                        if departure:self.glider,self.flight_horizon=departure
                        else:self.glider=regional_vehicle(self.outing,self.elevation)
                        if self.outing=='helicopter':self.parked_helicopter=None
                        if self.pending_outing=='agua-kayak':
                            from pnw.terrain import location
                            self.glider.x,self.glider.z=location('sound',47.651298,-122.314344)
                            self.glider.inland=True
                            self.glider.heading=math.pi/2
                            self.glider.altitude=self.terrain_height(self.glider.x,self.glider.z)-.52
                        if self.pending_outing=='hospital-helicopter':
                            pad=next(site for site in coastal_sites.sites() if site[1]=='Mary Bridge Heliport')
                            self.glider.coastal_target=pad
                            self.glider.x,self.glider.z=pad[2:4]
                            self.glider.altitude=self.terrain_height(*pad[2:4])+65.
                            self.glider.clearance=65.
                            self.glider.external=True
                    elif self.outing=='hangar':
                        owner.x,owner.z=HANGAR[0],HANGAR[1]-45
                        owner.pitch=-.055
                        self.photo_hint="Walk up to a plane to board"
                        self.hint_until=self.age+6.
                    elif self.outing in AIR_SPORTS:self.glider=start_sport(self.outing,self.elevation)
                    elif self.outing in ('market','fishshop'):
                        from pnw.seattle_places import arcade_origin
                        from pnw.pike_market import arrival,offset,HEADING
                        owner.x,owner.z,owner.yaw,owner.pitch=arrival(arcade_origin())
                        if self.outing=='fishshop':
                            owner.x,owner.z=offset(arcade_origin(),2.78,.5)
                            owner.yaw,owner.pitch=HEADING,.06
                    elif self.outing in market_visit.DESTINATIONS.values():
                        owner.x,owner.z,owner.yaw,owner.pitch=market_visit.arrival(self.outing, getattr(world[0],'scenery_path',None))
                    elif self.outing=='needle':
                        from pnw.seattle_places import places
                        nx,nz=places()['Space Needle']
                        owner.x,owner.z=nx,nz-215.
                        owner.yaw,owner.pitch=0.,-.38
                    elif self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()):
                        hull=ride_pose(self.outing,self.ride_time)
                        owner.x,owner.z,owner.yaw,owner.pitch,_=hull
                        if self.outing in ferries.SERVICES:
                            sailing=ferries.SERVICES[self.outing]
                            owner.x,owner.z=sailing.deck_position((0.,0.,0.),hull,(-1.5,-11.))
                            self.cabin_walk=None if sailing.fast else ferries.CabinWalk()
                            owner.yaw+=.35
                    if self.outing in BAYS and self.stair_landing:
                        self.glider.board(self.stair_landing)
                        self.stair_landing=None
                    if getattr(self,'stair_landing',None):
                        owner.x,owner.z,owner.yaw,owner.pitch=self.stair_landing
                        self.stair_landing=None
                    if terminal:
                        sailing=ferries.SERVICES[terminal[1]]
                        owner.x,owner.z,_,_=sailing.road_exit(0)
                        dx,dz=sailing.path[0][0]-owner.x,sailing.path[0][1]-owner.z
                        self.road.x,self.road.z=owner.x,owner.z
                        self.road.heading=self.road.chase_heading=owner.yaw=math.atan2(dx,dz)
                        self.road.assist=False
                    if self.arriving_vehicle:
                        self.road=self.arriving_vehicle
                        self.arriving_vehicle=None
                        self.road.x,self.road.z,self.road.heading=owner.x,owner.z,owner.yaw
                        self.road.chase_heading=owner.yaw
                        self.road.bridge_roads=None
                        if self.road.assist:
                            # Resume manual driving on the new shore. Its previous
                            # guided delivery route runs on the other side.
                            self.road.assist=False
                else:
                    owner.x,owner.z=summit_start(world[0])
                    owner.yaw,owner.pitch=0.,-.38
                    self.meadow_site=lookout.location(world[0],paradise.LATITUDE,paradise.LONGITUDE)
                    self.flower_sites=[]
                    if self.meadow_site:
                        mx,mz=self.meadow_site
                        self.flower_sites=[(key,mx+dx,mz+dz) for key,dx,dz in paradise.patches()]
                        if self.meadow_arrival:self.visit_meadow()
                    site_xz=lookout.location(world[0])
                    if site_xz:
                        self.lookout_site=(*site_xz,lookout.base_level(self.elevation,*site_xz))
                        if self.lookout_arrival:self.visit_lookout()
                    if self.pending_sport and not self.start_mountain_sport(self.pending_sport):
                        self.notebook=ExploreMenu(self)
                    self.pending_sport=None
            finally:
                if self.travel_pool:self.travel_pool.shutdown(wait=False)
                self.travel_pool=self.travel_job=None
            if self.radio_ride:self.radio_ride.board(self)
        if self.error:return
        if self.world is None:
            if self.travel_job:return
            if self.job is None:
                self.pool=ThreadPoolExecutor(max_workers=1)
                from pnw.river_scene_cache import valley_world
                self.job=self.pool.submit(trail_world,valley_world,self.quality.high,self.plant_sites)
            if not self.job.done():return
            try:self.world=self.job.result()
            except MemoryError:
                if self.quality.auto and self.quality.high:self.quality.limit_memory()
                else:self.error="Not enough memory for the river scene."
                return
            except Exception as error:self.error=str(error);return
            finally:self.pool.shutdown(wait=False);self.pool=self.job=None
            from pnw.river_camp import octopus_perch
            self.perch=octopus_perch(self.plant_sites)
        arriving=arrived or self.trip_pose is not None or self.map_position is not None
        if arriving:self.riding=self.ride_level=None
        if self.trip_pose:
            owner.x,owner.z,owner.yaw,owner.pitch=self.trip_pose
            self.trip_pose=None
            owner.cancel_keys()
        if self.regional and self.map_position:
            self.upper_room=None
            self.needle_deck=False
            owner.x,owner.z=self.map_position
            owner.pitch=-.12
            self.map_position=None
        if not self.regional and self.valley_pose:
            owner.x,owner.z,owner.yaw,owner.pitch=self.valley_pose
            self.valley_pose=None
        now=owner.clock()
        real_dt=max(0.,now-self.last_tick) if self.last_tick is not None else 0.
        dt=min(MAX_DRIVE_STEP,real_dt)
        if self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()) and not self.notebook:
            from pnw.outings import ride_pose
            previous=ride_pose(self.outing,self.ride_time)
            if self.train_trip and self.outing in rail.RIDES.values():
                from pnw.timetables import scheduled_ride_time
                stops,elapsed=self.train_trip
                self.train_trip=stops,elapsed+dt
                self.ride_time=scheduled_ride_time(rail.routes()[self.outing][2],*self.train_trip)
            else:self.ride_time+=dt
            current=ride_pose(self.outing,self.ride_time)
            if self.outing in ferries.SERVICES:
                sailing=ferries.SERVICES[self.outing]
                owner.x,owner.z=sailing.deck_position(previous,current,(owner.x,owner.z))
                if self.destination:
                    self.destination=sailing.deck_position(previous,current,self.destination)
                if self.cruise and self.cruise_heading is not None:self.cruise_heading+=current[2]-previous[2]
            else:owner.x,owner.z=current[:2]
            owner.yaw+=current[2]-previous[2]
        patrol=self.road or self.patrol_owner
        if patrol and patrol.patrol:patrol.patrol_blocked=self.patrol_blocked
        if not self.road and patrol and patrol.patrol and patrol.pursuit in ('reported','responding','following'):
            patrol.can_see_driver=False
            patrol.advance_patrol(dt)
        road=self.road
        stepped_trip=False
        self.trip_traffic=None
        if road and not self.notebook:
            manual=road.keys or any(abs(v)>.12 for v in (*road.drag,*self.pad_sticks[:2]))
            if not road.autopilot or not road.trip:road.trip_slip=None
            if self.radio_ride or road.crossing:
                road.keys.clear()
                road.drag=0.,0.
            elif manual:road.autopilot=None
            if road.autopilot and (road.trip or road.simulation_rate!=1.):
                stepped_trip=True
                if arrived:real_dt=0.
                start_age=now-owner.started-owner.paused_total+self.world_time_offset-real_dt
                # Trip physics already divides the elapsed frame into collision steps.
                dt=self.advance_trip(owner,real_dt,start_age)
                road.measure_rate(real_dt,dt)
                self.world_time_offset+=dt-real_dt
            else:self.advance_driver(owner,dt)
        if not stepped_trip:
            self.trip_backlog=None
            if not self.notebook:self.advance_parked(dt)
        if self.vehicle_slip and self.road and not self.travel_job:
            slip=self.vehicle_slip
            along,across=slip.offsets(self.road.x,self.road.z)
            if slip.unloading and (along<1 or abs(across)>14):
                self.vehicle_slip=None
            elif not slip.unloading:
                if along>slip.length+8 and abs(across)<4.4:self.board_ferry(slip.service,slip.end)
                elif math.dist(slip.shore,(self.road.x,self.road.z))>slip.length+200:self.vehicle_slip=None
        if self.bike:owner.x,owner.z,owner.yaw,owner.pitch=self.bike.advance(dt,self.walk_height)
        if self.scout:
            self.scout.advance(self,dt)
            self.pixel_dirty=True
        elif any(self.pad_sticks) and not (self.road or self.bike or self.ski or self.climb or self.glider or self.radio_ride or self.notebook or self.album):
            self.walk_with_controller(owner,dt)
        if self.radio_ride:
            if not self.notebook:self.radio_ride.advance(self,owner,dt)
        elif self.glider and self.outing=='helicopter':
            craft=self.glider
            lifting=craft.collective>0 or craft.motor and not craft.descending
            if self.riding and lifting:
                craft.speed=self.riding.speed
                self.riding=self.ride_level=None
            elif not self.riding and self.freight_decks and (craft.collective<0 or craft.descending):
                self.board_freight(craft)
        if self.glider and not self.riding and not self.radio_ride:
            args=(dt,self.walk_height,self.movement_bounds() if self.outing=='helicopter' else bounds(self.world[0]))
            if self.outing=='helicopter' or self.outing in AIRCRAFT:
                args+=([] if self.god_mode else [wall for wall in self.wall_layers if wall],)
            owner.x,owner.z,owner.yaw,owner.pitch=self.glider.advance(*args)
            if self.glider.landed:
                self.glider=None
                owner.cancel_keys()
                self.photo_hint='Back on the trail'
                self.hint_until=self.age+3
        if self.climb:
            owner.x,owner.z,owner.yaw,owner.pitch=self.climb.advance(dt,self.walk_height)
        if self.ski:
            before_landing=self.ski.landings
            owner.x,owner.z,owner.yaw,owner.pitch=self.ski.advance(dt,self.walk_height)
            if self.sound and self.ski.landings>before_landing:self.landing_sound=True
        if (self.path_steps or self.path_search) and not self.notebook:
            from pnw.field_trips import guide_step
            guide_step(self,owner.x,owner.z,owner)
        if self.destination is not None and not (self.radio_ride and self.notebook):
            self.destination=walk_to(owner,self.destination,dt,face_path=not self.trail.free_look,speed=3.2*self.pace)
            if self.destination is None and self.stair_goal:
                self.destination,self.stair_goal=self.stair_goal,None
        else:self.stair_goal=None
        if self.cruise:owner._translate(1.,0.,dt*2.5,self.cruise_heading)
        for plant,px,pz in (self.flower_sites if self.regional else self.plant_sites):
            if self.regional and not paradise.blooming(plant,self.season):continue
            if plant not in self.found_plants and (owner.x-px)**2+(owner.z-pz)**2<=2.5**2:
                from pnw.river_notebook import PLANTS,record_plant
                try:record_plant(plant)
                except OSError:continue
                self.found_plants.add(plant)
                if self.regional:
                    self.photo_hint=PLANTS[plant][0]+' in guidebook'
                    self.hint_until=self.age+2.5
        if self.perch and (not self.regional or self.outing=='hoh'):
            key='hoh' if self.regional else 'valley'
            if 'octopus-'+key not in self.found_plants:
                from pnw.river_camp import perch_tip
                px,pz=perch_tip(*self.perch)
                if math.hypot(owner.x-px,owner.z-pz)<3.5:
                    from pnw.river_notebook import record_legend
                    try:record_legend(key)
                    except OSError:pass
                    self.found_plants.add('octopus-'+key)
                    self.photo_hint='Look up · Pacific Northwest tree octopus!'
                    self.hint_until=self.age+6
        before=len(self.trail.picked)
        fed=self.trail.fed
        if not self.regional:
            self.trail.advance(owner,dt,local_pick=self.party is None)
            # Transfer at the survey boundary. Multiplayer stays in the
            # valley until all peers support the regional coordinate system.
            self.check_trail_edge(owner)
        if self.party:
            self.party.step(owner.x,owner.z)
            shared=self.party.trail
            if self.trail.picked!=shared.picked or self.trail.fed!=shared.fed:self.trail.guiding=False
            self.trail.picked=set(shared.picked)
            self.trail.fed=shared.fed
            self.hearts=self.party.hearts
        if self.trail.fed and not fed:
            if not self.party:self.hearts+=1
            self.cue=4;self.cruise=False
        elif len(self.trail.picked)>before:self.cue=len(self.trail.picked)
        self.last_tick=now
        gear=self.winter_gear
        if gear and (arriving or not self.can_equip_winter_gear()):
            self.winter_gear=None
        elif gear and self.camera and not self.notebook:
            x,z=self.camera[:2]
            origin=self.world[1]
            def gear_height(u,v):
                west,east,south,north=self.movement_bounds()
                return self.walk_height(max(west,min(east,u))+origin.x,max(south,min(north,v))+origin.z)
            before=gear.landings
            owner.x,owner.z=gear.advance((x,z),(owner.x-x,owner.z-z),owner.yaw,dt,
                                         gear_height,self.season==2 or self.weather==6 or gear_height(x,z)>=2700)
            if self.sound and gear.landings!=before:self.landing_sound=True
        west,east,south,north=self.movement_bounds()
        owner.x=max(west,min(east,owner.x));owner.z=max(south,min(north,owner.z))
        if self.outing=='needle' and self.needle_deck:
            from pnw.seattle_places import places
            nx,nz=places()['Space Needle']
            dx,dz=owner.x-nx,owner.z-nz
            radius=math.hypot(dx,dz)
            if radius<.01:dx,dz,radius=0.,1.,1.
            reach=max(18.65,min(20.9,radius))/radius
            owner.x,owner.z=nx+dx*reach,nz+dz*reach
        if self.outing in market_visit.FLOORS:
            owner.x,owner.z=market_visit.walk_inside(self.outing,owner.x,owner.z)
            target=market_visit.stair_exit(self.outing,owner.x,owner.z)
            if target and not self.travel_job:
                landing=(1. if owner.x<0 else -1.,-4.6,0.,-.03)
                if target=='market':
                    from pnw.pike_market import offset,HEADING
                    from pnw.seattle_places import arcade_origin
                    landing=(*offset(arcade_origin(),-8,1.8),HEADING+math.pi,0.)
                self.cruise=False;self.destination=None
                self.start_outing(target,landing)
        elif self.outing in market_visit.STREETS and not self.travel_job and not self.road:
            from pnw.pike_market import offset
            from pnw.seattle_places import arcade_origin
            stair=offset(arcade_origin(),-8,5.5)
            if math.hypot(owner.x-stair[0],owner.z-stair[1])<1.05:
                self.cruise=False;self.destination=None
                self.start_outing('down5',(-1.,-4.6,0.,0.))
        if self.outing in market_visit.STREETS:
            cx,cz=market_visit.site('gum')
            if abs(owner.x-cx)<2.55 and cz-16<=owner.z<=cz+15:owner.x=max(cx-2.1,min(cx+2.1,owner.x))
        if self.upper_room:
            room=self.neighborhood.room if self.neighborhood else None
            if room!=self.upper_room or room.lounge is None:
                owner.x,owner.z=self.upper_room.point(0.,-1.)
                self.upper_room=None
            else:
                self.upper_room=room
                owner.x,owner.z,self.upper_drop=room.upper_move(owner.x,owner.z,None if arriving else self.camera,self.upper_drop)
        elif self.riding:
            age=now-owner.started-owner.paused_total+self.world_time_offset
            pose=self.freight_pose(self.riding,age)
            if pose:
                owner.x,owner.z,heading,self.ride_level=pose
                if self.glider:
                    craft=self.glider
                    craft.x,craft.z,craft.heading,craft.altitude=pose
                    craft.speed=craft.side_speed=craft.clearance=0.
                    owner.yaw=heading
            else:
                # The service ended or entered an unrendered tunnel.
                self.riding=self.ride_level=None
                self.walk_bridges=None
        elif self.scout:
            owner.x,owner.z=self.scout.home
        elif self.on_city_foot():
            if self.walk_bridges is None:
                from pnw.seattle_places import BridgeRoads
                from copy import copy
                self.walk_bridges=copy(self.traffic_bridges) if self.traffic_bridges else BridgeRoads(lambda u,v:surface(self.world[0],u,v),self.terrain_height)
            self.walk_bridges.allow_paths=True
            from pnw.foot_contacts import separate
            owner.x,owner.z=separate(owner.x,owner.z,self.walk_height(owner.x,owner.z),self.foot_contacts.people.values())
            walking=self.camera and not arriving and self.roof_level is None and not self.climb_trip
            start=self.camera[:2] if walking else (owner.x,owner.z)
            reach=1.5+math.dist(start,(owner.x,owner.z))
            owner.x,owner.z=self.traffic.separate_walker(owner.x,owner.z,self.walk_height(*start),
                (b for _,b in self.service_bodies(owner.x,owner.z,reach)),start)
            if self.winch and self.winch.carrying and math.dist((owner.x,owner.z),self.winch.lift)>self.winch.reach:
                self.winch.release(self.age)
                self.photo_hint='End of cable · hook returned'
                self.hint_until=self.age+2.
            if walking:
                owner.x,owner.z=self.walk_through_doors(start,(owner.x,owner.z))
            support=self.walk_bridges
            bed=self.terrain_height(owner.x,owner.z)
            if arriving or self.roof_level is not None or self.climb_trip:
                support.sample(owner.x,owner.z,bed,update=True)
            elif not support.move_supported(owner.x,owner.z,bed,.55):
                owner.x,owner.z=support.last_position
                self.destination=None
        if self.climb_trip:
            from pnw.city_climbs import climb_position
            started,a,b,kind,peak=self.climb_trip
            duration=1.2 if kind=='Vault' else max(1.2,abs(a[2]-b[2])/2.)
            t=min(1.,max(0.,(self.age-started)/duration))
            owner.x,owner.z,self.roof_level=climb_position(a,b,kind,peak,t)
            if t>=1:
                self.climb_trip=None
                self.roof_level=b[2] if kind=='Ladder' and b[2]>a[2] else None
        elif self.roof_level is not None and (self.street_walls or self.nearby_walls) and self.camera:
            top=max(w.roof_height(owner.x,owner.z,self.roof_level+.35)
                    for w in self.wall_layers if w)
            if abs(top-self.roof_level)>.35:owner.x,owner.z=self.camera[:2]
        if self.outing in ferries.SERVICES:
            sailing=ferries.SERVICES[self.outing]
            hull=sailing.pose(self.ride_time)
            if self.cabin_walk and not sailing.fast:
                local=sailing.deck_position(hull,(0.,0.,0.),(owner.x,owner.z))
                local=self.cabin_walk.move(*local)
                owner.x,owner.z=sailing.deck_position((0.,0.,0.),hull,local)
            else:owner.x,owner.z=sailing.deck_position(hull,hull,(owner.x,owner.z))
        if self.career.fieldbook.sites and self.camera and not arriving and not (self.road or self.glider):
            a,b=self.camera[:2]
            distance=math.hypot(owner.x-a,owner.z-b)
            if .0001<distance<5 and not homestead.blocked(self,a,b):
                n=math.ceil(distance/.18)
                if any(homestead.blocked(self,a+(owner.x-a)*i/n,b+(owner.z-b)*i/n) for i in range(1,n+1)):
                    owner.x,owner.z=a,b
                    self.destination=None
                    self.path_steps=[]
        camera=(owner.x,owner.z,owner.yaw,owner.pitch)
        age=now-owner.started-owner.paused_total+self.world_time_offset
        if self.fishing.state!='idle':
            if self.regional or math.dist(camera[:2],TROUT_POOL)>12:self.fishing.state='idle'
            else:
                self.update_fishing(age)
        if self.fly_start is not None and self.fly_start is not False and age-self.fly_start>=4.5:
            self.fly_start=False
            if not (self.regional or self.notebook or self.travel_job or self.party or self.destination):
                from pnw.field_trips import WalkerMenu
                self.notebook=WalkerMenu(self)
        if stepped_trip or self.camera!=camera or age-self.age>=1/20:
            step=math.dist(camera[:2],self.camera[:2]) if self.camera else 0.
            elapsed=age-self.age
            sprinting=self.on_city_foot() and (self.run_toggle or self.shift_keys) and .01<step<4 and not arriving
            self.stamina=max(0.,min(1.,self.stamina-step/85 if sprinting and not self.wind_down else self.stamina+max(0.,elapsed)/16))
            self.wind_down=self.stamina<(.55 if self.wind_down else .01)
            if self.weather in (2,5):self.wet_walk_time+=max(0.,elapsed)
            if self.camera is None or self.road or self.glider or self.bike or step>=4. or arriving:
                self.gait=FootGait(camera[2])
            else:
                self.gait.advance(camera[0]-self.camera[0],camera[1]-self.camera[1],camera[2],elapsed,camera[3])
            if not self.notebook:
                self.career.tick(elapsed)
                if self.career.fieldbook.crew:self.career.fieldbook.crew.step(self,elapsed)
                if self.career.fieldbook.camp:self.career.fieldbook.tick(self,step,elapsed)
                if not self.regional:
                    self.reactions.update(camera,step,elapsed,self.subjects)
            self.camera=camera;self.age=age;self.pixel_dirty=True
            if self.career.journal.trip and not (self.notebook or self.travel_job or self.party):
                self.career.journal.tick(self,step,elapsed)
            if self.auto_weather:
                from pnw.weather import front
                self.weather=front(self.season,age)
            if self.regional and not self.notebook:
                from pnw.utility_calls import storm
                storm(self)
            if self.hoops and not self.notebook:self.hoops.update(self,max(0.,elapsed))
            if not self.notebook and not arriving:self.career.circle.update(self,elapsed)
            if not self.notebook and self.career.mission and elapsed>0:
                self.career.mission.update(self,min(elapsed,.5))

    @property
    def elevation(self):
        field=self.world[0]
        if self._elevation is None or self._elevation.base is not field:
            self._elevation=Elevation(field)
        return self._elevation

    def prepare_flight_elevation(self,x,z,altitude,ctx=None):
        if self.pending_relief:
            candidate,changes=self.pending_relief
            fine=changes.get(110)
            if fine and self.road:
                from pnw.stream_ground import STREET_WIDTH,FINE_WIDTH
                # A neighborhood rebuild can outlive the acceleration onto a
                # highway. Once the previous street grid is behind us, keep
                # riding the medium surface instead of briefly activating a
                # different grade that the horizon will immediately retire.
                if fine[2]==STREET_WIDTH and abs(self.road.streaming_speed)*3>=FINE_WIDTH/2:
                    old=self.elevation.tiles.get(110)
                    if not old or max(abs(x-old[0]),abs(z-old[1]))>=old[2]:
                        self.flight_horizon.resident.pop(110,None)
                        self.flight_horizon.settled=None
                        changes[110]=None
                        candidate=candidate.with_tile(110,None)
                        self.pending_relief=candidate,changes
            return candidate
        field=self.world[0]
        from pnw.terrain import FlightHorizon,FlightImagery,LANDMARKS,PATCH_STEP
        if os.environ.get('TERRAIN_LIVE_PACK') and time.monotonic()>=getattr(self,'next_pack_check',0.):
            from pnw.terrain import refresh_live_pack
            self.next_pack_check=time.monotonic()+1.
            if refresh_live_pack():
                for manager in (self.flight_imagery,self.flight_horizon):
                    if manager:manager.close()
                self.photo_transfer=None
                self.flight_imagery=self.flight_horizon=None
        if self.flight_imagery is None:self.flight_imagery=FlightImagery()
        mover=self.road or self.glider
        heading=getattr(mover,'heading',0.)
        forward=self.road.streaming_speed if self.road else getattr(mover,'speed',0.)
        side=getattr(mover,'side_speed',0.)
        velocity=(forward*math.sin(heading)+side*math.cos(heading),
                  forward*math.cos(heading)-side*math.sin(heading))
        if self.photo_transfer:return self.stage_relief(ctx,self.photo_transfer)
        patch=self.flight_imagery.update(x,z,field,self.ground_source,velocity,driving=bool(self.road))
        if self.flight_horizon is None:
            self.flight_horizon=FlightHorizon()
            self.flight_horizon.bridges=self.traffic_bridges
        long_range=self.outing in AIRCRAFT or self.outing=='helicopter'
        airborne_flight=long_range or self.outing in ('skydive','balloon')
        setting=self.horizon_range if long_range and self.ground_source=='Aerial' else 'Local'
        if self.road and self.ground_source=='Aerial':setting='Street'
        # Hills under a level orbit can cross the entry altitude every lap.
        # Keep its medium survey through that band once it is on screen.
        medium=self.elevation.tiles.get(109)
        survey_loaded=medium is not None and bool(getattr(medium[3],'offsets',None))
        agl=altitude-self.walk_height(x,z) if airborne_flight else 0.
        if airborne_flight:
            self.flight_horizon.select_flight_detail(agl,math.hypot(*velocity),getattr(mover,'roll_state',None) in GROUND_ROLL)
        low_flight=(airborne_flight and self.ground_source=='Aerial' and
                    agl<(750 if survey_loaded else 600))
        # The three landmark photos use the same 8 km squares as local imagery.
        # Suppress the duplicate only after the local replacement is on screen.
        local_landmarks=[]
        for ix,iz in LANDMARKS:
            tile=self.elevation.tiles.get(ix//2%5+5*(iz//2%5))
            if tile and tile[:3]==(ix*PATCH_STEP,iz*PATCH_STEP,PATCH_STEP):
                local_landmarks.append((ix,iz))
        self.flight_horizon.background_tiles=self.elevation.tiles
        removed,distant=self.flight_horizon.visible_updates(
            x,z,field,setting,low_flight,local_landmarks=tuple(local_landmarks),
            pilot=self.road.autopilot if self.road and not self.road.crossing else None,
            aircraft=airborne_flight,velocity=velocity,
            flight_speed=math.hypot(*velocity) if airborne_flight or self.road else 0.,
            allow_survey=self.ground_source=='Aerial' and (not airborne_flight or low_flight))
        changes=dict.fromkeys(removed)
        for tile in (patch,*distant):
            if tile is None:continue
            slot,(ix,iz),rgb,(grid,mesh)=tile
            width=self.flight_horizon.resident[slot][1] if tile is not patch else 2*PATCH_STEP
            cx,cz=ix*PATCH_STEP,iz*PATCH_STEP
            survey=getattr(field,'survey',None)
            if survey and not getattr(grid,'survey',None):
                west,east,south,north=bounds(survey)
                if cx+width/2>west and cx-width/2<east and cz+width/2>south and cz-width/2<north:
                    changes[slot]=None
                    continue
            changes[slot]=(cx,cz,width,rgb,grid,mesh)
        if not changes:return self.elevation
        from copy import copy
        from pnw.terrain import PhotoPyramid
        # Cached surveys share image bytes but each transfer owns its cursor.
        for slot,change in changes.items():
            if change and isinstance(change[3],PhotoPyramid):
                changes[slot]=(*change[:3],copy(change[3]),*change[4:])
        return self.stage_relief(ctx,changes)

    def stage_relief(self,ctx,changes):
        from pnw.terrain import PhotoPyramid
        batch=getattr(ctx.lib,'pocket_scene_photo_slices',None) if ctx else None
        upload=getattr(ctx.lib,'pocket_scene_photo_slice',None) if ctx else None
        if batch:batch.argtypes=[C.c_void_p,C.c_uint,C.c_uint,C.POINTER(PhotoSlice)]
        elif upload:upload.argtypes=[C.c_void_p]+[C.c_uint]*5+[C.c_char_p]
        # Finish a primed departure immediately so the first street snapshot
        # matches its survey. In motion all levels share one transfer budget.
        self.photo_upload_bytes=0
        limit=2*1024**2 if self.neighborhood.cell else 64*1024**2
        for slot,change in changes.items():
            if not change or not isinstance(change[3],PhotoPyramid):continue
            image=change[3]
            if not (batch or upload):
                changes[slot]=(*change[:3],image.levels[0],*change[4:])
                continue
            parts=[]
            def transfer(level,side,first,rows,data):
                if batch:parts.append(PhotoSlice(level,side,first,rows,data))
                else:ctx.check(upload(ctx.handle,slot,level,side,first,rows,data))
                self.photo_upload_bytes+=side*rows*3
            cursor=image.level,image.row
            complete=image.transfer(transfer,limit-self.photo_upload_bytes)
            if parts:
                result=batch(ctx.handle,slot,len(parts),(PhotoSlice*len(parts))(*parts))
                if result:
                    image.level,image.row=cursor
                    ctx.check(result)
            if not complete:
                self.photo_transfer=changes
                return self.elevation
        self.photo_transfer=None
        patches={slot:(change[0],change[1],change[2]/2,change[4]) if change else None
                 for slot,change in changes.items()}
        candidate=self.elevation.with_tiles(patches.items())
        self.pending_relief=candidate,changes
        return candidate

    @staticmethod
    def present_crowns(ctx,stand):
        upload=getattr(ctx.lib,'pocket_scene_crowns',None)
        groups=getattr(stand,'crowns',())
        if upload:
            from pnw.regional_scenery import crown_templates
            upload.argtypes=[C.c_void_p]+[C.c_void_p,C.c_uint,C.c_void_p,C.c_uint]*2
            args=[]
            for i,shape in enumerate(crown_templates()):
                rows=groups[i] if groups else ()
                args.extend((shape.buffer_info()[0],len(shape)//7,rows.buffer_info()[0] if rows else None,len(rows)//8))
            if upload(ctx.handle,*args)==0:return
        if groups:stand.expand_crowns()

    def present_city_tiles(self,ctx,tiles,upcoming=()):
        wanted={tile.serial:tile for tile in tiles}
        unchanged=wanted.keys()==self.city_tile_slots.keys()
        if unchanged and (not upcoming or all(t.serial in self.city_tile_buffers for t in upcoming)):return
        # Keep a short return path in spare slots. Entries contain only the GPU
        # slot and byte size, so they do not pin Python meshes or collision data.
        buffers=self.city_tile_buffers
        retained={}
        from pnw.regional_scenery import flight_cache_limits
        limits=flight_cache_limits()
        upload=getattr(ctx.lib,'pocket_scene_city_tiles_sized',None)
        capacity=limits.gpu_slots if upload else 98
        spare_bytes=limits.spare_gpu_mib*1024**2
        # Prefer the outgoing version of a district to unrelated return
        # buffers. Only GPU slots survive a handoff, never collision meshes.
        previous=getattr(self,'city_districts',{})
        districts={tile.district:key for key,tile in wanted.items() if hasattr(tile,'district')}
        pairs={previous[d]:key for d,key in districts.items() if d in previous and previous[d]!=key}
        # Reserve room before retaining cold return buffers, otherwise a
        # full cache prevents staging for the rest of the trip. Do not
        # evict a still-visible or outgoing version for a speculative one.
        def retain(keys,limit):
            nonlocal spare_bytes
            for key in keys:
                if len(retained)>=limit:break
                if key in retained or key in wanted or key not in buffers:continue
                slot,size=buffers[key]
                if size<=spare_bytes:
                    retained[key]=(slot,size)
                    spare_bytes-=size
        room=capacity-len(wanted) if wanted else 0
        retain(pairs,room)
        retain((t.serial for t in upcoming),room)
        # Several skyline districts can fit within the existing 1 MiB
        # upload budget. Reserve their slots together, keeping them hidden
        # until the corresponding street and collision snapshot is ready.
        preload={}
        if upcoming and upload:
            missing=[tile for key,tile in wanted.items() if key not in buffers]
            if len(missing)<=1:
                # Only speculative buildings wait behind a busy survey upload.
                remaining=2*1024**2-getattr(self,'photo_upload_bytes',0)
                allowance=min(1024**2,remaining)-sum(len(t)*t.itemsize for t in missing)
                for tile in upcoming:
                    if len(retained)>=room or len(preload)>=4:break
                    key=tile.serial
                    if key in buffers or key in wanted or key in preload:continue
                    size=len(tile)*tile.itemsize
                    if 0<size<=min(spare_bytes,allowance):
                        preload[key]=tile
                        spare_bytes-=size
                        allowance-=size
                        room-=1
        retain(reversed(buffers),room)
        # Restore oldest-first order before appending this frame's visible tiles.
        retained=dict(reversed(retained.items()))
        for key in wanted:
            if key in buffers:retained[key]=buffers[key]
        available=iter(sorted(set(range(capacity))-{slot for slot,_ in retained.values()}))
        updates=[]
        for key,tile in (wanted|preload).items():
            if key in retained:continue
            slot=next(available)
            updates.append((slot,tile.buffer_info()[0],len(tile)//7))
            retained[key]=(slot,len(tile)*tile.itemsize)
        if unchanged and not updates:return
        removed={slot for slot,_ in buffers.values()}-{slot for slot,_ in retained.values()}
        updates.extend((slot,None,0) for slot in sorted(removed))
        visible={key:retained[key][0] for key in wanted}
        mask=(C.c_ubyte*capacity)()
        for slot in visible.values():mask[slot]=1
        if hasattr(ctx.lib,'pocket_scene_city_fades') and districts:
            # 2/3 start complementary coverage, 4 carries an in-flight
            # dissolve through unrelated horizon uploads. A missing old
            # slot must never fade a replacement in over an empty street.
            for key in retained.keys()-visible.keys():mask[retained[key][0]]=4
            for d,key in districts.items():
                old=previous.get(d)
                if old in pairs and old in retained:
                    mask[retained[old][0]]=3
                    mask[visible[key]]=2
                elif old is None and (previous or not self.neighborhood.render_tiles):
                    mask[visible[key]]=2
            for d,key in previous.items():
                if d not in districts and key in retained:mask[retained[key][0]]=3
        self.city_districts=districts
        slots,meshes,counts=zip(*updates) if updates else ((),(),())
        n=len(updates)
        suffix=(capacity,) if upload else ()
        upload=upload or ctx.lib.pocket_scene_city_tiles
        upload.argtypes=[C.c_void_p,C.c_uint,C.POINTER(C.c_uint),C.POINTER(C.c_void_p),C.POINTER(C.c_uint),C.POINTER(C.c_ubyte)]+([C.c_uint] if suffix else [])
        ctx.check(upload(ctx.handle,n,(C.c_uint*n)(*slots),(C.c_void_p*n)(*meshes),(C.c_uint*n)(*counts),mask,*suffix))
        self.city_tile_slots=visible
        self.city_tile_buffers=retained

    def present_flight_elevation(self,ctx):
        if not self.pending_relief:return
        candidate,changes=self.pending_relief
        key=self.neighborhood.loaded_key
        if key and key[1]!=candidate.cell_detail(*key[0][:2])[1]:return
        # Terrain, baked geometry corrections and the CPU height service become
        # visible in one draw, alongside the neighborhood built on this surface.
        for slot,change in changes.items():
            if change is None:
                drop=ctx.lib.pocket_scene_drop_flight_photo
                drop.argtypes=[C.c_void_p,C.c_uint]
                ctx.check(drop(ctx.handle,slot))
                continue
            cx,cz,width,rgb,grid,mesh=change
            upload=ctx.lib.pocket_scene_flight_photo
            upload.argtypes=[C.c_void_p,C.c_uint,C.c_uint,C.c_char_p,C.c_float,C.c_float,C.c_float,C.c_void_p,C.c_uint,C.c_uint,C.c_uint]
            columns=grid.nx if getattr(grid,'offsets',None) else getattr(mesh,'columns',0)
            from pnw.terrain import PhotoPyramid
            staged=isinstance(rgb,PhotoPyramid)
            size=rgb.size if staged else math.isqrt(len(rgb)//3)
            ctx.check(upload(ctx.handle,slot,size,None if staged else rgb,cx,cz,width,mesh.buffer_info()[0],len(mesh)//7,columns,grid.nz if columns else 0))
            if slot>=109:
                delta=ctx.lib.pocket_scene_survey_delta
                delta.argtypes=[C.c_void_p,C.c_uint,C.c_char_p]
                ctx.check(delta(ctx.handle,slot,getattr(grid,'offsets',None)))
        self._elevation=candidate
        self.pending_relief=None

    def baked_offset(self,x,z):
        road=getattr(self.world[0],'road_surface',None) if self.world else None
        if road is not None and road.contains(x,z):return 0.
        return self.elevation.baked_offset(x,z)

    def terrain_height(self,x,z):
        return self.elevation(x,z)

    def walk_through_doors(self,start,goal):
        from pnw.vehicle_impact import walk_past_obstacles
        home=getattr(self.neighborhood,'home',None)
        if not (home and home.contains(*start)):
            goal=walk_past_obstacles(start,goal,self.walk_height,[w for w in self.wall_layers if w])
            room=self.neighborhood.room if self.neighborhood else None
            if room and room.contains(*goal):return room.aisle_clearance(*goal)
            if not (home and home.contains(*goal)):return goal
            # A wall seam can admit the edge of a foot into a side room.
            # Never snap from outside onto the room's furniture clearance.
            if 0<=home.local(*start)[1]<=home.depth:return start
            self.apartment=(None,0)
            self.neighborhood.downstairs=bool(home.rear and home.local(*start)[1]>home.depth)
        # The street index sees both floors at the same XZ. Inside the
        # threshold the stair plan owns collision and the current storey.
        x,z,self.neighborhood.downstairs=home.move(start,goal,self.neighborhood.downstairs)
        if home.floors>1:
            from pnw.neighbors import unit
            if unit(self,home):
                u,d=home.local(x,z)
                if d<.28:return home.point(u,.28)
        return x,z

    def walk_height(self,x,z):
        base=self.unedited_height(x,z)
        if not hasattr(self,"career") or not self.career.fieldbook.sites:return base
        return homestead.floor(self,x,z,base)

    def unedited_height(self,x,z):
        if self.road and self.road.crossing and math.hypot(x-self.road.x,z-self.road.z)<12.:return 2.3
        slip=self.vehicle_slip or (self.road and self.road.trip_slip)
        if slip:
            deck=slip.floor(x,z)
            if deck is not None:return deck
        if self.outing in market_visit.FLOORS:return market_visit.stairs(self.outing,x,z)
        if self.outing=='needle' and self.needle_deck:
            from pnw.seattle_places import DECK_HEIGHT,places
            return self.elevation(*places()['Space Needle'])+DECK_HEIGHT
        if self.road and self.road.bridge_roads and self.road.bridge_roads.deck is not None:
            return self.road.bridge_roads.sample(x,z,self.terrain_height(x,z))
        if self.on_city_foot():
            hood=getattr(self,'neighborhood',None)
            if getattr(hood,'home',None):
                y=hood.home.height(x,z,hood.downstairs)
                if y is not None:
                    if hood.home.floors>1 and hood.home.contains(x,z):
                        from pnw.neighbors import unit
                        from pnw.home_interior import STOREY
                        y+=unit(self,hood.home)*STOREY
                    return y+.025
            if self.walk_bridges and self.walk_bridges.deck is not None:
                bed=self.terrain_height(x,z)
                return self.walk_bridges.sample(x,z,bed)
        return self.surface_walk_height(x,z)

    def surface_walk_height(self,x,z):
        if (self.on_city_foot() or self.road or self.outing in market_visit.STREETS):
            from pnw.pike_market import floor_height
            from pnw.seattle_places import arcade_origin
            terrain=self.terrain_height
            cx,cz=market_visit.site('overlook')
            if abs(x-cx)<=6 and -38<=z-cz<=20:return market_visit.deck_height(terrain,x,z)
            room=self.neighborhood.room if self.neighborhood else None
            if room and room.contains(x,z):return room.floor(terrain,x,z)+.025
            if self.edit_tile:
                from pnw.world_edits import floor
                y=floor(self.edit_tile.lots,terrain,x,z)
                if y is not None:return y
            bed=floor_height(arcade_origin(),terrain,x,z)
            for walls in self.wall_layers:
                if walls:bed=walls.top_surface(walls.pavement,x,z,bed,bed+.24)
            return bed
        if self.outing in AIRCRAFT:
            from pnw.inland_water import water_class
            if water_class(x,z)==255:return 0.
        elevation=self.elevation
        if self.outing in AIRCRAFT and (elevation.base.nx,elevation.base.nz)!=(241,289) and elevation.grid_at(x,z) is elevation.base:
            west,east,south,north=bounds(self.world[0])
            if not (west<=x<=east and south<=z<=north):return 0.
        terrain=elevation(x,z)
        return terrain if self.regional else valley_floor()[1].height(x,z,terrain)

    def eye_position(self,x,z):
        field,origin=self.world[:2]
        ground=self.walk_height(x+origin.x,z+origin.z)
        if self.regional and self.lookout_site:
            cx,cz,base=self.lookout_site
            if max(abs(x-cx),abs(z-cz))<=3.2:ground=base+lookout.DECK
            elif abs(x-cx)<=.7 and -7.4<=z-cz<-3.2:
                bottom=self.elevation(cx,cz-7.4)
                step=min(14,int((z-cz+7.4)/.3)+1)
                ground=bottom+(base+lookout.DECK-bottom)*step/14
        if self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values()):
            from pnw.outings import ride_pose
            if self.outing in ferries.SERVICES:
                load=abs(ferries.SERVICES[self.outing].wake(self.ride_time))
                ground=(self.cabin_walk.rise if self.cabin_walk else 0.)+.005*load*math.sin(self.ride_time*35.)

            ground+=ride_pose(self.outing,self.ride_time)[4]
            if self.outing in ferries.SERVICES and self.cabin_walk and self.cabin_walk.standing_spot:ground-=.27
        if getattr(self,"roof_level",None) is not None:ground=self.roof_level
        if self.upper_room:ground=self.upper_room.lounge-self.upper_drop
        if self.riding:ground=self.ride_level
        if self.glider:ground=self.glider.altitude
        if getattr(self,"ski",None):ground+=self.ski.lift
        return x,ground-origin.y+1.25+(self.jump_height() if self.on_city_foot() else 0.),z

    def draw_rainier(self,ctx):
        uniforms={}
        self.pixel_dirty=False
        from pnw.shop_counter import CounterMenu,draw_delivery
        from pnw.domestic import LifeMenu
        from pnw.field_trips import WalkerMenu
        choosing=isinstance(self.notebook,WalkerMenu)
        from pnw.classifieds import Classifieds
        paused=isinstance(self.notebook,(PauseMenu,CounterMenu,LifeMenu,WalkerMenu,Classifieds))
        book=isinstance(self.notebook,DiscoveryBook)
        if self.world is None or self.camera is None or (self.notebook and not paused and not book and not isinstance(self.notebook,(ReliefMap,market_visit.DistrictMap))):return ()
        field,origin,data,terrain_count,indices,spans,base_count,shadows=self.world
        # Apply the moving frame budget in flight as well as on the road.
        vehicle=self.road or self.glider
        self.quality.frame(time.monotonic(),bool(vehicle and abs(getattr(vehicle,'speed',0.))>1.))
        detailed_lighting=self.lighting_quality=="High" or (self.lighting_quality=="Auto" and self.quality.high)
        high=self.quality.high and not self.regional
        x,z,yaw,pitch=self.camera
        _,eye,_=self.eye_position(x,z)
        wx,wy,w,h=self.host.bounds(self.host.window(self.name))
        ox,oy=self.host.origin
        rect=((wx+ox+1)*8,(wy+oy+1)*16,(w-2)*8,(h-3)*16)
        if min(rect[2:])<1:return ()
        if isinstance(self.notebook,(ReliefMap,market_visit.DistrictMap)):
            self.notebook.draw(ctx,rect)
            return rect
        def print_photo(path,frame):
            w=h=0;rgb=None
            if path!=self.album_loaded:
                try:w,h,rgb=read_photo(path)
                except (OSError,ValueError,zlib.error,struct.error):
                    if book:self.notebook.damaged.add(path)
                    elif self.album:
                        self.album.pop(self.album_index)
                        if self.album:self.album_index%=len(self.album)
                    return
            display=ctx.lib.pocket_scene_river_photo
            display.argtypes=[C.c_void_p]+[C.c_int]*6+[C.c_void_p]
            ctx.check(display(ctx.handle,*frame,w,h,rgb))
            self.album_loaded=path
        if self.album:
            print_photo(self.album[self.album_index],rect)
            ink=Ink(ctx,rect)
            for _,label,box in album_tools(w-2,h-3):ink.button(box,label)
            return rect
        draw=ctx.lib.pocket_scene_rainier
        self.subjects=[]
        from pnw.fieldcraft import region,available
        fieldbook=self.career.fieldbook
        on_trip=fieldbook.camp and fieldbook.camp.area==region(self) and available(self)
        self.frame_camera=((x,eye,z,yaw,pitch),rect[2]/rect[3])
        optics=(*self.frame_camera,self.zoom) if self.binoculars or self.lens else None
        daylight=(1.,.43,.04,.52+.48*math.cos(self.age*math.tau/720))[self.time_mode]
        watch=self.career.journal.watch if not self.regional else None
        if on_trip and fieldbook.meal:daylight=.39
        if watch:
            daylight=watch.light(daylight,self.career.journal.stage)
        hatch=self.weather==0 and self.season in (0,3) and daylight>.35
        fly=self.fishing.position(self.age)
        chasing=(*fly[:2],self.age-self.fishing.bite) if self.fishing.state in ('bite','fight','landed') else None
        if self.regional:commands=summit_dancers(self.climb,field,origin,spans[:-len(PARK_SPECIES)])
        else:commands=encounters(field,origin,spans,self.age,self.trail.fed and not watch,(x,z),self.subjects,optics,hatch,chasing,self.fishing.target,self.fishing.kept_brook,self.reactions)
        # Road audio is mixed after the nearest traffic and tunnel state are known.
        if self.road:
            vx=self.road.speed*math.sin(self.road.heading)
            vz=self.road.speed*math.cos(self.road.heading)
        elif self.outing in ferries.SERVICES:
            load=abs(ferries.SERVICES[self.outing].wake(self.ride_time))
            sound=ctx.lib.pocket_scene_ferry_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_float]
            sound(ctx.handle,self.sound and not paused,load)
        elif self.radio_ride and self.radio_ride.phase=='hoist':
            sound=ctx.lib.pocket_scene_rotor_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_float,C.c_int]
            sound(ctx.handle,self.sound and not paused,0.,1)
        elif self.glider and self.outing=='helicopter':
            sound=ctx.lib.pocket_scene_rotor_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_float,C.c_int]
            sound(ctx.handle,self.sound and not paused,self.glider.speed,self.glider.motor and not self.glider.descending)
        elif self.regional:
            gear=self.winter_gear
            speed=self.ski.speed/28. if self.ski else gear.speed/28. if gear else 0.
            from pnw.weather import WIND_GAIN
            wind=WIND_GAIN[self.weather]+.30*speed
            if self.glider:wind+=.21+.06*abs(self.glider.bank)
            skis=0.
            if self.ski and self.ski.mode=='ski' and self.ski.air_y is None:
                skis=math.sqrt(speed)*(.65+.45*abs(math.sin(self.ski.angle)))
            elif gear and not gear.lift and gear.kind!='Snowshoes':skis=math.sqrt(speed)*.78
            sound=ctx.lib.pocket_scene_summit_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_float,C.c_float,C.c_int]
            sound(ctx.handle,self.sound and not paused,wind,skis,self.landing_sound)
            self.landing_sound=False
        else:
            voices=nearby_calls(self.subjects,x,eye,z)
            voice=0
            if self.sound and self.age>=self.next_call and voices:
                key,voice,_=next((v for v in voices if v[0]>self.last_caller),voices[0])
                self.last_caller=key
                self.next_call=self.age+4.5+.3*voice
            gain=next((gain for key,_,gain in voices if key==self.last_caller),0.)
            sound=ctx.lib.pocket_scene_river_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_int,C.c_float,C.c_int,C.c_float]
            sound(ctx.handle,self.sound and not paused,self.cue,river_gain(x,z,site()[1]),voice,gain)
        shelter=False
        exposure=0.
        if self.weather in (2,5) and self.outing and self.outing not in (*market_visit.FLOORS,'scuba'):
            shelter=self.traffic_bridges and self.traffic_bridges.overhead(x,z,eye+origin.y)
            indoors=self.neighborhood and self.neighborhood.room and self.neighborhood.room.contains(x,z)
            home=getattr(self.neighborhood,'home',None)
            indoors=indoors or home and home.contains(x,z)
            if self.edit_tile and self.on_city_foot():
                from pnw.world_edits import inside
                house=inside(self.edit_tile.lots,x,z)
                indoors=indoors or house and house.stage>=5
            exposure=(.55 if self.weather==2 else 1.)*(.06 if shelter or indoors else 1.)
        cabin=bool(self.road and self.road.has_cabin and not self.road.overhead)
        ambience=ctx.lib.pocket_scene_street_ambience
        ambience.argtypes=[C.c_void_p,C.c_float,C.c_float,C.c_int,C.c_float,C.c_float,C.c_float,C.c_float]
        ambience.restype=None
        period=1.05 if self.weather==5 else 2.7
        swing=1. if self.weather==5 else 1.4
        swipe=abs(math.sin(math.tau*(self.age%period)/swing)) if self.age%period<swing else 0.
        self.cue=0
        draw.argtypes=[C.c_void_p]+[C.c_int]*4+[C.c_void_p,C.c_uint,C.c_uint,C.c_void_p,
                       C.c_uint,C.POINTER(AnimalDraw),C.c_uint]+[C.c_float]*6+[C.c_int,C.c_float,C.c_int,C.c_int,C.c_void_p,C.POINTER(C.c_float),C.c_uint,C.POINTER(C.c_float),C.POINTER(C.c_float),C.c_int,C.c_void_p,C.c_int,C.c_float,C.c_int,C.c_int,C.c_int,C.c_float,C.c_float,C.c_float,C.c_float,C.c_float,C.c_void_p,C.c_uint,C.c_uint,C.c_uint,C.c_uint,C.POINTER(C.c_float),C.POINTER(C.c_float),C.c_uint,C.c_void_p,C.c_uint]
        target_x,target_z=self.trail.target(x,z)
        direction=math.atan2(target_x-x,target_z-z)-yaw
        mask=sum(1<<i for i,p in enumerate(BUSHES) if p in self.trail.picked)
        if self.upload:self.counts=len(data)//7,len(indices)
        hikers=[]
        if self.party:
            for uid,(px,pz) in self.party.roster.items():
                if uid!=self.party.ident:
                    hx,hz=px/10,pz/10
                    hikers.extend((hx,self.walk_height(hx+origin.x,hz+origin.z)-origin.y,hz))
        if self.ski and self.ski.room:
            for hx,hz in self.ski.family_positions():
                hikers.extend((hx,self.walk_height(hx,hz)-origin.y,hz))
        hikers_buffer=(C.c_float*len(hikers))(*hikers)
        marker=(C.c_float*3)() if self.destination is not None else None
        if marker is not None:
            mx,mz=self.destination
            marker[:]=mx,self.walk_height(mx+origin.x,mz+origin.z)-origin.y+.07,mz
        fish=next(((fx,fz) for key,fx,_,fz,_ in self.subjects if key=='trout'),None)
        ripple=None
        if fish:
            fx,fz=fish
            level=channel().water_height(fx,fz)
            if level is not None:ripple=(C.c_float*3)(fx,level-origin.y+.035,fz)
        pixels=(C.c_ubyte*(3*rect[2]*rect[3]))() if self.shutter else None
        # Compose the keepsake from the player's real eye position. A short
        # telephoto view gives small birds and insects enough pixels to see.
        focal=self.zoom if self.lens or self.binoculars else 1.
        if self.climb and self.climb.raised and self.climb.panorama and not self.climb.dancing:focal=2.5
        spotting=self.subjects
        if self.binoculars and not self.regional:
            spotting=self.subjects+[(f'Berries {i+1}',bx,self.elevation(bx,bz)-origin.y+.48,bz,1.2)
                for i,(bx,bz) in enumerate(BUSHES) if (bx,bz) not in self.trail.picked]
        if self.binoculars and self.perch and (not self.regional or self.outing=='hoh'):
            from pnw.river_camp import perch_subject
            key,px,py,pz,size=perch_subject(self)
            spotting=spotting+[(key,px-origin.x,py-origin.y,pz-origin.z,size)]
        if self.lens or self.binoculars:
            # Near a survey blind, prefer the assigned animal over smaller
            # background wildlife. Explicit taps still select any subject.
            tracked=self.focus_key
            if watch and self.lens and watch.at_hide(self,self.career.journal.stage):
                tracked=watch.target(self.career.journal.stage)
            self.focus_key=sighting(self.frame_camera[0],.5,.5,self.frame_camera[1],spotting,
                lambda px,pz:self.terrain_height(px+origin.x,pz+origin.z)-origin.y,zoom=focal,
                tracked=tracked)
        focus=self.shutter
        for key,fx,fy,fz,size in self.subjects:
            if key!=focus:continue
            dx,dz=fx-x,fz-z
            horizontal=math.hypot(dx,dz)
            yaw=math.atan2(dx,dz)
            pitch=math.atan2(eye-fy,horizontal)
            focal=max(focal,min(12.,horizontal*min(1.,rect[2]/rect[3])/(size*2.8)))
            break
        photo_index=next((i for i,p in enumerate(self.subjects) if p[0]==self.shutter),-1)
        if 'Night vision' in self.career.active and self.on_city_foot():daylight=max(.52,daylight)
        sun_angle=(.64,-.82,.64,.64-self.age*math.tau/720)[self.time_mode]
        if watch and (watch.cooking or watch.supper):sun_angle=-.82
        center=(0,0)
        self.photo_upload_bytes=0
        if self.upload:self.present_city_tiles(ctx,())
        field_tile=None
        if fieldbook.sites:
            from pnw.field_shelter import tile
            field_tile=tile(self,x,z,origin)
        field_changed=self.field_tile is not field_tile
        self.field_tile=field_tile
        if self.upload or field_changed:
            cuts=[(p.x,p.z,math.cos(p.yaw),-math.sin(p.yaw)) for p in fieldbook.sites
                  if p.area==region(self) and p.yard and p.yard.stage]
            upload_cuts=ctx.lib.pocket_scene_excavations
            upload_cuts.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_int]
            ctx.check(upload_cuts(ctx.handle,(C.c_float*(4*len(cuts)))(*(a for row in cuts for a in row)),len(cuts)))
        stand_ptr=None
        upload_shade=self.upload
        sound_region=self.outing not in (None,'hoh','terrain-pack')
        carried=None
        if fieldbook.sites and available(self):
            from pnw.yard_mesh import carried_tile
            carried=carried_tile(self,origin)
        moving_load=bool(carried or getattr(self,'had_load',False))
        self.had_load=bool(carried)
        if not sound_region and (field_changed or self.upload or moving_load):
            self.present_city_tiles(ctx,tuple(t for t in (field_tile,carried) if t))
        if self.upload:
            from pnw.quad import ASSETS
            road=getattr(self.world[0],'road_surface',None)
            upload_road=ctx.lib.pocket_scene_roadbed
            upload_road.argtypes=[C.c_void_p,C.c_void_p,C.c_uint,C.c_float,C.c_float,C.c_float]
            if road is None:
                ctx.check(upload_road(ctx.handle,None,0,0,0,0))
            else:
                half=(road.nx-1)*road.dx/2
                mesh=road.vertices
                ctx.check(upload_road(ctx.handle,C.c_char_p(mesh),len(mesh)//28,
                                      road.origin.x+half,road.origin.z+half,half))
            upload_ground=ctx.lib.pocket_scene_ground_map
            upload_ground.argtypes=[C.c_void_p,C.c_uint,C.c_char_p,C.c_uint]
            for slot,name in enumerate(('ground','quad-ground') if sound_region else ('ground',)):
                ground_pixels=zlib.decompress((ASSETS/(name+'.rgba.zlib')).read_bytes())
                ctx.check(upload_ground(ctx.handle,slot,ground_pixels,len(ground_pixels)))
            lamps=None
            if sound_region and self.outing not in (*market_visit.FLOORS,'scuba'):
                from pnw.seattle_places import arcade_origin
                from pnw.pike_market import offset
                from pathlib import Path
                from pnw.outings import runway_geometry
                strips=list(runway_geometry())
                frames=(C.c_float*(4*len(strips)))(*(v for u,w,a,_,_ in strips for v in (u,w,math.sin(a),math.cos(a))))
                sizes=(C.c_float*(2*len(strips)))(*(v for _,_,_,length,width in strips for v in (length,width/2)))
                runways=ctx.lib.pocket_scene_runways
                runways.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.POINTER(C.c_float),C.c_int]
                ctx.check(runways(ctx.handle,frames,sizes,len(strips)))
                self.uploaded_vehicle_slots=set()
                self.uploaded_cart=None
                self.uploaded_quad=False
                from pnw.inland_water import contours as hydrography
                water_mask=hydrography()
                upload=ctx.lib.pocket_scene_sound_water
                upload.argtypes=[C.c_void_p,C.c_char_p,C.c_uint]
                ctx.check(upload(ctx.handle,water_mask,len(water_mask)))
                materials=zlib.decompress((Path(__file__).resolve().parents[1]/'assets/seattle/materials.rgba.zlib').read_bytes())
                upload=ctx.lib.pocket_scene_market_materials
                upload.argtypes=[C.c_void_p,C.c_char_p,C.c_uint]
                if upload(ctx.handle,materials,len(materials)):raise RuntimeError('Market surface texture upload failed')
                sx,sz=offset(arcade_origin(),0,-1.45)
                spots=[(sx,self.terrain_height(*arcade_origin())+4.25,sz),*market_visit.alley_lamps(self.terrain_height)]
                lamps=(C.c_float*12)(*(v for px,py,pz in spots for v in (px-origin.x,py-origin.y,pz-origin.z)))
            lights=ctx.lib.pocket_scene_market_lights
            lights.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_int]
            lights.restype=None
            lights(ctx.handle,lamps,int(bool(lamps)))
        occupied_roads=self.road.bridge_roads if self.road else self.walk_bridges if self.on_city_foot() else None
        viewer_deck=occupied_roads.deck if occupied_roads else None
        in_tunnel=bool(occupied_roads and occupied_roads.is_tunnel(viewer_deck))
        deep=False
        if sound_region and self.outing not in (*market_visit.FLOORS,'scuba'):
            from pnw.regional_scenery import BORE_PORTAL_RANGE,Neighborhood
            if self.neighborhood is None:self.neighborhood=Neighborhood(source=getattr(field,'scenery_path',None))
            from pnw.vehicle_impact import StreetObstacles
            if self.street_walls is None:self.street_walls=StreetObstacles(data,base_count)
            airborne=(self.outing in AIRCRAFT or self.outing in ('helicopter','skydive','balloon')) and bool(self.glider)
            if self.traffic_bridges is None:
                from pnw.seattle_places import BridgeRoads
                self.traffic_bridges=BridgeRoads(lambda u,v:surface(field,u,v),self.terrain_height)
            end_distance=occupied_roads.end_distance(viewer_deck,x,z) if in_tunnel else 0.
            # A short bore already fits in the street mesh. Replacing that
            # mesh and invalidating its survey just to restore both before
            # the next tile boundary causes two expensive scene changes.
            long_bore=in_tunnel and occupied_roads.lengths[viewer_deck]>=2*BORE_PORTAL_RANGE+512
            enclosed=long_bore and end_distance>=BORE_PORTAL_RANGE
            terrain=self.elevation if enclosed or town_walk.local_visit(self.outing) else self.prepare_flight_elevation(x,z,eye+origin.y,ctx)
            interior=None
            if long_bore and end_distance>=BORE_PORTAL_RANGE/2:
                interior=self.neighborhood.tunnel_interior(x,z,viewer_deck,self.elevation,self.traffic_bridges,enclosed)
            prepared_walls=None
            mover=self.road or (self.glider if airborne else None)
            if interior is not None:
                stand,prepared_walls=interior
                deep=True
            elif mover:
                heading,speed=mover.heading,self.road.streaming_speed if self.road else mover.speed
                if mover is self.glider and self.outing=='helicopter':
                    heading+=math.atan2(mover.side_speed,speed)
                    speed=math.hypot(mover.side_speed,speed)
                from pnw.terrain import offline
                stand,prepared_walls=self.neighborhood.drive(x,z,heading,speed,terrain,field,self.traffic_bridges,
                    pilot=self.road.autopilot if self.road and not self.road.crossing else None,
                    airborne=airborne,stream_canopy=airborne and self.ground_source=='Aerial' and not offline())
            elif self.on_city_foot():
                task=self.career.mission
                stop=task.route.stops[task.stage] if task and task.route else None
                destination=stop.site if stop and not (stop.outside or stop.path) else None
                stand,prepared_walls=self.neighborhood.walk(x,z,terrain,field,self.traffic_bridges,
                                                            destination=destination)
            else:
                stand=self.neighborhood.update(x,z,terrain,bool(airborne),field,False,self.traffic_bridges)
            previous=self.elevation
            if not deep and stand is not None:self.neighborhood.bore_active=None
            if not enclosed and not self.neighborhood.bore_active:self.present_flight_elevation(ctx)
            terrain=self.elevation
            if terrain is not previous and not self.glider:
                _,eye,_=self.eye_position(x,z)
                self.frame_camera=((x,eye,z,yaw,pitch),rect[2]/rect[3])
            home=getattr(self.neighborhood,'home',None)
            opening_key=(math.floor(x/32),math.floor(z/32),terrain,home)
            if not deep and (self.upload or opening_key!=self.opening_key):
                openings=self.traffic_bridges.openings(*opening_key[:3])
                if home:openings=[home.opening(),*openings[:47]]
                buffer=C.c_float*(len(openings)*4)
                frames,sections,widths=(buffer(*(v for row in openings for v in row[i])) for i in (1,2,3))
                upload=ctx.lib.pocket_scene_openings
                upload.argtypes=[C.c_void_p,*([C.POINTER(C.c_float)]*3),C.c_int]
                ctx.check(upload(ctx.handle,frames,sections,widths,len(openings)))
                self.opening_key=opening_key
            tiles=self.neighborhood.render_tiles
            magnified=self.on_city_foot() and not in_tunnel and focal>1 and (self.binoculars or self.lens)
            distant=not in_tunnel and self.neighborhood.cell and (self.scout or airborne or
                     (self.road and self.quality.high and detailed_lighting))
            if magnified:
                tiles=tiles+self.neighborhood.sightline(yaw,focal,rect[2]/rect[3],terrain)
            elif distant:
                altitude=self.scout.height if self.scout else max(0.,eye+origin.y-terrain(x,z)) if airborne else 0.
                tiles=tiles+self.neighborhood.horizon(self.scout.yaw if self.scout else yaw,
                    rect[2]/rect[3],terrain,altitude,abs(mover.speed) if mover else 0.,
                    self.quality.high and detailed_lighting)
            # A separate, retained mesh keeps local edits out of survey caches.
            key=None
            if self.career.edits and not deep:
                from pnw.world_edits import open_doors
                doors=open_doors(self.edit_tile.entries,x,z) if self.edit_tile else ()
                pantry=self.career.household
                meal_site=(self.home_site() or self.camp_site()) if pantry.servings else None
                plating=(meal_site,pantry.meal,pantry.servings) if meal_site else None
                preview=getattr(self.notebook,'finish_preview',None)
                key=(self.career.edition,math.floor(x/128),math.floor(z/128),terrain,plating,preview,doors)
            changed=key!=self.edit_key
            if changed:
                from pnw.world_edits import mesh
                self.edit_key=key
                visible=[o for o in self.career.edits if o.distance(x,z)<520] if key else []
                if visible:
                    if preview:
                        original,sample=preview
                        visible=[sample if o==original else o for o in visible]
                    doors=open_doors(visible,x,z)
                    self.edit_key=(*key[:-1],doors)
                    self.edit_tile=mesh(visible,terrain,self.neighborhood,doors,plating)
                else:self.edit_tile=None
                self.edit_walls=self.edit_tile.obstacles if self.edit_tile else None
            mission=self.career.mission
            boxes=None
            if home and mission and mission.name=='Moving day' and mission.house.entry==home:
                boxes=mission.house.boxes(mission)
            upcoming=self.neighborhood.upcoming_tiles() if mover and not deep and stand is None else ()
            if moving_load or field_changed or changed or stand is not None or magnified or distant or self.optic_tiles_visible or boxes is not self.porch_boxes or upcoming:
                self.porch_boxes=boxes
                if self.edit_tile or boxes or field_tile or carried:
                    from pnw.regional_scenery import flight_cache_limits
                    capacity=flight_cache_limits().gpu_slots if hasattr(ctx.lib,'pocket_scene_city_tiles_sized') else 98
                    extras=tuple(tile for tile in (self.edit_tile,boxes,field_tile,carried) if tile)
                    tiles=(*tiles[:capacity-len(extras)],*extras)
                self.present_city_tiles(ctx,tiles,upcoming)
            self.optic_tiles_visible=bool(magnified or distant)
            parking_cell=(math.floor(x/64),math.floor(z/64))
            if not deep and (stand is not None or parking_cell!=self.parking_cell):
                self.refresh_parked_cars(x,z)
                self.parking_cell=parking_cell
            if stand is not None:
                self.nearby_walls=prepared_walls or StreetObstacles(stand,len(stand)//7)
                if not airborne and prepared_walls is None:
                    from pnw.street_furniture import fence_colliders
                    fence_colliders(x,z,terrain,self.nearby_walls)
                self.present_crowns(ctx,stand)
                stand_ptr=stand.buffer_info()[0];self.stand_count=len(stand)//7
        if sound_region:center=((field.nx-1)*field.dx,(field.nz-1)*field.dz)
        if self.regional and self.outing in (None,'hoh'):
            center=self.stand_center
            if center is None or max(abs(x-center[0]),abs(z-center[1]))>64:
                center=(96*round(x/96),96*round(z/96))
            if center!=self.stand_center or self.upload:
                stand,shadows=regional_stand(field,origin.y,*center,surface,self.lookout_site,self.meadow_site,
                                             rainforest=self.outing=='hoh')
                stand_ptr=stand.buffer_info()[0]
                self.stand_count=len(stand)//7
                self.stand_center=center
                upload_shade=True
        omit_first=omit_end=0
        if deep:
            omit_end=terrain_count
        elif sound_region:
            if (self.glider and self.outing in (*AIRCRAFT,'helicopter','skydive','balloon')
                    and self.flight_horizon and not self.flight_horizon.close_terrain):
                omit_first,omit_end=base_count,terrain_count
        elif self.regional and base_count<terrain_count:
            from pnw import summit_approach
            patch=field.inset.inset
            west,east,south,north=bounds(patch)
            near=math.hypot(max(west-x,0.,x-east),max(south-z,0.,z-north))<600.
            if near:omit_first,omit_end=base_count-6*summit_approach.COLUMNS*summit_approach.ROWS,base_count
            else:omit_first,omit_end=base_count,terrain_count
        equipment=None
        if self.glider:
            mode={'kayak':19,'canoe':18,'helicopter':17,'scuba':15,'boat':3,'jet':9,'hangar-jet':9,'skydive':int(getattr(self.glider,'open',False))*10,'balloon':11}.get(self.outing,2 if self.outing in AIRCRAFT else self.glider.powered)
            equipment_pitch=-self.glider.elevation/.40 if self.outing in AIRCRAFT else self.glider.pitch
            if mode in (18,19):equipment_pitch=self.glider.stroke
            if self.outing!='skydive' or mode:equipment=(C.c_float*3)(mode,self.glider.bank,equipment_pitch)
        if self.glider and self.outing in AIRCRAFT:
            from pnw.cockpit import panel
            jet=self.outing in ('jet','hangar-jet')
            setup=ctx.lib.pocket_scene_cockpit
            setup.argtypes=[C.c_void_p,C.c_void_p,C.c_float,C.c_float]
            panel_pixels=panel(jet) if self.cockpit_kind!=jet else None
            ctx.check(setup(ctx.handle,panel_pixels,self.glider.speed,self.glider.altitude))
            self.cockpit_kind=jet
            if jet:equipment=(C.c_float*5)(mode,self.glider.bank,equipment_pitch,self.glider.heading,self.glider.throttle)
            look=ctx.lib.pocket_scene_cockpit_look
            look.argtypes=[C.c_void_p,C.c_float,C.c_float]
            look.restype=None
            look(ctx.handle,self.glider.look_yaw,self.glider.look_pitch)
        if self.outing and getattr(self,'market_snack',None) and not equipment and not (self.lens or self.binoculars):
            if self.market_snack in ('coffee','piroshky'):
                mesh=market_visit.held_item(self.market_snack)
                setup=ctx.lib.pocket_scene_snack
                setup.argtypes=[C.c_void_p,C.c_uint,C.c_void_p,C.c_uint]
                ctx.check(setup(ctx.handle,int(self.market_snack=='piroshky'),mesh.buffer_info()[0],len(mesh)//6))
            equipment=(C.c_float*3)({'coffee':5,'piroshky':6,'flowers':7,'honey':8}[self.market_snack],0.,0.)
        if self.road and not self.road.has_cabin:equipment=(C.c_float*3)({'car':12,'motorcycle':13,'bicycle':14,'sports-car':12,'scooter':16}[self.road.kind] if self.road.actor_kind not in (19,40,43) else 13,self.road.steer,self.road.speed)

        market=None
        actor_count=0
        poses=[]
        wheel_owners={}
        ground=self.walk_height
        pedestrian_ground=self.surface_walk_height if viewer_deck is not None else ground
        if sound_region and not deep and self.outing not in market_visit.FLOORS and not self.needle_deck and hasattr(self,'fish_counter'):
            from pnw.market_life import plaza_walkers,street_walkers
            from pnw.seattle_places import places
            if math.dist((x,z),places()['Pike Place Fish Market'])<120:
                from pnw.market_life import actors
                poses=actors(self.age,pedestrian_ground,self.fish_counter.advance(self.age))
                van=self.delivery.advance(self.age,(x,z),poses,pedestrian_ground)
                if van and not self.road:
                    wheel_owners[van[0],van[1],van[3]]=id(self.delivery)
                    poses.append(van)
            poses.extend(street_walkers(self.age,pedestrian_ground,x,z,self.wet_walk_time))
            nx,nz=places()['Space Needle']
            if math.hypot(x-nx,z-(nz-183))<140:
                poses.extend(plaza_walkers(self.age,pedestrian_ground))
        elif self.outing in market_visit.FLOORS:
            from pnw.market_life import stroll
            for i,lane in enumerate((-4.4,-1.55,1.55,4.4)):
                dx,dz,heading,gait,identity=stroll(self.outing,i,self.age,8.)
                poses.append((0,lane+dx,0.,dz,math.degrees(heading),gait,identity))
        if self.road and self.road.trip_slip:
            slip=self.road.trip_slip
            poses.append((21,slip.shore[0],slip.height,slip.shore[1],math.degrees(slip.heading),slip.length,2.3-slip.height))
        if self.road and self.road.crossing:
            poses.append(self.road.crossing.ship.actor(x,z,self.road.heading))
        elif self.outing in ferries.SERVICES:
            sailing=ferries.SERVICES[self.outing]
            hx,hz,angle,_,deck=sailing.pose(self.ride_time)
            poses.append(sailing.actor(hx,hz,angle))
            vehicle=self.ferry_vehicle
            if vehicle:
                kind=13 if vehicle.kind=='bicycle' else vehicle.actor_kind
                along=-10. if sailing.fast else 6.
                across=2.6
                vx=hx+across*math.cos(angle)+along*math.sin(angle)
                vz=hz-across*math.sin(angle)+along*math.cos(angle)
                poses.append((kind,vx,deck,vz,math.degrees(angle),0.,vehicle.paint))
        elif sound_region and not deep:
            docks=set()
            if self.vehicle_slip:
                slip=self.vehicle_slip
                docks.add((ferries.SERVICES[slip.service].ports[slip.end],False))
                poses.extend(slip.actors())
            for sailing in ferries.SERVICES.values():
                for end,port in enumerate(sailing.ports):
                    if (port,sailing.fast) in docks:continue
                    px,pz=sailing.path[-1 if end else 0]
                    if math.hypot(x-px,z-pz)>550:continue
                    docks.add((port,sailing.fast))
                    angle=sailing.landside(end)[2]+math.pi
                    reach=17 if sailing.fast else sailing.half_length-2
                    poses.append(sailing.actor(px+reach*math.sin(angle),pz+reach*math.cos(angle),angle))
        alerts=0
        headlamps=[]
        lights_on=daylight<.65 or bool(self.weather)
        if lights_on and self.glider and self.outing in (*AIRCRAFT,'helicopter'):
            from pnw.outings import landing_beam
            headlamps.extend(landing_beam(self.outing,self.glider,origin))
        landing=bool(headlamps)
        def headlights(kind,px,py,pz,angle,grade,steer,setting=0):
            from pnw.traffic import beam_pattern
            spread,aim=beam_pattern(kind,setting,angle,steer)
            half_length,height=BODY_SIZE.get(kind,(2.2,1.45))
            sn,cs=math.sin(angle),math.cos(angle)
            front=half_length*.93
            headlamps.extend((px+sn*front-origin.x,py-origin.y+min(1.2,height*.46)+grade*front,
                              pz+cs*front-origin.z,0. if kind==19 else .68,math.sin(aim),math.cos(aim),grade,spread))
        if (lights_on or in_tunnel) and self.road and self.road.kind not in ('bicycle','scooter'):
            angle=self.road.heading
            sn,cs=math.sin(angle),math.cos(angle)
            grade=(ground(x+sn,z+cs)-ground(x-sn,z-cs))*.5
            headlights(self.road.actor_kind,x,ground(x,z),z,angle,grade,
                       .48*self.road.steer/(1.+abs(self.road.speed)*.075),self.road.beam_setting)
        vehicle_decks={}
        # Only the detailed street view requests optional civic activity.
        civic=(sound_region and self.neighborhood and not deep and (self.road or self.on_city_foot())
               and self.quality.high and self.quality.render_step(self.lighting_quality)<2)
        if civic and self.dispatch is None:
            from pnw.civic_life import Dispatch,CurbService
            self.dispatch=Dispatch()
            self.traffic.curb=CurbService()
        elif not civic and self.dispatch:
            self.dispatch.close()
            self.dispatch=self.traffic.curb=None
        disabled_wrecks=set()
        crossing_walkers=[]
        actor_limit=96
        focus_x,focus_z=x,z
        self.traffic_gain=0.
        closing=pan=0.
        listener_height=eye+origin.y
        if sound_region and self.outing not in (*market_visit.FLOORS,'scuba'):
            altitude=max(0.,eye+origin.y-ground(x,z))
            if altitude<4000.:
                radius=400.
                if self.glider and self.outing in (*AIRCRAFT,'helicopter'):
                    focus_x,focus_z=self.traffic.flight_focus(x,z,self.glider.heading,altitude)
                    radius=self.traffic.flight_radius(focus_x,focus_z,altitude,actor_limit)
                frame=self.trip_traffic
                predict=0.
                distant_flight=self.glider and altitude>150. and not (deep or self.road)
                if distant_flight and not frame:
                    frame,predict=self.traffic.flight_frame(focus_x,focus_z,self.age,terrain)
                if not frame:
                    frame=self.step_traffic(focus_x,focus_z,yaw,self.age,radius,terrain,altitude,deep,viewer_deck)
                    if distant_flight:self.traffic.air_frame=self.age,terrain,focus_x,focus_z,frame
                if not distant_flight:self.traffic.air_frame=None
                cars,lane_height,signals_and_tows,recovery_decks,recovery_wheels,crossing_walkers=frame
                # The road simulation preceded this frame's terrain handoff.
                # Resample visible cars on the new deck without stepping twice.
                regrade=frame is self.trip_traffic and lane_height is not self.traffic_sampler(terrain)
                if regrade:lane_height=self.lane_sample
                vehicle_decks.update(recovery_decks)
                poses.extend(signals_and_tows)
                # Reserve at most two of the shared beam slots for nearby working traffic.
                if lights_on and not deep and (self.commuters or self.municipal):
                    lamps=[(q.body.x,q.body.z,q.body.heading,q.kind) for q in self.commuters.values()]
                    lamps.extend((j.truck.x,j.truck.z,j.truck.heading,5) for j in self.municipal.values()
                                 if j.truck is not self.road and not j.finished and not j.truck.disabled)
                    for px,pz,heading,kind in sorted(lamps,key=lambda a:math.hypot(a[0]-x,a[1]-z))[:2]:
                        if len(headlamps)>=32 or math.hypot(px-x,pz-z)>100:break
                        if not self.traffic_bridges.shares_light(viewer_deck,None,x,z,px,pz):continue
                        sn,cs=math.sin(heading),math.cos(heading)
                        grade=(ground(px+sn,pz+cs)-ground(px-sn,pz-cs))*.5
                        headlights(kind,px,ground(px,pz),pz,heading,grade,0.)
                for (sx,sz),cx,cz,sign_heading,deck,symbol in self.traffic.merge_signs:
                    if math.hypot(sx-x,sz-z)<radius and (not deep or deck==viewer_deck):
                        poses.append((69,sx,lane_height(cx,cz,sign_heading,deck),sz,math.degrees(sign_heading),symbol,0))
                wheel_owners.update(recovery_wheels)
                crossing_walkers=list(crossing_walkers)
                for bodies in (self.traffic.bodies,self.traffic.wrecks):
                    for traffic_key,body in bodies.items():
                        identity=traffic_key[0]+traffic_key[2]
                        if body.damage>=.9:disabled_wrecks.add((body.x,body.z))
                        vehicle_decks[body.x,body.z]=getattr(body,'deck',None)
                        wheel_owners[vehicle_type(identity),body.x,body.z]=traffic_key
                for tow in self.traffic.tows.values():
                    for truck in (tow.truck,tow.winch_anchor):
                        if truck and (not deep or truck.deck==viewer_deck):
                            vehicle_decks[truck.x,truck.z]=truck.deck
                            wheel_owners[62,truck.x,truck.z]=('tow',id(truck) if truck is tow.winch_anchor else id(tow))
                            poses.append((62,truck.x,truck.elevation+.06,truck.z,math.degrees(truck.heading),0.,2))
                incident=self.traffic.control
                if incident.route is not None:
                    from pnw.incident_control import sample
                    deck=sample(self.traffic.network[incident.route],incident.at)[4]
                    if not deep or deck==viewer_deck:
                        vehicle_decks[incident.cruiser.x,incident.cruiser.z]=incident.cruiser.deck
                        wheel_owners[9,incident.cruiser.x,incident.cruiser.z]=("incident",incident.route)
                        poses.extend(incident.actors(self.traffic,self.age,lane_height))
                if self.road and self.road.has_cabin and not self.road.overhead:
                    alerts=mirror_alerts(self.road,ground(x,z),cars)
                rendered_cars=0
                forward_x,forward_z=math.sin(yaw),math.cos(yaw)
                for distance,px,pz,angle,index,braking,turn,road_y,curve,speed in cars:
                    deck=vehicle_decks.get((px,pz))
                    if deep and deck!=viewer_deck:continue
                    if regrade:
                        road_y=lane_height(px,pz,angle,deck)
                    # Reserve the actor budget for the visible corridor.
                    # Keep the ground below us when looking straight down.
                    if distant_flight and (px-x)*forward_x+(pz-z)*forward_z < -altitude:continue
                    if rendered_cars>=actor_limit:break
                    rendered_cars+=1
                    if focus_x!=x or focus_z!=z:distance=math.hypot(px-x,pz-z)
                    gain=1./(1.+distance/12.)**2
                    if gain>self.traffic_gain and abs(road_y-listener_height)<5.:
                        self.traffic_gain=gain
                        if self.road:
                            pan=((px-x)*math.cos(yaw)-(pz-z)*math.sin(yaw))/max(1.,distance)
                            closing=((vx-speed*math.sin(angle))*(px-x)+(vz-speed*math.cos(angle))*(pz-z))/max(1.,distance)
                    car_lights=lights_on or self.traffic_bridges.is_tunnel(deck)
                    lamps=int(braking)+2*int(car_lights)+256*int((px,pz) in disabled_wrecks)
                    if self.weather in (2,5) and distance<100 and not self.traffic_bridges.is_tunnel(deck):lamps|=spray_flags(speed)
                    if turn==2:lamps+=16
                    if (self.age+index*.17)% .78<.39:lamps+=12 if turn==2 else 4 if turn<0 else 8 if turn>0 else 0
                    kind=vehicle_type(index)
                    curb=self.traffic.curb
                    if curb and index in curb.fleet and distance<75:
                        lamps|=curb.fleet[index]<<14
                        if index in curb.handoff and abs(speed)<.6:
                            team=list(curb.actors(index,px,pz,angle,pedestrian_ground))
                            uniforms.update((p[6],6) for p in team if p[0]==0)
                            poses.extend(team)
                    if (car_lights and distance<145 and len(headlamps)<32 and
                        self.traffic_bridges.shares_light(viewer_deck,deck,x,z,px,pz)):
                        sn,cs=math.sin(angle),math.cos(angle)
                        # Sample on the same level as this car at stacked junctions.
                        def axle_height(u,v):
                            bed=terrain(u,v)
                            mapped=vehicle_decks.get((px,pz))
                            deck=lane_height(u,v,angle,mapped)
                            return deck if mapped is not None else min((bed,deck),key=lambda h:abs(h-road_y))
                        grade=(axle_height(px+sn,pz+cs)-axle_height(px-sn,pz-cs))*.5
                        headlights(kind,px,road_y,pz,angle,grade,curve)
                    if predict:
                        # Display-only motion, at most a few metres between
                        # simulation ticks. Never advance the collision body.
                        px+=speed*predict*math.sin(angle)
                        pz+=speed*predict*math.cos(angle)
                    poses.append((kind,px,road_y+.06,pz,
                                  math.degrees(angle),-1. if kind==9 else float(lamps+32*(kind==19)),vehicle_paint(index)+32*int(distance>100)))
        rail_gain=air_gain=air_pitch=0.
        local_walk=sound_region and self.on_city_foot() and not (deep or self.travel_job)
        street=self.street
        from pnw import block_power
        street.offline=block_power.offline(self,x,z)
        company=(self.career.circle.guest is not None and not (self.party or choosing or self.radio_ride)
                 and (local_walk or not sound_region) and not (self.ski or self.climb or self.bike))
        if local_walk or company:
            street.prepare(self.age,self.submit_asset,self.sound and not (paused or book))
        elif street.last is not None:
            if street.speaker is not None:
                from pnw.street_life import submit
                submit(ctx,None,0.,0.,(0.,0.),(0.,0.))
            street.reset()
        if sound_region and self.outing not in market_visit.FLOORS:
            reserved=crossing_walkers
            if not deep:reserved.extend(block_power.actors(self,x,z,pedestrian_ground,lights_on))
            if self.neighborhood and (local_walk or self.road) and not deep:
                from pnw import yard_state
                reserved.extend(yard_state.actors(self,x,z,pedestrian_ground,daylight<.64))
            if local_walk:reserved.extend(self.career.actors(x,z,pedestrian_ground,getattr(self.neighborhood,"room",None)))
            elif self.road and self.career.mission and self.career.mission.route:
                route=self.career.mission.route
                if isinstance(route,municipal.Beat):
                    reserved.extend(route.props(self.career.mission.stage,x,z,pedestrian_ground,None))
            for who,commute in self.commuters.items():
                body=commute.body
                if not deep and math.hypot(body.x-x,body.z-z)<350:
                    wheel_owners[commute.kind,body.x,body.z]=who
                    reserved.append((commute.kind,body.x,body.elevation+.05,body.z,math.degrees(body.heading),
                                     commute.lamps(self.age,lights_on),int(who[-2:],16)%10))
            for job in self.municipal.values():
                if not job.claimed and not job.finished:
                    reserved.extend(job.props(job.index,x,z,pedestrian_ground,None))
                elif job.finished and job.kind==municipal.REFUSE:
                    reserved.extend(job.props(len(job.rows),x,z,pedestrian_ground,None))
            from pnw.parcel_routes import COURIER,PARCEL
            run=self.municipal.get(PARCEL)
            if run:
                count=run.boxes()
                uniforms[COURIER]=6+count if count else 3
            if self.street.memory.parcels and self.neighborhood:
                if local_walk:reserved.extend(self.post.parcels.actors(self,uniforms))
                if not deep and (local_walk or self.road):
                    reserved.extend(self.post.parcels.porches(self,x,z,pedestrian_ground,uniforms))
            if not deep and (local_walk or self.road):
                from pnw.mail_service import CARRIER
                uniforms[CARRIER]=3
                reserved.extend(self.post.actors(self,x,z,pedestrian_ground))
            craft=self.parked_helicopter
            if not deep and craft and math.hypot(craft.x-x,craft.z-z)<450:
                reserved.append((20,craft.x,craft.altitude,craft.z,math.degrees(craft.heading),0.,-1))
            self.freight_decks=[] if self.on_city_foot() or self.outing=='helicopter' else None
            if self.outing!='scuba' and not deep:
                from pnw.freight import nearby as freight_near
                trains,rail_gain=freight_near(x,eye+origin.y,z,self.age,terrain,lambda u,v:surface(field,u,v),decks=self.freight_decks)
                from pnw.port_work import actors as port_actors
                reserved.extend(port_actors(x,z,self.age,terrain))
                reserved.extend(trains)
                from pnw import timetables
                reserved.extend(timetables.actors(x,z,pedestrian_ground))
                if altitude<120:
                    if civic:
                        from pnw.civic_life import outdoors
                        if not local_walk and self.road and self.time_mode==3 and self.camera:
                            from pnw import routines
                            reserved.extend(routines.walkers(self,pedestrian_ground))
                        crew=list(outdoors(self,x,z,pedestrian_ground))
                        uniforms.update((p[6],6) for p in crew if p[0]==0)
                        reserved.extend(crew)
                    from pnw.neighborhood_visits import actors as visitors
                    if self.golf and math.dist((x,z),self.golf.origin)<145:
                        bx,bz,lift=self.golf.position(self.age)
                        gx,gz=self.golf.flag
                        reserved.extend(((49,gx,ground(gx,gz),gz,0,0,0),(50,bx,ground(bx,bz)+lift,bz,0,0,0)))
                    from pnw.foot_traffic import actors as foot_trips
                    sailing=(self.outing,self.ride_time) if self.outing in ferries.SERVICES else None
                    reserved.extend(foot_trips(x,z,self.age,pedestrian_ground,routes=self.neighborhood.foot_routes,
                                               sailing=sailing,activity=street.activity if local_walk else None,
                                               delays=street.delays,origins=street.origins if local_walk else None))
                    reserved.extend(visitors(x,z,self.age,self.season,pedestrian_ground,self.outing=='gameday'))
                reserved.extend(coastal_sites.actors(x,z,self.age,terrain,self.wall_layers))
                from pnw.airport_traffic import aircraft_near
                flights=aircraft_near(x,z,self.age,terrain,self.airport_traffic,eye+origin.y)
                reserved.extend(flights)
                previous=getattr(self,'aircraft_ranges',{})
                ranges={}
                for craft in flights:
                    if craft[0]!=28:continue
                    _,px,py,pz,heading,_,flags=craft
                    # Identify the circuit by the runway order, even at adjacent
                    # Sea-Tac thresholds where the nearest aircraft can change.
                    key=(flags>>3)&7
                    distance=math.dist((x,eye+origin.y,z),(px,py,pz))
                    ranges[key]=(self.age,distance)
                    last,old=previous.get(key,(self.age,distance))
                    radial=(distance-old)/(self.age-last) if .001<self.age-last<1. else 0.
                    jet=flags&2
                    gain=(.66 if jet else .42)/(1.+distance/(160. if jet else 75.))**2
                    if gain>air_gain:
                        air_gain=gain
                        air_pitch=(83. if jet else 49.)*343./(343.+max(-130.,min(130.,radial)))
                self.aircraft_ranges=ranges
            if local_walk:
                from pnw import neighbors
                household=self.career.household
                from pnw.shop_orders import Shopping
                task=self.career.mission
                order=task.route if task and isinstance(task.route,Shopping) else None
                shopping=order and self.shop_counter()==order.employer
                reserved.extend(p for p in household.actors(self,x,z,yaw,ground) if not shopping or p[0]!=70)
                carrier,names=household.carrier,household.basket if household.store else ()
                if shopping:
                    carrier,names='Basket',order.items[:task.stage]
                    a,b=order.employer.constrain(x+.34*math.sin(yaw)+.31*math.cos(yaw),
                                                 z+.34*math.cos(yaw)-.31*math.sin(yaw))
                    reserved.append((70,a,order.employer.floor(ground,a,b)+.025,b,math.degrees(yaw),1.,len(names)))
                if names:
                    from pnw.field_trips import IDENTITIES
                    load=(carrier,tuple(names),IDENTITIES[self.career.circle.look])
                    if load!=getattr(self,'uploaded_cart',None):
                        from pnw.shop_goods import carried_mesh
                        mesh,solid=carried_mesh(*load[:2])
                        upload=ctx.lib.pocket_scene_cart_load
                        upload.argtypes=[C.c_void_p,C.c_char_p,C.c_uint,C.c_uint,C.c_uint]
                        ctx.check(upload(ctx.handle,mesh,len(mesh),solid,load[2]))
                        self.uploaded_cart=load
                from pnw import routines
                if self.hoops:reserved.extend(self.hoops.actors(self))
                if self.hoops and self.hoops.host:
                    reserved.append(self.hoops.partner_pose(self))
                else:
                    for person in (neighbors.actor(self,ground),routines.family_actor(self)):
                        if person:reserved.append(person)
                reserved.extend(routines.walkers(self,pedestrian_ground))
                mission=self.career.mission
                if mission and mission.route:
                    dog=mission.route.dog(mission,self,pedestrian_ground)
                    if dog:reserved.append(dog)
                if self.visiting() and self.career.household.servings:
                    from pnw.home_interior import STOREY
                    e=self.neighborhood.home
                    a,b=e.point(-.39,e.depth-.30)
                    served=self.career.household
                    reserved.append((72,a,e.main+neighbors.unit(self,e)*STOREY+.80,b,
                                     math.degrees(math.atan2(-e.nx,-e.nz)),served.meal,served.servings))
            if self.neighborhood and self.neighborhood.room:
                room=self.neighborhood.room
                worker=neighbors.actor(self,pedestrian_ground,room) if local_walk else None
                bay=room.service_bay
                from pnw.opening_hours import open_now
                trading=open_now(self,room)
                from pnw import workrooms
                first_staff=len(reserved)
                if trading and bay:
                    from pnw.repair_bay import actors as service_bay
                    working=7<=neighbors.hour(self)<19 and not block_power.dark(self,room.x,room.z)
                    staff=worker or room.walker(self.age,pedestrian_ground)
                    reserved.extend(service_bay(room,self.age,pedestrian_ground,staff,working,self.career.mission))
                elif room.form=='hospital':
                    from pnw.emergency_room import actors
                    reserved.extend(actors(self,room,pedestrian_ground,worker))
                elif trading and room.sales_floor:
                    from pnw.shop_floor import employees
                    reserved.extend(employees(room,neighbors.hour(self),pedestrian_ground,worker,room.kiosks_online(self)))
                elif trading:
                    from pnw import counter_trades,work_shifts,service_work
                    staff=worker or room.walker(self.age,pedestrian_ground)
                    route=self.career.mission.route if self.career.mission else None
                    ticket=counter_trades.ticket(room)
                    if workrooms.fitted(room):
                        if room.kind=='post_office' and room.depth>=9:
                            from pnw.market_life import shopper
                            u,d,_,_=workrooms.layout.desk(room)
                            reserved.append(workrooms.layout.pose(room,pedestrian_ground,shopper(room.name,33),u-1.36,d+.95,0,-1))
                        if not (getattr(route,"employer",None)==room and
                                (isinstance(route,workrooms.Shift) or room.kind=='post_office')):
                            sorting=self.post.sorting
                            if sorting and sorting[0]==room:
                                reserved.extend(workrooms.sort_letter(room,self.age-sorting[2],pedestrian_ground,staff[6]))
                            else:reserved.extend(workrooms.pieces(room,self.age,pedestrian_ground,staff))
                    elif ticket:
                        # The player covers the desk during a shift. Don't put
                        # the regular clerk or a second prop at the same station.
                        if not (isinstance(route,counter_trades.CounterShift) and route.employer==room):
                            slot=work_shifts.station_index(self.age,staff[6],len(ticket.steps))
                            reserved.extend((staff,counter_trades.item(room,pedestrian_ground,slot)))
                    elif not (isinstance(route,service_work.ServiceShift) and route.employer==room):
                        reserved.append(staff)
                from pnw.work_shifts import dress_staff
                dress_staff(uniforms,room,reserved[first_staff:])
                if trading and local_walk and not bay and room.form!='hospital':
                    from pnw.shop_floor import visits
                    clock=self.age-street.delays.get(room,0.)
                    if workrooms.fitted(room) and (room.kind=='bank' or room.depth>=9):
                        serving=route.customer_time if isinstance(route,workrooms.Teller) and route.employer==room else None
                        shoppers=workrooms.layout.visitors(room,clock,pedestrian_ground,serving)
                    elif room.sales_floor:shoppers=visits(self,room,clock,pedestrian_ground)
                    elif room.front_desk and isinstance(route,service_work.ServiceShift) and route.employer==room:
                        shoppers=()
                    else:shoppers=(room.customer(clock,pedestrian_ground),)
                    if room.kind=='post_office' and room.depth>=9 and workrooms.fitted(room):
                        _,t=workrooms.layout.counter_clock(room,clock)
                        if 2.1<t<7:
                            u,d,_,_=workrooms.layout.desk(room)
                            reserved.append(workrooms.prop(room,pedestrian_ground,(u-1.36,d),1.06,37,1))
                    for customer in shoppers:
                        street.activity[customer[6]]=('shop',0,room)
                        reserved.append(customer)
            parked_here=(car for car in self.parked_cars if not deep or getattr(car.bridge_roads,'deck',None)==viewer_deck)
            for car in sorted(parked_here,key=lambda car:math.hypot(car.x-x,car.z-z))[:PARKED_CAR_LIMIT]:
                if math.hypot(car.x-x,car.z-z)<350:
                    # A parked car keeps its own deck while the observer walks
                    # above or below it. Garage floors are set by the garage.
                    y=self.parked_level(car)
                    settling=max(0.,self.age-getattr(car,'parked_at',-10.))
                    if settling<1.5:y+=.018*math.exp(-3*settling)*math.sin(11*settling)
                    wheel_owners[car.actor_kind,car.x,car.z]=id(car)
                    flags=16*int(car.damage>.35)+256*int(car.disabled)
                    flags|=municipal.flags(car,self.age,lights_on)
                    reserved.append((car.actor_kind,car.x,y+.05,car.z,math.degrees(car.heading),
                                     -1. if car.actor_kind==9 else flags,car.paint))
            protected=len(poses) if self.outing in ferries.SERVICES else 0
            # Allocate the shared actor budget by proximity across road traffic,
            # pedestrians and props. A distant ferry cannot evict a nearby car.
            candidates=poses[protected:]+reserved
            if self.traffic_bridges:
                candidates=[p for p in candidates if p[0] not in (0,1) or
                            not self.traffic_bridges.on_passage_roadway(p[1],p[2],p[3],terrain)]
            slots=max(0,actor_limit-2-protected)
            if len(candidates)>slots:
                priority=sorted(range(len(candidates)),key=lambda i:
                                (candidates[i][1]-focus_x)**2+(candidates[i][3]-focus_z)**2)
                candidates=[candidates[i] for i in sorted(priority[:slots])]
            poses=poses[:protected]+candidates
        journal=self.career.journal
        if journal.sighting and not self.regional and not (paused or book) and self.sound and self.age>=journal.next_knock:
            from pnw.field_radio import burst
            from pnw.street_life import submit
            submit(ctx,burst(3),.48,0.,(0.,0.),(0.,0.))
            journal.next_knock=self.age+3.2
        radio=self.scanner
        scanning=radio.channel and (local_walk or self.road) and not (paused or book)
        if scanning:
            if radio.channel==1:
                chirp=radio.incidents((x,z),self.traffic,block_power.active(self))
            else:
                walls=tuple(w for w in self.wall_layers if w)
                survey=radio.channel==3
                reward=radio.update((x,z),yaw,self.age,local_walk,pedestrian_ground,walls)
                if reward:
                    self.wallet+=reward
                    report='Knocks confirmed' if survey and journal.confirm() else 'Report received'
                    self.career.save(self)
                    self.photo_hint=f'{report} · +${reward} · Wallet ${self.wallet}'
                    self.hint_until=self.age+5.
                chirp=self.age>=radio.next_audio
                if radio.channel==2 and not radio.captured and len(poses)<actor_limit:
                    rx,rz=radio.link.beacon
                    if math.hypot(rx-x,rz-z)<90:
                        from pnw.market_life import shopper
                        poses.append((0,rx,pedestrian_ground(rx,rz),rz,
                                      math.degrees(math.atan2(x-rx,z-rz)),12.5,shopper('lost hiker',0)))
            if chirp and self.sound and not (street.partner or street.queue or street.speaker is not None):
                from pnw.field_radio import burst
                from pnw.street_life import submit
                submit(ctx,burst(radio.channel),.13+.44*radio.strength,0.,(0.,0.),(0.,0.))
                radio.next_audio=self.age+2.4-1.8*radio.strength
        if sound_region and self.outing not in (*ferries.SERVICES,*market_visit.FLOORS):
            from pnw.vehicle_impact import Body
            walker=Body(x,z,yaw,0,0,0,75,.32,.32,elevation=ground(x,z)) if self.on_city_foot() else None
            layers=[w for w in self.wall_layers if w]
            self.foot_contacts.update(poses,self.age,(x,z),pedestrian_ground,layers,self.traffic,walker,wheel_owners)
            ward=self.neighborhood.room if self.neighborhood else None
            if ward and ward.form=='hospital':
                from pnw.emergency_room import visitors
                poses.extend(visitors(self,ward,pedestrian_ground))
            for slot,joints in enumerate(self.foot_contacts.ragdolls):
                upload_rig=ctx.lib.pocket_scene_casualty
                upload_rig.argtypes=[C.c_void_p,C.c_uint,C.POINTER(C.c_float)]
                upload_rig.restype=None
                upload_rig(ctx.handle,slot,(C.c_float*22)(*(v for joint in joints for v in joint)))
        else:self.foot_contacts.people.clear()
        if self.road and self.foot_contacts.people and not paused:
            self.foot_contacts.approach(self.road,self.walk_height(x,z),self.age)
        if self.road or street.alert_active:
            street.driving_sound(ctx,self.submit_asset,bool(self.road and self.sound and not paused),
                                 self.camera,self.foot_contacts.reaction)
        self.foot_contacts.reaction=None
        if company:
            friend=self.career.circle.walker(self,x,z,yaw)
            if friend:
                friend=street.accompany(self.career.circle,friend)
                poses=poses[:actor_limit-2]+[(*friend[:2],friend[2]-origin.y,*friend[3:])]
            if not local_walk:
                street.update(ctx,poses,self.camera,ground(x,z)-origin.y,(),None,self.weather,
                              daylight<.25,self.sound and not (paused or book),not (self.lens or self.binoculars))
        if local_walk:
            can_talk=not (self.lens or self.binoculars or self.roof_level is not None or
                          (self.shop_counter() and not street.partner))
            foot=int(self.gait.phase/6) if self.gait.weight>.12 and not self.jump_height() else None
            events=[]
            if self.age>=street.memory.next_observation:
                events=[('wreck',(body.x,body.elevation,body.z)) for body in self.traffic.wrecks.values()
                        if abs(body.x-x)<32 and abs(body.z-z)<32]
                events.extend(('tow',(tow.truck.x,tow.truck.elevation,tow.truck.z))
                              for tow in self.traffic.tows.values() if tow.truck
                              and abs(tow.truck.x-x)<32 and abs(tow.truck.z-z)<32)
            street.routes=self.neighborhood.foot_routes if self.neighborhood else ()
            street.update(ctx,poses,self.camera,pedestrian_ground(x,z),layers,
                          self.neighborhood.room if self.neighborhood else None,self.weather,
                          daylight<.25,self.sound and not (paused or book),can_talk,foot,events,pedestrian_ground)
        if self.road:
            road=self.road
            sound=ctx.lib.pocket_scene_road_sound
            sound.argtypes=[C.c_void_p,C.c_int,C.c_float,C.c_int,C.c_float,C.c_int]+[C.c_float]*7
            motor=4 if road.actor_kind==18 else int(road.kind in ('sports-car','car','motorcycle'))
            road_noise=1. if road.loose else -.6 if self.weather==6 and not in_tunnel else .35*road.wetness
            sound(ctx.handle,self.sound and not paused,road.speed,motor+2*int(road.siren),
                  self.traffic_gain,(-round(100*self.traffic.impact) if self.traffic.impact else self.traffic.horn),
                  road.tyre_squeal,road.rpm if road.has_cabin else 0.,road.engine_load,closing,road_noise,float(in_tunnel),pan)
            self.traffic.impact=0.
            self.traffic.horn=False
        ambience(ctx.handle,exposure,self.traffic_gain if self.on_city_foot() or self.road else 0.,
                 cabin,swipe,air_gain*(.45 if cabin else 1.),air_pitch,rail_gain*(.55 if cabin else 1.))
        patrol=self.road or self.patrol_owner
        if sound_region and not deep and patrol and patrol.patrol and math.dist((x,z),patrol.patrol)<240:
            px,pz=patrol.patrol
            flash=self.age%1 if patrol.pursuit in ('responding','following','At collision') else -1.
            wheel_owners[9,px,pz]=('patrol',id(patrol))
            poses.append((9,px,self.terrain_height(px,pz),pz,math.degrees(patrol.patrol_heading),flash,0))
        if self.road and self.road.delivery_goal and len(poses)<actor_limit:
            from pnw.market_life import shopper,BOUQUET
            rx,rz=self.road.delivery_goal
            if (math.hypot(x-rx,z-rz)<120 and not (self.traffic_bridges and
                    self.traffic_bridges.on_passage_roadway(rx+1.8,pedestrian_ground(rx+1.8,rz),rz,terrain))):
                identity=shopper('flower delivery',0)|(BOUQUET if self.road.delivered else 0)
                poses.append((0,rx+1.8,pedestrian_ground(rx+1.8,rz),rz,225.,12.5,identity))
        camera_x,camera_z=x,z
        if self.outing=='helicopter' and self.glider:
            yaw+=self.glider.look_yaw
            pitch+=self.glider.look_pitch
        if self.outing=='helicopter' and self.glider and self.glider.external:
            equipment=None
            target=self.glider.altitude-origin.y
            poses=poses[:actor_limit-1]+[(20,x,target,z,math.degrees(self.glider.heading),(self.age*720)%360,0)]
            pullback=15.+min(abs(self.glider.speed)*.08,4.)
            orbit=math.atan2(5.6,pullback)+self.glider.look_pitch
            radius=math.hypot(pullback,5.6)
            pullback=radius*math.cos(orbit)
            camera_x=x-pullback*math.sin(yaw)
            camera_z=z-pullback*math.cos(yaw)
            eye=max(target+1.4+radius*math.sin(orbit),ground(camera_x,camera_z)-origin.y+1.2)
            pitch=math.atan2(eye-target-1.4,pullback)
        if self.outing=='seaplane' and self.glider and self.glider.external:
            equipment=None
            target=self.glider.altitude-origin.y
            yaw=self.glider.heading
            poses=poses[:actor_limit-1]+[(44,x,target,z,math.degrees(yaw),math.degrees(self.glider.elevation),math.degrees(self.glider.roll_angle))]
            camera_x=x-18*math.sin(yaw)
            camera_z=z-18*math.cos(yaw)
            eye=target+6.
            pitch=.22
        if self.outing in coastal_sites.CRAFT and self.glider:
            equipment=None
            pullback={'speedboat':11.,'jet-ski':5.,'sailboat':17.,'yacht':19.}[self.outing]
            level=self.glider.altitude-origin.y
            poses=poses[:actor_limit-1]+[(coastal_sites.CRAFT[self.outing],x,level,z,math.degrees(yaw),self.glider.bank*5.,-1)]
            camera_x=x-pullback*math.sin(yaw)
            camera_z=z-pullback*math.cos(yaw)
            eye=level+pullback*.52
            pitch=.34
        vehicle_motion=None
        pilot=self.road.autopilot if self.road and self.road.has_cabin else None
        indicator=pilot.lane_target-pilot.lane_offset if pilot else 0.
        if self.road and self.road.overhead:
            equipment=None
            wheel_owners[self.road.actor_kind,x,z]=id(self.road)
            lamps=int(self.road.braking)+2*int(lights_on or in_tunnel)
            lamps|=municipal.flags(self.road,self.age)
            if self.radio_ride:lamps|=8192  # taxi roof light, above the spray intensity bits
            if self.road.damage>.35:lamps|=16
            if self.road.disabled:lamps|=256
            if self.road.actor_kind in (13,19,39,40,41,42,43,57) and not self.door_transition:lamps|=160
            if self.weather in (2,5) and not in_tunnel:lamps|=spray_flags(abs(self.road.speed))
            if self.road.has_cabin and abs(indicator)>.18 and self.age%.78<.39:
                lamps|=4 if indicator<0 else 8
            player=(self.road.actor_kind,x,ground(x,z)+.05,z,math.degrees(yaw),lamps,self.road.paint)
            if self.road.actor_kind==9:player=(*player[:5],self.age%1 if self.road.siren else -1.,player[6])
            if self.road.actor_kind in (13,19,40,43,57):
                vehicle_motion=((self.road.actor_kind,x,z),self.road.fork,self.road.bank+self.road.pedal_sway,0.)
            poses=poses[:actor_limit-1]+[player]
            yaw=self.road.chase_heading
            half_length,height=BODY_SIZE.get(self.road.actor_kind,(2.2,1.45))
            length=half_length*2
            pullback=length*.85+3.7+min(abs(self.road.speed)*.065,3.6)
            two_wheels=self.road.actor_kind in (13,19,40,43,57)
            if two_wheels:pullback=3.25+min(abs(self.road.speed)*.05,1.35)
            camera_x=x-pullback*math.sin(yaw)
            camera_z=z-pullback*math.cos(yaw)
            target=ground(x,z)-origin.y
            eye=max(ground(camera_x,camera_z)-origin.y+1.2,target+height+(.90 if two_wheels else 1.65)+pullback*.12)
            if self.road.bridge_roads and self.road.bridge_roads.deck in self.road.bridge_roads.covered:
                eye=min(eye,target+3.7)
            pitch=math.atan2(eye-target-height*.48,pullback+length*.65)
        elif self.road and self.road.has_cabin:
            glance=self.road.cabin_direction(*self.pad_sticks[2:])
            camera_x,eye,camera_z,yaw=self.road.cabin_camera(x,eye,z,yaw,glance)
            # The low five bits are the paint index. A seated passenger
            # uses the same 15-bit wardrobe seed as the walking companion.
            passenger=self.career.circle.appearance
            trim=self.road.paint%32
            if passenger is not None:trim+=32*(1+passenger)
            if getattr(self.road,'chassis',None):
                # Upper three bits of the exactly representable 24-bit integer.
                trim|=(1 | 2*int(self.road.chassis.sweep) | 4*int(self.road.working))<<21
            equipment=(C.c_float*10)(21 if glance==2 else 20,self.road.steer,self.road.speed,
                                    self.road.actor_kind,trim,glance*math.pi/2,
                                    self.road.rpm,self.road.gear,indicator,min(1.,abs(self.road.brake_pressure)))
        if self.regional and self.outing in (None,"terrain-pack") and self.parked_bike:
            bx,bz,bh,_=self.parked_bike.advance(0.,ground)
            if math.hypot(x-bx,z-bz)<140:
                poses=poses[:actor_limit-1]+[(13,bx,ground(bx,bz)-origin.y,bz,math.degrees(bh),0.,0.)]
        gear=self.winter_gear
        if gear:
            gx,gz=x+origin.x,z+origin.z
            gear_heading=gear.bearing if gear.bearing is not None else yaw
            sn,cs=math.sin(gear_heading),math.cos(gear_heading)
            eye+=gear.lift
            grade=(ground(gx+sn,gz+cs)-ground(gx-sn,gz-cs))*.5
            poses=poses[:actor_limit-2]+[(68,x,ground(gx,gz)-origin.y+.04+gear.lift,z,math.degrees(gear_heading),
                                         WinterGear.choices.index(gear.kind),math.degrees(math.atan(grade)))]
            if gear.kind=='Sled':eye-=.55
        inside_shop=self.neighborhood and self.neighborhood.room and self.neighborhood.room.contains(x,z) and self.on_city_foot()
        home=getattr(self.neighborhood,'home',None)
        if home and self.on_city_foot() and home.height(x,z,self.neighborhood.downstairs) is not None:
            inside_shop=True
        if self.edit_tile and self.on_city_foot():
            from pnw.world_edits import inside
            inside_shop=inside_shop or inside(self.edit_tile.lots,x,z)
        scouting=self.scout is not None
        if (self.third_person or scouting or choosing) and not (inside_shop or self.road or self.glider or self.lens or self.binoculars or self.shutter
                                      or self.outing in (*ferries.SERVICES,'wheel',*rail.RIDES.values())):
            foot=(self.ride_level if self.riding else self.roof_level if self.roof_level is not None else ground(x,z))-origin.y+(self.jump_height() if self.on_city_foot() else 0.)
            if self.bike:
                wheel_owners[13,x,z]=id(self.bike)
                poses=poses[:actor_limit-1]+[(13,x,foot,z,math.degrees(yaw),160.,0.)]
                vehicle_motion=((13,x,z),self.bike.fork,self.bike.bank+self.bike.pedal_sway,0.)
            else:
                body_heading=yaw if gear else self.gait.heading
                phase=40. if gear and gear.kind=='Sled' else 12. if gear and gear.kind=='Skis' else self.gait.phase
                from pnw.field_trips import IDENTITIES
                identity=65536|IDENTITIES[self.notebook.choice if choosing else self.career.circle.look]
                if foot+origin.y>1550 and self.season==2:identity|=(1<<17)|(2<<18)
                if choosing:body_heading,phase=yaw+math.pi,12.5
                if gear:
                    foot=ground(gx,gz)-origin.y+.06+gear.lift
                    if gear.kind=='Snowboard':body_heading,phase=gear_heading+math.pi/2,12.
                    elif gear.kind=='Skis':body_heading=gear_heading
                    if gear.kind!='Snowshoes':identity=2|(1<<17)|(2<<18)  # Use the planted or seated pose.
                    if gear.kind=='Sled':foot-=.32
                elif not choosing and available(self):
                    if homestead.carrying(self):phase=400+min(12.,phase)
                    elif fieldbook.stroke and self.age<fieldbook.stroke[1]:
                        body_heading=fieldbook.stroke[2]
                        phase=200+20*fieldbook.stroke[0]+12.
                poses=poses[:actor_limit-1]+[(0,x,foot,z,math.degrees(body_heading),phase,identity)]
            motion=ctx.lib.pocket_scene_avatar_motion
            motion.argtypes=[C.c_void_p]+[C.c_float]*7
            motion.restype=None
            motion(ctx.handle,self.gait.weight,self.gait.run,self.gait.stride,self.gait.look,
                   *(t-self.gait.heading for t in self.gait.toes),self.gait.pitch)
            camera_x=x-4.2*math.sin(yaw)
            camera_z=z-4.2*math.cos(yaw)
            eye=max(foot+2.35,ground(camera_x,camera_z)-origin.y+1.1)
            pitch=math.atan2(eye-foot-1.,5.2)
            if not self.riding and not inside_shop and foot+origin.y>1400:
                # Follow the slope with the camera boom. On a steep ascent
                # a horizontal boom fills the entire frame with the slope.
                dx,dz=camera_x-x,camera_z-z
                floor=ground(camera_x,camera_z)-origin.y
                eye=max(floor+1.25,min(eye,2.4+.65*floor+.35*foot))
                for t in (.25,.5,.75):
                    bed=ground(x+t*dx,z+t*dz)-origin.y
                    eye=max(eye,foot+1.+(bed+.45-foot-1.)/t)
                pitch=math.atan2(eye-foot-1.15,4.2)-.12
            if choosing:
                camera_x,camera_z=x-3.3*math.sin(yaw),z-3.3*math.cos(yaw)
                eye,pitch=foot+1.3,.075
        if self.door_transition:
            start,car,outside,entering=self.door_transition
            t=min(1.,max(0.,(self.age-start)/.85))
            if t>=1:self.door_transition=None
            elif car.overhead:
                seat=t if entering else 1-t
                sn,cs=math.sin(car.heading),math.cos(car.heading)
                side=1 if (outside[0]-car.x)*cs-(outside[1]-car.z)*sn>0 else -1
                seat_x,seat_z=car.x,car.z
                if car.actor_kind in (5,9,10,11,12,14,15,17,18,22,23,24,25,61,62):
                    seat_x+=car.door_station*sn+side*.48*cs
                    seat_z+=car.door_station*cs-side*.48*sn
                    opening=min(1.,seat/.27,(1.-seat)/.27)
                    angle=-side*math.radians(65)*opening*opening*(3.-2.*opening)
                    vehicle_motion=((car.actor_kind,car.x,car.z),0.,0.,angle)
                    seat=max(0.,min(1.,(seat-.17)/.66))
                blend=seat*seat*(3-2*seat)
                px=outside[0]+(seat_x-outside[0])*blend
                pz=outside[1]+(seat_z-outside[1])*blend
                seat_drop=.40 if car.has_car_camera and car.actor_kind!=19 else 0.
                sill_height=ground(px,pz)-origin.y-seat_drop*blend
                poses=[p for p in poses if not (p[0]==0 and int(p[6])&65536)]
                poses=poses[:actor_limit-1]+[(0,px,sill_height,pz,math.degrees(car.heading),12*t if seat<.6 else 40.,2)]
                # Hold a view outside the door while the driver steps across the sill.
                yaw=car.heading-side*.80
                camera_x=seat_x-4.2*math.sin(yaw)
                camera_z=seat_z-4.2*math.cos(yaw)
                eye=max(sill_height+2.55,ground(camera_x,camera_z)-origin.y+1.1)
                pitch=.24
                equipment=None
        if (camera_x,camera_z)!=(x,z) and (self.road or self.on_city_foot()):
            roads=self.road.bridge_roads if self.road else self.walk_bridges
            if roads and roads.deck in roads.covered:
                from pnw.vehicle_impact import passage_camera
                floor=ground(x,z)
                target_y=floor+1.25
                end_y=eye+origin.y
                if roads.regional_spans[roads.deck][0][1]=='tunnel':
                    end_y=min(end_y,floor+3.7)
                clipped=passage_camera((x,target_y,z),(camera_x,end_y,camera_z),
                                       self.wall_layers)
                if clipped!=(camera_x,eye+origin.y,camera_z):
                    camera_x,eye,camera_z=clipped
                    eye-=origin.y
                    pitch=math.atan2(eye+origin.y-target_y,math.hypot(x-camera_x,z-camera_z)+1.)
        if self.fly_start is None:
            # Only introduce fresh, local starts. Explicit visits keep their camera.
            self.fly_start=(self.age if not (self.notebook or self.regional or self.party or self.travel_job or self.valley_pose)
                            and self.career.path and not self.career.path.exists() else False)
        if self.fly_start is not False:
            elapsed=self.age-self.fly_start
            if (elapsed>=4.5 or self.regional or self.notebook or self.destination or self.third_person
                    or self.lens or self.binoculars or math.hypot(x,z)>.15):
                self.fly_start=False
            else:
                t=1.-elapsed/4.5
                f=t*t*(3.-2.*t)
                yaw-=.78*f
                camera_x+=f*(15.-112.*f*math.sin(yaw))
                camera_z-=112.*f*f*math.cos(yaw)
                eye+=285.*f*f+27.*f
                pitch+=(.86-.39*f-pitch)*min(1.,f*5.)
                self.frame_camera=((camera_x,eye,camera_z,yaw,pitch),rect[2]/rect[3])
                self.photo_hint='Ohanapecosh · Explore · Pocket field radio'
                self.hint_until=self.age+7
        if scouting:
            camera_x,camera_z=self.scout.x,self.scout.z
            eye=self.scout.y-origin.y
            yaw,pitch=self.scout.yaw,self.scout.pitch
        line=None
        if self.radio_ride and self.radio_ride.phase=='hoist':
            aircraft,cable_points,camera=self.radio_ride.hoist(self,ground(x,z)-origin.y)
            poses=poses[:actor_limit-1]+[aircraft]
            line=(C.c_float*6)(*cable_points)
            camera_x,eye,camera_z,yaw,pitch=camera
        elif self.winch and (self.winch.carrying or self.winch.load):
            from pnw.player_winch import end_point
            wx,wz=self.winch.lift
            if self.winch.load:
                hx,hz=end_point(self.winch.load,self.winch.offset)
                hy=self.parked_level(self.winch.load)+.55
            else:
                hx,hz=x+.30*math.cos(yaw),z-.30*math.sin(yaw)
                hy=ground(x,z)+.95
            line=(C.c_float*6)(wx-origin.x,self.parked_level(self.winch.truck)+.75-origin.y,wz-origin.z,
                               hx-origin.x,hy-origin.y,hz-origin.z)
        elif self.traffic.tows:
            nearby=[(math.hypot(tow.winch_anchor.x-x,tow.winch_anchor.z-z),tow.winch_anchor,self.traffic.wrecks[k])
                    for k,tow in self.traffic.tows.items() if tow.winch_anchor]
            if nearby:
                distance,truck,wreck=min(nearby,key=lambda job:job[0])
                if distance<100.:
                    wx=truck.x-truck.length*math.sin(truck.heading)
                    wz=truck.z-truck.length*math.cos(truck.heading)
                    line=(C.c_float*6)(wx-origin.x,truck.elevation+.75-origin.y,wz-origin.z,
                                       wreck.x-origin.x,wreck.elevation+.55-origin.y,wreck.z-origin.z)
        cable=ctx.lib.pocket_scene_winch
        cable.argtypes=[C.c_void_p,C.POINTER(C.c_float)]
        cable.restype=None
        cable(ctx.handle,line)
        motion=ctx.lib.pocket_scene_vehicle_motion
        motion.argtypes=[C.c_void_p,C.c_int]+[C.c_float]*4
        motion.restype=None
        index=-1
        if vehicle_motion:
            key,fork,bank,door=vehicle_motion
            index=next((i for i,p in enumerate(poses) if (p[0],p[1],p[3])==key),-1)
        else:
            fork=door=0.
            bank=self.road.body_roll if self.road and self.road.has_cabin else self.road.bank if self.road else 0.
        motion(ctx.handle,index,math.degrees(fork),math.degrees(bank),math.degrees(door),
               self.road.pedal_phase if self.road else self.bike.pedal_phase if self.bike else 0.)
        from pnw.fleet_meshes import wheel_travel
        self.wheel_travel,travel=wheel_travel(poses,wheel_owners,self.wheel_travel)
        wheels=ctx.lib.pocket_scene_wheel_travel
        wheels.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_uint]
        wheels.restype=None
        wheels(ctx.handle,travel,len(poses))
        if poses:
            if sound_region and hasattr(self,'uploaded_vehicle_slots'):
                from pnw.fleet_meshes import upload_visible
                upload_visible(ctx,poses,self.uploaded_vehicle_slots,self.vehicle_jobs,self.submit_asset,
                               self.road.actor_kind if self.road and self.road.overhead else None)
                if not self.uploaded_quad and any(pose[0]==45 for pose in poses):
                    from pnw.quad import upload_tree
                    upload_tree(ctx)
                    self.uploaded_quad=True
            actor_count=len(poses)
            packed=[]
            previous_wheels=self.wheel_poses if self.wheel_surface is self.elevation else {}
            self.wheel_surface=self.elevation
            self.wheel_poses={}
            cp=math.cos(pitch)
            forward=(cp*math.sin(yaw),-math.sin(pitch),cp*math.cos(yaw))
            for pose in poses:
                slopes=(0.,0.)
                if self.outing not in ferries.SERVICES and (pose[0] in (5,9,10,11,12,14,17,18,19,15,22,23,24,25,61,62,39,40,41,42,43) or sound_region and pose[0] in (13,57)):
                    px,py,pz=pose[1:4]
                    angle=math.radians(pose[4])
                    sn,cs=math.sin(angle),math.cos(angle)
                    axle=BODY_SIZE.get(pose[0],(2.2,1.45))[0]*.71
                    samples=(-6.2,2.7,6.55) if pose[0]==12 else (-axle,axle)
                    mapped=vehicle_decks.get((px,pz))
                    if self.road and (px,pz)==(x,z) and self.road.bridge_roads:
                        mapped=self.road.bridge_roads.deck
                        if mapped is None:mapped=-1
                    active=(px,pz)==(x,z) and self.road
                    key=(pose[0],px,py,pz,angle,mapped)
                    # The native renderer culls road vehicles using a 20 m
                    # bounding box. Avoid fitting wheels behind its near plane.
                    depth=(px-camera_x)*forward[0]+(py-eye)*forward[1]+(pz-camera_z)*forward[2]
                    if not active and pose[0] in (5,10,11,12,14,15,17,18,19,22,23,24,25,61,62) and depth < -38.:
                        packed.extend((*pose,0.,0.))
                        continue
                    reuse=not active and not self.vehicle_slip
                    if reuse and key in previous_wheels:
                        chassis,slopes=previous_wheels[key]
                        self.wheel_poses[key]=(chassis,slopes)
                        packed.extend((*pose[:2],chassis,*pose[3:],*slopes))
                        continue
                    def wheel_height(u,v):
                        if active and self.road and self.road.crossing:return 2.3
                        bed=self.terrain_height(u,v)
                        # Continue the surface under this axle only when it is
                        # close to the vehicle's actual elevation.
                        deck=self.traffic_bridges.lane_height(u,v,angle,bed,mapped,survey=self.elevation) if self.traffic_bridges else bed
                        slip=self.vehicle_slip or (active and self.road and self.road.trip_slip)
                        slip_floor=slip.floor(u,v) if slip else None
                        height=(slip_floor if slip_floor is not None and abs(slip_floor-py)<4.
                                       else deck if mapped is not None else min((bed,deck),key=lambda h:abs(h-py)))
                        # A wheel outside its supporting deck cannot carry load
                        # from a different storey. Use the chassis plane there.
                        return height if abs(height-py)<.35+.40*math.hypot(u-px,v-pz) else py-.05
                    heights=[wheel_height(px+d*sn,pz+d*cs) for d in samples]
                    grade=(heights[-1]-heights[-2])/(samples[-1]-samples[-2])
                    if self.road and (px,pz)==(x,z):grade+=self.road.suspension
                    if pose[0]==12:
                        trailer_grade=(heights[1]-heights[0])/(samples[1]-samples[0])
                        slopes=(grade,trailer_grade-grade)
                        # Place the fifth wheel on its sampled contact plane.
                        pose=(*pose[:2],heights[1]-samples[1]*grade+.06,*pose[3:])
                    else:
                        cross=(wheel_height(px+.8*cs,pz-.8*sn)-wheel_height(px-.8*cs,pz+.8*sn))/1.6
                        if self.road and (px,pz)==(x,z):cross+=self.road.body_roll
                        slopes=(grade*sn+cross*cs,grade*cs-cross*sn)
                        pose=(*pose[:2],max(py,sum(heights)*.5+.045),*pose[3:])
                    if reuse:self.wheel_poses[key]=(pose[2],slopes)
                elif pose[0] in (0,1) and sound_region and self.outing not in (*ferries.SERVICES,*market_visit.FLOORS):
                    px,pz=pose[1],pose[3]
                    slopes=(ground(px+.5,pz)-ground(px-.5,pz),ground(px,pz+.5)-ground(px,pz-.5))
                if pose[0] in (20,44):slopes=(float(landing),0.)
                if pose[0]==68:
                    slopes=(.22*self.gait.weight*math.sin(self.gait.phase*math.tau/12),0.)
                if pose[0]==8 and self.outing in ferries.SERVICES:
                    slopes=(ferries.SERVICES[self.outing].wake(self.ride_time),0.)
                if pose[0]==0 and pose[5]<14 and (self.weather in (2,5) or street.gestures or (company and not sound_region)):
                    key=int(pose[6])
                    indoors=self.neighborhood and self.neighborhood.room and self.neighborhood.room.contains(pose[1],pose[3])
                    dwelling=getattr(self.neighborhood,'home',None)
                    if dwelling and dwelling.contains(pose[1],pose[3]):indoors=True
                    outfit=key if indoors else rainwear(key,pose[1],pose[3],self.weather)
                    if company and not sound_region and street.companion and street.companion[0]==key:
                        if pose[2]+origin.y>=2200 or self.season==2 or self.weather in (2,5):
                            outfit=key|RAINCOAT
                    pose=(*pose[:6],outfit|street.gestures.get(key,0))
                # Uniform codes travel in a private pose range only after
                # animation, collision, rainwear and identity matching.
                if uniforms and pose[0]==0 and 0<=pose[5]<14:
                    duty=uniforms.get(int(pose[6])&0x3ffff)
                    if duty:pose=(*pose[:5],200+20*duty+pose[5],pose[6])
                if (fieldbook.crew and company and pose[0]==0 and street.companion
                        and (int(pose[6])&0x3ffff)==street.companion[0]):
                    duty=fieldbook.crew.duty
                    progress=fieldbook.crew.timer/1.25 if duty==17 else min(12.5,pose[5])
                    pose=(*pose[:5],200+20*duty+progress,*pose[6:])
                packed.extend((*pose,*slopes))
            market=(C.c_float*len(packed))(*packed)
        if sound_region and not deep and spans and self.neighborhood and self.outing not in market_visit.FLOORS:
            from pnw.park_wildlife import animals
            sightings=self.neighborhood.encounters.approach(self.neighborhood.wildlife,x,z,daylight)
            moving=[(b.x,b.elevation,b.z) for b in self.traffic.bodies.values() if b.vx*b.vx+b.vz*b.vz>4] if sightings else []
            if sightings and self.road and abs(self.road.speed)>2:moving.append((x,ground(x,z),z))
            commands=animals(sightings,spans,self.age,x,z,lambda u,v:self.terrain_height(u,v)-origin.y,
                             self.neighborhood.encounters.alerts,moving)
        fieldbook.subject=None
        if on_trip and fieldbook.proof not in (4,5) and len(spans)>=len(PARK_SPECIES) and not self.climb:
            from pnw.park_wildlife import animals
            cx,cz=fieldbook.point(40)
            trail=animals([(fieldbook.species(),cx,cz,fieldbook.day)],spans[-len(PARK_SPECIES):],self.age,x,z,
                          lambda u,v:self.terrain_height(u,v)-origin.y,fieldbook.alerts)
            if trail:
                actor=trail[0]
                key,size=PARK_SPECIES[fieldbook.species()]
                fieldbook.subject=(key,actor.x,actor.y+size*.36,actor.z,size)
                commands=(AnimalDraw*(1+min(63,len(commands))))(actor,*commands[:63])
        needed=set(range(min(2,len(hikers)//3)))
        if self.fly_start is not False or choosing:needed.update((0,1))
        if self.road and self.road.has_cabin and self.career.circle.guest is not None:
            needed.add(self.career.circle.appearance&1)
        if actor_count:needed.update(int(p[6])%2 if p[0]==0 else 0 for p in poses if p[0]<=1 or p[0]==67)
        if any(p[0] in (13,19,39,40,41,42,43,57) and int(p[5])&32 for p in poses):needed.add(0)
        for slot in sorted(needed-self.person_slots):
            if slot not in self.person_jobs:
                self.person_jobs[slot]=self.submit_asset(load_person_mesh,slot)
        for slot,job in self.person_jobs.items():
            if job.done():
                upload=ctx.lib.pocket_scene_market_person
                upload.argtypes=[C.c_void_p,C.c_uint,C.c_void_p,C.c_uint]
                mesh=job.result()
                ctx.check(upload(ctx.handle,slot,mesh,len(mesh)))
                self.person_slots.add(slot)
                del self.person_jobs[slot]
                break  # Limit new GPU model uploads to one per draw.
        from pnw.weather import marine_fog
        fog=ctx.lib.pocket_scene_marine_fog
        fog.argtypes=[C.c_void_p,C.c_float]
        fog.restype=None
        fog(ctx.handle,marine_fog(camera_x,camera_z,eye+origin.y,self.age,self.weather) if sound_region else 0.)
        from pnw import block_power
        active=block_power.active(self) if sound_region else ()
        upload=getattr(ctx.lib,'pocket_scene_circuit',None)
        outage=getattr(ctx.lib,'pocket_scene_faults',None)
        if outage and upload:
            if active:
                key=tuple((f.circuit,f.backup(self.age)) for f in active)
                if getattr(ctx,'circuit',None)!=key:
                    masks=b''.join(c.emergency if backup else c.mask for c,backup in key)
                    upload.argtypes=[C.c_void_p,C.c_char_p,C.c_size_t]
                    upload.restype=None
                    upload(ctx.handle,masks,len(masks))
                    ctx.circuit=key
            offsets=[u for f in active for u in (f.source[0]-camera_x,f.source[1]-camera_z)]
            outage.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_uint]
            outage.restype=None
            outage(ctx.handle,(C.c_float*len(offsets))(*offsets),len(active))
        rooms=getattr(ctx.lib,'pocket_scene_room_lights',None)
        if rooms:
            rooms.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.POINTER(C.c_float),C.c_uint]
            rooms.restype=None
            room=getattr(self.neighborhood,'room',None) if sound_region else None
            from pnw import workrooms
            if room and room.level is not None and (room.sales_floor or room.form=='hospital' or workrooms.fitted(room)):
                from pnw.shop_floor import light_footprints
                if room.sales_floor:
                    from pnw.shop_goods import artwork
                    tags=ctx.lib.pocket_scene_product_tags
                    tags.argtypes=[C.c_void_p,C.c_char_p,C.c_uint]
                    art=artwork()
                    ctx.check(tags(ctx.handle,art,len(art)))
                data_frame=(C.c_float*8)(room.x-origin.x,room.level-origin.y,room.z-origin.z,room.width,
                                         room.nx,room.nz,room.depth,-2.5 if room.form=='hospital' else .39*room.width)
                footprints=workrooms.layout.blocks if workrooms.fitted(room) else light_footprints
                blocks=[a for bounds in footprints(room) for a in bounds]
                for kind,px,py,pz,_,_,_ in poses:
                    if len(blocks)>=12*4:break
                    if kind==0 and abs(py-room.level)<.4 and room.contains(px,pz):
                        blocks.extend((*room.local(px,pz),.14,.08))
                rooms(ctx.handle,data_frame,(C.c_float*len(blocks))(*blocks),len(blocks)//4)
            else:rooms(ctx.handle,None,None,0)
        street_lamps=[]
        if on_trip and fieldbook.meal and fieldbook.camp.distance((x,z))<20:
            hx,hz=fieldbook.camp.frame.point(0,-2.)
            street_lamps.extend((hx-origin.x,self.terrain_height(hx,hz)+.42-origin.y,hz-origin.z,0.))
        if watch and watch.fuel and watch.at_camp(self):
            from pnw.river_camp import RING
            street_lamps.extend((RING[0]-origin.x,self.terrain_height(*RING)+.42-origin.y,RING[1]-origin.z,0.))
        if sound_region and self.edit_tile and not deep:
            from pnw.world_edits import HEARTH,FIRE_RING,inside,closest
            home=inside(self.edit_tile.lots,x,z)
            tent=closest(self.edit_tile.items,x,z,('camp',),16.)
            if tent and tent.key&HEARTH:
                hx,hz=tent.point(*FIRE_RING)
                street_lamps.extend((hx-origin.x,terrain(hx,hz)+.52-origin.y,hz-origin.z,0.))
            if inside_shop and home and home.key&HEARTH:
                hx,hz=home.point(2.57,2.29)
                street_lamps.extend((hx-origin.x,terrain(home.x,home.z)+1.18-origin.y,hz-origin.z,0.))
        dwelling=getattr(self.neighborhood,'home',None)
        if dwelling and self.on_city_foot() and dwelling.contains(x,z) and not block_power.dark(self,x,z):
            from pnw.neighbors import unit
            level=-1 if self.neighborhood.downstairs else unit(self,dwelling)
            for u,y,v in dwelling.lights(level):
                street_lamps.extend((u-origin.x,y-origin.y,v-origin.z,.5))
        elif sound_region and self.neighborhood and not deep and daylight<.64:
            dark=self.career.mission.down if self.career.mission else ()
            if active:
                dark=set(dark)
                dark.update((u,v) for u,_,v,_ in self.neighborhood.lamps
                            if (u,v) not in self.neighborhood.solar_lamps and block_power.dark(self,u,v))
                for entry in self.neighborhood.entries[:16]:
                    if block_power.dark(self,entry.x,entry.z):
                        dark.update((u,v) for u,_,v,_ in entry.fixtures)
            if self.crew_runs and poses and not in_tunnel:
                from pnw.line_crew import truck_lights
                truck_lights(packed,camera_x,camera_z,headlamps,street_lamps)
            from pnw.postal import exterior_lights
            for _,u,y,v,height in exterior_lights(self,x,z,8-len(street_lamps)//4,dark):
                street_lamps.extend((u-origin.x,y-origin.y,v-origin.z,height))
        lights=ctx.lib.pocket_scene_street_lamps
        lights.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_uint]
        lights.restype=None
        lights(ctx.handle,(C.c_float*len(street_lamps))(*street_lamps),len(street_lamps)//4)
        beams=ctx.lib.pocket_scene_headlamps
        beams.argtypes=[C.c_void_p,C.POINTER(C.c_float),C.c_uint]
        beams.restype=None
        beams(ctx.handle,(C.c_float*len(headlamps))(*headlamps),len(headlamps)//8)
        anchors=getattr(data,"anchors",None) if self.upload else None
        render_flags = int(high) | (int(detailed_lighting)<<1) | (int(getattr(field,'winter_snow_cover',False))<<2)
        render_flags |= self.quality.render_step(self.lighting_quality)<<3
        if self.lighting_quality=='High' and sound_region and not pixels:render_flags|=32
        if in_tunnel:render_flags|=64
        render_flags|=alerts<<7
        camp=1+int(self.story) if self.tent else 0
        if journal.sighting and not self.regional:
            from pnw.expeditions import LISTEN
            if math.dist((x,z),LISTEN)<5:camp=2
        start_draw=time.perf_counter()
        result=draw(ctx.handle,*rect,data.buffer_info()[0] if self.upload else None,self.counts[0],terrain_count if high or self.regional else base_count,
                       indices.buffer_info()[0] if self.upload else None,self.counts[1],commands,len(commands),
                       camera_x,eye,camera_z,yaw,pitch,self.age,mask,direction,self.trail.fed,render_flags,
                       C.addressof(C.c_ubyte.from_buffer(shadows)) if upload_shade and shadows is not None else None,hikers_buffer,len(hikers)//3,marker,ripple,-2 if sound_region else -1 if self.regional else int(self.lens or self.binoculars),pixels,photo_index,focal, (camp+4*self.supplies+32*int(self.camp_built)) if not self.regional else 0,self.season,self.weather+(8 if inside_shop or shelter else 0),origin.y,daylight,sun_angle,*center,stand_ptr,self.stand_count if self.regional else 0,0 if self.regional else 6*(len(channel().rows)-1),omit_first,omit_end,equipment,market,actor_count,
                       anchors.buffer_info()[0] if anchors else None,len(anchors)//4 if anchors else 0)
        # CPU time inside the GL entry point, including driver waits.
        # Forcing GPU completion here would change the pacing being measured.
        self.native_draw_ms=1000.*(time.perf_counter()-start_draw)
        self.context=ctx
        if result==-2 and high and self.quality.auto:
            self.release()
            self.quality.limit_memory()
            return ()
        if result==1 and pixels is not None:
            pixels=self.shutter=None
            self.photo_hint="View blocked";self.hint_until=self.age+1.2
        else:ctx.check(result)
        if pixels is not None:
            from pnw.wildlife_models import NAMES
            try:
                species=self.shutter.split('#')[0]
                save_photo(species,rect[2],rect[3],bytes(pixels))
                self.photo_hint=NAMES[species];self.review_key=self.shutter;self.cue=1
                if watch:watch.photo(self,journal,species)
            except OSError:self.photo_hint='Save failed'
            self.hint_until=self.age+2.
            self.shutter=None
        if self.upload:self.world=field,origin,None,terrain_count,None,spans,base_count,None
        self.upload=False
        ink=Ink(ctx,rect)
        if paused:self.notebook.draw(ink,w-2,h-3)
        elif book:
            def picture(path,box):
                bx,by,bw,bh=box
                print_photo(path,(rect[0]+bx*8,rect[1]+by*16,bw*8,bh*16))
            draw_book(ink,self.notebook,w-2,h-3,picture)
        else:
            if fly and not self.regional and not (self.binoculars or self.lens):
                fx,fz,_=fly
                fy=channel().water_height(fx,fz)
                point=project_subject(self.frame_camera[0],self.frame_camera[1],1.,('',fx,fy-origin.y+.03,fz,.3))
                if point:
                    u,v,_=point
                    rod=ctx.lib.pocket_scene_fishing_rod
                    rod.argtypes=[C.c_void_p]+[C.c_int]*4+[C.c_float]*3
                    bend=min(1.,self.fishing.tension+(.32 if self.fishing.pulling(self.age) else 0.))
                    ctx.check(rod(ctx.handle,*rect,u,v,bend))
                if self.fishing.state=='fight':
                    ink.label(1,6,'Fish running - ease line' if self.fishing.pulling(self.age) else 'Fish resting - reel',0xFFF6DA)
                    ink.label(1,7,f'Reeled {round(100*(1-self.fishing.remaining))}%   Tension',0xFFF6DA)
                    ink.fill((1,8.1,18,.36),0x283832FF)
                    ink.fill((1,8.1,18*self.fishing.tension,.36),0xFD996EFF)
            if self.outing in market_visit.DESTINATIONS.values():
                label=market_visit.outing_caption(self.outing,x,z)
                if self.outing in market_visit.FLOORS and z>3:
                    label=market_visit.FLOORS[self.outing][int(x>0)]
                if self.outing in market_visit.STREETS and self.shop_target:
                    from pnw.seattle_places import bearing_label
                    label=bearing_label(self.shop_target,x,z)
                if label:ink.label(1,h-5,label,0xFFF6DD)
            if self.golf and sound_region and math.dist((x,z),self.golf.origin)<85:
                status=f'Round complete · {self.golf.total} strokes' if self.golf.finished else f'Hole {self.golf.hole+1}/3 · {self.golf.strokes} strokes · {round(math.dist(self.golf.ball,self.golf.flag)*1.094)} yd'
                if self.golf.charge is not None:status+=f' · {self.golf.power(self.age):.0%}'
                ink.label(1,5,status,0xFFF6DD)
            if self.outing in rail.RIDES.values():
                ink.label(1,1,rail.sample(self.outing,self.ride_time)[1],0xFFEDBF)
            if self.outing in ferries.SERVICES:
                from pnw.outings import ferry_stop
                dock=ferry_stop(self.ride_time,self.outing)
                ink.label(1,1,ferries.SERVICES[self.outing].label,0xFFEDBF)
                if dock:ink.label(1,4,ferries.PORTS[dock],0xFFF6DD)
                if self.cabin_walk:
                    label={'car':'Passenger stairs · aft, port side','stairs':'Passenger stairs','cabin':'Passenger cabin · galley forward'}
                    ink.label(1,2,label[self.cabin_walk.level],0xFFF6DD)
            if not self.road and self.outing in ('wheel','market','fishshop','needle','hoh'):
                place={'wheel':'Pier 57 · Great Wheel','market':'Pike Place Market','fishshop':'Pike Place Fish Market','needle':'Space Needle','hoh':'Hoh Rain Forest'}
                label=place[self.outing]
                if self.outing=='market':
                    from pnw.street_map import neighborhood
                    label=neighborhood(math.floor(x/32),math.floor(z/32))
                if self.outing in ('market','fishshop'):
                    from pnw.seattle_places import market_shops
                    distance,name=min((math.dist((x,z),point),name) for name,point in market_shops().items())
                    if distance<=18:label=name
                    if self.shop_target:
                        from pnw.seattle_places import bearing_label
                        label=bearing_label(self.shop_target,x,z)
                ink.label(1,h-7 if self.outing in ('market','fishshop') else h-5,label,0xFFF6DD)
            if self.on_city_foot() or self.road:
                from pnw.street_map import coordinates,neighborhood
                area=getattr(field,'area_name','') or neighborhood(math.floor(x/32),math.floor(z/32))
                lat,lon=coordinates(x,z)
                ink.label(1,4,f'{area}  {lat:.4f}, {lon:.4f}'[:w-4],0xEEE8CC)
            if self.on_city_foot():
                if street.radio:
                    status='Listen' if street.queue or street.speaker is not None else f'Copy · Word {street.radio.index+1} of 3'
                    ink.label(1,6,status,0xFFD15A)
                elif self.neighborhood and self.neighborhood.entries and not self.notebook and not street.partner:
                    from pnw.block_jobs import near_box
                    box=near_box(self)
                    note=street.notice
                    if box and not (self.career.mission and self.career.mission.route):
                        note=('E · Lobby lockers · ' if box.floors>1 else 'E · Mailbox · ')+box.label
                    if note:ink.label(1,6,note[:w-18],0xFFD15A)
                elif street.notice and not street.partner:
                    ink.label(1,6,street.notice[:w-18],0xFFD15A)
            if sound_region and patrol and patrol.patrol and patrol.pursuit in ('following','Traffic stop'):
                label='* WANTED - POLICE PURSUIT' if patrol.pursuit=='following' else '* WANTED - TRAFFIC STOP'
                if patrol.pursuit=='following' and patrol.hidden_time:
                    label=f'* SEARCHING · stay hidden {math.ceil(12-patrol.hidden_time)}s'
                ink.label(1,3,label[:w-4],0xFFD15A)
            if self.road:
                if not self.radio_ride:ink.label(1,1,self.road.hint(),0xFFEDBF)
                if self.road.fuel_use:
                    from pnw.fuel import gauge
                    ink.label(1,2,gauge(self)[:w-18],0xFFD15A if self.road.fuel<.15 else 0xFFEDBF)
                if self.vehicle_slip:
                    instruction='Drive down the ramp to shore' if self.vehicle_slip.unloading else 'Drive up the striped ferry ramp'
                    ink.label(1,3,instruction,0xFFEDBF)
                if self.road.actor_kind==9:
                    label='Traffic stop active' if self.road.stop_target is not None else 'Siren on' if self.road.siren else 'J: siren   K: stop car ahead'
                    ink.label(1,6,label[:w-4],0xFFEDBF)
                self.road.draw_minimap(ink,w-2,h-3,getattr(self.neighborhood,"scenery_path",None))
                if self.neighborhood and abs(self.road.speed)<12 and not self.road.fuel_use:
                    place=self.neighborhood.nearby(x,z)
                    if place:ink.label(1,2,place[:w-4],0xEEE8CC)
            if sound_region and not self.road and (self.glider or self.outing in (*ferries.SERVICES,*rail.RIDES.values())):
                from pnw.outings import draw_vehicle_map
                if not getattr(self.glider,'menu',False):
                    draw_vehicle_map(ink,w-2,h-3,x,z,getattr(self.glider,'heading',yaw),getattr(self.glider,'speed',0.))
            if self.radio_ride:self.radio_ride.draw(self,ink,w-2)
            elif self.glider:self.glider.draw(ink,w-2,h-3)
            if getattr(self.glider,'coastal_target',None):
                ink.label(1,8,coastal_sites.navigation(self.glider.coastal_target,x,z)[:w-4],0xFFEDBF)
            if self.climb:self.climb.draw(ink,w-2,h-3)
            if self.winter_gear:
                ink.label(1,2,f'{self.winter_gear.kind} · {self.winter_gear.speed*3.6:.0f} km/h',0xFFEDBF)
            if self.ski:self.ski.draw(ink,w-2,h-3,*self.frame_camera,lambda px,pz:self.walk_height(px,pz)-origin.y)
            for action,label,box in self.walk_tools(w-2,h-3):
                if action=='mirror' and not label:continue
                if self.glider and self.glider.menu:
                    bx,by,bw,bh=box
                    ink.label(bx+(bw-len(label))/2,by+(bh-1)/2,label,0xFFF6DA)
                else:ink.button(box,label)
                if self.ski and action=='brake':
                    bx,by,bw,bh=box
                    if self.ski.mode=='ski':
                        for offset in (.7,1.6):ink.fill((bx+offset,by+bh/2-.6,.55,1.2),0xFFE3AAFF)
                    else:
                        for i in range(4):ink.fill((bx+.7+i*.3,by+bh/2-.6+i*.12,.32,1.2-i*.24),0xD3EDD5FF)
            if watch and self.lens and watch.at_hide(self,journal.stage) and watch.still<2:
                ink.label(1,7,'Hold still · %.1fs'%max(.1,2-watch.still),0xFFF6DA)
            if self.age<self.hint_until and self.photo_hint:
                if self.on_city_foot():ink.fill((.5,5,min(w-2,len(self.photo_hint)+1),1.1),0x122024DA)
                ink.label(1,5,self.photo_hint[:w-2],0xFFF6DA)
            elif self.on_city_foot() and (relief:=municipal.near(self)):
                ink.label(1,5,('E · '+('Resume ' if relief.claimed else 'Take over ')+relief.name)[:w-2],0xFFF6DA)
            elif self.foot_contacts.status and (self.road or self.on_city_foot()):
                ink.label(1,5,self.foot_contacts.status[:w-2],0xFFF6DA)
            elif (self.lens or self.binoculars) and self.focus_key:
                from pnw.wildlife_models import NAMES
                subject=next(s for s in spotting if s[0]==self.focus_key)
                u,v,_=project_subject(self.frame_camera[0],self.frame_camera[1],self.zoom,subject)
                cx=max(1.2,min(w-3.2,u*(w-2)))
                cy=max(.8,min(h-3.8,v*(h-3)))
                for offset in (-1.,1.):
                    ink.fill((cx+offset,cy-.36,.16,.72),0xFFE6A4FF)
                label=NAMES.get(self.focus_key.split('#')[0],self.focus_key)[:w-4]
                from pnw.expeditions import CANOPY
                if journal.trip==CANOPY and journal.listen:label=journal.hint(self)[:w-4]
                ink.fill((1,5,len(label)+1,1.2),0x1E352CDB)
                ink.label(1.5,5,label,0xFFF6DA)
            elif self.on_city_foot() and not (street.partner or self.lens or self.binoculars):
                from pnw.road_recovery import parking_label
                nearby_car=min(((math.hypot(car.x-x,car.z-z),car) for car in self.parked_cars
                                if abs(car.x-x)<5 and abs(car.z-z)<5 and car.has_car_camera
                                and abs(self.parked_level(car)-self.walk_height(x,z))<1.5),
                               key=lambda item:item[0],default=None)
                if nearby_car and nearby_car[0]<5:
                    label=parking_label(nearby_car[1],self.age)
                    ink.fill((.5,5,min(w-2,len(label)+1),1.1),0x122024DA)
                    ink.label(1,5,label[:w-2],0xFFF6DA)
            if scanning and not (street.partner or self.lens or self.binoculars):
                radio.draw(ink,w-2,10.6 if self.food_order or self.sale or self.work_order or self.career.target else 7.5)
            if self.sale and (self.road or self.on_city_foot()) and not self.food_order:
                ink.fill((1,7.4,min(w-18,45),2.9),0x122024ED)
                ink.label(1.5,7.65,f'Chop shop · ${self.sale.value()}',0xFFD15A)
                ink.label(1.5,8.9,self.sale.status(self)[:w-20],0xFFF6DA)
            mission=self.career.mission
            viewport=(camera_x,eye,camera_z,yaw,pitch),self.frame_camera[1]
            if scouting:
                ink.label((w-2)/2-2.5,(h-3)/2-.5,'[   ]',0x95F8DF)
                status=self.scout.status(self)
                ink.label((w-2-len(status))/2,1,status,0x95F8DF)
                if w>=76:ink.label(21,h-5,'Move L / WASD   Look R / arrows   B / R recall',0x95F8DF)
            if mission and self.road:
                for key in self.traffic.formation:
                    b=self.traffic.bodies.get(key)
                    if not b:continue
                    tag=project_subject(*viewport,1.,('car',b.x,b.elevation-origin.y+2.6,b.z,1.))
                    if tag and .04<tag[0]<.96 and .04<tag[1]<.95:
                        ink.label(tag[0]*(w-2)-1,tag[1]*(h-3),'[+]',0x8FEAFB)
            if mission and mission.incoming and 'Motion sensor' in self.career.active:
                ink.label(1,13.6 if scanning else 10.6,'Motion · '+'  '.join(f'{abs(30-at)/2:.1f}s' for _,at in mission.incoming),0xFFBB66)
            if self.career.waypoint and not (self.work_order or self.food_order or self.career.target):
                from pnw.shop_counter import delivery_guide
                name,direction=delivery_guide(self.career.waypoint,x,z,yaw)
                if math.dist((x,z),self.career.waypoint[1:])<12:
                    direction='Pause > Sandbox > Build' if name=='Your lot' else 'Pause > Career > Garage'
                ink.fill((.5,7.4,42,2.9),0x122024ED)
                ink.label(1.5,7.65,name[:40],0xFFD15A)
                ink.label(1.5,8.9,direction,0xFFF6DA)
            elif (self.career.household.order>=0 and (self.on_city_foot() or self.road)
                  and not (self.work_order or self.food_order or self.career.target or self.sale or scanning or self.notebook)):
                title,step=self.career.household.guide(self,x,z,yaw)
                ink.fill((.5,7.4,46,2.9),0x122024ED)
                ink.label(1.5,7.65,title[:44],0xFFD15A)
                ink.label(1.5,8.9,step[:44],0xFFF6DA)
            job=self.work_order
            order=(job.name,job.x,job.z) if job else self.food_order or self.career.target
            if self.career.target:job=self.career
            if order and (self.road or self.on_city_foot()) and not (self.lens or self.binoculars):
                room=self.shop_counter()
                if not self.road and (mission or not room) and not (mission and mission.at_equipment):
                    _,u,v=(mission.guide if mission else None) or order
                    if math.hypot(u-camera_x,v-camera_z)<55:
                        height=1. if mission and not scouting and (mission.house or mission.route) else 2.4
                        marker=project_subject(*viewport,1.,('door',u,self.walk_height(u,v)-origin.y+height,v,1.))
                        if marker and .04<marker[0]<.96 and .04<marker[1]<.95:
                            bx,by=marker[0]*(w-2),marker[1]*(h-3)
                            ink.fill((bx-1.6,by-1.5,3.2,1.5),0x122024EA)
                            ink.label(bx-.5,by-1.25,'!' if mission else '$',0xFFD15A)
                            ink.fill((bx-.15,by,.3,.7),0xFFD15AFF)
                ox,oz=(camera_x,camera_z) if scouting else (x,z)
                draw_delivery(ink,order,job.pay if job else self.delivery_pay,ox,oz,yaw,room,bool(self.road),w-2,job)
            if on_trip and not (self.notebook or self.binoculars or self.lens or self.radio_ride):
                ink.label(1,8,fieldbook.hint(self)[:w-5],0xFFF6DA)
            if watch and not (self.notebook or self.binoculars or self.lens or self.radio_ride):
                text=watch.condition()[:w-6]
                ink.fill((1,9,len(text)+1,1.3),0x173B32EE)
                ink.label(1.5,9,text,0xFFF6DA)
            if not self.radio_ride and (self.path_search or self.path_steps):
                tip='Finding a trail…' if self.path_search else f'{self.path_name.capitalize()} · {math.dist(self.path_steps[-1],(x,z)):.0f} m'
                ink.fill((1,7,len(tip)+1,1.3),0x254137EE)
                ink.label(1.5,7,tip,0xFFF6DA)
            elif self.gathering and not self.regional and not self.camp_built:
                remaining=[(name,px,pz) for i,(name,px,pz) in enumerate(SUPPLIES) if not self.supplies & (1<<i)]
                name,px,pz=min(remaining,key=lambda item:math.hypot(item[1]-x,item[2]-z)) if remaining else ('Camp',*CAMP)
                dist=math.hypot(px-x,pz-z)
                angle=math.atan2(px-x,pz-z)-self.camera[2]
                bearing=('ahead','right','behind','left')[round(angle/(math.pi/2))%4]
                tip=f'{name.capitalize()}  {dist:.0f} m {bearing}'
                ink.fill((1,7,len(tip)+1,1.3),0x254137EE)
                ink.label(1.5,7,tip,0xFFF6DA)
            elif (journal.trip and not (self.career.target or self.work_order or self.food_order or self.sale
                    or self.career.waypoint or self.radio_ride or scanning or self.debug_overlay or self.notebook
                    or self.lens or self.binoculars or self.glider or self.climb or self.career.household.order>=0)):
                tip=journal.hint(self)[:w-6]
                ink.fill((1,7,len(tip)+1,1.3),0x173B32EE)
                ink.label(1.5,7,tip,0xFFF6DA)
            if self.debug_overlay:
                place='Terrain pack' if self.outing=='terrain-pack' else 'Summit' if self.regional else 'Ohanapecosh'
                lines=(f'{place}  t={self.age:.1f}s',f'E {x:+.1f}  N {z:+.1f} m',
                       f'Elev {eye+origin.y-1.25:.1f} m',f'Heading {round(math.degrees(self.camera[2]))%360:03d}  Pitch {math.degrees(self.camera[3]):+.0f}')
                top=max(1,h-11)
                ink.fill((.5,top-.15,min(w-3,max(map(len,lines))+1),4.3),0x10251EF0)
                for row,line in enumerate(lines):ink.label(1,top+row,line[:w-4],0xFFF6DA)
        self.pixel_jobs+=1;self.pixel_frames+=1
        return rect
