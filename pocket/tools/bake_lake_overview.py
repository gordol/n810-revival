"""Sample USGS 3DEP at the fixed vertices of the Sound terrain overviews."""
from array import array
import argparse
import math
from pathlib import Path
import struct
import sys
import tempfile
import zlib

from osgeo import gdal

graphics=Path(__file__).resolve().parents[1]/'graphics'
sys.path[:0]=[str(graphics),str(graphics.parent/'shell')]
from pnw.terrain import GRIDS,layout,location,patch_corner


def install_bytes(target, packed):
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as output:
        staged=Path(output.name)
        try:
            output.write(packed)
            output.close()
            staged.replace(target)
        finally:
            staged.unlink(missing_ok=True)


def bake(source,target,lowlands=False):
    _,_,_,_,nx,nz=GRIDS['sound']
    step=layout('sound')[2]
    if lowlands:
        from pnw.lowland_ground import COVERED,DIVISIONS
        first,bottom,last,top=COVERED
        divisions=DIVISIONS
    else:
        west,south=location('sound',47.48,-122.31)
        east,north=location('sound',47.77,-122.18)
        first=max(0,math.floor(west/step)+nx//2)
        last=min(nx-1,math.ceil(east/step)+nx//2)
        bottom=max(0,math.floor(south/step)+nz//2)
        top=min(nz-1,math.ceil(north/step)+nz//2)
        divisions=1
    def mercator(i,j):
        lon,lat=patch_corner((i-nx//2)*step,(j-nz//2)*step)
        return 6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    half=.5/divisions
    bounds=(*mercator(first-half,bottom-half),*mercator(last+half,top+half))
    raster=gdal.Warp('',str(source),format='MEM',dstSRS='EPSG:3857',outputBounds=bounds,
                     width=(last-first)*divisions+1,height=(top-bottom)*divisions+1,
                     resampleAlg='near',overviewLevel='NONE',
                     errorThreshold=0,dstNodata=-32768)
    samples=raster.ReadAsArray()[::-1]
    if samples.min()<=-500 or samples.max()>=6000:raise ValueError('Incomplete Sound overview coverage')
    heights=array('h',(round(float(v)) for v in samples.flat))
    if sys.byteorder!='little':heights.byteswap()
    header=b'' if lowlands else struct.pack('<4H',first,bottom,last-first+1,top-bottom+1)
    install_bytes(target,zlib.compress(header+heights.tobytes(),9))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--lowlands',action='store_true',help='bake the Seattle–Tacoma base mesh')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    from data_paths import rainier_cache
    name='lowland-overview' if args.lowlands else 'lake-overview'
    bake(args.source,args.output or rainier_cache()/f'{name}.i16.zlib',args.lowlands)
