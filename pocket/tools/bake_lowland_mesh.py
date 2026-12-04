"""Bake surveyed lowland triangles. Requires GDAL, NumPy and SciPy only at build time."""
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

import numpy as np
from osgeo import gdal
from scipy.ndimage import distance_transform_edt, maximum_filter, minimum_filter
from scipy.spatial import Delaunay

graphics=Path(__file__).resolve().parents[1]/'graphics'
sys.path[:0]=[str(graphics),str(graphics.parent/'shell')]
from pnw.lowland_ground import COVERED
from pnw.terrain import layout,patch_corner


def bake(source,target):
    from pnw.seattle_places import road_lines
    from pnw.terrain import GRIDS
    west,south,east,north=COVERED
    spacing=layout('sound')[2]
    step=spacing/16
    columns,rows=GRIDS['sound'][-2:]
    x0,z0=(west-columns//2)*spacing,(south-rows//2)*spacing
    nx,nz=(east-west)*16+1,(north-south)*16+1

    def mercator(x,z):
        lon,lat=patch_corner(x,z)
        return 6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))

    bounds=(*mercator(x0-step/2,z0-step/2),*mercator(x0+(nx-.5)*step,z0+(nz-.5)*step))
    grid=gdal.Warp('',str(source),format='MEM',dstSRS='EPSG:3857',outputBounds=bounds,width=nx,height=nz,
                   resampleAlg='bilinear',overviewLevel='NONE',errorThreshold=0,dstNodata=-32768,
                   warpOptions=['XSCALE=1','YSCALE=1']).ReadAsArray()[::-1]
    if not np.all(np.isfinite(grid)&(grid>-500)&(grid<6000)):raise ValueError('Incomplete Sound survey')
    heights=np.maximum(grid,0)
    z,x=np.indices(heights.shape)
    points=np.column_stack((x.ravel(),z.ravel()))
    edge=np.minimum.reduce((x,z,nx-1-x,nz-1-z))
    roads=np.ones(heights.shape,dtype=bool)
    for _,_,line,_,_ in road_lines():
        for a,b in zip(line,line[1:]):
            count=max(1,math.ceil(math.dist(a,b)/step))
            i=np.rint((np.linspace(a[0],b[0],count+1)-x0)/step).astype(int)
            j=np.rint((np.linspace(a[1],b[1],count+1)-z0)/step).astype(int)
            valid=(i>=0)&(i<nx)&(j>=0)&(j<nz)
            roads[j[valid],i[valid]]=False
    distance=distance_transform_edt(roads)*step
    flat=maximum_filter(heights,3)-minimum_filter(heights,3)<2
    bank=maximum_filter(heights,11)-minimum_filter(heights,11)>10
    weight=(1+4*np.exp(-(distance/100)**2)+3*((heights>0)&flat&bank)).ravel()
    selected=np.flatnonzero((x%16==0)&(z%16==0))
    # Match the shipped 208 m rectangle's triangle budget, with its parent-cell perimeter.
    budget=4*(east-west)*(north-south)+(east-west)+(north-south)+1
    while True:
        mesh=Delaunay(points[selected])
        if len(selected)==budget:break
        face=mesh.find_simplex(points)
        transform=mesh.transform[face]
        uv=np.einsum('ijk,ik->ij',transform[:,:2],points-transform[:,2])
        barycentric=np.column_stack((uv,1-uv.sum(axis=1)))
        predicted=(barycentric*heights.ravel()[selected[mesh.simplices[face]]]).sum(axis=1)
        error=np.abs(predicted-heights.ravel())*weight
        error[edge.ravel()==0]=-1
        error[selected]=-1
        order=np.lexsort((-error,face))
        best=order[np.r_[True,face[order[1:]]!=face[order[:-1]]]]
        batch=min(budget-len(selected),max(512,len(selected)//3))
        selected=np.r_[selected,best[np.argsort(-error[best])[:batch]]]
    nodes=np.column_stack((points[selected],np.rint(10*heights.ravel()[selected]))).astype('<u2')
    faces=mesh.simplices
    centers=points[selected[faces]].mean(axis=1)//16
    faces=faces[np.lexsort((centers[:,0],centers[:,1]))].astype('<u2')
    target.write_bytes(zlib.compress(struct.pack('<4sII',b'TIN1',len(nodes),len(faces))+nodes.tobytes()+faces.tobytes(),9))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--output',type=Path,default=graphics/'assets/seattle/lowland-mesh.zlib')
    args=parser.parse_args()
    bake(args.source,args.output)
