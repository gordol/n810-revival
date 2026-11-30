"""Bake near-ground materials and the mapped Quad footpaths for the native renderer."""
import argparse
import json
from pathlib import Path
import sys
import zlib
from PIL import Image, ImageDraw, ImageFilter, ImageOps

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.terrain import location
from pnw.quad import TREES


def bake(grass,forest,quad_export,out):
    size=(512,512)
    ground=Image.open(grass).convert('RGB').resize(size,Image.Resampling.LANCZOS)
    litter=ImageOps.grayscale(Image.open(forest)).resize(size,Image.Resampling.LANCZOS)
    ground.putalpha(ImageOps.autocontrast(litter,cutoff=1))
    (out/'ground.rgba.zlib').write_bytes(zlib.compress(ground.tobytes(),9))
    paving=Image.new('L',size)
    shade=Image.new('L',size)
    draw=ImageDraw.Draw(paving)
    def pixels(x,z):return ((x+9830)*2,(z-47542)*2)
    for line in quad_export.read_text().splitlines():
        if not line.strip():continue
        feature=json.loads(line)
        tags=feature['properties']
        shape=feature['geometry']
        if tags.get('highway')=='footway' and tags.get('surface')=='paving_stones' and shape['type']=='LineString':
            path=[pixels(*location('sound',lat,lon)) for lon,lat in shape['coordinates']]
            draw.line(path,fill=255,width=6,joint='curve')
    pen=ImageDraw.Draw(shade)
    for x,z in TREES:
        a,b=pixels(x/10,z/10)
        pen.ellipse((a-7,b-6,a+9,b+10),fill=195)
    shade=shade.filter(ImageFilter.GaussianBlur(3))
    mask=Image.merge('RGBA',(paving,shade,Image.new('L',size),Image.new('L',size,255)))
    (out/'quad-ground.rgba.zlib').write_bytes(zlib.compress(mask.tobytes(),9))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('grass','forest','quad_export','out'):parser.add_argument(arg,type=Path)
    bake(**vars(parser.parse_args()))
