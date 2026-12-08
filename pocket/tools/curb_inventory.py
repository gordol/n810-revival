"""Match municipal curb capacity to eligible road edges in the regional bake."""
from collections import defaultdict
import json
import math
import zlib
from seattle_curbs import ASSET


class CurbInventory:
    def __init__(self,project):
        self.cells=defaultdict(list)
        # Keep just sampled positions and the direction of legal travel.
        for side,capacity,coords in json.loads(zlib.decompress(ASSET.read_bytes())):
            path=[project(lon/1e7,lat/1e7) for lon,lat in coords]
            segments=[(a,b,math.dist(a,b)) for a,b in zip(path,path[1:]) if a!=b]
            length=sum(d for _,_,d in segments)
            count=min(capacity,int(length//70))
            along=0.
            idx=0
            sx,sz={'N':(0,1),'S':(0,-1),'E':(1,0),'W':(-1,0)}[side]
            for i in range(count):
                at=length*(i+.5)/count
                while along+segments[idx][2]<at:
                    along+=segments[idx][2]
                    idx+=1
                a,b,d=segments[idx]
                ux,uz=(b[0]-a[0])/d,(b[1]-a[1])/d
                x,z=round(a[0]+(at-along)*ux),round(a[1]+(at-along)*uz)
                if uz*sx-ux*sz<0:ux,uz=-ux,-uz
                self.cells[x//640,z//640].append((x,z,ux,uz))

        self.covered={(i+dx,j+dz) for i,j in self.cells for dx in (-1,0,1) for dz in (-1,0,1)}

    def near_cell(self,i,j):
        return (i,j) in self.covered

    def matches(self,a,b):
        # Return mapped capacity on the same side, parallel to this OSM edge.
        # Index the segment in short intervals to avoid scanning a diagonal bbox.
        length=math.dist(a,b)
        if length<110:return
        ux,uz=(b[0]-a[0])/length,(b[1]-a[1])/length
        steps=math.ceil(length/480)
        cells=set()
        for i in range(steps+1):
            x,z=a[0]+i/steps*(b[0]-a[0]),a[1]+i/steps*(b[1]-a[1])
            cells.update((math.floor(x/640)+dx,math.floor(z/640)+dz)
                         for dx in (-1,0,1) for dz in (-1,0,1))
        for cell in sorted(cells):
            for x,z,vx,vz in self.cells.get(cell,()):
                along=(x-a[0])*ux+(z-a[1])*uz
                across=(x-a[0])*uz-(z-a[1])*ux
                direction=ux*vx+uz*vz
                if not 55<=along<=length-55 or not 12<=abs(across)<=90:continue
                if direction*math.copysign(1,across)<.90:continue
                yield x,z,along,across,ux,uz
