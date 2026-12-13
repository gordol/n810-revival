PYTHON ?= python3
INSTANCE ?= default
EXTRA ?=
ADDRESS ?= $(or $(LINK),$(SSH_TARGET))
SSH_KEY ?=
.PHONY: shell n810 test check native dist fcc-data setup
shell n810:
	$(PYTHON) shell/launch.py --instance "$(INSTANCE)" $(if $(strip $(ADDRESS)),--connection-address "$(ADDRESS)") $(if $(strip $(SSH_KEY)),--connection-key "$(SSH_KEY)") $(EXTRA)
test:
	$(PYTHON) -B -m unittest discover -s tests -v
check: test

native:
	$(PYTHON) tools/build_native.py

dist:
	$(PYTHON) tools/release.py

# Explicit preparation; starting Pocket never downloads a database.
fcc-data:
	PYTHONPATH=shell $(PYTHON) -m fcc_download $(FCC_ARGS)
setup:
	$(PYTHON) shell/launch.py --instance "$(INSTANCE)" --setup $(EXTRA)

# Independent pixel frontend. Terminal launch is unchanged.
.PHONY: tui gui graphics-native graphics-check
tui: shell
graphics-native:
	$(PYTHON) graphics/build.py
graphics-check: graphics-native
	$(PYTHON) graphics/check.py $(EXTRA)
# Keep Mac graphics dependencies in the ignored build tree.
GUI_PYTHON = $(PYTHON)
ifeq ($(shell uname -s),Darwin)
GUI_PYTHON = build/mac-gui/bin/python
MAC_GUI_BOOTSTRAP = build/mac-gui/.installed
$(MAC_GUI_BOOTSTRAP): requirements-graphics-macos.txt Makefile
	@command -v brew >/dev/null || { echo "Install Homebrew, then retry." >&2; exit 1; }
	brew install sdl2 python@3.12
	"$$(brew --prefix python@3.12)/bin/python3.12" -m venv build/mac-gui
	$(GUI_PYTHON) -m pip install Pillow -r requirements-graphics-macos.txt
	touch $@
gui explore jet uw-terrain terrain-stream terrain-on-demand terrain-live terrain-live-gui terrain-profile terrain-play road-trip terrain-offline: export SDL_RENDER_DRIVER ?= opengl
endif

.PHONY: scenery regional-scenery scenic-highways regional-scenery-launch
scenery scenic-highways: $(MAC_GUI_BOOTSTRAP)
	$(GUI_PYTHON) tools/prepare_region.py $(if $(filter bundled,$(REGIONAL_SCENERY)),--scenic-only,--scenic)

regional-scenery:
	$(PYTHON) tools/prepare_region.py

BUNDLED_WALK = $(wildcard graphics/assets/$(GUI_OUTING)/heights.i16.zlib)
SCENIC_OUTING = $(filter olympic-drive mountain-drive oyster-saloon,$(GUI_OUTING) $(EXTRA))
ifeq ($(strip $(BUNDLED_WALK) $(filter --terrain-pack --terrain-pack=%,$(EXTRA))),)
ifneq ($(REGIONAL_SCENERY),bundled)
gui explore jet uw-terrain terrain-stream terrain-download terrain-base terrain-on-demand terrain-live mobile termux-gui: regional-scenery-launch
regional-scenery-launch: $(if $(SCENIC_OUTING),$(MAC_GUI_BOOTSTRAP))
	$(if $(SCENIC_OUTING),$(GUI_PYTHON),$(PYTHON)) tools/prepare_region.py --launch $(if $(SCENIC_OUTING),--scenic)
else ifneq ($(SCENIC_OUTING),)
gui mobile termux-gui: scenic-highways
endif
endif

gui: $(MAC_GUI_BOOTSTRAP)
	$(GUI_PYTHON) graphics/gui.py $(if $(GUI_OUTING),--outing "$(GUI_OUTING)") $(EXTRA)

.PHONY: explore
explore: $(MAC_GUI_BOOTSTRAP)
	$(MAKE) terrain-prepare PYTHON="$(GUI_PYTHON)"
	$(GUI_PYTHON) graphics/gui.py --explore $(EXTRA)

# The survey launchers share the desktop's native SDL/OpenGL build.
SURVEY_BOOTSTRAP = $(MAC_GUI_BOOTSTRAP)
SURVEY_PYTHON = $(GUI_PYTHON)
ifneq ($(shell uname -s),Darwin)
SURVEY_PYTHON = build/terrain-gui/bin/python
SURVEY_BOOTSTRAP = build/terrain-gui/.installed
$(SURVEY_BOOTSTRAP):
	$(PYTHON) -m venv --system-site-packages build/terrain-gui
	$(SURVEY_PYTHON) -c 'import PIL.Image' || $(SURVEY_PYTHON) -m pip install Pillow
	touch $@
