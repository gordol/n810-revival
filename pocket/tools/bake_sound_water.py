"""Bake the Puget Sound surface mask from 2024 Census TIGER/Line AREAWATER ZIPs."""
import math
from pathlib import Path
import sys
import zlib

from osgeo import gdal, ogr, osr

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.terrain import patch_corner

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
        layer.SetAttributeFilter("MTFCC <> 'H2081'")
        if gdal.RasterizeLayer(grid,[1],layer,burn_values=[255]):
            raise RuntimeError('Failed to rasterize county '+county)
    output.write_bytes(zlib.compress(grid.ReadRaster(),9))

if __name__=='__main__':
    bake(Path(sys.argv[1]),Path(sys.argv[2]))
