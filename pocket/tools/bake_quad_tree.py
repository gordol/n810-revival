"""Bake a compact Quad tree from Poly Haven's separate-buffer Jacaranda glTF.

Pass the glTF, its external .bin, the diffuse/alpha image directory, the Yoshino
photograph listed in assets/nature/README.md and the destination directory.
Runtime assets require neither the source geometry nor scientific Python.
"""
import argparse
import json
from pathlib import Path
import struct
import zlib

import numpy as np
from PIL import Image


def bake(gltf, binary, textures, flower, output):
    doc = json.loads(gltf.read_text())
    data = np.memmap(binary, mode='r', dtype='u1')

    def accessor(index):
        acc = doc['accessors'][index]
        view = doc['bufferViews'][acc['bufferView']]
        dtype = {5126: '<f4', 5125: '<u4', 5123: '<u2'}[acc['componentType']]
        n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[acc['type']]
        offset = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
        assert 'byteStride' not in view
        return np.frombuffer(data, dtype, acc['count'] * n, offset).reshape(-1, n)

    mesh = []
    for limb, primitive in zip(('branches', 'trunk'), doc['meshes'][0]['primitives']):
        attr = primitive['attributes']
        xyz = accessor(attr['POSITION'])
        triangles = accessor(primitive['indices']).reshape(-1, 3)
        # Weld neighbouring samples and remove the zero-area triangles left
        # along UV seams. Preserve the indexed scan's branching topology.
        cell = .64 if limb == 'branches' else .17
        grid = np.floor(xyz / cell).astype('i4')
        keys = grid @ np.array([1, 4096, 4096**2], dtype='i8')
        _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
        faces = inverse[triangles]
        faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) &
                      (faces[:, 0] != faces[:, 2])]
        _, unique = np.unique(np.sort(faces, axis=1), axis=0, return_index=True)
        face = faces[unique].ravel()
        counts = np.bincount(inverse)
        centers = np.column_stack([np.bincount(inverse, v)/counts for v in xyz.T])
        uv = accessor(attr['TEXCOORD_0'])[first] % 1
        image = np.asarray(Image.open(textures / f'jacaranda_tree_{limb}_diff_1k.jpg').convert('RGB'))
        color = image[(uv[:, 1]*image.shape[0]).astype(int), (uv[:, 0]*image.shape[1]).astype(int)]/255.
        normal = accessor(attr['NORMAL'])[first]
        light = .72 + .30*np.maximum(0, normal @ [-.40, .82, .40])
        wood = np.column_stack((uv, color*light[:, None], centers*.46))
        mesh.append(wood[face])

    wood_count = sum(len(part) for part in mesh)
    leaves = doc['meshes'][0]['primitives'][2]['attributes']
    tips = accessor(leaves['POSITION'])[::49] * .46
    _, first = np.unique(np.floor(tips/.64), axis=0, return_index=True)
    rng = np.random.default_rng(1203)
    cards = []
    for center in tips[first]:
        angle = rng.uniform(0, 2*np.pi)
        wide = rng.uniform(.34, .62)*np.array([np.cos(angle), 0, np.sin(angle)])
        up = rng.uniform(.30, .53)*np.array([-.42*np.sin(angle), 1, .42*np.cos(angle)])
        shade = np.clip(.59 + center[1]*.045 + .022*center[0] + rng.uniform(-.08,.08), .5, 1.)
        for u,v in ((0,0),(1,0),(1,1),(0,0),(1,1),(0,1)):
            point = center + (2*u-1)*wide + (1-2*v)*up
            cards.append([u,v,shade,shade,shade,*point])
    mesh.append(cards)
    packed = np.concatenate(mesh).astype('<f4')
    output.mkdir(parents=True, exist_ok=True)
    (output/'quad-tree.zlib').write_bytes(zlib.compress(struct.pack('<II',wood_count,len(packed))+packed.tobytes(),9))

    # Use the left spray against clear sky. Remove blue spill around petal edges.
    photo = Image.open(flower).convert('RGB').resize((960,640)).crop((32,104,585,540))
    pixels = np.asarray(photo).astype(float)
    alpha = np.clip((pixels[:,:,0]-pixels[:,:,2]+36)/32,0,1)
    photo.putalpha(Image.fromarray((alpha*255).astype('u1')))
    # A card is roughly a metre across. Place several small sprays on each
    # twig so single flowers keep their scale when walked past at eye level.
    spray = photo.resize((76,60), Image.Resampling.LANCZOS)
    photo = Image.new('RGBA',(256,256))
    for y in range(25,235,23):
        for side in (-1,1):
            reach = int(15 + .28*y)
            spray_angle = side * rng.uniform(14,50)
            cluster = spray.rotate(spray_angle,Image.Resampling.BICUBIC,expand=True)
            cx = 127 + side * rng.uniform(.25,1.)*reach
            photo.alpha_composite(cluster,(int(cx-cluster.width/2),int(y-cluster.height/2)))
    leaf = Image.open(textures/'jacaranda_tree_leaves_diff_1k.jpg').convert('RGBA')
    leaf.putalpha(Image.open(textures/'leaf-alpha.jpg').convert('L'))
    for name, surface in [('blossom',photo),('leaf',leaf)]:
        tile = surface.resize((256,256), Image.Resampling.LANCZOS)
        (output/(name+'.rgba.zlib')).write_bytes(zlib.compress(tile.tobytes(),9))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('gltf','binary','textures','flower','output'):
        parser.add_argument(arg,type=Path)
    bake(**vars(parser.parse_args()))
