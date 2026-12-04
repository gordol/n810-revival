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


def survey_grid(source,x0,z0,step,nx,nz):
    def mercator(x,z):
        lon,lat=patch_corner(x,z)
        return 6378137*math.radians(lon),6378137*math.asinh(math.tan(math.radians(lat)))

    bounds=(*mercator(x0-step/2,z0-step/2),*mercator(x0+(nx-.5)*step,z0+(nz-.5)*step))
    grid=gdal.Warp('',str(source),format='MEM',dstSRS='EPSG:3857',outputBounds=bounds,width=nx,height=nz,
                   resampleAlg='bilinear',overviewLevel='NONE',errorThreshold=0,dstNodata=-32768,
                   warpOptions=['XSCALE=1','YSCALE=1']).ReadAsArray()[::-1]
    if not np.all(np.isfinite(grid)&(grid>-500)&(grid<6000)):raise ValueError('Incomplete Sound survey')
    return np.maximum(grid,0)


def refine_sites(nodes,source,scenery,x0,z0,step,nx,nz):
    """Spend extra vertices at surveyed sites where a structure would change height."""
    import json
    import sqlite3
    from contextlib import closing
    from pnw.seattle_places import road_lines
    from pnw.regional_roads import SEGMENT
    candidates={}
    def point(x,z,priority=1):
        i,j=round((x-x0)/step),round((z-z0)/step)
        if 64<i<nx-65 and 64<j<nz-65:
            candidates[i,j]=max(priority,candidates.get((i,j),0))
    def segment(a,b,priority=1):
        count=max(1,math.ceil(math.dist(a,b)/20))
        for k in range(count):
            point(a[0]+(b[0]-a[0])*k/count,a[1]+(b[1]-a[1])*k/count,priority)
        point(*b,priority)
    for _,kind,line,_,_ in road_lines():
        for a,b in zip(line,line[1:]):segment(a,b,3 if kind.startswith('motorway') else 2)
    bounds=(math.floor(x0/512),math.floor((x0+(nx-1)*step)/512),
            math.floor(z0/512),math.floor((z0+(nz-1)*step)/512))
    cells=' WHERE tx BETWEEN ? AND ? AND tz BETWEEN ? AND ?'
    with closing(sqlite3.connect(scenery.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for blob, in db.execute('SELECT data FROM features'+cells+" AND model IN ('house','building','garage')",bounds):
            _,_,cx,cz,*_=json.loads(zlib.decompress(blob))
            point(cx/10,cz/10)
        for blob, in db.execute('SELECT data FROM road_tiles'+cells,bounds):
            for ax,az,bx,bz,_ in SEGMENT.iter_unpack(zlib.decompress(blob)):
                segment((ax/10,az/10),(bx/10,bz/10))
        for blob, in db.execute('SELECT points FROM regional_bridges'):
            deck=json.loads(blob)
            point(*deck[0],3)
            point(*deck[-1],3)
        for before,after in db.execute('SELECT before,after FROM bridge_approaches'):
            for path in (json.loads(before),json.loads(after)):
                for x,z in path:point(x,z,3)
    sites=sorted(candidates)
    xy=np.asarray(sites)
    priority=np.array([candidates[site] for site in sites])
    # Sample the same bare-earth product across the region once, at the
    # quantized site coordinates. No regional pack or GDAL is used in flight.
    heights=survey_grid(source,x0,z0,step,nx,nz)[xy[:,1],xy[:,0]]
    nodes=nodes.astype(int)
    nodes[:,:2]*=4
    # At most 3,072 new survey vertices across the entire corridor. Refine
    # at most one site per triangle before evaluating the changed surface.
    for _ in range(4):
        mesh=Delaunay(nodes[:,:2])
        faces=mesh.find_simplex(xy)
        transform=mesh.transform[faces]
        uv=np.einsum('ijk,ik->ij',transform[:,:2],xy-transform[:,2])
        weights=np.column_stack((uv,1-uv.sum(axis=1)))
        errors=np.abs((weights*nodes[mesh.simplices[faces],2]).sum(axis=1)*.1-heights)
        score=errors*priority
        order=np.lexsort((-score,faces))
        best=order[np.r_[True,faces[order[1:]]!=faces[order[:-1]]]]
        add=best[np.argsort(-score[best])[:768]]
        add=add[errors[add]>1.]
        if not len(add):break
        # Source samples at an existing node can differ slightly after
        # resampling. Keep one height per horizontal coordinate.
        existing=set(map(tuple,nodes[:,:2]))
        add=[k for k in add if tuple(xy[k]) not in existing]
        if not add:break
        nodes=np.vstack((nodes,np.column_stack((xy[add],np.rint(10*heights[add]))).astype(int)))
    return nodes.astype('<u2'),Delaunay(nodes[:,:2]).simplices


def bake(source,target,scenery=None):
    from pnw.seattle_places import road_lines
    from pnw.terrain import GRIDS
    west,south,east,north=COVERED
    spacing=layout('sound')[2]
    step=spacing/16
    columns,rows=GRIDS['sound'][-2:]
    x0,z0=(west-columns//2)*spacing,(south-rows//2)*spacing
    nx,nz=(east-west)*16+1,(north-south)*16+1

    heights=survey_grid(source,x0,z0,step,nx,nz)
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
    if scenery is None:
        tag,divisions,faces=b'TIN1',16,mesh.simplices
    else:
        tag,divisions=b'TIN2',64
        nodes,faces=refine_sites(nodes,source,scenery,x0,z0,step/4,(nx-1)*4+1,(nz-1)*4+1)
    centers=nodes[faces,:2].mean(axis=1)//divisions
    faces=faces[np.lexsort((centers[:,0],centers[:,1]))].astype('<u2')
    target.write_bytes(zlib.compress(struct.pack('<4sII',tag,len(nodes),len(faces))+nodes.tobytes()+faces.tobytes(),9))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--output',type=Path,default=graphics/'assets/seattle/lowland-mesh.zlib')
    parser.add_argument('--scenery',type=Path,help='Refine elevations at features in this Puget Sound scenery database')
    args=parser.parse_args()
    bake(args.source,args.output,args.scenery)