endif

.PHONY: terrain-index
terrain-index:
	@test -d "$$TERRAIN_DIR" || { echo 'Set TERRAIN_DIR to an installed survey directory.' >&2; exit 1; }
	$(PYTHON) tools/index_terrain.py "$$TERRAIN_DIR"

OUTING ?= uw
.PHONY: uw-terrain terrain-stream
uw-terrain: export POCKET_UW_TERRAIN_PILOT=1
terrain-stream: export POCKET_TERRAIN_STREAM=1
ifeq ($(shell uname -s),Darwin)
terrain-stream terrain-index terrain-download terrain-base terrain-on-demand terrain-live terrain-offline: terrain-gdal
.PHONY: terrain-gdal
terrain-gdal:
	@command -v gdalwarp >/dev/null || brew install gdal
endif
uw-terrain terrain-stream: $(SURVEY_BOOTSTRAP)
	@if test -n "$$TERRAIN_FINE_DEM$$TERRAIN_MEDIUM_DEM" && ! command -v gdalwarp >/dev/null; then echo 'Local survey rasters require GDAL (brew install gdal or apt install gdal-bin).' >&2; exit 1; fi
	@for f in "$$TERRAIN_MEDIUM_DEM" "$$TERRAIN_FINE_DEM"; do test -z "$$f" || test -r "$$f" || { echo "Cannot read survey raster: $$f" >&2; exit 1; }; done
	$(MAKE) terrain-prepare TERRAIN_REGIONS=sound PYTHON="$(SURVEY_PYTHON)"
	$(SURVEY_PYTHON) graphics/gui.py --outing "$(OUTING)" $(EXTRA)

.PHONY: jet
ifneq ($(findstring com.termux,$(PREFIX)),)
jet:
	$(MAKE) mobile EXTRA="--outing jet $(EXTRA)"
else
jet: $(MAC_GUI_BOOTSTRAP)
	$(GUI_PYTHON) graphics/gui.py --outing jet $(EXTRA)
endif

# Area-selected map acquisition and local derived levels.
include maps.mk

REGION ?= seattle
REGION_DIR ?= $(or $(XDG_DATA_HOME),$(HOME)/.local/share)/pocket/regions/$(REGION)

TRIP_ENV = build/road-router
TRIP_PYTHON ?= $(GUI_PYTHON)
FROM ?= Seattle
TO ?= Snoqualmie Pass
ROUTE ?= 1
VEHICLE ?= car
RATE ?= 1
SEASON ?= Summer
WEATHER ?= Clear
$(TRIP_ENV)/.installed: $(MAC_GUI_BOOTSTRAP)
	$(TRIP_PYTHON) -m venv $(TRIP_ENV)
	$(TRIP_ENV)/bin/python -m pip install pyvalhalla==3.9.3
	touch $@

.PHONY: road-trip-index road-trip
road-trip-index: $(TRIP_ENV)/.installed
	$(TRIP_ENV)/bin/python tools/plan_road_trip.py build $(if $(OSM_PBF),--source "$(OSM_PBF)")

road-trip: $(TRIP_ENV)/.installed $(MAC_GUI_BOOTSTRAP)
	@set -e; trip=$$(mktemp -d); trap 'rm -rf "$$trip"' EXIT; \
	$(TRIP_ENV)/bin/python tools/plan_road_trip.py plan --from "$(FROM)" --to "$(TO)" --route "$(ROUTE)" $(if $(VIA),--via "$(VIA)") $(if $(DEPART),--depart "$(DEPART)") --output "$$trip/route.json" --scenery-output "$$trip/scenery" --routing-output "$$trip/graph" $(if $(OSM_PBF),--source "$(OSM_PBF)"); \
	POCKET_ROUTING_PACK="$$(cat "$$trip/graph")" POCKET_REGION_SCENERY="$$(cat "$$trip/scenery")" $(GUI_PYTHON) $(if $(filter 1,$(VERIFY)),tests/integration/road_trip.py,graphics/gui.py) --outing "$(VEHICLE)" --road-trip "$$trip/route.json" --trip-rate "$(RATE)" --season "$(SEASON)" --weather "$(WEATHER)" $(EXTRA)

.PHONY: places-index
places-index:
	$(PYTHON) tools/build_places_index.py $(EXTRA)

.PHONY: terrain-bake terrain-play
ifeq ($(REGION),seattle)
terrain-bake:
	$(PYTHON) tools/bake_lowland_mesh.py $(EXTRA)

terrain-play: OUTING = sr99-northbound
terrain-play:
	$(MAKE) gui GUI_OUTING="$(OUTING)"
