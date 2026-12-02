"""Resample the Lake Washington 3DEP survey at the regional mesh vertices."""
from array import array
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

from osgeo import gdal

graphics=Path(__file__).resolve().parents[1]/'graphics'
sys.path.insert(0,str(graphics))
from pnw.terrain import GRIDS,layout,location,patch_corner


def bake(source,target):
    _,_,_,_,nx,nz=GRIDS['sound']
    step=layout('sound')[2]
    west,south=location('sound',47.48,-122.31)
    east,north=location('sound',47.77,-122.18)
    first=max(0,math.floor(west/step)+nx//2)
    last=min(nx-1,math.ceil(east/step)+nx//2)
    bottom=max(0,math.floor(south/step)+nz//2)
    top=min(nz-1,math.ceil(north/step)+nz//2)
    def mercator(i,j):
        lon,lat=patch_corner((i-nx//2)*step,(j-nz//2)*step)
        return 6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))
    bounds=(*mercator(first-.5,bottom-.5),*mercator(last+.5,top+.5))
    raster=gdal.Warp('',str(source),format='MEM',dstSRS='EPSG:3857',outputBounds=bounds,
                     width=last-first+1,height=top-bottom+1,resampleAlg='near',overviewLevel='NONE',
                     errorThreshold=0,dstNodata=-32768)
    samples=raster.ReadAsArray()[::-1]
    if samples.min()<=-500 or samples.max()>=6000:raise ValueError('Incomplete lake overview coverage')
    heights=array('h',(round(float(v)) for v in samples.flat))
    if sys.byteorder!='little':heights.byteswap()
    header=struct.pack('<4H',first,bottom,last-first+1,top-bottom+1)
    target.write_bytes(zlib.compress(header+heights.tobytes(),9))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--output',type=Path,default=graphics/'assets/seattle/lake-overview.i16.zlib')
    args=parser.parse_args()
    bake(args.source,args.output)
