"""Walk through a streamed shop door while its side windows remain solid."""
from pathlib import Path
import sys
import unittest

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.shop_rooms import Room
from pnw.vehicle_impact import StreetObstacles,walk_past_obstacles


class RoomTests(unittest.TestCase):
    def test_fit_and_entry(self):
        wall=((0,0),(12,0))
        room=Room('Wash','laundry',6,0,0,-1,3,wall,6)
        self.assertTrue(room.fits([*wall,(12,9),(0,9)]))
        self.assertFalse(room.fits([*wall,(12,9),(7,9),(7,3),(6,3),(6,9),(0,9)]))
        mesh=[]
        def face(vertices,color,material):
            for v in vertices:mesh.extend((*v,*color,material))
        ground=lambda x,z:0.
        room.render(ground,face)
        x,y,z,height=room.lamp(ground)
        self.assertTrue(room.contains(x,z))
        self.assertEqual(y,height)
        self.assertEqual([mesh[k-5] for k in range(6,len(mesh),7) if mesh[k]==.247],[y]*6)
        obstacles=StreetObstacles(mesh,len(mesh)//7)
        for side,enters in ((0,True),(2,False)):
            end=walk_past_obstacles(room.point(side,-2),room.point(side,2),ground,[obstacles])
            self.assertEqual(room.contains(*end),enters)

    def test_shoppers_face_their_direction_through_turns(self):
        import math
        room=Room('Wash','laundry',6,0,0,-1,3,((0,0),(12,0)),6)
        for outside in (False,True):
            def pose(t):return room.walker(t,lambda x,z:0.,outside)
            for frame in range(120):
                t=frame/10.
                _,x,_,z,yaw,gait,_=pose(t)
                _,x1,_,z1,*_=pose(t+.001)
                if math.hypot(x1-x,z1-z)<1e-8:
                    self.assertGreaterEqual(gait,12.)
                    continue
                tangent=math.atan2(x1-x,z1-z)
                self.assertLess(abs(math.remainder(math.radians(yaw)-tangent,math.tau)),.01)
