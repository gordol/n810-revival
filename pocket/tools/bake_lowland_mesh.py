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


def fit_hillside_roads(nodes,roads,survey,x0,z0,step):
    """Give sloping ground roads a surveyed bench in the shared terrain mesh."""
    from scipy.ndimage import map_coordinates
    from scipy.spatial import cKDTree
    from pnw.road_banks import MAX_CROSSFALL

    # Work in survey-grid coordinates. Keep the original seam with the parent DEM.
    origins=[]
    normals=[]
    widths=[]
    starts=[]
    for a,b,width in roads:
        ax,az=(a[0]-x0)/step,(a[1]-z0)/step
        bx,bz=(b[0]-x0)/step,(b[1]-z0)/step
        margin=(width+4.)/step+1.
        if (min(ax,bx,az,bz)<margin or max(ax,bx)>survey.shape[1]-1-margin
                or max(az,bz)>survey.shape[0]-1-margin):continue
        length=math.hypot(bx-ax,bz-az)
        if length<.01:continue
        count=math.ceil(length*step/max(8.,2*width))
        starts.append(len(origins))
        for i in range(count+1):
            t=i/count
            origins.append((ax+t*(bx-ax),az+t*(bz-az)))
            normals.append(((bz-az)/length,(ax-bx)/length))
            widths.append(width)
    nodes=nodes.astype(int)
    nodes[:,:2]*=4
    if not origins:return nodes
    centers=np.asarray(origins)
    normals=np.asarray(normals)
    widths=np.asarray(widths)
    edges=normals*(widths/step)[:,None]
    mesh=Delaunay(nodes[:,:2]/4)
    def estimated(points):
        faces=mesh.find_simplex(points)
        transform=mesh.transform[faces]
        uv=np.einsum('ijk,ik->ij',transform[:,:2],points-transform[:,2])
        levels=nodes[mesh.simplices[faces],2]*.1
        return levels[:,2]+((levels[:,:2]-levels[:,2,None])*uv).sum(axis=1)
    difference=np.abs(estimated(centers+edges)-estimated(centers-edges))
    # Spend static mesh vertices on visible tilts. Rank by the excess height
    # difference across the pavement so both wide and narrow streets compete.
    excess=difference-2*widths*MAX_CROSSFALL
    # Keep complete road segments together within the regional draw budget.
    severity=np.maximum.reduceat(excess,starts)
    groups=np.flatnonzero(severity>1.5)
    groups=groups[np.argsort(-severity[groups],kind='stable')]
    ends=starts[1:]+[len(centers)]
    selected=[]
    remaining=4800
    for group in groups:
        count=ends[group]-starts[group]
        if count>remaining:continue
        selected.extend(range(starts[group],ends[group]))
        remaining-=count
    if not selected:return nodes
    indices=np.asarray(selected)
    centers,normals,widths,edges=(v[indices] for v in (centers,normals,widths,edges))
    def measured(points):
        return map_coordinates(survey,points.T[::-1],order=1,mode='nearest')
    bank=np.clip((measured(centers+edges)-measured(centers-edges))/(2*widths),
                 -MAX_CROSSFALL,MAX_CROSSFALL)
    # Keep the quantized vertices outside the asphalt. This leaves a small
    # shoulder between the lane and the first triangle of the untreated slope.
    shoulders=normals*((widths+2.)/step)[:,None]
    xy=np.unique(np.rint(4*np.concatenate((centers-shoulders,centers+shoulders))).astype(int),axis=0)
    # Refit old mesh vertices inside each bench too. A retained hill sample
    # between the shoulders would otherwise leave a spike in the pavement.
    tree=cKDTree(centers)
    points=np.vstack((nodes[:,:2],xy))
    # Candidate stations have different widths. A nearby narrow street must
    # not pull a wider carriageway's outer shoulder back up the hill.
    owners=np.full(len(points),-1)
    lateral=np.zeros(len(points))
    best=np.full(len(points),np.inf)
    for i,candidates in enumerate(tree.query_ball_point(points/4,(widths.max()+12.)/step)):
        for k in candidates:
            delta=(points[i]/4-centers[k])*step
            cross=delta@normals[k]
            along=delta[1]*normals[k,0]-delta[0]*normals[k,1]
            if abs(cross)>widths[k]+3.5 or abs(along)>max(5.,widths[k]+1.):continue
            dist=delta@delta
            if dist<best[i]:
                owners[i]=k
                lateral[i]=cross
                best[i]=dist
    original=len(nodes)
    fixed=owners>=0
    owner=owners[fixed]
    cross=lateral[fixed]
    projected=points[fixed]/4-normals[owner]*(cross/step)[:,None]
    levels=np.zeros(len(points))
    levels[fixed]=np.maximum(0.,measured(projected)+bank[owner]*cross)
    nodes[fixed[:original],2]=np.rint(10*levels[:original][fixed[:original]])
    new=fixed[original:]
    extra=np.column_stack((xy[new],np.rint(10*levels[original:][new]))).astype(int)
    result=np.unique(np.vstack((nodes,extra)),axis=0)
    return result