else
terrain-bake:
	@test -n "$(strip $(MAP_BBOX))" || { echo 'Set MAP_BBOX="WEST SOUTH EAST NORTH" for the selected region.' >&2; exit 1; }
	$(PYTHON) tools/elevation_pipeline.py --bbox $(MAP_BBOX) --output "$(REGION_DIR)" --spacing-m $(MAP_SPACING) --workers $(MAP_WORKERS) $(EXTRA)

terrain-play: $(MAC_GUI_BOOTSTRAP)
	$(GUI_PYTHON) graphics/gui.py --terrain-pack "$(REGION_DIR)" $(EXTRA)
endif

# Explicit optional game preparation; app opening never downloads data.
.PHONY: doom
doom:
	$(PYTHON) shell/apps/doom-app/build.py $(EXTRA)

# N810 managed graphics session; APP=chess or APP=snakes.
APP ?= chess
.PHONY: symbian
symbian:
	$(PYTHON) shell/symbian_launch.py "$(APP)"

.PHONY: symbian-install
symbian-install:
	$(PYTHON) shell/symbian_install.py "$(PACKAGE)"

# Use the portable terminal renderer on Android; extra options follow the defaults.
.PHONY: termux termux-gui
termux:
	POCKET_TERMUX=1 POCKET_PHONE_RADIO="$(PHONE_RADIO)" $(PYTHON) shell/launch.py --instance "$(INSTANCE)" --no-native --no-animation $(if $(strip $(ADDRESS)),--connection-address "$(ADDRESS)") $(if $(strip $(SSH_KEY)),--connection-key "$(SSH_KEY)") $(EXTRA)

TERMUX_GRAPHICS = set -e; \
	export DISPLAY="$${DISPLAY:-:1}"; \
	if [ -z "$${VK_DRIVER_FILES:-}$${VK_ICD_FILENAMES:-}$${GALLIUM_DRIVER:-}$${MESA_LOADER_DRIVER_OVERRIDE:-}" ]; then \
		for icd in "$$PREFIX"/share/vulkan/icd.d/freedreno_icd*.json; do \
			if [ -f "$$icd" ]; then \
				export VK_DRIVER_FILES="$$icd" MESA_LOADER_DRIVER_OVERRIDE=zink GALLIUM_DRIVER=zink; \
				break; \
			fi; \
		done; \
		if [ -z "$$VK_DRIVER_FILES" ] && [ "$$(getprop ro.product.device 2>/dev/null)" = FP4 ]; then \
			echo "Fairphone 4 Vulkan driver missing. Run pkg install mesa-vulkan-icd-freedreno." >&2; exit 1; \
		fi; \
	fi; \
	POCKET_TERMUX=1 POCKET_PHONE_RADIO="$(PHONE_RADIO)" SDL_VIDEODRIVER=x11

termux-gui mobile:
	@$(TERMUX_GRAPHICS) $(PYTHON) graphics/gui.py $(if $(GUI_OUTING),--outing "$(GUI_OUTING)") $(if $(strip $(ADDRESS)),--connection-address "$(ADDRESS)") $(if $(strip $(SSH_KEY)),--connection-key "$(SSH_KEY)") $(EXTRA)

.PHONY: mobile
mobile: override EXTRA += --mobile-shell
mobile: mobile-map-deps mobile-api-deps

.PHONY: street-dialogue street-voices voice-cache npc-benchmark npc-voice-preview
voice-cache npc-benchmark npc-voice-preview:
	PYTHONPATH=graphics $(PYTHON) tools/voice_lab.py $@

street-dialogue: street-voices
	PYTHONPATH=graphics $(PYTHON) tools/install_dialogue.py

street-voices:
	PYTHONPATH=graphics $(PYTHON) tools/install_street_voices.py

.PHONY: mobile-api-deps
mobile-api-deps:
	@if ! command -v termux-vibrate >/dev/null; then \
		pkg install -y termux-api || echo "Phone haptics unavailable. Retry with pkg install termux-api." >&2; \
	fi

TERRAIN_REGIONS ?= sound hoh rainier
.PHONY: terrain-prepare mobile-prepare-terrain mobile-update
terrain-prepare:
	PYTHONPATH=graphics:shell:shell/apps/landscape-lab:shell/apps/surface-renderer $(PYTHON) -m pnw $(TERRAIN_REGIONS)

mobile-prepare-terrain: mobile-map-deps
	POCKET_TERMUX=1 $(MAKE) terrain-prepare

mobile-update:
	@branch=$$(git branch --show-current); case "$$branch" in \
	  feat/offline-field-companion|feat/ohanapecosh-wildlife) git pull --ff-only origin "$$branch" ;; \
	  *) echo "Switch to a Pocket mobile feature branch to update this build." >&2; exit 1 ;; \
	esac
