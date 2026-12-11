# Pocket

Pocket is the N810's desktop: windows, keyboard and touch input,
local apps, and explicit connections to separately owned services. It also
runs on a laptop for development.

## Run it locally

From this directory:

```sh
make
```

Python 3.11 or newer and a UTF-8 terminal are required. The shell starts
locally; it does not contact a Nokia or activate a radio by opening. Use
**Connections** to attach a local service socket or a previously configured
remote host. **Ctrl-]**, then **q**, quits. See [navigation](docs/navigation.md)
and [connections](docs/connections.md).

Use the [field companion guide](docs/field-companion.md) to prepare a regional
reference pack, look up offline phrases and exchange private field observations.

## Graphical frontend

`make gui` runs the same desktop and apps through the native SDL2/OpenGL
frontend. Install a C compiler, Python development headers, SDL2 and OpenGL first;
see the [graphics build guide](graphics/README.md) for platform commands, optional
Apple Silicon compute dependencies and verification. `make tui` selects the
terminal frontend explicitly. Both builds use repository sources and generated
local outputs, without sibling experiment directories or downloaded map data.

On Android with Termux:X11 configured, run `make mobile` to open the
fullscreen touch launcher. Home, Apps and Windows stay within thumb reach
while field notes, maps and messaging run in the existing Pocket runtime.
See the [phone setup instructions](docs/field-companion.md#pocket-home-on-android).

## Source layout

| Path | Contents |
|---|---|
| `shell/launch.py`, `shell/desktop.py` | Startup and the window host. |
| `shell/apps/` | Registered app modules, including renderer, map library, touch lab, and optional Doom adapter. Registration is not device acceptance. |
| `shell/owner-service/` | Processes that own shared radio and device services. |
| `graphics/` | SDL2/OpenGL frontend, native input/presentation, effects, font and Room mesh builders. |
| `shell/native/` | Optional C code and its build instructions. |
| [`shell/vendor/`](shell/vendor/README.md) | Imported domain code and dependencies used by Pocket. The older packet console implementation is carried here as source, without its separate Git history. |
| `shell/heard/` | Heard station UI and model. |
| `platform/n810/` | Packaging adapter for the existing Nokia supervisor. It is not the OS platform tree at the repository root. |
| `tools/` | Explicit build, package, data preparation, and profiling commands. |
| `tests/` | Local and integration tests; some need reference data or host facilities absent from this selected tree. |
| `docs/` | Setup, controls, connections, and service behavior. |

The source here omits local Git history, experimental work folders, private
provenance notes, and prepared regional maps. Map and scenery views may need
separately installed reference data. The portable shell is the first thing to
try; Nokia packaging has a distinct build and acceptance path in
[the install guide](docs/nokia.md).

Version 0.1.0 names the integrated source release. It does not certify every
physical radio, input, or long-session path. [Release notes](docs/releases-0.1.0.md).

## Rainier Walk credits

Seattle landmarks, building footprints, and the delivery route use map data
© OpenStreetMap contributors, available under the
[Open Database License](https://www.openstreetmap.org/copyright).
In the game, open **Explore → Credits**. The [Seattle asset notes](graphics/assets/seattle/README.md)
identify the source features and how the extracts were prepared.

Road-trip preparation uses GDAL to cache US EPA Level III ecoregions and satellite land cover before driving. Ecoregions select the regional tree mix in the Pacific Northwest and southeastern US. Cover classes select forest understory, shrubs and flowering grass, and nearby water or wetland selects streamside vegetation. Tree locations come from mapped OSM woodland where available and satellite tree cover elsewhere. An explicitly mapped leaf type takes precedence. Species mixes are illustrative.

The EPA lookup uses the 2015 contiguous US boundaries sampled at 0.01°. Land cover comes from the 10 m ESA WorldCover 2021 v200 product, resampled into the game’s cached map blocks and then sampled on a 64 m habitat grid. Small watercourses and narrow verges can fall between samples. © ESA WorldCover project, licensed under CC BY 4.0. [EPA Level III ecoregions](https://www.epa.gov/eco-research/level-iii-and-iv-ecoregions-continental-united-states) · [ESA WorldCover 2021 v200](https://doi.org/10.5281/zenodo.7254221) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Regional building scenery uses OpenStreetMap footprints, mapped use, construction date, wall and roof materials, colors, and supported roof shapes. Anonymous low-rise footprints can inherit a use from a mapped retail or industrial area. Short stretches of Front Street in Leavenworth, Main Street SW in Lakewood Towne Center, Pacific Avenue in Tacoma, and Morris Avenue in Birmingham carry illustrative frontage styles where building details are sparse. Outside those stretches, the renderer uses the building tags and local land use. Mapped homes, schools, and service buildings keep their own uses. The extent and treatment of each frontage are editable in the [frontage data](graphics/assets/building-frontages.json). [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

### Family launcher on Termux or a laptop

From the repository root run `make family`. Use `make family EXTRA="--offline"` to
skip the GitHub release check or `make family EXTRA="--outing sports-car"` to
start driving. The launcher requires a Git checkout and the usual GUI build
dependencies. On Termux, set up Termux:X11 and the mobile dependencies first.

On launch it checks the latest published stable GitHub Release, stages its tag
in a separate checkout under `~/.local/share/pocket/family` (or XDG_DATA_HOME),
and builds it with the existing GUI target. It trusts the project's GitHub
release and tag over HTTPS. A release must descend from the installed revision.
Development branch commits reach this channel once included in a stable release.
The first successful exit promotes the release. A failed or interrupted trial
is skipped on later launches. The original checkout and previous release stay on
disk. Games and preferences use the usual user data directories.

After an unsuccessful launch, Pocket tries Home once with a fresh, unsaved
layout. On Termux this retry requests software rendering. The terminal retains
diagnostics if Home also fails. Recovery preserves the saved desktop layout.
