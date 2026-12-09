"""Read the one-feature-per-line GeoJSON sequences used by the scenery bake."""
import json


def geojson_features(lines):
    for line in lines:
        record = line.lstrip(b'\x1e')
        if record.strip():
            yield json.loads(record)
