# Leavenworth walking area

The starting path is in Front Street Park in Leavenworth, Washington. The bundled area spans 4.096 km on each side. Building shapes, paths and streets follow mapped geometry. Facades and vegetation models are illustrative.

The scenery database derives from the Washington OpenStreetMap extract dated December 8, 2026, distributed by Geofabrik. © OpenStreetMap contributors. The derived database is available under the Open Database License 1.0. [Source](https://download.geofabrik.de/north-america/us/washington.html) · [ODbL](https://opendatacommons.org/licenses/odbl/1-0/)

The elevation grid uses the Mapzen terrain tiles Skadi N47W121 elevation raster, resampled to 32 m in the game's regional coordinates. [Source tile](https://s3.amazonaws.com/elevation-tiles-prod/skadi/N47/N47W121.hgt.gz) · [Elevation sources and attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)

The bundled planting grid combines US EPA Level III ecoregions with ESA WorldCover 2021 v200 (© ESA WorldCover project, CC BY 4.0). The walking area includes the derived vegetation choices for offline play. Rebuilding downloads missing source data. [Regional vegetation sources](../../../README.md#rainier-walk-credits)

To rebuild from the repository root with GDAL, osmium-tool and the scenery builder's Python dependencies installed, run the following with local source files.

```sh
PYTHONPATH=pocket/graphics:pocket/shell:pocket/shell/apps/landscape-lab \
  python3 pocket/tools/bake_town_walk.py leavenworth washington.osm.pbf N47W121.hgt
```

The Front Street Park gazebo follows its mapped octagonal footprint. The shopping row uses timbered gables and warm plaster inspired by photographs of the square. Winter adds snow and holiday lights to the gazebo, rooflines and park trees. Choose **Winter** and **Dusk** or **Night** in the outing's environment controls to see the lighting. Select **Snow flurries** under **Weather** for falling snow. [Leavenworth Chamber of Commerce Christmas Village photos](https://leavenworth.org/christmastown/)
