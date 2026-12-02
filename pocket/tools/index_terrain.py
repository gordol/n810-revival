"""Create a window-readable GDAL mosaic of installed, same-CRS survey GeoTIFFs."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    root=args.directory.resolve()
    tiles=sorted(p for p in root.rglob('*') if p.suffix.lower() in ('.tif','.tiff') and p.is_file())
    if not tiles:parser.error('No GeoTIFFs in the survey directory')
    with tempfile.TemporaryDirectory(dir=root) as work:
        files=Path(work)/'sources'
        files.write_text(''.join(str(p)+'\n' for p in tiles))
        out=Path(work)/'terrain.vrt'
        # Force absolute sources so moving the finished index out of work is safe.
        subprocess.run(['gdalbuildvrt','-strict','-input_file_list',str(files),str(out)],check=True)
        import xml.etree.ElementTree as ET
        tree=ET.parse(out)
        for node in tree.iter('SourceFilename'):
            if node.get('relativeToVRT')=='1':
                node.text=os.path.relpath(out.parent/node.text,root)
        tree.write(out,encoding='utf-8')
        out.replace(root/'terrain.vrt')
    print(f'Indexed {len(tiles)} rasters in {root/"terrain.vrt"}')

if __name__=='__main__':main()
