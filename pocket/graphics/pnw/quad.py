"""UW Quad trees surveyed by OpenStreetMap contributors, in Sound coordinates."""
from pathlib import Path
import ctypes as C
import struct
import zlib

ASSETS=Path(__file__).resolve().parents[1]/'assets/nature'


def upload_tree(ctx):
    mesh=zlib.decompress((ASSETS/'quad-tree.zlib').read_bytes())
    wood,total=struct.unpack_from('<II',mesh)
    if len(mesh)!=8+total*32:raise ValueError('Invalid Quad tree vertex count')
    textures=[zlib.decompress((ASSETS/(name+'.rgba.zlib')).read_bytes()) for name in ('blossom','leaf')]
    if any(len(image)!=256*256*4 for image in textures):raise ValueError('Invalid Quad canopy texture')
    upload=ctx.lib.pocket_scene_quad_tree
    upload.argtypes=[C.c_void_p,C.c_uint,C.c_uint,C.c_char_p,C.c_char_p,C.c_char_p]
    ctx.check(upload(ctx.handle,wood,total,mesh[8:],*textures))

# Rounded to the same decimetre grid as the regional scenery pack.
TREES=(
    (-97525,476512),(-97432,476593),(-97409,476487),(-97358,476390),
    (-97343,476685),(-97330,476547),(-97292,476339),(-97274,476758),
    (-97268,476480),(-97205,476287),(-97191,476843),(-97141,476200),
    (-97099,476936),(-97070,476268),(-97011,477030),(-96998,476340),
    (-96931,476401),(-96927,477104),(-96854,477173),(-96841,476484),
    (-96780,477243),(-96735,476605),(-96713,477309),(-96651,477381),
    (-96632,476708),(-96580,476764),(-96518,476821),(-96433,476903),
)
TREE_KEYS=frozenset(TREES)


def lawn_mesh(ground,face):
    # Lay the material on the same elevation samples used to ground the trunks.
    # Subdivide to follow the DEM through the sloping court.
    def vertex(along,across):
        across-=.09*along
        x=-9702+.647*along-.762*across
        z=47670+.762*along+.647*across
        return x,ground(x,z)+.075,z
    previous=None
    for across in range(-28,29,4):
        row=[vertex(along,across) for along in range(-76,77,4)]
        if previous:
            for a,b,c,d in zip(previous,previous[1:],row,row[1:]):
                face((a,c,b,b,c,d),(.23,.36,.16),.521)
        previous=row
