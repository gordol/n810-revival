"""Bake the Puget Sound surface mask from 2024 Census TIGER/Line AREAWATER ZIPs."""
from array import array
import json
import math
from urllib.parse import parse_qs,urlsplit
from pathlib import Path
import sys
import zlib

from osgeo import gdal, ogr, osr

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.terrain import patch_corner

def sloping_lakes(layer,assets):
    """Check standing-water interiors against the available bare-earth DEM."""
    meta=json.loads((assets/'source.json').read_text())
    extent=parse_qs(urlsplit(meta['request']).query)['bbox'][0]
    west,south,east,north=map(float,extent.split(','))
    size=meta['size']
    dx,dz=(east-west)/size,(north-south)/size
    heights=array('h')
    heights.frombytes(zlib.decompress((assets/'elevation.i16.zlib').read_bytes()))
    if sys.byteorder!='little':heights.byteswap()
    layer.SetSpatialFilterRect(west,south,east,north)
    layer.SetAttributeFilter("MTFCC = 'H2030'")
    rejected=[]
    point=ogr.Geometry(ogr.wkbPoint)
    for feature in layer:
        geom=feature.GetGeometryRef()
        x0,x1,z0,z1=geom.GetEnvelope()
        if x0<west or x1>east or z0<south or z1>north:continue
        samples=[]
        for j in range(int((z0-south)/dz),min(size,int((z1-south)/dz)+1)):
            for i in range(int((x0-west)/dx),min(size,int((x1-west)/dx)+1)):
                point.SetPoint_2D(0,west+(i+.5)*dx,south+(j+.5)*dz)
                if geom.Contains(point):samples.append(heights[j*size+i])
        if len(samples)>=8:
            samples.sort()
            if samples[9*len(samples)//10]-samples[len(samples)//10]>50:
                rejected.append(str(int(feature.GetField('HYDROID'))))
    layer.SetSpatialFilter(None)
    return rejected

def bake(source,output):
    # Raster rows run northward, in the same orientation as the flight mesh.
    width=4096
    west,south=patch_corner(-65536,-49152)
    east,north=patch_corner(65536,81920)
    def mercator(lon,lat):
        return (6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat))))
    x,z=mercator(west,south)
    right,top=mercator(east,north)
    grid=gdal.GetDriverByName('MEM').Create('',width,width,1,gdal.GDT_Byte)
    grid.SetGeoTransform((x,(right-x)/width,0,z,0,(top-z)/width))
    crs=osr.SpatialReference()
    crs.ImportFromEPSG(3857)
    grid.SetProjection(crs.ExportToWkt())
    for county in ('029','033','035','045','053','061','067'):
        shapes=ogr.Open('/vsizip/'+str((source/(county+'.zip')).resolve()))
        layer=shapes.GetLayer()
        # TIGER includes glaciers in AREAWATER. Ice retains terrain
        # scenery and collision, including where glaciers reach a lake.
        ids=sloping_lakes(layer,Path(__file__).resolve().parents[1]/'graphics/assets/summit')
        where="MTFCC <> 'H2081'"
        if ids:where+=" AND HYDROID NOT IN ('"+"','".join(ids)+"')"
        if layer.SetAttributeFilter(where)!=ogr.OGRERR_NONE:
            raise ValueError('Invalid hydrography filter')
        if gdal.RasterizeLayer(grid,[1],layer,burn_values=[160]):
            raise RuntimeError('Failed to rasterize county '+county)
        # Preserve the tidal class for the sea-level mesh. Inland water
        # retains the elevation of its own basin or channel.
        layer.SetAttributeFilter("MTFCC IN ('H2051','H2053')")
        if gdal.RasterizeLayer(grid,[1],layer,burn_values=[255]):
            raise RuntimeError('Failed to rasterize tidal water in '+county)
    output.write_bytes(zlib.compress(grid.ReadRaster(),9))

if __name__=='__main__':
    bake(Path(sys.argv[1]),Path(sys.argv[2]))
