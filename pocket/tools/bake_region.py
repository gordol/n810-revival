"""Build Pocket's offline scenery database from an OSM or Overture GeoJSON sequence."""
import argparse
from collections import Counter,defaultdict
from contextlib import nullcontext
import json
from pathlib import Path
import sqlite3
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from geojson_sequence import geojson_features
from pnw.building_profile import dimensions,metres
from pnw.waterways import channel_width,channels
from pnw.terrain import layout, pixel
from bake_parking import Parking
from bake_housing import AreaMask, ResidentialAreas, classify_workplaces, postal_tags, attach_numbers
from bake_walkways import sidewalk_quads,row_trees

# A facility can occupy an ordinary industrial building. Keep the surveyed
# structure, workplace and customer-facing tenant as distinct attributes.
def facility_type(props):
    for key in ('telecom','industrial','building:use','building'):
        value=props.get(key)
        if value in ('data_center','data_centre','datacenter','datacentre'):
            return key+'='+value
    if props.get('telecom') in ('exchange','central_office'):return 'telecom='+props['telecom']
    if props.get('power')=='plant':return 'power=plant'
    return ''


def place_type(props,facility=None):
    if props.get('amenity')=='fuel':return 'amenity=fuel'
    if props.get('highway')=='services':return 'highway=services'
    if props.get('sport')=='climbing' and props.get('leisure') in ('fitness_centre','sports_centre'):
        return 'sport=climbing'
    if facility is None:facility=facility_type(props)
    for key in ('shop','amenity','tourism'):
        if props.get(key):return key+'='+str(props[key])
    if facility:return facility
    for key in ('office','craft','leisure','public_transport'):
        if props.get(key):
            return key+'='+str(props[key])
    if props.get('railway')=='station':return 'railway=station'
    if props.get('aeroway')=='terminal':return 'aeroway=terminal'
    if props.get('healthcare'):return 'healthcare='+props['healthcare']
    primary=(props.get('categories') or {}).get('primary','')
    return 'category='+primary if primary else ''


def interior_point(polygons):
    """Pick the widest interior span on a component midline, excluding holes."""
    best=None
    for polygon in polygons:
        ys=[p[1] for p in polygon[0]]
        y=(min(ys)+max(ys))/2
        cuts=sorted(a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1])
                    for ring in polygon for a,b in zip(ring,ring[1:])
                    if (a[1]>y)!=(b[1]>y))
        for left,right in zip(cuts[::2],cuts[1::2]):
            candidate=(right-left,(left+right)/2,y)
            if best is None or candidate>best:best=candidate
    return best[1:] if best else None


def farm_sites(polygon,project,kind):
    """Choose a few repeatable sites with room inside the enclosure, including its holes."""
    import math
    import random
    rings=[[project(*p[:2]) for p in ring] for ring in polygon if len(ring)>=4]
    if not rings:return
    edges=[(a,b) for ring in rings for a,b in zip(ring,ring[1:]) if a!=b]
    if not edges:return
    xs,zs=zip(*rings[0])
    rng=random.Random(min(xs)*73856093 ^ min(zs)*19349663)
    margin=18 if kind=='cattle' else 8
    sites=[]
    for _ in range(48):
        x,z=rng.randint(min(xs),max(xs)),rng.randint(min(zs),max(zs))
        if not sum((a[1]>z)!=(b[1]>z) and x<a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1])
                   for a,b in edges)%2:continue
        for (ax,az),(bx,bz) in edges:
            dx,dz=bx-ax,bz-az
            t=max(0.,min(1.,((x-ax)*dx+(z-az)*dz)/(dx*dx+dz*dz)))
            if math.hypot(x-ax-t*dx,z-az-t*dz)<margin:break
        else:
            if all(math.hypot(x-u,z-v)>3*margin for u,v in sites):
                sites.append((x,z))
                yield x,z
                if len(sites)>=6:return


