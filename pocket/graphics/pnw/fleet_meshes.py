"""Stream visible vehicle bodies into the current scene."""
import ctypes as C
from itertools import chain
import math
from pathlib import Path
import zlib

MODELS={10:(0,'coupe'),5:(1,'delivery-van'),11:(2,'transit-bus'),
        12:(3,'tractor-trailer'),14:(4,'sedan'),15:(5,'crossover'),9:(6,'patrol'),
        17:(7,'pickup'),62:(7,'pickup'),18:(8,'electric'),19:(9,'motorbike'),22:(10,'hatchback'),
        23:(11,'wagon'),24:(12,'three-row-suv'),25:(13,'minivan'),61:(14,'beetle')}
SLOT_COUNT=len(set(MODELS.values()))
ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'


def load_vehicle_mesh(name):
    """Disk access, inflation and payload slicing all run on the asset worker."""
    mesh=zlib.decompress((ASSETS/(name+'.zlib')).read_bytes())
    header=C.c_uint*29
    offset=C.sizeof(header)
    if len(mesh)<=offset or (len(mesh)-offset)%24:
        raise ValueError(f'Invalid vehicle mesh: {name}')
    return header.from_buffer_copy(mesh),mesh[offset:]


def upload_visible(ctx,poses,loaded,jobs,submit,player=None):
    """Keep at most two pending meshes and submit one ready VBO per frame."""
    if len(loaded)==SLOT_COUNT:return
    # Different actors can use the same slot (e.g. pickup and wrecker).
    # Finish pending uploads even when traffic has moved out of view.
    for slot,job in jobs.items():
        if not job.done():continue
        groups,vertices=job.result()
        upload=ctx.lib.pocket_scene_vehicle_mesh
        upload.argtypes=[C.c_void_p,C.c_uint,C.POINTER(C.c_uint),C.c_char_p,C.c_uint]
        ctx.check(upload(ctx.handle,slot,groups,vertices,len(vertices)//24))
        loaded.add(slot)
        del jobs[slot]
        break
    if len(jobs)>=2:return
    for kind in chain((player,),(pose[0] for pose in poses)):
        spec=MODELS.get(22 if kind==79 else kind)
        if spec is None:continue
        slot,name=spec
        if slot in loaded or slot in jobs:continue
        jobs[slot]=submit(load_vehicle_mesh,name)
        if len(jobs)>=2:break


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