def refine_freeways(nodes,roads,survey,x0,z0,step):
    """Fit excessive transverse and longitudinal grades on the finished freeway mesh."""
    from scipy import sparse
    from scipy.ndimage import map_coordinates
    from scipy.spatial import cKDTree
    from scipy.sparse.linalg import lsmr
    from pnw.road_banks import MAX_CROSSFALL

    # Use the same quantized horizontal coordinates that ship in the mesh.
    # Grades below 10% along an 8 m wheel path need no longitudinal correction.
    half_run=4.
    rise_limit=2.*half_run*.10
    scale=4./step
    centers=[]
    tangents=[]
    widths=[]
    for a,b,width in roads:
        delta=np.subtract(b,a)
        length=np.linalg.norm(delta)
        if length<.1:continue
        n=max(1,math.ceil(length/3.))
        for i in range(n):
            centers.append((np.asarray(a)+delta*((i+.5)/n)-(x0,z0))*scale)
            tangents.append(delta/length)
            widths.append(width)
    if not centers:return nodes
    centers=np.asarray(centers)
    tangent=np.asarray(tangents)
    width=np.asarray(widths)
    normal=np.column_stack((tangent[:,1],-tangent[:,0]))
    margin=((width+10)*scale)[:,None]
    valid=np.all((centers>margin)&(centers<nodes[:,:2].max(axis=0)-margin),axis=1)
    if not valid.any():return nodes
    centers,tangent,normal,width=(v[valid] for v in (centers,tangent,normal,width))
    edges=normal*(width*scale)[:,None]
    forward=tangent*(half_run*scale)
    def samples(mesh,points):
        face=mesh.find_simplex(points)
        transform=mesh.transform[face]
        uv=np.einsum('ijk,ik->ij',transform[:,:2],points-transform[:,2])
        weights=np.column_stack((uv,1.-uv.sum(axis=1)))
        return sparse.csr_matrix((weights.ravel(),mesh.simplices[face].ravel(),
                                  np.arange(0,3*len(points)+1,3)),shape=(len(points),len(mesh.points)))

    mesh=Delaunay(nodes[:,:2])
    heights=nodes[:,2]*.1
    left=samples(mesh,centers-edges)@heights
    right=samples(mesh,centers+edges)@heights
    level=samples(mesh,centers)@heights
    rise=(samples(mesh,centers+forward)-samples(mesh,centers-forward))@heights
    excess=np.maximum(np.maximum(abs(left-level),abs(right-level))-width*MAX_CROSSFALL,abs(rise)-rise_limit)
    bad=np.flatnonzero(excess>.5)
    if not len(bad):return nodes
    # Spend a bounded number of new vertices on the most distorted pavement.
    ranked=bad[np.argsort(-excess[bad],kind='stable')]
    # A long bank should not consume the budget at every three-metre sample.
    # Retain its worst station per eight-metre square.
    _,first=np.unique(np.floor(centers[ranked]/(8.*scale)),axis=0,return_index=True)
    chosen=ranked[np.sort(first)[:384]]
    shoulder=normal*((width+2.)*scale)[:,None]
    tie=normal*((width+8.)*scale)[:,None]
    extra=np.rint(np.vstack([p[chosen] for p in (centers,centers-shoulder,centers+shoulder,
                                                  centers-tie,centers+tie)])).astype(int)
    xy=np.unique(np.vstack((nodes[:,:2],extra)),axis=0)
    initial=samples(mesh,xy)@heights
    mesh=Delaunay(xy)
    # At a bend a single edge-to-edge measurement can hide a ridge down the
    # middle. Test both half-widths and travel along both lanes as well.
    middle=samples(mesh,centers)
    differences=[samples(mesh,centers+side*edges)-middle for side in (-1,1)]
    bounds=[width*MAX_CROSSFALL]*2
    for side in (-.65,0.,.65):
        lane=centers+side*edges
        differences.append(samples(mesh,lane+forward)-samples(mesh,lane-forward))
        bounds.append(np.full(len(lane),rise_limit))
    # Anchor the fitted grade to the surveyed road centers. Several returns
    # along the roadway keep a single retaining wall from setting its height.
    run=np.minimum(24.,width*3.)*scale
    profile=np.mean([map_coordinates(survey,((centers+tangent*(f*run)[:,None])/4).T[::-1],
                                     order=1,mode='nearest') for f in (-1.,-.5,0.,.5,1.)],axis=0)
    differences.append(.35*middle)
    bounds.append(np.full(len(centers),.35*.75))
    matrix=sparse.vstack(differences,format='csr')
    bounds=np.concatenate(bounds)
    # Leave hills and the parent-mesh seam fixed. The freedom to adjust a
    # vertex fades between the outer lane and the bank beyond its shoulder.
    tree=cKDTree(centers)
    gap,station=tree.query(xy)
    freedom=np.clip((width[station]+6.-gap/scale)/4.,0.,1.)
    movable=np.flatnonzero(freedom>0.)
    base=matrix@initial
    base[-len(centers):]-=.35*profile
    adjust=matrix[:,movable].multiply(freedom[movable]).tocsr()
    delta=np.zeros(len(movable))
    anchor=.10*sparse.eye(len(movable),format='csr')
    for _ in range(20):
        error=base+adjust@delta
        residual=error-np.clip(error,-bounds,bounds)
        active=np.abs(residual)>.015
        if not active.any():break
        system=sparse.vstack((adjust[active],anchor),format='csr')
        correction=lsmr(system,np.r_[-residual[active],-.10*delta],damp=.17,maxiter=65)[0]
        delta+=.75*correction
    initial[movable]+=freedom[movable]*delta
    return np.column_stack((xy,np.rint(10*np.maximum(initial,0.)))).astype(int)


