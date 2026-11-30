# UW Quad trees

The 28 planting positions are derived from Yoshino cherry nodes in OpenStreetMap
(© OpenStreetMap contributors, ODbL). Heights, crown diameters and branch shapes
are artistic approximations. The broadleaf scaffold and summer leaves use a
reduced [Poly Haven Jacaranda tree](https://polyhaven.com/a/jacaranda_tree)
(CC0). Spring cards use Pseudopanax's public-domain photograph
[Cherry blossoms with dew drops](https://commons.wikimedia.org/wiki/File:Cherry_blossoms_(Prunus_x_yedoensis_%27Awanui%27)_with_dew_drops.jpg).

The source glTF and source photos are offline baker inputs. The game uploads
the compact mesh and textures when the grove first comes into view.
See `pocket/tools/bake_quad_tree.py` for input dimensions and layout.

The ground tile combines Poly Haven's CC0 [Aerial Grass Rock](https://polyhaven.com/a/aerial_grass_rock)
and [Forest Floor](https://polyhaven.com/a/forest_floor) scans. The Quad mask
uses OpenStreetMap paved footway lines and the mapped tree positions, sampled
at half-metre intervals. Rebuild it with `pocket/tools/bake_ground_surfaces.py`
using a local osmium GeoJSON sequence export of the UW campus.
