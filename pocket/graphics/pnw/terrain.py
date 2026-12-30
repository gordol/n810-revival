"""Offline georeferenced outings using Mapzen Terrarium elevation tiles."""
from array import array
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import URLError
import zlib

# Centre, zoom, source pixels per vertex, columns and rows.
GRIDS={'sound':(47.23,-122.18,9,2,241,289),'hoh':(47.861,-123.935,15,2,257,257)}

def pixel(lat,lon,zoom):
    scale=256*(1<<zoom)
    return (lon+180)*scale/360,(1-math.asinh(math.tan(math.radians(lat)))/math.pi)*scale/2

def layout(region):
    lat,lon,zoom,step,nx,nz=GRIDS[region]
    cx,cy=map(round,pixel(lat,lon,zoom))
    spacing=40075016.686*math.cos(math.radians(lat))*step/(256*(1<<zoom))
    return cx,cy,spacing

def location(region,lat,lon):
    _,_,zoom,step,_,_=GRIDS[region]
    cx,cy,spacing=layout(region)
    px,py=pixel(lat,lon,zoom)
    return (px-cx)*spacing/step,(cy-py)*spacing/step

def convert(region,folder):
    from PIL import Image
    _,_,_,step,nx,nz=GRIDS[region]
    cx,cy,_=layout(region)
    values=array('h')
    tiles={}
    for row in range(nz):
        py=cy+(nz//2-row)*step
        for col in range(nx):
            px=cx+(col-nx//2)*step
            key=px//256,py//256
            if key not in tiles:
                with Image.open(folder/f'{key[0]}-{key[1]}.png') as im:
                    if im.size!=(256,256):raise ValueError('Invalid elevation tile')
                    tiles[key]=im.convert('RGB')
            r,g,_=tiles[key].getpixel((px%256,py%256))
            values.append(256*r+g-32768)
    if sys.byteorder!='little':values.byteswap()
    (folder/'grid').write_bytes(zlib.compress(values.tobytes()))

def elevations(region):
    from data_paths import rainier_cache
    _,_,zoom,step,nx,nz=GRIDS[region]
    cx,cy,_=layout(region)
    dest=rainier_cache()/f'{region}-terrarium-v1.i16.zlib'
    def read(path):
        data=array('h')
        data.frombytes(zlib.decompress(path.read_bytes()))
        if len(data)!=nx*nz:raise ValueError('Incomplete outing grid')
        if sys.byteorder!='little':data.byteswap()
        if region=='sound':
            from struct import unpack_from
            try:packed=(rainier_cache()/'lake-overview.i16.zlib').read_bytes()
            except FileNotFoundError:return data
            overview=zlib.decompress(packed)
            left,bottom,width,height=unpack_from('<4H',overview)
            values=array('h')
            values.frombytes(overview[8:])
            if sys.byteorder!='little':values.byteswap()
            if len(values)!=width*height or left+width>nx or bottom+height>nz:raise ValueError('Invalid lake overview')
            for j in range(height):
                start=(bottom+j)*nx+left
                data[start:start+width]=values[j*width:(j+1)*width]
        return data
    try:return read(dest)
    except (FileNotFoundError,zlib.error,ValueError):pass
    if region=='sound' and offline():raise FileNotFoundError(f'Missing regional elevation overview: {dest}')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder=Path(tmp)
        def fetch(key):
            x,y=key
            url=f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{x}/{y}.png'
            with urlopen(url,timeout=15) as stream:data=stream.read(300001)
            if len(data)>300000:raise ValueError('Oversize elevation tile')
            (folder/f'{x}-{y}.png').write_bytes(data)
        cols=range((cx-nx//2*step)//256,(cx+nx//2*step)//256+1)
        rows=range((cy-nz//2*step)//256,(cy+nz//2*step)//256+1)
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(fetch,((x,y) for x in cols for y in rows)))
        convert(region,folder)
        result=read(folder/'grid')
        (folder/'grid').replace(dest)
        return result

# Tile keys use the original cache coordinate system (two steps per tile).
PATCH_WIDTH=8192
PATCH_STEP=4096
PATCH_LIMIT=1024**3

# A 5:6 export matches the 240 by 288 Sound grid cells.
IMAGE_SIZE=(1280,1536)

def aerial_url(patch=None,pixels=1024,width=PATCH_WIDTH):
    _,_,zoom,step,nx,nz=GRIDS['sound']
    cx,cy,_=layout('sound')
    world=40075016.68557849
    scale=world/(256*(1<<zoom))
    x=cx*scale-world/2
    y=world/2-cy*scale
    w=(nx-1)*step*scale/2
    h=(nz-1)*step*scale/2
    size=IMAGE_SIZE
    if patch is not None:
        _,_,spacing=layout('sound')
        projection=step*scale/spacing
        x+=patch[0]*PATCH_STEP*projection
        y+=patch[1]*PATCH_STEP*projection
        w=h=width*projection/2
        size=(pixels,pixels)
    args={'bbox':','.join(map(str,(x-w,y-h,x+w,y+h))),'bboxSR':3857,
          'imageSR':3857,'size':','.join(map(str,size)),'format':'jpg','f':'image'}
    return 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/export?'+urlencode(args)

def decode_aerial(folder,size=IMAGE_SIZE):
    from PIL import Image
    with Image.open(folder/'image.jpg') as im:
        if im.size!=size:raise ValueError('Unexpected aerial extent')
        rgb=im.convert('RGB').transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        (folder/'rgb').write_bytes(rgb.tobytes())

def use_installed_pack():
    """Prefer the last installed Sound pack on ordinary desktop launches."""
    from data_paths import rainier_cache
    if any(k in os.environ for k in ('POCKET_TERRAIN_STREAM','POCKET_TERRAIN_OFFLINE',
                                      'TERRAIN_AERIAL','TERRAIN_MEDIUM_DEM','TERRAIN_FINE_DEM')):
        return
    try:
        config=json.loads((rainier_cache()/'terrain-pack.json').read_text())
        folder=Path(config['directory'])
        area=config['area']
        if area not in ('sound','uw'):return
        sources={key:folder/f'{area}-{layer}.vrt' for key,layer in
                 (('TERRAIN_AERIAL','aerial'),('TERRAIN_MEDIUM_DEM','medium'),('TERRAIN_FINE_DEM','fine'))}
        if not all(sources[key].is_file() for key in ('TERRAIN_AERIAL','TERRAIN_MEDIUM_DEM')):return
    except (OSError,KeyError,TypeError,ValueError):
        return
    os.environ.update({key:str(path) for key,path in sources.items() if path.is_file()})
    manifest=folder/f'{area}-inventory-v2.json'
    if manifest.is_file():os.environ['TERRAIN_SURVEY_INDEX']=str(manifest)
    os.environ.update(POCKET_TERRAIN_STREAM='1',POCKET_TERRAIN_OFFLINE='1')


def refresh_live_pack():
    folder=Path(os.environ['TERRAIN_LIVE_PACK'])
    area=os.environ.get('TERRAIN_AREA','sound')
    changed=False
    for variable,suffix in (('TERRAIN_AERIAL','aerial.vrt'),('TERRAIN_SURVEY_INDEX','inventory-v2.json'),
                            ('TERRAIN_MEDIUM_DEM','medium.vrt'),('TERRAIN_FINE_DEM','fine.vrt')):
        path=folder/f'{area}-{suffix}'
        if os.environ.get(variable)!=str(path) and path.is_file():
            os.environ[variable]=str(path)
            changed=True
    return changed


def offline():
    return os.environ.get('POCKET_TERRAIN_OFFLINE')=='1' or os.environ.get('POCKET_TERRAIN_ON_DEMAND')=='1'


def sound_aerial(*,local_only=False):
    from data_paths import rainier_cache
    dest=rainier_cache()/'sound-usgs-1280x1536-v1.rgb'
    expected=math.prod(IMAGE_SIZE)*3
    def read(path):
        if path.stat().st_size!=expected:raise ValueError('Incomplete aerial texture')
        return bytearray(path.read_bytes())
    try:return read(dest)
    except (FileNotFoundError,ValueError):pass
    if local_only or offline():return None
    # A cached heightfield remains playable when the imagery server is offline.
    try:
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            folder=Path(tmp)
            with urlopen(aerial_url(),timeout=12) as stream:data=stream.read(expected+1)
            if len(data)>expected:return None
            (folder/'image.jpg').write_bytes(data)
            decode_aerial(folder)
            rgb=read(folder/'rgb')
            (folder/'rgb').replace(dest)
            return rgb
    except (OSError,ValueError,URLError,subprocess.SubprocessError):return None


def relief_url(key,width=PATCH_WIDTH,samples=129):
    from urllib.parse import parse_qs,urlsplit
    args=parse_qs(urlsplit(aerial_url(key,width=width)).query)
    left,bottom,right,top=map(float,args['bbox'][0].split(','))
    # ArcGIS samples pixel centres. Extend the box by half a grid step.
    half=(right-left)/(2*(samples-1))
    query=dict(bbox=','.join(map(str,(left-half,bottom-half,right+half,top+half))),
               bboxSR=3857,imageSR=3857,size=f'{samples},{samples}',pixelType='F32',format='tiff',
               adjustAspectRatio='false',interpolation='RSP_BilinearInterpolation',f='image')
    return 'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?'+urlencode(query)

def decode_relief(folder):
    from PIL import Image
    with Image.open(folder/'height.tif') as image:
        if image.size!=(129,129):raise ValueError('Unexpected elevation extent')
        pixels=image.convert('F').transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        elevations=array('f')
        elevations.frombytes(pixels.tobytes())
        values=array('h',(max(0,min(5000,round(v))) if math.isfinite(v) else 0 for v in elevations))
    if sys.byteorder!='little':values.byteswap()
    (folder/'height').write_bytes(values.tobytes())

def flight_relief(key,field,*,local_only=False,width=PATCH_WIDTH):
    from data_paths import rainier_cache
    cache=rainier_cache()/'flight-imagery-v1'
    prefix='' if width==PATCH_WIDTH else f'{width}-'
    dest=cache/f'{prefix}{key[0]}_{key[1]}.dem'
    try:data=dest.read_bytes()
    except FileNotFoundError:data=b''
    if len(data)!=129*129*2:
        if offline():
            source=os.environ.get('TERRAIN_MEDIUM_DEM')
            if source:
                from pnw.stream_ground import raster_samples,window_raster
                values=raster_samples(window_raster([source],key,width))
                if all(math.isfinite(v) and -500<v<6000 for v in values):
                    return relief_mesh(key,field,values,width)
            return None
        if local_only:return None
        cache.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            folder=Path(tmp)
            with urlopen(relief_url(key,width),timeout=8) as stream:raw=stream.read(1024**2+1)
            if len(raw)>1024**2:raise ValueError('Oversized elevation patch')
            (folder/'height.tif').write_bytes(raw)
            decode_relief(folder)
            data=(folder/'height').read_bytes()
            (folder/'height').replace(dest)
            trim_patch_cache(cache)
    values=array('h')
    values.frombytes(data)
    if sys.byteorder!='little':values.byteswap()
    return relief_mesh(key,field,values,width)

class FlightGrid(array):
    """Row-major grid vertices, optionally followed by explicit edge triangles."""
    def __new__(cls, columns):
        mesh=super().__new__(cls,'f')
        mesh.columns=columns
        return mesh


def aligned_photo(field,origin,nx,nz,dx,dz,x0,z0,width,values):
    from geometry import HeightField,Vec
    from pnw.elevation import AlignedRelief,BaseCrop,surface,triangle_height
    from pnw.hiking import bounds
    from struct import Struct
    west,east,south,north=bounds(field)
    dem=HeightField(129,129,Vec(x0,0,z0),width/128,width/128,values) if values is not None else None
    heights=[]
    changed=[]
    for j in range(nz):
        z=origin.z+j*dz
        for i in range(nx):
            x=origin.x+i*dx
            y=surface(field,x,z)
            if dem and (y>400 or not (west<=x<=east and south<=z<=north)):
                weight=1.
                if west<=x<=east and south<=z<=north:
                    edge=min(x-x0,z-z0,x0+width-x,z0+width-z)
                    weight=max(0.,min(1.,(y-400.)/250.,edge/(5*dem.dx)))
                if weight:
                    y+=weight*(triangle_height(dem,values,x,z)-y)
                    changed.append((x,z))
            heights.append(y)
    args=(nx,nz,origin,dx,dz,tuple(heights),'meters')
    if changed:
        from pnw.outings import terrain_grid_mesh
        xs,zs=zip(*changed)
        grid=AlignedRelief(*args,(min(xs)-dx,max(xs)+dx,min(zs)-dz,max(zs)+dz))
        mesh=FlightGrid(nx)
        mesh.extend(terrain_grid_mesh(grid,heights,None,'sound',photo=True,indexed=True))
        return grid,mesh
    grid=BaseCrop(*args)
    vertex=Struct('=7f').pack
    mesh=FlightGrid(nx)
    for j in range(nz):
        z=origin.z+j*dz
        mesh.frombytes(b''.join(vertex(origin.x+i*dx,heights[j*nx+i],z,.28,.39,.24,.219) for i in range(nx)))
    return grid,mesh


def relief_mesh(key,field,values=None,width=PATCH_WIDTH):
    from pnw.hiking import bounds
    from pnw.elevation import BaseCrop,surface
    from geometry import HeightField,Vec
    from struct import Struct
    west,east,south,north=bounds(field)
    x0,z0=(v*PATCH_STEP-width/2 for v in key)
    inside=west<=x0 and x0+width<=east and south<=z0 and z0+width<=north
    if not inside and values is None:
        raise ValueError('Elevation is unavailable beyond the prepared map')
    inset=getattr(field,'inset',None)
    if inset and hasattr(field,'covered'):
        left,right,bottom,top=bounds(inset)
        if hasattr(inset,'photo') and x0<right and x0+width>left and z0<top and z0+width>bottom:
            return inset.photo(key,field,values,width)
        if left<=x0 and x0+width<=right and bottom<=z0 and z0+width<=top:
            return relief_mesh(key,inset,values,width)
        if x0<right and x0+width>left and z0<top and z0+width>bottom:
            # Snap the photo to the fixed survey triangles. Beyond its rectangle
            # this grid subdivides the parent triangles on the same diagonal.
            dx,dz=inset.dx,inset.dz
            ix,iz=math.floor((x0-west)/dx),math.floor((z0-south)/dz)
            nx=math.ceil((x0+width-west)/dx)-ix+1
            nz=math.ceil((z0+width-south)/dz)-iz+1
            origin=Vec(west+ix*dx,0,south+iz*dz)
            return aligned_photo(field,origin,nx,nz,dx,dz,x0,z0,width,values)
    if inside:
        # Use the source DEM triangles where roads are baked onto that surface.
        # An independently sampled regular grid cuts across its ridges and valleys.
        ix=max(0,math.floor((x0-west)/field.dx))
        iz=max(0,math.floor((z0-south)/field.dz))
        ex=min(field.nx-1,math.ceil((x0+width-west)/field.dx))
        ez=min(field.nz-1,math.ceil((z0+width-south)/field.dz))
        samples=[field.values[j*field.nx+i] for j in range(iz,ez+1) for i in range(ix,ex+1)]
        if values is not None and min(samples)<=400<max(samples) and max(ex-ix,ez-iz)<=128:
            # Align mixed lowland/upland tiles to the original DEM edges AND
            # diagonals. A regular grid aligned only to the photo footprint
            # interpolates across ridges even where survey weight is zero.
            n=max(1,128//max(ex-ix,ez-iz))
            origin=Vec(west+ix*field.dx,0,south+iz*field.dz)
            return aligned_photo(field,origin,(ex-ix)*n+1,(ez-iz)*n+1,
                                 field.dx/n,field.dz/n,x0,z0,width,values)
        if (values is None or max(samples)<=400) and (ex-ix)*(ez-iz)<=128*128:
            child=getattr(field,'survey',None)
            if child:
                left,bottom,right,top=field.covered
                if ix<right and ex>left and iz<top and ez>bottom:
                    from dataclasses import replace
                    from pnw.outings import terrain_grid_mesh
                    crop=replace(field,nx=ex-ix+1,nz=ez-iz+1,origin=Vec(west+ix*field.dx,0,south+iz*field.dz),
                                 values=tuple(samples),covered=(left-ix,bottom-iz,right-ix,top-iz))
                    return crop,terrain_grid_mesh(crop,samples,None,'sound',photo=True)
            vertex=Struct('=7f').pack
            rows=[[vertex(west+i*field.dx,field.values[j*field.nx+i],south+j*field.dz,.28,.39,.24,.219)
                   for i in range(ix,ex+1)] for j in range(iz,ez+1)]
            columns=ex-ix+1
            if 2<=columns<=129 and 2<=len(rows)<=129:
                mesh=FlightGrid(columns)
                for row in rows:mesh.frombytes(b''.join(row))
            else:
                mesh=array('f')
                for a,b in zip(rows,rows[1:]):
                    mesh.frombytes(b''.join(v for i in range(ex-ix) for v in (a[i],b[i],a[i+1],a[i+1],b[i],b[i+1])))
            return BaseCrop(ex-ix+1,ez-iz+1,Vec(west+ix*field.dx,0,south+iz*field.dz),
                               field.dx,field.dz,tuple(samples),'meters'),mesh
    cells=128 if values is not None and (width>PATCH_WIDTH or not inside or max(values)>=400) else 32
    heights=[]
    vertex=Struct('=7f').pack
    step=width/cells
    mesh=FlightGrid(cells+1)
    corridor=getattr(field,"route_relief",None)
    for j in range(cells+1):
        row=[]
        for i in range(cells+1):
            x,z=x0+i*step,z0+j*step
            y=surface(field,x,z)
            if values is not None and cells==128:
                dem=values[j*129+i]
                if west<=x<=east and south<=z<=north:
                    # Keep shoreline structures and runways seated on the base mesh.
                    weight=max(0.,min(1.,(y-400.)/250.,min(i,j,128-i,128-j)/5.))
                    y+=weight*(dem-y)
                else:
                    level=corridor(x,z,backdrop=dem) if corridor else None
                    y=dem if level is None else level
            heights.append(y)
            row.append(vertex(x,y,z,.28,.39,.24,.219))
        mesh.frombytes(b''.join(row))
    # Overlapping tiles can sample a steep ridge at different intervals.
    # A downward edge strip closes the exposed side until the neighbor arrives.
    if max(heights)-min(heights)>1.:
        stride=cells+1
        edges=(range(stride),range(cells*stride,stride*stride),
               range(0,stride*stride,stride),range(cells,stride*stride,stride))
        # A skirt seals sub-cell cracks. Extending it by the relief of
        # the entire tile exposed kilometre-deep walls on alpine tiles.
        depth=min(step*1.5,max(heights)-min(heights))
        for edge in edges:
            last=None
            for index in edge:
                j,i=divmod(index,stride)
                x,z=x0+i*step,z0+j*step
                y=heights[index]
                pair=(vertex(x,y,z,.28,.39,.24,.219),vertex(x,y-depth,z,.28,.39,.24,.219))
                if last:mesh.frombytes(b''.join((last[0],pair[0],last[1],pair[0],pair[1],last[1])))
                last=pair
    return HeightField(cells+1,cells+1,Vec(x0,0,z0),step,step,tuple(heights),'meters'),mesh

def overview_image(key,pixels,width,*,fill=None):
    """Sample the south-first regional photo without starting a download."""
    from PIL import Image
    nx,nz=GRIDS['sound'][-2:]
    spacing=layout('sound')[2]
    x,z=(v*PATCH_STEP for v in key)
    w,h=IMAGE_SIZE
    box=tuple((.5+v/span)*size for v,span,size in (
        (x-width/2,(nx-1)*spacing,w),(z-width/2,(nz-1)*spacing,h),
        (x+width/2,(nx-1)*spacing,w),(z+width/2,(nz-1)*spacing,h)))
    if fill is None and (min(box[:2])<0 or box[2]>w or box[3]>h):return None
    overview=sound_aerial(local_only=True)
    if overview is None:return Image.new('RGB',(pixels,pixels),fill) if fill else None
    return Image.frombytes('RGB',IMAGE_SIZE,bytes(overview)).transform(
        (pixels,pixels),Image.Transform.EXTENT,box,Image.Resampling.BILINEAR,fillcolor=fill)


def survey_backdrop(key,pixels,width):
    """A moving survey can straddle four cached 8 km photographs."""
    from PIL import Image
    from data_paths import rainier_cache
    cache=rainier_cache()/'flight-imagery-v1'
    def spans(v):
        start=v*PATCH_STEP-width/2
        for i in range(math.floor((start+PATCH_STEP)/PATCH_WIDTH),
                       math.ceil((start+width+PATCH_STEP)/PATCH_WIDTH)):
            origin=i*PATCH_WIDTH-PATCH_STEP
            lo=max(0,round((origin-start)*pixels/width))
            hi=min(pixels,round((origin+PATCH_WIDTH-start)*pixels/width))
            if hi>lo:yield 2*i,lo,hi,start-origin
    base=None
    for ix,left,right,dx in spans(key[0]):
        for iz,bottom,top,dz in spans(key[1]):
            for size,suffix in ((2048,'-2048'),(1024,''),(512,'-512')):
                try:
                    with Image.open(cache/f'{ix}_{iz}{suffix}.jpg') as photo:
                        if photo.size!=(size,size):continue
                        # Source JPEG rows run north to south, unlike GPU textures.
                        scale=size/PATCH_WIDTH
                        box=((dx+left*width/pixels)*scale,size-(dz+top*width/pixels)*scale,
                             (dx+right*width/pixels)*scale,size-(dz+bottom*width/pixels)*scale)
                        crop=photo.transform((right-left,top-bottom),Image.Transform.EXTENT,
                                             box,Image.Resampling.BILINEAR).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                except (OSError,ValueError):continue
                if crop.size==(pixels,pixels):return crop.convert('RGB').tobytes()
                if base is None:base=overview_image(key,pixels,width,fill=(83,99,67))
                base.paste(crop,(left,bottom))
                break
    if base is None:base=overview_image(key,pixels,width,fill=(83,99,67))
    return base.tobytes()


def installed_aerial(source,key,pixels,width,folder):
    from PIL import Image
    from urllib.parse import parse_qs,urlsplit
    bounds=parse_qs(urlsplit(aerial_url(key,pixels,width)).query)['bbox'][0].split(',')
    out=folder/'aerial.tif'
    subprocess.run(['gdalwarp','-q','-t_srs','EPSG:3857','-te',*bounds,'-ts',str(pixels),
                    str(pixels),'-r','bilinear','-dstalpha',source,str(out)],
                   check=True,capture_output=True,timeout=45)
    with Image.open(out) as im:
        rgba=im.convert('RGBA').transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    alpha=rgba.getchannel('A')
    if alpha.getextrema()==(255,255):
        return rgba.convert('RGB').tobytes()
    base=overview_image(key,pixels,width,fill=(71,99,61))
    base.paste(rgba.convert('RGB'),mask=alpha)
    return base.tobytes()


def flight_patch(key,field=None,pixels=1024,width=PATCH_WIDTH,*,cache_only=False):
    from data_paths import rainier_cache
    cache=rainier_cache()/'flight-imagery-v1'
    cache.mkdir(parents=True,exist_ok=True)
    suffix='' if pixels==1024 else f'-{pixels}'
    prefix='' if width==PATCH_WIDTH else f'{width}-'
    target=cache/f'{prefix}{key[0]}_{key[1]}{suffix}.jpg'
    if cache_only and not target.is_file():raise FileNotFoundError(target)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        folder=Path(tmp)
        image=folder/'image.jpg'
        source=os.environ.get('TERRAIN_AERIAL')
        if source and not (target.is_file() and width/pixels<4):
            rgb=installed_aerial(source,key,pixels,width,folder)
        else:
            cached=True
            try:image.write_bytes(target.read_bytes())
            except FileNotFoundError:
                if cache_only or offline():raise
                cached=False
                with urlopen(aerial_url(key,pixels,width),timeout=8) as stream:data=stream.read(4*1024**2+1)
                if len(data)>4*1024**2:raise ValueError('Oversized aerial patch')
                image.write_bytes(data)
            try:decode_aerial(folder,(pixels,pixels))
            except (OSError,ValueError,ImportError,subprocess.SubprocessError):
                target.unlink(missing_ok=True)
                raise
            rgb=(folder/'rgb').read_bytes()
            if len(rgb)!=pixels*pixels*3:raise ValueError('Incomplete aerial patch')
            if cached and target.exists():os.utime(target,None)
            else:image.replace(target)
        overview=None
        relief=None
        if field is not None and width<=PATCH_WIDTH:
            try:overview=relief_mesh(key,field,width=width)
            except ValueError:pass  # Outside the overview, 3DEP supplies the surface.
            if overview is not None and max(overview[0].values)<=400:relief=overview
        if field is not None and relief is None:
            try:relief=flight_relief(key,field,width=width,local_only=cache_only)
            except (OSError,ValueError,ImportError,subprocess.SubprocessError):pass
        if cache_only and field is not None and relief is None:raise FileNotFoundError('Missing departure relief')
        if not cache_only and not source and not offline():trim_patch_cache(cache)
        if field is not None and relief is None:relief=overview or relief_mesh(key,field,width=width)
        return rgb,relief


def trim_patch_cache(cache):
    files=[]
    for path in cache.iterdir():
        if path.suffix not in ('.jpg','.dem'):continue
        try:stat=path.stat()
        except FileNotFoundError:continue
        files.append((stat.st_mtime,stat.st_size,path))
    total=sum(size for _,size,_ in files)
    limit=min(PATCH_LIMIT,(total+shutil.disk_usage(cache).free)//10)
    for _,size,path in sorted(files):
        if total<=limit:break
        path.unlink(missing_ok=True)
        total-=size


def patch_corner(x,z):
    cx,cy,spacing=layout('sound')
    _,_,zoom,step,_,_=GRIDS['sound']
    size=256*(1<<zoom)
    px=cx+x*step/spacing
    py=cy-z*step/spacing
    return px/size*360-180,math.degrees(math.atan(math.sinh(math.pi*(1-2*py/size))))

def draw_map_patch(folder):
    """Paint water and street features over the relief image."""
    from PIL import Image,ImageDraw
    image=Image.frombytes('RGB',(129,129),(folder/'base').read_bytes())
    image=image.resize((1024,1024),Image.Resampling.BILINEAR,box=(.5,.5,128.5,128.5))
    features=json.loads((folder/'features').read_text())
    draw=ImageDraw.Draw(image)
    for rings in features['water']:
        # Preserve terrain and islands inside polygon holes.
        mask=Image.new('1',image.size)
        pen=ImageDraw.Draw(mask)
        for i,ring in enumerate(rings):
            if len(ring)>=6:pen.polygon(ring,fill=i==0)
        image.paste((47,92,107),(0,0,1024,1024),mask)
    for points,stream,width in features['lines']:
        if len(points)>=4:draw.line(points,fill=(64,114,133) if stream else (134,129,113),width=width)
    (folder/'rgb').write_bytes(image.tobytes())

def relief_colors(heights,x0,z0,width):
    from pnw.elevation import surface
    step=width/128
    base=bytearray()
    for j in range(129):
        z=z0+j*step
        for i in range(129):
            x=x0+i*step
            y=surface(heights,x,z)
            slope=(surface(heights,x-step,z)-surface(heights,x+step,z)
                   +surface(heights,x,z+step)-surface(heights,x,z-step))/(2*step)
            shade=max(.60,min(1.17,.92+.25*slope))
            color=(47,92,107) if y<=0 else (213,220,223) if y>2350 else (135,133,117) if y>1550 else (85,109,84)
            base.extend(min(255,round(c*shade)) for c in color)
    return base


def horizon_patch(key,field,pixels,width):
    try:return flight_patch(key,field,pixels,width)
    except (OSError,ValueError,subprocess.SubprocessError):
        # A missing horizon photograph must not lose a usable elevation
        # tile outside the regional overview. Never fetch a second source.
        if width<=PATCH_WIDTH:raise
        relief=flight_relief(key,field,local_only=True,width=width)
        if relief is None:raise
        from PIL import Image
        x0,z0=(v*PATCH_STEP-width/2 for v in key)
        overview=overview_image(key,512,width)
        if overview is not None:return overview.tobytes(),relief
        colors=relief_colors(relief[0],x0,z0,width)
        image=Image.frombytes('RGB',(129,129),bytes(colors))
        return image.resize((512,512),Image.Resampling.BILINEAR).tobytes(),relief


def map_patch(key,field,*,fetch_missing=False):
    """Paint south-first pixels in the same Sound coordinates as the GPU mesh."""
    from types import SimpleNamespace
    import map_geography
    import map_hydrography
    x0,z0=(v*PATCH_STEP-PATCH_WIDTH/2 for v in key)
    bounds=(*patch_corner(x0,z0),*patch_corner(x0+PATCH_WIDTH,z0+PATCH_WIDTH))
    relief=flight_relief(key,field,local_only=True)
    if relief is None:
        try:relief=relief_mesh(key,field)
        except ValueError:
            if not fetch_missing:raise
            relief=flight_relief(key,field)
            if relief is None:raise ValueError('Outside installed terrain')
    if fetch_missing:
        overview=overview_image(key,512,PATCH_WIDTH)
        if overview is not None:return overview.tobytes(),relief
    heights=relief[0]
    base=relief_colors(heights,x0,z0,PATCH_WIDTH)
    def points(coords):
        line=[]
        for lon,lat in coords:
            x,z=location('sound',lat,lon)
            line.extend((round((x-x0)/8-.5),round((z-z0)/8-.5)))
        return line
    features={'water':[[points(ring) for ring in poly['rings']] for poly in map_hydrography.polygons_in(bounds)],'lines':[]}
    view=SimpleNamespace(bbox=bounds,span=PATCH_WIDTH/1000,ground_m_per_halfcell=8.)
    streams,roads,_=map_geography.selected_geography(None,view,forest_roads=True)
    for group,stream in ((streams,True),(roads,False)):
        for feature in group:
            width=2 if feature.get('kind') in ('motorway','trunk','river') else 1
            features['lines'].append((points(feature['points']),stream,width))
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/'base').write_bytes(base)
        (folder/'features').write_text(json.dumps(features,separators=(',',':')))
        draw_map_patch(folder)
        return (folder/'rgb').read_bytes(),relief

def load_surface(key,field,source,pixels=1024,*,draw_fallback=True):
    if source!='Drawn terrain':
        try:return flight_patch(key,field,pixels)
        except (OSError,ValueError,ImportError,subprocess.SubprocessError):
            from data_paths import rainier_cache
            cache=rainier_cache()/'flight-imagery-v1'
            for size in (2048,1024,512):
                suffix='' if size==1024 else f'-{size}'
                if size!=pixels and (cache/f'{key[0]}_{key[1]}{suffix}.jpg').is_file():
                    try:return flight_patch(key,field,size)
                    except (OSError,ValueError,ImportError,subprocess.SubprocessError):pass
            # A cold central tile has no cached alternative. Try one smaller
            # image on this worker before falling back to cartography.
            if pixels==2048 and not offline() and not os.getenv('TERRAIN_AERIAL'):
                try:return flight_patch(key,field,1024)
                except (OSError,ValueError,ImportError,subprocess.SubprocessError):pass
            if not draw_fallback:raise
    return map_patch(key,field,fetch_missing=source!='Drawn terrain')


# Wide tiles use the same metre coordinates and image/DEM registration as local tiles.
HORIZON_WIDTH=4*PATCH_WIDTH
LANDMARKS=tuple(tuple(2*round(v/PATCH_WIDTH) for v in location('sound',lat,lon))
                for lat,lon in ((46.852,-121.760),(47.603,-122.382),(47.266,-122.449)))

def available_memory():
    """Available host memory in bytes, capped by the remaining cgroup allowance."""
    try:
        if sys.platform=='darwin':
            stats=subprocess.check_output(['/usr/bin/vm_stat'],text=True,timeout=2)
            page=int(stats.split('page size of ')[1].split()[0])
            rows=dict(line.rstrip('.').split(':') for line in stats.splitlines()[1:] if ':' in line)
            return page*sum(int(rows[k]) for k in ('Pages free','Pages inactive','Pages speculative'))
        info=Path('/proc/meminfo').read_text()
        free=int(info.split('MemAvailable:')[1].split()[0])*1024
        group=Path('/sys/fs/cgroup')
        try:
            limit=int((group/'memory.max').read_text())
            free=min(free,max(0,limit-int((group/'memory.current').read_text())))
        except (OSError,ValueError):pass
        return free
    except (OSError,IndexError,KeyError,ValueError,subprocess.SubprocessError):return None

def street_photo_key(x,z):
    return tuple(round(v/256)/16 for v in (x,z))


def flight_backdrop(field,x,z,velocity,aircraft):
    """Prioritize coverage where there is no base mesh under the surveys."""
    if (getattr(field,'nx',0),getattr(field,'nz',0))!=(241,289):return {}
    keys={}
    # The small survey can turn over faster than a worker finishes it.
    # Retain the current horizon square and prefetch across its leading edge.
    for distance in ((0,4000,12000,24000) if aircraft else (0,)):
        scale=distance/max(1.,math.hypot(*velocity))
        u,w=x+scale*velocity[0],z+scale*velocity[1]
        if abs(u)<120*field.dx-2000 and abs(w)<144*field.dz-2000:continue
        i,j=round(u/HORIZON_WIDTH),round(w/HORIZON_WIDTH)
        keys[28+i%9+9*(j%9)]=((8*i,8*j),HORIZON_WIDTH)
    return keys


class FlightHorizon:
    """One independent worker keeps the distant scenery from queuing behind local detail."""
    def __init__(self):
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.job=self.pending=None
        self.resident={}
        self.retry={}
        self.settled=None
        self.memory_job=None
        self.next_sample=0.
        self.auto=90
        self.deferred_medium=None
        self.stream_parent=None
        self.ahead=None
        self.departure_fine=None
        self.close_terrain=None
        self.pending_parent=None
        self.submitted_at=0.
        self.survey_seconds=0.
        self.horizon_seconds=0.
        self.survey_windows=OrderedDict()
        self.previous_flight_relief=OrderedDict()
        self.survey_base=None
        self.background_tiles={}
        self.bridges=None

    def select_flight_detail(self,agl,speed,ground_roll=False):
        # Use wider exit thresholds so small changes in speed or grade do not
        # switch a landing aircraft back and forth between the two meshes.
        close=self.close_terrain
        self.close_terrain=ground_roll or (agl<=(95 if close else 75) and abs(speed)<=(25 if close else 21))
        return self.close_terrain

    def prime_street_photo(self,x,z,field):
        """Decode a warm street tile on the outing loader. Cold starts stay asynchronous."""
        key=street_photo_key(x,z)
        try:rgb,relief=photo_levels(*flight_patch(key,field,2048,512,cache_only=True))
        except (ValueError,OSError,ImportError,subprocess.SubprocessError):return
        self.ahead=((110,(key,512)),rgb,relief,None)

    def prime_departure(self,x,z,field,speed,*,agl=0.,ground_roll=False,street=False):
        """Prepare installed terrain on the outing loader before its first draw."""
        from pnw.stream_ground import FLIGHT_WIDTH,MEDIUM_WIDTH,FINE_WIDTH,window_key,street_width
        close=self.select_flight_detail(agl,speed,ground_roll)
        width=street_width() if street else MEDIUM_WIDTH if close else FLIGHT_WIDTH
        entry=(window_key(x,z,width),width)
        try:rgb,relief=self.prepare_survey(entry,None,field,field)
        except (ValueError,OSError,ImportError,subprocess.SubprocessError,sqlite3.Error):
            self.retry[109,entry]=time.monotonic()+60.
            return
        self.ahead=((109,entry),rgb,relief,None)
        if close and speed*3<FINE_WIDTH/2:
            from pnw.stream_ground import street_window
            child=street_window(x,z,driving=True) if street else (window_key(x,z,FINE_WIDTH),FINE_WIDTH)
            from pnw.stream_ground import fine_available
            if not (os.environ.get('TERRAIN_FINE_DEM') or os.environ.get('TERRAIN_SURVEY_INDEX')):return
            if not fine_available(*child):return
            try:fine=self.prepare_survey(child,entry,relief[0],field)
            except (ValueError,OSError,ImportError,subprocess.SubprocessError,sqlite3.Error):
                self.retry[110,child]=time.monotonic()+60.
            else:self.departure_fine=child,entry,fine

    def departure_surface(self,field):
        """CPU surface for scenery prepared alongside the first survey uploads."""
        from pnw.elevation import Elevation
        tiles=[]
        if self.ahead:
            (slot,entry),_,(grid,_),_=self.ahead
            tiles.append((slot,entry,grid))
        if self.departure_fine:
            entry,_,(_,(grid,_))=self.departure_fine
            tiles.append((110,entry,grid))
        return Elevation(field).with_tiles((slot,(key[0]*PATCH_STEP,key[1]*PATCH_STEP,width/2,grid))
                                          for slot,(key,width),grid in tiles)

    def prepare_survey(self,entry,parent_entry,parent,field,background=None):
        # The outing loader hands ownership to the horizon worker. A fine mesh includes
        # its parent's blended border, so the parent is part of its cache key.
        from pnw.stream_ground import DRIVE_WIDTH,FLIGHT_WIDTH,PORTAL_WIDTH,STREET_WIDTH,streamed_patch,survey_image
        if self.survey_base is not field:
            self.survey_windows.clear()
            self.previous_flight_relief.clear()
            self.survey_base=field
        key=(entry,parent_entry)
        if background and parent is field:
            # A walking survey replaces a photo grid, which can be tens of
            # metres above the overview in mountains. Match its actual rim.
            from pnw.elevation import Elevation
            (ix,iz),width=entry
            tiles={slot:tile for slot,tile in background.items() if slot<109 and tile[3] is not field
                   and max(abs(tile[0]-ix*PATCH_STEP),abs(tile[1]-iz*PATCH_STEP))<=tile[2]+width/2}
            if tiles:
                parent=Elevation(field,tiles)
                key=(entry,tuple(sorted((i,*t[:3],t[3].dx) for i,t in tiles.items())))
        if key in self.survey_windows:
            self.survey_windows.move_to_end(key)
            return self.survey_windows[key]
        relief=self.previous_flight_relief.pop(key,None)
        if relief is None:result=streamed_patch(entry[0],parent,entry[1],field,roads=self.bridges)
        else:result=survey_image(*entry),relief
        result=photo_levels(*result)
        self.survey_windows[key]=result
        # Flight and portal windows use about four times the bytes of a normal window.
        # Bound retained area so a long flight cannot keep six large meshes.
        costs={FLIGHT_WIDTH:4,PORTAL_WIDTH:4,STREET_WIDTH:4,DRIVE_WIDTH:2}
        while sum(costs.get(entry[1],1) for entry,_ in self.survey_windows)>6:
            old,(_,relief)=self.survey_windows.popitem(last=False)
            if old[0][1]==FLIGHT_WIDTH:
                # Retain corrections and mesh for a return pass. Drop the large RGB image.
                self.previous_flight_relief[old]=relief
                if len(self.previous_flight_relief)>2:self.previous_flight_relief.popitem(last=False)
        return result

    def update(self,x,z,field,setting,near_ground=False,*,allow_survey=True,aircraft=False,flight_speed=0.,velocity=(0.,0.),local_landmarks=(),pilot=None):
        now=time.monotonic()
        # macOS vm_stat can take seconds. Never wait for a system query
        # while selecting terrain. Keep the previous range until it returns.
        if self.memory_job and self.memory_job.done():
            free=self.memory_job.result()
            self.memory_job=None
            self.auto=90
            if free is not None and free<1024**3:
                self.auto=0 if free<512*1024**2 else 50
        if setting=='Auto' and now>=self.next_sample and self.memory_job is None:
            self.memory_job=self.pool.submit(available_memory)
            self.next_sample=now+30.
        radius={'Street':0,'Local':0,'50 km':50,'80 km':80,'90 km':90,'120 km':120}.get(setting,self.auto)
        if near_ground and setting=='Auto':
            radius=min(radius,50)
        if radius in (0,50,80):
            rings={0:0,50:1,80:2}[radius]
            cx,cz=(round(v/HORIZON_WIDTH) for v in (x,z))
            west,east,south,north=cx-rings,cx+rings,cz-rings,cz+rings
        else:
            metres=radius*1000
            west,east,south,north=(math.floor(v/HORIZON_WIDTH+.5)
                                   for v in (x-metres,x+metres,z-metres,z+metres))
        detail=setting=='Street' or near_ground and (setting!='Auto' or self.auto!=0)
        street_key=street_photo_key(x,z) if detail else None
        stream=allow_survey and os.environ.get('POCKET_TERRAIN_STREAM')=='1' and not getattr(field,'survey',None)
        if os.environ.get('TERRAIN_LIVE_PACK') and not os.environ.get('TERRAIN_MEDIUM_DEM'):
            stream=False
        prediction=None
        if stream:
            from pnw.stream_ground import (MEDIUM_WIDTH,DRIVE_WIDTH,FLIGHT_WIDTH,FINE_WIDTH,STREET_WIDTH,
                driving_focus,street_velocity,route_window,window_reach,window_key,street_width,next_window,
                fine_available,baked_flight_window,street_window)
            close_flight=self.close_terrain if aircraft else None
            medium_width=street_width() if setting=='Street' else MEDIUM_WIDTH
            if aircraft and not close_flight:
                if os.environ.get('TERRAIN_MEDIUM_DEM') or baked_flight_window(field,window_key(x,z,FLIGHT_WIDTH)):
                    medium_width=FLIGHT_WIDTH
            resident_medium=self.resident.get(109)
            # Don't replace a valid walking survey just for boarding a
            # stationary vehicle. The wider window primes as it pulls away.
            if (setting=='Street' and resident_medium and resident_medium[1]==MEDIUM_WIDTH
                    and math.hypot(*velocity)<.1):
                medium_width=MEDIUM_WIDTH
            # Exiting a car should not recenter and rebuild the same 10 m
            # surface. Leave room to step out across a handoff boundary.
            # Leave at least a quarter-width on each side. Fine detail
            # still streams independently as the player slows down.
            if (setting=='Local' and not aircraft and resident_medium and
                    resident_medium[1]==DRIVE_WIDTH and street_width()==DRIVE_WIDTH and
                    max(abs(p-v*PATCH_STEP) for p,v in zip((x,z),resident_medium[0]))<DRIVE_WIDTH/4):
                medium,medium_width=resident_medium
            else:
                # A parent swap invalidates its fine grid. While crossing
                # town keep that pair until the normal boundary, even when
                # the car starts to accelerate onto a ramp.
                paired=(110 in self.resident and resident_medium and resident_medium[1]==DRIVE_WIDTH and
                        max(abs(p-k*PATCH_STEP) for p,k in zip((x,z),resident_medium[0]))<window_reach(DRIVE_WIDTH))
                focus=driving_focus(x,z,velocity,medium_width,resident_medium) if setting=='Street' and not paired else (x,z)
                medium=window_key(*focus,medium_width,resident_medium)
            if medium_width==FLIGHT_WIDTH and (medium,medium_width)!=resident_medium:
                # A plane may pass several 80 m anchors before the worker is
                # ready. Accept the in-flight request while it covers us.
                queued=self.pending if self.job else None
                if self.ahead and self.ahead[0][0]==109:queued=self.ahead[0]
                if queued and queued[0]==109 and queued[1][1]==FLIGHT_WIDTH:
                    key=queued[1][0]
                    if max(abs(x-key[0]*PATCH_STEP),abs(z-key[1]*PATCH_STEP))<medium_width/4:
                        medium=key
            # At cruise the plane crosses a half-window before a new survey
            # can be prepared. Keep the medium survey in view until approach.
            fine=None
            approaching=close_flight is not False and flight_speed*3<FINE_WIDTH/2
            local_velocity=velocity
            if close_flight is not False:
                if setting=='Street' and flight_speed*3<FINE_WIDTH/2 and pilot is not None:
                    local_velocity=street_velocity(x,z,velocity,pilot)
                candidate=((window_key(x,z,FINE_WIDTH,self.resident.get(110)),FINE_WIDTH)
                           if aircraft else street_window(x,z,self.resident.get(110),driving=setting=='Street',velocity=local_velocity))
                key,width=candidate
                # Spend the wider street window on overlap. Raising the
                # cruise threshold would queue expensive 1 m rebuilds faster
                # than the paired scenery worker can finish them on highways.
                lead=3. if aircraft or 110 in self.resident else 4.
                reach=FINE_WIDTH/2 if width==STREET_WIDTH else width/2
                approaching=flight_speed*lead<reach
                if approaching and fine_available(key,width):
                    fine=candidate
                elif not approaching and 110 in self.resident:
                    key,width=self.resident[110]
                    if max(abs(x-key[0]*PATCH_STEP),abs(z-key[1]*PATCH_STEP))<=width/2:
                        fine=key,width
            street_key=None  # The survey windows replace the street imagery windows.
            # Prepare at most one upcoming window. Keep its CPU mesh out of the
            # renderer and height queries until the actual position calls for it.
            follow_turn=(pilot is not None and setting=='Street' and not aircraft and
                         fine and fine[1]==STREET_WIDTH and approaching)
            if any(velocity) or follow_turn:
                # A running horizon job cannot be preempted. Allow time for
                # that job and the survey build before the next crossing.
                lead=min(12.,max(3.,self.horizon_seconds+self.survey_seconds))
                if setting=='Street':lead=max(lead,10.)
                earliest=math.inf
                for slot,entry in ((109,(medium,medium_width)),(110,fine)):
                    if entry is None:continue
                    current,width=entry
                    if slot==110 and not approaching:continue
                    if slot==110 and follow_turn:
                        upcoming=route_window(x,z,pilot,entry,flight_speed,lead)
                        if upcoming and upcoming[0]<earliest and fine_available(*upcoming[1]):
                            prediction=(slot,upcoming[1])
                        continue
                    origin=driving_focus(x,z,velocity,width,entry) if setting=='Street' else (x,z)
                    crossing=next_window(*origin,velocity,width,current)
                    if crossing is None:continue
                    arrival,key=crossing
                    if arrival>lead or arrival>=earliest:continue
                    if slot==110:
                        if not aircraft:
                            # Predict the actual street key just beyond this window.
                            t=arrival+.1
                            key,width=street_window(x+velocity[0]*t,z+velocity[1]*t,fine,driving=setting=='Street',velocity=velocity)
                            if (key,width)==fine:continue
                        if not fine_available(key,width):continue
                    prediction=(slot,(key,width))
                    earliest=arrival
        # Keep the offline 3DEP survey on the same priority layer when
        # changing transport. Installed live surveys retain precedence.
        from pnw import valley_link
        valley=not stream and max(abs(x-valley_link.X),abs(z-valley_link.Z))<1850
        photo_key=None
        if street_key and not stream:
            if aircraft and not offline():
                # Overlap a low flyover's 1 km photos. Even at a seam, keep
                # the plane inside the frame and detail ahead of its nose.
                lead=min(4.,192./max(1.,math.hypot(*velocity)))
                photo_key=tuple(round((v+speed*lead)/512)/8 for v,speed in zip((x,z),velocity))
            else:
                photo_key=tuple(round(v/1024)/4 for v in (x,z))
        if setting=='Street' and not stream and not valley:
            # Decode the next overlapping street image before reaching its
            # midpoint. Keep the current image visible until the crossing.
            lead=min(6.,240./max(1.,math.hypot(*velocity)))
            key=street_photo_key(x+velocity[0]*lead,z+velocity[1]*lead)
            if key!=street_key:prediction=(110,(key,512))
        coverage=flight_backdrop(field,x,z,velocity,aircraft)
        neighborhood=(west,east,south,north,radius,valley,tuple(coverage.items()),local_landmarks,(medium,medium_width,fine,prediction) if stream else prediction,street_key,photo_key)
        if self.settled==neighborhood:return [],None
        self.settled=None
        wanted={} if street_key is None else {
            110:(street_key,512),
            109:(photo_key,1024),
        }
        if street_key and aircraft and not stream and not offline():
            # Cover the approach before spending a request on the smaller
            # square immediately beneath the aircraft.
            wanted[110]=wanted.pop(110)
        if valley:
            wanted={109:((valley_link.X/PATCH_STEP,valley_link.Z/PATCH_STEP),valley_link.WIDTH)}
        if stream:
            wanted={109:(medium,medium_width)}
            if fine:wanted[110]=fine
        if radius:
            grid=sorted(((i,j) for i in range(west,east+1) for j in range(south,north+1)),
                        key=lambda ij:(ij[0]*HORIZON_WIDTH-x)**2+(ij[1]*HORIZON_WIDTH-z)**2)
            # Load the local backdrop before distant landmarks on a cold start.
            for index,(i,j) in enumerate(grid):
                wanted[28+i%9+9*(j%9)]=((8*i,8*j),HORIZON_WIDTH)
                if index==0:
                    for slot,key in enumerate(LANDMARKS,25):
                        if key not in local_landmarks:wanted[slot]=(key,PATCH_WIDTH)
        if coverage:wanted={**coverage,**wanted}
        removed=[slot for slot in self.resident if slot not in wanted]
        for slot in removed:del self.resident[slot]
        self.retry={item:t for item,t in self.retry.items() if t>now and (wanted.get(item[0])==item[1] or item==prediction)}
        ready=None
        if self.ahead:
            item,_,_,parent=self.ahead
            slot,entry=item
            if slot==110 and parent!=(wanted.get(109) if stream else None):
                self.ahead=None
            elif item!=prediction:
                if wanted.get(slot)==entry:
                    ready=self.ahead
                self.ahead=None
        if ready is None and self.job and self.job.done():
            elapsed=now-self.submitted_at
            if self.pending[0]>=109:
                self.survey_seconds=max(elapsed,.9*self.survey_seconds)
            else:
                self.horizon_seconds=max(elapsed,.9*self.horizon_seconds)
            try:rgb,relief=self.job.result()
            except (ValueError,OSError,ImportError,subprocess.SubprocessError,sqlite3.Error):
                self.retry[self.pending]=now+60.
            else:
                slot,entry=self.pending
                if slot!=110 or self.pending_parent==(wanted.get(109) if stream else None):
                    completed=(self.pending,rgb,relief,self.pending_parent)
                    if self.pending==prediction:self.ahead=completed
                    elif wanted.get(slot)==entry:ready=completed
            self.job=None
        patch=None
        if ready:
            (slot,entry),rgb,relief,_=ready
            self.resident[slot]=entry
            if stream and slot==109:
                self.stream_parent=relief[0]
                # Fine edges were blended against the previous parent grid.
                if 110 in self.resident:
                    del self.resident[110]
                    removed.append(110)
            patch=(slot,entry[0],rgb,relief)
        if self.job is None:
            requests=list(wanted.items())
            if prediction and self.ahead is None:
                requests.insert(1+int(not stream or fine is not None),prediction)
            for slot,entry in requests:
                if self.ahead and self.ahead[0]==(slot,entry):continue
                if self.resident.get(slot)==entry or (slot,entry) in self.retry:continue
                if stream and slot==110 and self.resident.get(109)!=wanted[109]:continue
                self.pending_parent=wanted.get(109) if stream and slot==110 else None
                self.pending=slot,entry
                self.submitted_at=now
                if valley and slot==109:
                    self.job=self.pool.submit(valley_link.survey,field)
                elif stream and slot>=109:
                    parent=self.stream_parent if slot==110 else field
                    if slot==110 and self.departure_fine and self.departure_fine[:2]==(entry,self.pending_parent):
                        self.job=Future()
                        self.job.set_result(self.departure_fine[2])
                    else:self.job=self.pool.submit(self.prepare_survey,entry,self.pending_parent,parent,field,self.background_tiles)
                else:self.job=self.pool.submit(layered_surface,horizon_patch,entry[0],field,2048 if slot>=109 else 1024,entry[1])
                break
        if not self.job and not self.retry:self.settled=neighborhood
        return removed,patch

    def visible_updates(self,*args,**kwargs):
        removed,tile=self.update(*args,**kwargs)
        if self.departure_fine:
            child,parent,_=self.departure_fine
            self.departure_fine=None
            if (tile and tile[0]==109 and self.resident.get(109)==parent and self.job
                    and self.pending==(110,child) and self.job.done()):
                dropped,fine=self.update(*args,**kwargs)
                if fine:return removed+dropped,(tile,fine)
        if self.deferred_medium:
            parent,child_job=self.deferred_medium
            if self.job is child_job and 109 not in removed and tile is None:
                return removed,()
            self.deferred_medium=None
            if tile and tile[0]==110:
                return removed,(parent,tile)
            # The fine request failed or became obsolete while flying.
            if 110 not in removed:removed.append(110)
            if 109 not in removed and (tile is None or tile[0]!=109):
                return removed,(parent,tile) if tile else (parent,)
        if tile and tile[0]==109 and 110 in removed and self.job and self.pending[0]==110:
            # Keep the current pair visible until both replacements are ready.
            self.deferred_medium=tile,self.job
            removed.remove(110)
            return removed,()
        return removed,(tile,) if tile else ()

    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)

class PhotoPyramid:
    """Build the texture levels on the imagery worker, including the 1px tip."""
    def __init__(self,rgb,size):
        from PIL import Image
        self.size=size
        self.levels=[rgb]
        image=Image.frombytes('RGB',(size,size),rgb)
        while image.width>1:
            image=image.reduce(2)
            self.levels.append(image.tobytes())
        self.level=self.row=0

    def transfer(self,upload,budget=2*1024*1024):
        while self.level<len(self.levels):
            side=self.size>>self.level
            stride=side*3
            rows=min(side-self.row,budget//stride)
            if not rows:return False
            upload(self.level,side,self.row,rows,self.levels[self.level])
            budget-=rows*stride
            self.row+=rows
            if self.row==side:
                self.level+=1
                self.row=0
        return True


def layered_surface(loader,*args):
    return photo_levels(*loader(*args))


def photo_levels(rgb,relief):
    size=math.isqrt(len(rgb)//3)
    if size in (512,1024,2048) and len(rgb)==size*size*3:
        try:rgb=PhotoPyramid(rgb,size)
        except (ImportError,MemoryError):pass
    return rgb,relief


def local_photo(key,field,source,pixels,refresh):
    """Return the actual photo resolution. Zero denotes temporary map fill."""
    try:
        if refresh:rgb,relief=flight_patch(key,field,pixels)
        else:rgb,relief=load_surface(key,field,source,pixels,draw_fallback=False)
    except (OSError,ValueError,ImportError,subprocess.SubprocessError):
        if refresh or source!='Aerial':raise
        return photo_levels(*map_patch(key,field,fetch_missing=True)),0
    size=math.isqrt(len(rgb)//3) if source=='Aerial' else pixels
    return photo_levels(rgb,relief),size


class FlightImagery:
    def __init__(self):
        self.pool=ThreadPoolExecutor(max_workers=2)
        self.jobs={}
        self.complete=None
        self.resident={}
        self.retry={}

    def update(self,x,z,field,source='Aerial',velocity=(0.,0.),*,driving=False):
        cx,cz=(2*round(v/PATCH_WIDTH) for v in (x,z))
        # Roads use the regional terrain for the distant horizon. Stream detailed
        # imagery around the vehicle, including both sides of an upcoming seam.
        def bounds(v,c):
            if driving:
                return (2*math.floor((v-1500+PATCH_STEP)/PATCH_WIDTH),
                        2*math.floor((v+1500+PATCH_STEP)/PATCH_WIDTH))
            return c-4,c+4
        xmin,xmax=bounds(x,cx)
        zmin,zmax=bounds(z,cz)
        neighborhood=(cx,cz,source,xmin,xmax,zmin,zmax)
        if self.complete==neighborhood:return
        self.complete=None
        wanted={}
        for ix in range(xmin,xmax+1,2):
            for iz in range(zmin,zmax+1,2):
                ring=max(abs(ix-cx),abs(iz-cz))//2
                size=(2048,1024,512)[ring] if source=='Aerial' else 1024
                wanted[ix,iz]=(source,size)
        now=time.monotonic()
        self.retry={item:t for item,t in self.retry.items() if t>now and wanted.get(item[0])==item[1:]}
        def loaded(key):
            slot=(key[0]//2)%5+5*((key[1]//2)%5)
            existing=self.resident.get(slot)
            return existing and existing[:2]==(key,source) and existing[2]>=wanted[key][1]
        result=None
        for item,job in list(self.jobs.items()):
            if not job.done():continue
            del self.jobs[item]
            key,requested,size=item
            if key not in wanted or wanted[key][0]!=requested:continue
            slot=(key[0]//2)%5+5*((key[1]//2)%5)
            if loaded(key):continue
            try:(rgb,relief),actual=job.result()
            except (OSError,ValueError,ImportError,subprocess.SubprocessError):
                self.retry[item]=now+30.
                continue
            if actual<size and not offline():
                self.retry[item]=now+10.
                previous=self.resident.get(slot)
                if previous and previous[:2]==item[:2] and previous[2]>=actual:continue
                item=key,requested,actual
            self.resident[slot]=item
            result=slot,key,rgb,relief
            break  # Bound GL upload work to one patch per frame.
        workers=1 if driving else 2
        if len(self.jobs)<workers:
            vx,vz=velocity
            lead=min(10.,PATCH_WIDTH*.65/max(1.,math.hypot(vx,vz)))
            tx,tz=x+vx*lead,z+vz*lead
            for key in sorted(wanted,key=lambda k:(k!=(cx,cz),(k[0]*PATCH_STEP-tx)**2+(k[1]*PATCH_STEP-tz)**2)):
                item=(key,*wanted[key])
                if loaded(key) or item in self.jobs or item in self.retry:continue
                existing=self.resident.get((key[0]//2)%5+5*((key[1]//2)%5))
                refresh=source=='Aerial' and existing is not None and existing[:2]==item[:2] and not offline()
                self.jobs[item]=self.pool.submit(local_photo,key,field,*wanted[key],refresh)
                if len(self.jobs)==workers:break
        if not self.jobs and not self.retry:self.complete=neighborhood
        return result

    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)
