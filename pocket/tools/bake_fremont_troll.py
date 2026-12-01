"""Bake the Fremont landmark from sculpted volumes into a compact indexed mesh."""
from pathlib import Path
import struct
import zlib

import numpy as np
from scipy.ndimage import map_coordinates
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D, vtkQuadricDecimation

# Local coordinates in metres: visitor's right, up, towards the visitor.
STEP=.065
ORIGIN=np.array([-5.7,-.75,-3.4])
x,y,z=np.ogrid[-5.7:5.8:STEP,-.75:6.4:STEP,-3.4:4.7:STEP]
shape=(len(x),y.shape[1],z.shape[2])
stone=np.full(shape,9.)
parts=[]


def blend(field,distance,soft):
    field[:]=np.minimum(field,distance)-np.maximum(soft-np.abs(field-distance),0)**2/(4*soft)


def oval(cx,cy,cz,rx,ry,rz):
    return (np.sqrt(((x-cx)/rx)**2+((y-cy)/ry)**2+((z-cz)/rz)**2)-1)*min(rx,ry,rz)


def mass(center,radii,soft=.19):
    blend(stone,oval(*center,*radii),soft)


def limb(points,soft=.15):
    for (a,ra),(b,rb) in zip(points,points[1:]):
        vx,vy,vz=np.subtract(b,a)
        t=np.clip(((x-a[0])*vx+(y-a[1])*vy+(z-a[2])*vz)/(vx*vx+vy*vy+vz*vz),0,1)
        d=np.sqrt((x-a[0]-t*vx)**2+(y-a[1]-t*vy)**2+(z-a[2]-t*vz)**2)
        blend(stone,d-ra-t*(rb-ra),soft)


def mesh(field,color,detail,target):
    image=vtkImageData()
    image.SetDimensions(shape)
    image.SetOrigin(*ORIGIN)
    image.SetSpacing(STEP,STEP,STEP)
    image.GetPointData().SetScalars(numpy_to_vtk(np.ascontiguousarray(field.T,dtype='f').ravel()))
    contour=vtkFlyingEdges3D()
    contour.SetInputData(image)
    contour.SetValue(0,0)
    contour.Update()
    reduce=vtkQuadricDecimation()
    reduce.SetInputConnection(contour.GetOutputPort())
    reduce.SetTargetReduction(max(0,1-target/max(1,contour.GetOutput().GetNumberOfCells())))
    reduce.Update()
    poly=reduce.GetOutput()
    pts=vtk_to_numpy(poly.GetPoints().GetData())
    indices=vtk_to_numpy(poly.GetPolys().GetConnectivityArray()).reshape(-1,3)
    samples=((pts-ORIGIN)/STEP).T
    normals=np.array([map_coordinates(g,samples,order=1) for g in np.gradient(field,STEP)]).T
    normals/=np.maximum(.001,np.linalg.norm(normals,axis=1)[:,None])
    px,py,pz=pts.T
    light=.86+.18*(normals@[-.55,.67,.50])
    grain=.018*np.sin(79*px+45*py)*np.sin(52*py-29*pz)+.022*np.cos(5*px+7*py+4*pz)
    if detail:
        grain+=.043*np.sin(42*px+2*np.sin(py*4)+6*pz)*np.clip(1-abs(px+.55)/1.5,0,1)
    rgb=np.uint8(np.clip((light+grain)[:,None]*np.array(color),0,255))
    parts.append((pts,rgb,indices))


# Hunched back, shoulders and head share a surface with the bent arms.
mass((-.15,1.27,-.84),(3.05,1.98,1.62))
mass((-.15,2.67,-.75),(3.73,1.30,1.49),.48)
mass((-.02,3.93,.06),(1.11,1.54,1.03),.32)
mass((.05,3.55,.60),(.84,1.08,.66))
mass((-.04,3.00,1.01),(.53,.57,.37))
limb([((-.07,4.42,.94),.22),((-.18,3.91,1.29),.34),((-.25,3.85,1.47),.27)])
mass((.04,3.81,1.28),(.35,.17,.23))
mass((.03,3.28,1.24),(.42,.12,.16))
mass((.02,3.12,1.24),(.35,.10,.12),.05)
# Hair swept across one eye, brow over the hubcap and hanging beard.
for i in range(7):
    t=i/6
    limb([((-.41+.47*t,5.18+.08*t,.34),.25),
          ((-.91+.61*t,4.58,.59+.41*t),.22),
          ((-1.01+.49*t,3.69+.38*t,.62+.44*t),.12)],.12)
limb([((.16,4.55,.89),.15),((.48,4.62,.88),.16),((.73,4.46,.72),.12)])
for i in range(7):
    t=i/6
    limb([((-.37+.67*t,2.97,1.24),.15),
          ((-.39+.65*t,2.32+.17*abs(2*t-1),1.03),.12),
          ((-.47+.64*t,1.78+.45*abs(2*t-1),.77),.06)],.10)
limb([((-2.58,2.81,-.54),.96),((-3.43,2.22,-.20),.75),
      ((-3.21,1.05,.76),.59),((-3.18,.79,1.51),.49)])
mass((-3.15,.71,1.62),(.90,.41,.58))
for i,(end,depth) in enumerate([(-4.53,2.1),(-3.84,2.72),(-3.04,2.94),(-2.07,2.43)]):
    base=-3.82+i*.44
    limb([((base,.70,1.62),.24),(((base+end)/2,.55,depth-.20),.21),
          ((end,.08,depth),.16)],.09)
limb([((2.48,2.66,-.70),1.02),((3.25,1.98,-.12),.83),
      ((2.60,1.74,.78),.70),((1.58,1.86,1.28),.53)])
mass((1.59,1.81,1.41),(1.02,.48,.55))
for i in range(4):
    px=.82+i*.46
    limb([((px,1.88,1.50),.30),((px-.12,1.54,1.95+.10*i),.28),
          ((px-.15,.72,2.07+.10*i),.22),((px+.02,.36,2.16+.09*i),.15)],.09)
# Recesses retain the brow, nostrils and narrow mouth at viewing distance.
for cavity in [(.46,4.34,.94,.24,.19,.22),(-.38,3.77,1.59,.09,.06,.08),
               (.06,3.77,1.49,.08,.05,.07),(.02,3.20,1.34,.31,.035,.10)]:
    np.maximum(stone,-oval(*cavity),out=stone)
mesh(stone,(159,154,143),True,7400)
mesh(oval(.46,4.34,.92,.163,.145,.095),(204,211,214),False,120)

out=Path(__file__).resolve().parents[1]/'graphics/assets/seattle/fremont-troll.mesh.zlib'
vertices=bytearray();faces=bytearray()
for pts,rgb,tri in parts:
    offset=len(vertices)//9
    for point,color in zip(pts,rgb):
        vertices.extend(struct.pack('<3h3B',*np.rint(point*1000).astype(int),*color))
    faces.extend((tri+offset).astype('<u2').tobytes())
out.write_bytes(zlib.compress(struct.pack('<I',len(vertices)//9)+vertices+faces,9))
