"""Prepare a fixed road and terrain surface around a Sound driving location."""
import argparse
from dataclasses import replace
import math
import os
from pathlib import Path
import sys
import subprocess

graphics=Path(__file__).resolve().parents[1]/'graphics'
shell=graphics.parent/'shell'
sys.path[:0]=[str(graphics),str(shell),str(shell/'apps/landscape-lab'),str(shell/'apps/surface-renderer')]

from geometry import HeightField,Vec
from pnw.lowland_mesh import LowlandMesh
from pnw.portal_terrain import approaches,fit_approaches,local_mouths,surface_streets
from pnw.regional_scenery import database_path
from pnw.road_banks import bank_cells
from pnw.road_bake import RoadSurface,installed_path,write
from pnw.stream_ground import raster_samples,window_raster,window_surveys
from pnw.terrain import GRIDS,PATCH_STEP,elevations,layout,location


def lowland_base():
    step=layout('sound')[2]
    raw=elevations('sound')
    nx,nz=GRIDS['sound'][-2:]
    parent=HeightField(nx,nz,Vec(-(nx//2)*step,0,-(nz//2)*step),step,step,tuple(max(0,v) for v in raw))
    from pnw.lowland_mesh import installed_mesh
    if not installed_mesh().is_file():
        raise ValueError("Prepare the regional mesh first with tools/bake_lowland_mesh.py (see graphics/README.md)")
    return LowlandMesh(parent)


def bake(source,area,target,base=None):
    cx,cz,width=area
    if base is None:base=lowland_base()
    left,bottom=cx-width/2,cz-width/2
    if not (base.origin.x<left and left+width<base.origin.x+(base.nx-1)*base.dx and
            base.origin.z<bottom and bottom+width<base.origin.z+(base.nz-1)*base.dz):
        raise ValueError('Choose an area inside the Seattle–Tacoma lowland mesh')
    # Read a halo so the grade at the edge also sees the next road stations.
    pad=24
    extent=width+2*pad
    size=extent+1
    key=(cx/PATCH_STEP,cz/PATCH_STEP)
    sources=[source] if source else []
    index=os.environ.get('TERRAIN_SURVEY_INDEX')
    if not sources and index:
        folder=Path(index).parent/'fine'
        sources=[folder/(entry['name']+'.tif') for entry in window_surveys(index,key,extent)]
        sources=[path for path in sources if path.is_file()]
    if not sources:raise ValueError('Install fine DEM coverage for this area or supply --dem')
    values=raster_samples(window_raster(sources,key,extent,size),size)
    path=database_path().resolve()
    revision=path.stat().st_mtime_ns
    arms=set()
    mouths=set()
    for i in range(math.floor(left/512),math.floor((left+width)/512)+1):
        for j in range(math.floor(bottom/512),math.floor((bottom+width)/512)+1):
            arms.update(approaches(path,revision,i,j))
            mouths.update((tuple(p),tuple(d)) for p,d in local_mouths(path,revision,i,j))
    streets=surface_streets(path,left-pad,bottom-pad,extent)
    if not streets:raise ValueError('No mapped surface streets in this area')
    from pnw.waterways import fit_culverts
    fit_culverts(path,values,size,1,left-pad,bottom-pad)
    fit_approaches(values,size,1,left-pad,bottom-pad,sorted(arms),sorted(mouths),streets)
    n=width//2+1
    heights=[]
    for j in range(n):
        for i in range(n):
            x,z=left+2*i,bottom+2*j
            h=values[(2*j+pad)*size+2*i+pad]
            if not -500<h<6000:raise ValueError('Incomplete fine DEM coverage inside the requested area')
            edge=2*min(i,j,n-1-i,n-1-j)
            if edge<12:
                t=edge/12
                old=base.sample(x,z)
                h=old+(h-old)*t*t*(3-2*t)
            heights.append(h)
    grid=RoadSurface(n,n,Vec(left,0,bottom),2,2,heights,'meters')
    write(target,replace(grid,banks=bank_cells(grid,streets)))
    print(f'Baked {len(streets)} street segments into {target}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--center',action='append',nargs=2,type=float,metavar=('LAT','LON'),
                        help='center of the square (default: northbound SR 99 Chinatown entrance)')
    parser.add_argument('--width',type=int,default=256,help='width of the prepared square in metres')
    parser.add_argument('--dem',type=Path,default=os.environ.get('TERRAIN_FINE_DEM'))
    parser.add_argument('--output-dir',type=Path,help='write a road surface for each --center and leave the active world alone')
    args=parser.parse_args()
    centers = args.center or [(47.5934, -122.3352)]
    if len(centers)>1 and not args.output_dir:parser.error('multiple centers require --output-dir')
    if args.dem is None:
        from pnw.terrain import use_installed_pack
        use_installed_pack()
        args.dem=os.environ.get('TERRAIN_FINE_DEM')
    if args.width%2 or not 32<=args.width<=1024:parser.error('--width must be even and between 32 and 1024 metres')
    try:
        base=lowland_base()
        for center in centers:
            x,z=map(round,location('sound',*center))
            target=args.output_dir/f'sound-{x}-{z}-{args.width}.rbs' if args.output_dir else installed_path()
            bake(args.dem,(x,z,args.width),target,base)
        if args.output_dir:sys.exit(0)
        # Static street vertices are part of the regional mesh. Prepare those
        # now as well so the next outing can open its matching cache directly.
        from pnw.outings import build_world
        build_world('plane',prepare=True)
    except subprocess.CalledProcessError as error:
        parser.exit(1,(error.stderr or b'GDAL raster preparation failed').decode(errors='replace').strip()+'\n')
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:
        parser.exit(1,f'{error}\n')
