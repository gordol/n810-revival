"""Parent-aligned bare-earth tiles for the optional UW terrain pilot."""
from array import array
from dataclasses import dataclass,replace
import json
from pathlib import Path
import sys
import zlib

from geometry import HeightField,Vec
from pnw.summit_detail import RegionalTerrain

ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'


@dataclass(frozen=True)
class SurveyGround(RegionalTerrain):
    survey: HeightField=None
    # Parent cells to replace, in half-open index coordinates.
    covered: tuple=()

    def height(self,x,z):
        from pnw.elevation import surface
        if self.survey:
            child=self.survey
            if (child.origin.x<=x<=child.origin.x+(child.nx-1)*child.dx and
                child.origin.z<=z<=child.origin.z+(child.nz-1)*child.dz):
                return surface(child,x,z)
        return super().height(x,z)


def attach(field):
    from pnw.elevation import surface
    levels=json.loads((ASSETS/'uw-ground.json').read_text())['levels']
    samples=array('h')
    samples.frombytes(zlib.decompress((ASSETS/'uw-ground.cm.zlib').read_bytes()))
    if sys.byteorder!='little':samples.byteswap()
    if len(samples)!=sum((row['cells']+1)**2 for row in levels):raise ValueError('Incomplete UW ground survey')
    offset=0
    def insert(parent,depth):
        nonlocal offset
        row=levels[depth]
        i,j,div,cells=(row[k] for k in ('i','j','divide','cells'))
        x0=parent.origin.x+i*parent.dx
        z0=parent.origin.z+j*parent.dz
        step=parent.dx/div
        values=[]
        for z in range(cells+1):
            for x in range(cells+1):
                y=samples[offset]/100
                offset+=1
                edge=min(x,z,cells-x,cells-z)
                if edge<div:
                    coarse=surface(parent,x0+x*step,z0+z*step)
                    t=edge/div
                    y=coarse+(y-coarse)*t*t*(3-2*t)
                values.append(y)
        child=SurveyGround(cells+1,cells+1,Vec(x0,0,z0),step,step,tuple(values),'meters')
        if depth+1<len(levels):child=insert(child,depth+1)
        return replace(parent,survey=child,covered=(i,j,i+cells//div,j+cells//div))
    return insert(SurveyGround(field.nx,field.nz,field.origin,field.dx,field.dz,field.values,field.units),0)