ifeq ($(BUNDLED_WALK),)
	$(MAKE) mobile-prepare-terrain || echo "Terrain preparation incomplete. Retry with make mobile-prepare-terrain." >&2
endif
	$(MAKE) mobile

# Regional source rasters are persistent user data. Only the install target fetches.
TERRAIN_PACK ?= $(if $(XDG_DATA_HOME),$(XDG_DATA_HOME),$(HOME)/.local/share)/pocket/terrain-pack
TERRAIN_AREA ?= sound
TERRAIN_AERIAL_JOBS ?= 8
TERRAIN_ELEVATION_JOBS ?= 2
.PHONY: terrain-download terrain-base terrain-on-demand terrain-live terrain-live-gui terrain-base-worker terrain-launch-prepare terrain-offline
terrain-download terrain-base terrain-on-demand terrain-live: terrain-launch-prepare
terrain-launch-prepare: $(SURVEY_BOOTSTRAP)
	@command -v gdal_translate >/dev/null || { echo 'Install GDAL for survey terrain.' >&2; exit 1; }
	$(MAKE) terrain-prepare TERRAIN_REGIONS=sound PYTHON="$(SURVEY_PYTHON)"

terrain-on-demand:
	$(MAKE) -j2 terrain-base-worker terrain-live-gui

terrain-live:
	$(MAKE) terrain-live-gui

terrain-download terrain-base:
	$(MAKE) terrain-base-worker $(if $(filter terrain-download,$@),TERRAIN_ALL=1)

terrain-base-worker:
	$(SURVEY_PYTHON) tools/download_terrain_pack.py "$(TERRAIN_PACK)" --area "$(TERRAIN_AREA)" --aerial-jobs "$(TERRAIN_AERIAL_JOBS)" --elevation-jobs "$(TERRAIN_ELEVATION_JOBS)" $(if $(filter 1,$(TERRAIN_ALL)),,--base-only)

terrain-live-gui:
	$(TERRAIN_GUI_ENV) POCKET_TERRAIN_STREAM=1 POCKET_TERRAIN_ON_DEMAND=1 TERRAIN_LIVE_PACK="$(abspath $(TERRAIN_PACK))" TERRAIN_AREA="$(TERRAIN_AREA)" \
	$(SURVEY_PYTHON) graphics/gui.py --outing "$(OUTING)" $(EXTRA)

terrain-offline: $(SURVEY_BOOTSTRAP)
	@for layer in medium aerial; do test -r "$(TERRAIN_PACK)/$(TERRAIN_AREA)-$$layer.vrt" || { echo 'Run make terrain-download for this area first.' >&2; exit 1; }; done
	POCKET_TERRAIN_STREAM=1 POCKET_TERRAIN_OFFLINE=$(if $(filter 1,$(POCKET_TERRAIN_ON_DEMAND)),0,1) \
	TERRAIN_MEDIUM_DEM="$(abspath $(TERRAIN_PACK))/$(TERRAIN_AREA)-medium.vrt" \
	TERRAIN_FINE_DEM="$$(if test -f "$(TERRAIN_PACK)/$(TERRAIN_AREA)-fine.vrt"; then echo "$(abspath $(TERRAIN_PACK))/$(TERRAIN_AREA)-fine.vrt"; fi)" \
	TERRAIN_SURVEY_INDEX="$$(if test -f "$(TERRAIN_PACK)/$(TERRAIN_AREA)-inventory-v2.json"; then echo "$(abspath $(TERRAIN_PACK))/$(TERRAIN_AREA)-inventory-v2.json"; fi)" \
	TERRAIN_AERIAL="$(abspath $(TERRAIN_PACK))/$(TERRAIN_AREA)-aerial.vrt" \
	$(SURVEY_PYTHON) graphics/gui.py --outing "$(OUTING)" $(EXTRA)

ifneq ($(findstring com.termux,$(PREFIX)),)
terrain-profile terrain-live-gui: TERRAIN_GUI_ENV = $(TERMUX_GRAPHICS)
endif

.PHONY: terrain-profile terrain-bake-roads
ifeq ($(REGION),seattle)
terrain-bake-roads: $(SURVEY_BOOTSTRAP)
	$(SURVEY_PYTHON) tools/bake_road_surface.py $(EXTRA)
else
terrain-bake-roads:
	@echo 'The fixed road surface baker requires the Seattle lowland mesh.' >&2; exit 1
endif

terrain-profile: $(SURVEY_BOOTSTRAP)
	$(SURVEY_PYTHON) graphics/build.py --runtime-only
	$(TERRAIN_GUI_ENV) $(SURVEY_PYTHON) tools/profile_flight.py --pack "$(abspath $(TERRAIN_PACK))" --area "$(TERRAIN_AREA)" $(EXTRA)
