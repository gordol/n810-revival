"""Upload a vehicle body on its first visible frame in the current scene."""
import ctypes as C
import math
from pathlib import Path
import zlib

MODELS={10:(0,'coupe'),5:(1,'delivery-van'),11:(2,'transit-bus'),
        12:(3,'tractor-trailer'),14:(4,'sedan'),15:(5,'crossover'),9:(6,'patrol'),
        17:(7,'pickup'),62:(7,'pickup'),18:(8,'electric'),19:(9,'motorbike'),22:(10,'hatchback'),
        23:(11,'wagon'),24:(12,'three-row-suv'),25:(13,'minivan'),61:(14,'beetle')}
ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'

def upload_visible(ctx,poses,loaded):
    for pose in poses:
        spec=MODELS.get(pose[0])
        if spec is None or spec[0] in loaded:continue
        slot,name=spec
        mesh=zlib.decompress((ASSETS/(name+'.zlib')).read_bytes())
        upload=ctx.lib.pocket_scene_vehicle_mesh
        upload.argtypes=[C.c_void_p,C.c_uint,C.POINTER(C.c_uint),C.c_char_p,C.c_uint]
        groups=(C.c_uint*29).from_buffer_copy(mesh)
        ctx.check(upload(ctx.handle,slot,groups,mesh[116:],(len(mesh)-116)//24))
        loaded.add(slot)


def wheel_travel(poses,owners,previous):
    """Signed rolling distance for each final draw slot, tracked by vehicle identity."""
    state={}
    distances=(C.c_float*len(poses))()
    for i,(kind,x,height,z,yaw,pose,paint) in enumerate(poses):
        owner=owners.get((kind,x,z))
        if owner is None:continue
        distance=0.
        if owner in previous:
            last_x,last_z,last_yaw,distance=previous[owner]
            dx,dz=x-last_x,z-last_z
            # Project along the mean heading. Side slip and steering in place
            # do not roll a wheel. A respawn starts a fresh contact patch.
            if dx*dx+dz*dz>=60.**2:
                distance=0.
            elif dx or dz:
                heading=math.radians(last_yaw+math.remainder(yaw-last_yaw,360.)*.5)
                distance+=dx*math.sin(heading)+dz*math.cos(heading)
        state[owner]=(x,z,yaw,distance)
        distances[i]=distance
    return state,distances
