from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from geometry import Vec
from pnw.outings import terrain_grid_mesh
from pnw.scene import surface
from pnw.summit_detail import RegionalTerrain
from pnw.survey_ground import attach
from pnw.terrain import layout


class SurveyGroundTests(unittest.TestCase):
    def test_no_local_bake_uses_the_parent_terrain(self):
        import tempfile
        from pnw.lowland_ground import attach
        field=RegionalTerrain(2,2,Vec(0,0,0),10,10,(1,2,3,4))
        with tempfile.TemporaryDirectory() as empty, patch.dict(
                'os.environ',XDG_DATA_HOME=empty,POCKET_ADAPTIVE_LOWLANDS="1"):
            self.assertIs(attach(field),field)

    def test_rendered_cells_meet_and_share_heights_with_walkers(self):
        step=layout('sound')[2]
        field=attach(RegionalTerrain(241,289,Vec(-120*step,0,-144*step),step,step,(20.,)*(241*289)))
        child=field.survey
        while child:
            parent=replace(field,survey=None)
            for k in range(child.nx):
                for i,j in ((0,k),(k,0),(child.nx-1,k),(k,child.nz-1)):
                    x,z=child.origin.x+i*child.dx,child.origin.z+j*child.dz
                    self.assertAlmostEqual(surface(parent,x,z),surface(child,x,z),places=6)
            field,child=child,child.survey
        mesh=terrain_grid_mesh(field,field.values,None,'sound')
        self.assertEqual(len(mesh)//7,(field.nx-1)**2*6)
        for i in range(0,len(mesh),7*3):
            x,y,z=mesh[i:i+3]
            self.assertAlmostEqual(y,surface(field,x,z),delta=.01)
        self.assertAlmostEqual(field.dx,1.0381,places=3)

    def test_close_aerial_uses_the_walkable_survey_mesh(self):
        from pnw.terrain import PATCH_STEP,relief_mesh
        step=layout('sound')[2]
        field=attach(RegionalTerrain(241,289,Vec(-120*step,0,-144*step),step,step,(55.,)*(241*289)))
        fine=field.survey.survey.survey
        x,z=fine.origin.x+25,fine.origin.z+40
        key=round(x/PATCH_STEP),round(z/PATCH_STEP)
        photo,mesh=relief_mesh(key,field)
        self.assertEqual(surface(photo,x,z),surface(field,x,z))
        self.assertLessEqual(len(mesh)//7,(128*128+4*128)*6)
        self.assertTrue(all(abs(m-.219)<1e-6 for m in mesh[6::7]))

    @patch.dict("os.environ",POCKET_ADAPTIVE_LOWLANDS="0")
    def test_lowland_overview_is_seated_and_photos_keep_its_triangles(self):
        from data_paths import rainier_cache
        if not (rainier_cache()/'lowland-overview.i16.zlib').is_file():
            self.skipTest("requires the locally baked Seattle–Tacoma overview")
        from pnw.lowland_ground import attach as attach_lowlands
        from pnw.terrain import location,relief_mesh,PATCH_STEP
        from pnw.elevation import BaseCrop
        step=layout('sound')[2]
        parent=RegionalTerrain(241,289,Vec(-120*step,0,-144*step),step,step,(50.,)*(241*289))
        field=attach_lowlands(parent)
        child=field.inset
        for j in range(child.nz):
            self.assertEqual(child.values[j*child.nx],50.)
        # The survey varies by under 0.3 m in a 104 m square around this point.
        x,z=location('sound',47.302050,-122.259293)
        self.assertAlmostEqual(surface(field,x,z),23.84,delta=2.)
        self.assertEqual(surface(field,x,z),field.height(x,z))
        # The local photo crosses the east edge. Test both sides of the join.
        key=tuple(round(v/PATCH_STEP) for v in (x,z))
        photo,mesh=relief_mesh(key,field)
        self.assertIsInstance(photo,BaseCrop)
        self.assertEqual(len(mesh)//7,photo.nx*photo.nz)
        for j in range(photo.nz-1):
            for i in range(photo.nx-1):
                for fraction in (.25,.75):
                    u=photo.origin.x+(i+fraction)*photo.dx
                    v=photo.origin.z+(j+fraction)*photo.dz
                    self.assertAlmostEqual(surface(photo,u,v),surface(field,u,v),places=7)

    def test_lowland_triangles_replace_the_parent_cells(self):
        from geometry import HeightField
        from pnw.lowland_ground import LowlandTerrain
        child=HeightField(3,3,Vec(0,0,0),5,5,(0,)*4+(7,)+(0,)*4)
        field=LowlandTerrain(3,2,Vec(0,0,0),10,10,(0,)*6,inset=child,covered=(0,0,1,1))
        mesh=terrain_grid_mesh(field,field.values,None,'sound')
        self.assertEqual(len(mesh)//7,6*(4+1))
        for k in range(0,len(mesh),21):
            x,y,z=(sum(mesh[k+n:k+21:7])/3 for n in range(3))
            self.assertAlmostEqual(y,surface(field,x,z))

    def test_adaptive_ground_roads_and_photos_use_the_same_triangles(self):
        from pnw.lowland_mesh import installed_mesh
        if not installed_mesh().is_file():
            self.skipTest("requires the locally baked Seattle–Tacoma mesh")
        from pnw.lowland_ground import attach as attach_lowlands
        from pnw.terrain import location,relief_mesh,PATCH_STEP
        from pnw.seattle_places import pavement_faces
        step=layout('sound')[2]
        # Phinney Ridge is in the northern seam. Include the four parent
        # survey samples around the checkpoint so the edge blend is real.
        values=[50.]*(241*289)
        values[263*241+88:263*241+90]=(107,83)
        values[264*241+88:264*241+90]=(99,55)
        parent=RegionalTerrain(241,289,Vec(-120*step,0,-144*step),step,step,tuple(values))
        with patch.dict('os.environ',POCKET_ADAPTIVE_LOWLANDS='1'):
            field=attach_lowlands(parent)
        x,z=location('sound',47.415068,-122.290362)
        self.assertAlmostEqual(surface(field,x,z),123.45,delta=1.5)
        # Bare-earth checkpoints at the former I-5 jump and in the Phinney
        # Ridge neighborhood, sampled independently from the installed 10 m DEM.
        for lat,lon,reference in ((47.413377,-122.290818,128.21),(47.6750,-122.3508,74.19)):
            self.assertAlmostEqual(surface(field,*location('sound',lat,lon)),reference,delta=.5)
        # Overlapping cruise photos at different anchors use exactly the same
        # surface at the road, bridge approach and footprint under them.
        from pnw import stream_ground
        from pnw.elevation import Elevation
        heights=Elevation(field)
        signature=heights.cell_detail(int(x//512),int(z//512))[1]
        width=stream_ground.FLIGHT_WIDTH
        with patch.object(stream_ground,'survey_image',return_value=b'photo'), patch.object(
                stream_ground,'window_raster',side_effect=AssertionError('unexpected DEM read')):
            for offset in (0,640):
                key=stream_ground.window_key(x+offset,z,width)
                _,(photo,mesh)=stream_ground.streamed_patch(key,field,width)
                self.assertLess(len(mesh)//7,249*249)
                heights=heights.with_tile(109,(*(v*PATCH_STEP for v in key),width/2,photo))
                self.assertEqual(heights.cell_detail(int(x//512),int(z//512))[1],signature)
                for dx,dz in ((0,0),(5,2),(-30,50)):
                    self.assertEqual(heights(x+dx,z+dz),surface(field,x+dx,z+dz))
        # A moving photo straddles the baked boundary. Samples on both
        # sides of that seam still match the fixed regional triangles.
        seam=field.inset.origin.x
        with patch.object(stream_ground,'survey_image',return_value=b'photo'), patch.object(
                stream_ground,'window_raster',side_effect=AssertionError('unexpected DEM read')):
            for offset in (-200,200):
                key=stream_ground.window_key(seam+offset,z,width)
                _,(photo,mesh)=stream_ground.streamed_patch(key,field,width)
                for dx in (-100,0,100):
                    self.assertAlmostEqual(surface(photo,seam+dx,z),surface(field,seam+dx,z))
        # A footprint large enough to cross several irregular triangle edges.
        box=[(x-80,z-10),(x+80,z-10),(x+80,z+10),(x-80,z+10)]
        pieces=pavement_faces(box,field)
        self.assertGreater(len(pieces),1)
        area=0.
        for piece in pieces:
            cx=sum(u for u,v in piece)/len(piece)
            cz=sum(v for u,v in piece)/len(piece)
            self.assertAlmostEqual(surface(field,cx,cz),sum(surface(field,u,v) for u,v in piece)/len(piece),places=6)
            area+=abs(sum((u-x)*(vz-z)-(ux-x)*(v-z) for (u,v),(ux,vz) in zip(piece,piece[1:]+piece[:1])))/2
        self.assertAlmostEqual(area,3200.,places=5)
        for key in (tuple(round(t/PATCH_STEP) for t in (x,z)),
                    tuple(round(t/PATCH_STEP) for t in (field.inset.origin.x,z))):
            photo,mesh=relief_mesh(key,field)
            cx,cz=(v*PATCH_STEP for v in key)
            for k in range(0,len(mesh),21):
                u,y,v=(sum(mesh[k+i:k+21:7])/3 for i in range(3))
                if abs(u-cx)<=PATCH_STEP and abs(v-cz)<=PATCH_STEP:
                    self.assertAlmostEqual(y,surface(photo,u,v),delta=.015)
                    self.assertAlmostEqual(y,surface(field,u,v),delta=.015)