def build(files,target,*,buildings=(),places=(),municipal_curbs=None):
    cx,cy,spacing=layout('sound')
    def project(lon,lat):
        x,y=pixel(lat,lon,9)
        return round((x-cx)*spacing*5),round((cy-y)*spacing*5)
    # Older programmatic callers explicitly request the Seattle supplement by flag.
    if municipal_curbs is True:
        from seattle_curbs import cached_inventory
        municipal_curbs=cached_inventory()
    db=sqlite3.connect(target)
    db.execute('CREATE TABLE features (tx INTEGER,tz INTEGER,model TEXT,data BLOB)')
    from bake_details import Details
    details_index=Details()
    housing=ResidentialAreas(db)
    db.execute('CREATE TEMP TABLE postal(i,j,x,z,num,street,postcode)')
    workplaces={use:AreaMask() for use in ('retail','industrial','commercial')}
    db.execute('CREATE TEMP TABLE possible_workplaces(id INTEGER,x INTEGER,z INTEGER,area REAL)')
    from curb_inventory import CurbInventory
    parking=Parking(CurbInventory(project,municipal_curbs) if municipal_curbs else None)
    counts=Counter()
    def store(x,z,kind,data):
        counts[kind]+=1
        return db.execute('INSERT INTO features VALUES (?,?,?,?)',(x//5120,z//5120,kind,
                   zlib.compress(json.dumps(data,separators=(',',':')).encode(),1)))
    sidewalks=defaultdict(list)
    pending=0
    def flush_walkways():
        for (tx,tz),quads in sidewalks.items():
            store(tx*5120,tz*5120,'sidewalk',quads)
        sidewalks.clear()
    inputs = [(file, 'tagged') for file in files]
    inputs.extend((file, 'building') for file in buildings)
    inputs.extend((file, 'place') for file in places)
    for file, layer in inputs:
        with (nullcontext(file) if hasattr(file, 'read') else file.open('rb')) as source:
            for feature in geojson_features(source):
                props=feature['properties'];geometry=feature['geometry']
                if not geometry:continue
                source_id=None
                if props.get('@type') in ('node','way','relation') and str(props.get('@id','')).isdecimal():
                    source_id=f"{props['@type']}/{props['@id']}"
                coords=geometry['coordinates'];kind=geometry['type']
                if kind=='Point' and props.get('addr:housenumber'):
                    x,z=project(*coords[:2])
                    address=postal_tags(props)
                    if 'number' in address:
                        db.execute('INSERT INTO postal VALUES(?,?,?,?,?,?,?)',
                                   (x//320,z//320,x,z,address['number'],address.get('street',''),address.get('postcode','')))
                if (kind=='Point' and props.get('entrance') in ('main','yes','shop')
                        and props.get('access','yes') in ('yes','customers','permissive') and str(props.get('level',0))=='0'):
                    x,z=project(*coords[:2])
                    store(x,z,'entrance',[x,z])
                details_index.observe(props,kind,coords,project,source_id)
                parking.observe(props,kind,coords,project)
                name=props.get('name') or (props.get('names') or {}).get('primary','')
                if kind in ('Polygon','MultiPolygon'):
                    for polygon in coords if kind=='MultiPolygon' else [coords]:
                        if (props.get('amenity')=='parking' and props.get('parking','surface')=='surface'
                                and not props.get('building') and str(props.get('level',0))==str(props.get('layer',0))=='0'
                                and props.get('surface','asphalt') in ('asphalt','concrete','paved','paving_stones')
                                and polygon and 4<=len(polygon[0]) and sum(map(len,polygon))<=256):
                            rings=[[project(*pt[:2]) for pt in ring] for ring in polygon]
                            xs,zs=zip(*rings[0])
                            lot='unlit_parking_lot' if props.get('lit')=='no' else 'parking_lot'
                            store((min(xs)+max(xs))//2,(min(zs)+max(zs))//2,lot,rings)
                        cover=props.get('landuse')
                        if props.get('lit')!='no' and (cover=='port' or props.get('industrial') in ('port','terminal')
                                or props.get('harbour') in ('yes','industrial','container','cargo')
                                or (props.get('lit')=='yes' and (cover in ('industrial','railway','retail')
                                    or props.get('man_made')=='pier' or props.get('leisure')=='pitch'))):
                            from pnw.district_lighting import rim
                            for u,v in rim([project(*pt[:2]) for pt in polygon[0]],850):
                                store(round(u),round(v),'yard_light',[round(u),round(v)])
                        species=props.get('animal_keeping') or props.get('animal','')
                        farm={'chicken':'chickens','chickens':'chickens','cattle':'cattle','sheep':'sheep'}.get(species)
                        if props.get('building') or (not props.get('animal_keeping') and
                                cover not in ('animal_keeping','farmyard','meadow','farmland','pasture')):farm=None
                        if cover=='flowerbed' or props.get('garden:type')=='flower_garden':farm='flowers'
                        if farm:
                            for x,z in farm_sites(polygon,project,farm):store(x,z,'farm_site',[x,z,farm])
                        if cover=='residential':housing.add(polygon,project)
                        if cover in workplaces:workplaces[cover].add(polygon,project)
                        if props.get('leisure')=='garden' and len(polygon)==1:
                            ring=[project(*p[:2]) for p in polygon[0][:-1]]
                            if 3<=len(ring)<=80:
                                x=sum(p[0] for p in ring)//len(ring);z=sum(p[1] for p in ring)//len(ring)
                                store(x,z,'garden',ring)
                if kind=='LineString':
                    points=[project(*p[:2]) for p in coords]
                    if props.get('highway') in ('residential','living_street'):housing.street(points)
                    if (props.get('highway') in ('residential','living_street','primary','secondary','tertiary','unclassified','service')
                            and props.get('service') not in ('driveway','parking_aisle') and not (props.get('bridge') or props.get('tunnel'))):
                        details_index.street(points)
                        if details_index.spans>=50000:details_index.flush(store)
                    if props.get('waterway') and props.get('tunnel')=='culvert':
                        for (a,b),(c,d) in zip(points,points[1:]):
                            # A road midpoint can be 24 m past a tile edge.
                            for i in range((min(a,c)-240)//5120,(max(a,c)+240)//5120+1):
                                for j in range((min(b,d)-240)//5120,(max(b,d)+240)//5120+1):
                                    store(i*5120,j*5120,'culvert',[a/10,b/10,c/10,d/10])
                    if props.get('waterway') and (width:=channel_width(props)):
                        reaches=defaultdict(list)
                        for a,b in channels(points,width):
                            reaches[(a[0]+b[0])//10240,(a[1]+b[1])//10240].append((a,b))
                        for (tx,tz),lines in reaches.items():store(tx*5120,tz*5120,'waterway',lines)
                    for corners in sidewalk_quads(points,props):
                        x=sum(u for u,v in corners)//4;z=sum(v for u,v in corners)//4
                        sidewalks[x//5120,z//5120].append(corners)
                        parking.protect_curb(tuple(reversed(corners)))
                        pending+=1
                        if pending==4096:
                            flush_walkways()
                            pending=0
                    if props.get('natural')=='tree_row':
                        for x,z in row_trees(points):
                            store(x,z,'tree',[x,z,'',props.get('leaf_type',''),props.get('leaf_cycle','')])
                facility=facility_type(props)
                category=place_type(props,facility)
                if category or layer=='place':
                    label=name or props.get('brand') or ''
                    if not label and category.startswith('healthcare='):
                        label=category.partition('=')[2].replace('_',' ').title()
                    if not label and facility and category==facility:
                        label=facility.partition('=')[2].replace('_',' ').title()
                    if not label and props.get('shop') not in (None,'yes','vacant'):
                        label=props['shop'].replace('_',' ').title()
                    if not label and category in ('amenity=fuel','highway=services'):
                        label='Fuel' if category=='amenity=fuel' else 'Travel Center'
                    if not label and category in ('amenity=ferry_terminal','public_transport=station','public_transport=platform','amenity=bus_station'):
                        label=category.split('=')[1].replace('_',' ').title()
                    if label:
                        anchor=None
                        if kind=='Point':anchor=coords[:2]
                        elif kind in ('Polygon','MultiPolygon'):
                            anchor=interior_point([coords] if kind=='Polygon' else coords)
                        if anchor:
                            x,z=project(*anchor)
                            cuisine=props.get('cuisine','')
                            brand=props.get('brand','')
                            info=[cuisine,brand,source_id] if source_id else [cuisine,brand] if brand else [cuisine] if cuisine else []
                            if props.get('opening_hours'):
                                info=[cuisine,brand,source_id or '',str(props['opening_hours'])[:256]]
                            if props.get('lit')=='no':
                                info=[cuisine,brand,source_id or '',str(props.get('opening_hours',''))[:256],'no']
                            store(x,z,'place',[x,z,label,category]+info)
                if kind=='Point':
                    if props.get('highway')=='traffic_signals':model='signal'
                    elif props.get('highway')=='street_lamp':
                        x,z=project(*coords[:2])
                        solar=props.get('power_source')=='solar' or props.get('solar')=='yes'
                        store(x,z,'street_lamp',[x,z,props.get('lamp_mount',''),props.get('lamp_type',''),props.get('height','')]+([True] if solar else []))
                        continue
                    elif props.get('natural')=='tree':model='tree'
                    else:continue
                    x,z=project(*coords[:2])
                    details=([props.get('leaf_type',''),props.get('leaf_cycle','')] if model=='tree'
                             else [props.get('traffic_signals','')])
                    store(x,z,model,[x,z,name,*details])
                elif kind in ('MultiPolygon','Polygon') and props.get('building:part') in (None,'no') and (layer=='building' or 'building' in props or props.get('subtype')=='building' or 'num_floors' in props or props.get('parking')=='multi-storey'):
                    if props.get('building')=='no':continue
                    for polygon in coords if kind=='MultiPolygon' else [coords]:
                        ring=[project(*p[:2]) for p in polygon[0][:-1]]
                        if len(ring)<3:continue
                        x=sum(p[0] for p in ring)//len(ring);z=sum(p[1] for p in ring)//len(ring)
                        if parking.inventory:
                            xs,zs=zip(*ring)
                            l,r,b,t=min(xs),max(xs),min(zs),max(zs)
                            parking.protect_curb(((l,b),(r,b),(r,t),(l,t)))
                        model='garage' if props.get('parking')=='multi-storey' else 'building'
                        use=props.get('building:use') or props.get('building') or props.get('class') or ''
                        tags={key:props[source] for key,source in (('wall_color','building:colour'),
                              ('roof_color','roof:colour'),('roof','roof:shape'),('wall_material','building:material'),
                              ('roof_material','roof:material'),('year','start_date'),
                              ('roof_orientation','roof:orientation'),('roof_levels','roof:levels'),
                              ('roof_direction','roof:direction')) if props.get(source)}
                        height,surveyed=dimensions(props,ring,tags,
                            'retail' if props.get('shop') and use in ('','yes','building') else use)
                        row=[height,[[px-x,pz-z] for px,pz in ring],x,z,len(polygon)==1]
                        try:
                            clearance=metres(props.get('min_height')) or float(props.get('building:min_level',0))*3.15
                            # Preserve the distinction between a physical dimension
                            # and the old five-metre road clearance assumption.
                            if clearance==5.:tags['measured_clearance']=True
                            if not clearance and int(props.get('layer',0))>0:clearance=5.
                            if 0<clearance<500:tags['clearance']=clearance
                        except (TypeError,ValueError):pass
                        if use and use not in ('yes','building'):
                            tags['use']=use
                        elif props.get('shop'):
                            tags['use']='retail'
                        if surveyed:tags['survey_height']=True
                        if facility:tags['facility']=facility
                        if use in ('warehouse','industrial','manufacture','factory','hangar'):
                            if use=='warehouse':tags['workplace']='warehouse'
                            if use in ('manufacture','factory'):tags['workplace']='factory'
                            tags['use']='industrial'
                        structure=props.get('building')
                        if structure and structure!='yes' and (structure!=tags.get('use') or props.get('building:use')):
                            tags['structure']=structure
                        if use in ('barn','farm_auxiliary'):tags['workplace']='farm'
                        if use in ('house','detached','bungalow','semidetached_house','terrace','cabin'):
                            tags.update(home=use,year=props.get('start_date',''))
                        basement=props.get('basement')
                        if basement:tags['basement']=basement
                        elif 'building:levels:underground' in props:
                            depth=str(props['building:levels:underground'])
                            if depth.isdecimal():tags['basement']='yes' if int(depth)>0 else 'no'
                        architecture=props.get('building:architecture') or props.get('building:style')
                        if architecture in ('split_level','split-level','split_entry','split_foyer'):
                            tags['split_entry']=True
                        tags.update(postal_tags(props))
                        if source_id:tags['osm']=source_id
                        if tags:row.append(tags)
                        record=store(x,z,model,row)
                        if use=='yes' and props.get('building')=='yes' and not category and not name and model=='building' and height<=18 and len(polygon)==1:
                            # Exclude sheds, large buildings and long industrial footprints.
                            area=abs(sum(a*d-b*c for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1])))/200
                            xs,zs=zip(*ring)
                            if area>=65:
                                db.execute('INSERT INTO possible_workplaces VALUES(?,?,?,?)',(record.lastrowid,x,z,area))
                            if height<=10 and 44<=area<=365 and max(max(xs)-min(xs),max(zs)-min(zs))<=320:
                                db.execute('INSERT INTO possible_homes VALUES(?,?,?)',(record.lastrowid,x,z))
    flush_walkways()
    parking.finish(store)
    housing.finish(db,workplaces)
    classify_workplaces(db,workplaces)
    attach_numbers(db)
    details_index.finish(db,store)
    db.execute('CREATE INDEX tiles ON features(tx,tz)')
    db.commit();db.close()
    return counts

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path);p.add_argument('geojsonseq',nargs='*',type=Path)
    p.add_argument('--overture-buildings', action='append', type=Path, default=[],
                   help='GeoJSON sequence exported from the Overture building layer')
    p.add_argument('--overture-places', action='append', type=Path, default=[],
                   help='GeoJSON sequence exported from the Overture place layer')
    p.add_argument('--municipal-curbs',type=Path,help='Prepared municipal curb inventory to supplement OSM parking')
    args=p.parse_args()
    if not (args.geojsonseq or args.overture_buildings or args.overture_places):
        p.error('supply at least one input sequence')
    print(build(args.geojsonseq,args.output,buildings=args.overture_buildings,places=args.overture_places,
                municipal_curbs=args.municipal_curbs))
