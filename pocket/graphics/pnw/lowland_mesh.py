"""One baked triangle surface for lowland scenery, ground queries and photo tiles."""
from array import array
from dataclasses import dataclass
import hashlib
from struct import Struct,iter_unpack,unpack_from
import zlib

from data_paths import rainier_cache
from geometry import Vec
from pnw.elevation import BaseCrop,AlignedRelief,surface
from pnw.lowland_ground import COVERED

def installed_mesh():
    return rainier_cache()/'lowland-mesh.zlib'

VERTEX=Struct('=7f')


@dataclass(frozen=True)
class PhotoCrop(BaseCrop):
    inset: object=None


@dataclass(frozen=True)
class PhotoRelief(AlignedRelief):
    inset: object=None


class LowlandMesh:
    def __init__(self,parent):
        west,south,east,north=COVERED
        self.origin=Vec(parent.origin.x+west*parent.dx,0,parent.origin.z+south*parent.dz)
        self.dx=self.dz=parent.dx/4
        self.nx,self.nz=4*(east-west)+1,4*(north-south)+1
        packed=installed_mesh().read_bytes()
        self.cache_key=hashlib.sha256(packed).digest()
        data=zlib.decompress(packed)
        tag,n,f=unpack_from('<4sII',data)
        if tag not in (b'TIN1',b'TIN2',b'TIN3') or len(data)!=12+6*(n+f):raise ValueError('Invalid lowland mesh')
        divisions={b'TIN1':16,b'TIN2':64,b'TIN3':256}[tag]
        step=parent.dx/divisions
        vertices=[]
        self.photo_vertices=[]
        for i,j,dm in iter_unpack('<3H',data[12:12+6*n]):
            x,z=self.origin.x+i*step,self.origin.z+j*step
            edge=min(i,j,(east-west)*divisions-i,(north-south)*divisions-j)
            y=dm*.1
            if edge<divisions:
                old=surface(parent,x,z)
                y=old+(y-old)*edge/divisions
            vertices.append((x,y,z))
            self.photo_vertices.append(VERTEX.pack(x,y,z,.28,.39,.24,.219))
        self.values=tuple(y for x,y,z in vertices)
        self.max_height=max(self.values)
        slopes=[0.]*n
        areas=[0.]*n
        self.faces=list(iter_unpack('<3H',data[12+6*n:]))
        self.planes=[]
        self.bins=[[] for _ in range(self.nx*self.nz)]
        for face,(a,b,c) in enumerate(self.faces):
            ax,ay,az=vertices[a]; bx,by,bz=vertices[b]; cx,cy,cz=vertices[c]
            dx,dz=bx-ax,bz-az
            ex,ez=cx-ax,cz-az
            det=dx*ez-dz*ex
            # u,v are the weights of B,C. World-space derivatives also give the ground slope.
            ux,uz,vx,vz=ez/det,-ex/det,-dz/det,dx/det
            slope=(ez+ex)*(by-ay)-(dz+dx)*(cy-ay)
            for i in (a,b,c):
                slopes[i]+=slope
                areas[i]+=det
            self.planes.append((ax,az,ux,uz,vx,vz,ay,by-ay,cy-ay))
            lo=self.bin_at(min(ax,bx,cx),min(az,bz,cz))
            hi=self.bin_at(max(ax,bx,cx),max(az,bz,cz))
            for j in range(lo[1],hi[1]+1):
                for i in range(lo[0],hi[0]+1):self.bins[j*self.nx+i].append(face)

        self.ground_vertices=[]
        for i,(x,y,z) in enumerate(vertices):
            shade=max(.45,min(1.2,.88+.52*slopes[i]/areas[i]))
            r,g,b=(.11,.32,.37) if y<=0 else (.28,.39,.24)
            self.ground_vertices.append(VERTEX.pack(x,y,z,r*shade,g*shade,b*shade,.20 if y<=0 else .216))

    def bin_at(self,x,z):
        return (max(0,min(self.nx-1,int((x-self.origin.x)/self.dx))),
                max(0,min(self.nz-1,int((z-self.origin.z)/self.dz))))

    def sample(self,x,z):
        i,j=self.bin_at(x,z)
        for index in self.bins[j*self.nx+i]:
            ax,az,ux,uz,vx,vz,y,dy,ey=self.planes[index]
            dx,dz=x-ax,z-az
            u,v=ux*dx+uz*dz,vx*dx+vz*dz
            if u>=-1e-9 and v>=-1e-9 and u+v<=1+1e-9:return y+u*dy+v*ey
        raise ValueError('Point outside the lowland mesh')

    def candidates(self,left,bottom,right,top):
        i,j=self.bin_at(left,bottom)
        k,l=self.bin_at(right,top)
        faces=set()
        for row in range(j,l+1):
            for bucket in self.bins[row*self.nx+i:row*self.nx+k+1]:faces.update(bucket)
        return sorted(faces)

    def pavement(self,points):
        from pnw.seattle_places import split_pavement
        xs,zs=zip(*points)
        result=[]
        for index in self.candidates(min(xs),min(zs),max(xs),max(zs)):
            ax,az,ux,uz,vx,vz,*_=self.planes[index]
            poly=points
            # Intersect the pavement with the three inward-facing half planes.
            for a,b,offset in ((ux,uz,0),(vx,vz,0),(-ux-vx,-uz-vz,-1)):
                edge=a*ax+b*az+offset
                d=[a*x+b*z-edge for x,z in poly]
                if max(d)<=0:break
                if min(d)<0:_,poly=split_pavement(poly,a,b,edge)
                if len(poly)<3:break
            else:
                if poly is points:return [points]
                result.append(poly)
        return result

    def triangles(self,faces,vertices):
        result=array('f')
        for index in faces:
            a,b,c=self.faces[index]
            result.frombytes(vertices[a]+vertices[c]+vertices[b])
        return result

    def ground(self,aerial):
        vertices=self.ground_vertices
        if aerial is None:
            land_material=Struct('=f').pack(.197)
            vertices=[v[:-4]+land_material if y>0 else v for v,y in zip(vertices,self.values)]
        return self.triangles(range(len(self.faces)),vertices)

    def photo(self,key,field,values,width):
        from dataclasses import replace
        from pnw.terrain import PATCH_STEP,aligned_photo
        import math
        cx,cz=(v*PATCH_STEP for v in key)
        left,bottom=cx-width/2,cz-width/2
        right,top=left+width,bottom+width
        faces=self.candidates(left,bottom,right,top)
        mesh=self.triangles(faces,self.photo_vertices)
        ox,oz=self.origin.x,self.origin.z
        if ox<=left and oz<=bottom and right<=ox+(self.nx-1)*self.dx and top<=oz+(self.nz-1)*self.dz:
            grid=PhotoCrop(2,2,Vec(left,0,bottom),width,width,(self.max_height,)*4,'meters',self)
            return grid,mesh

        # The exterior uses the parent triangles and matches the inset's perimeter exactly.
        dx,dz=field.dx,field.dz
        ix,iz=math.floor((left-field.origin.x)/dx),math.floor((bottom-field.origin.z)/dz)
        nx=math.ceil((right-field.origin.x)/dx)-ix+1
        nz=math.ceil((top-field.origin.z)/dz)-iz+1
        origin=Vec(field.origin.x+ix*dx,0,field.origin.z+iz*dz)
        grid,regular=aligned_photo(replace(field,inset=None),origin,nx,nz,dx,dz,left,bottom,width,values)
        raw=memoryview(regular).cast('B')
        west,south,east,north=COVERED
        for j in range(nz-1):
            for i in range(nx-1):
                if west<=ix+i<east and south<=iz+j<north:continue
                a=(j*nx+i)*28
                b=a+nx*28
                mesh.frombytes(b''.join(raw[k:k+28] for k in (a,b,a+28,a+28,b,b+28)))
        args=(nx,nz,origin,dx,dz,grid.values,'meters')
        if isinstance(grid,AlignedRelief):return PhotoRelief(*args,grid.changed_bounds,self),mesh
        return PhotoCrop(*args,self),mesh