def refine_sites(nodes,source,scenery,x0,z0,step,nx,nz):
    """Spend extra vertices at surveyed sites where a structure would change height."""
    import json
    import sqlite3
    from contextlib import closing
    from pnw.seattle_places import road_lines,elevated_street_segments
    from pnw.regional_roads import SEGMENT,WIDTHS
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
    ground_roads=[]
    freeways=[]
    elevated=elevated_street_segments(scenery.resolve())
    for _,kind,line,width,_ in road_lines():
        for a,b in zip(line,line[1:]):
            segment(a,b,3 if kind.startswith('motorway') else 2)
            if frozenset((a,b)) not in elevated:
                ground_roads.append((a,b,width))
                if kind.startswith('motorway'):freeways.append((a,b,width))
    bounds=(math.floor(x0/512),math.floor((x0+(nx-1)*step)/512),
            math.floor(z0/512),math.floor((z0+(nz-1)*step)/512))
    cells=' WHERE tx BETWEEN ? AND ? AND tz BETWEEN ? AND ?'
    with closing(sqlite3.connect(scenery.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for blob, in db.execute('SELECT data FROM features'+cells+" AND model IN ('house','building','garage')",bounds):
            _,_,cx,cz,*_=json.loads(zlib.decompress(blob))
            point(cx/10,cz/10)
        for blob, in db.execute('SELECT data FROM road_tiles'+cells,bounds):
            for ax,az,bx,bz,width in SEGMENT.iter_unpack(zlib.decompress(blob)):
                a,b=(ax/10,az/10),(bx/10,bz/10)
                segment(a,b)
                ground_roads.append((a,b,width/10))
                if width/10>=WIDTHS['motorway']:freeways.append((a,b,width/10))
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
    survey=survey_grid(source,x0,z0,step,nx,nz)
    heights=survey[xy[:,1],xy[:,0]]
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
    nodes=fit_hillside_roads(nodes,ground_roads,survey,x0,z0,step)
    nodes=refine_freeways(nodes,freeways,survey,x0,z0,step)
    if len(nodes)>65536 or nodes.min()<0 or nodes.max()>65535:
        raise ValueError("Road terrain exceeds the indexed mesh format")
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
        tag,divisions=b'TIN3',256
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
