"""Bake UW's nested ground grids. Run with system Python/GDAL and the USGS GeoTIFF."""
from array import array
import json
import math
from pathlib import Path
import sys
import zlib

from osgeo import gdal

graphics=Path(__file__).resolve().parents[1]/'graphics'
sys.path.insert(0,str(graphics))
from pnw.terrain import layout,location,patch_corner

SOURCE='https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/WA_KingCounty_2021_B21/TIFF/USGS_1M_10_x55y528_WA_KingCounty_2021_B21.tif'


def mercator(x,z):
    lon,lat=patch_corner(x,z)
    return 6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))


def bake(source):
    x,z=location('sound',47.65732,-122.30780)
    step=layout('sound')[2]
    left,bottom=-120*step,-144*step
    levels=[]
    data=array('h')
    for radius,divide in ((1,5),(2,8),(3,10)):
        i=math.floor((x-left)/step)-radius
        j=math.floor((z-bottom)/step)-radius
        left+=i*step
        bottom+=j*step
        step/=divide
        cells=(2*radius+1)*divide
        half=step/2
        extent=(*mercator(left-half,bottom-half),*mercator(left+cells*step+half,bottom+cells*step+half))
        ds=gdal.Warp('',source,format='MEM',dstSRS='EPSG:3857',outputBounds=extent,
                     width=cells+1,height=cells+1,resampleAlg='average',dstNodata=-999999)
        samples=ds.ReadAsArray()[::-1]
        if not (samples.min()>-100 and samples.max()<500):raise ValueError('Missing or implausible survey heights')
        data.extend(round(float(h)*100) for h in samples.flat)
        levels.append(dict(i=i,j=j,divide=divide,cells=cells))
    if sys.byteorder!='little':data.byteswap()
    dest=graphics/'assets/seattle'
    (dest/'uw-ground.cm.zlib').write_bytes(zlib.compress(data.tobytes(),9))
    (dest/'uw-ground.json').write_text(json.dumps(dict(source=SOURCE,levels=levels),indent=2)+'\n')

if __name__=='__main__':bake(sys.argv[1])
