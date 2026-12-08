"""Refresh the geometry-only SDOT inventory used to supplement OSM curb tags."""
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import zlib

LAYER='https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Blockface/FeatureServer/1'
ASSET=Path(__file__).resolve().parents[1]/'graphics/assets/seattle/unrestricted-curbs.zlib'
# Omit mixed-use block faces where we cannot locate individual restrictions.
WHERE=("PARKING_CATEGORY='Unrestricted Parking' AND UNRESTRICTED>0 AND UNRESTRICTED=TOTAL_SPACES "
       "AND TOTAL_NOPARK=0 AND TOTAL_ZONES=0 AND (PEAK_HOUR IS NULL OR PEAK_HOUR='N')")


def query(**params):
    with urlopen(LAYER+'/query?'+urlencode(params),timeout=90) as response:
        data=json.load(response)
    if 'error' in data:raise ValueError(data['error'])
    return data


def main():
    ids=sorted(query(f='json',where=WHERE,returnIdsOnly='true')['objectIds'])
    rows=[]
    for i in range(0,len(ids),800):
        batch=ids[i:i+800]
        result=query(f='geojson',where=f'{WHERE} AND OBJECTID BETWEEN {batch[0]} AND {batch[-1]}',outSR=4326,
                     outFields='SIDE,UNRESTRICTED',geometryPrecision=7,returnGeometry='true')
        if len(result['features'])!=len(batch):raise ValueError('Incomplete SDOT response')
        for feature in result['features']:
            g=feature['geometry']
            side=feature['properties']['SIDE']
            if not g or g['type']!='LineString' or side not in ('N','E','S','W'):continue
            coords=[[round(lon*1e7),round(lat*1e7)] for lon,lat in g['coordinates']]
            rows.append([side,feature['properties']['UNRESTRICTED'],coords])
    if not rows:raise ValueError('Empty SDOT inventory')
    ASSET.write_bytes(zlib.compress(json.dumps(sorted(rows),separators=(',',':')).encode(),9))
    print(f'Saved {len(rows)} unrestricted curb faces')


if __name__=='__main__':main()
