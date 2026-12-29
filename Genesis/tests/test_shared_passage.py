import unittest

from genesis.comfort_trial import ComfortHabitat, pedestrian_offset
from genesis.fauna import DOOR_IN, DOOR_OUT, SHELTER, clear_line
from genesis.learning import TURN_LEFT
from genesis.rest_trial import REST
from genesis.response_trial import ResponseHabitat


class SharedPassageTests(unittest.TestCase):
    def setUp(self):
        self.env = ComfortHabitat(10000)
        self.env.cat.health = self.env.lion.health = 0.
        for b in self.env.bodies:
            b.fatigue = .1

    def place(self,a,b):
        for body,pos in zip(self.env.bodies,(a,b)):
            body.position = pos

    def test_enter_occupied_door_and_leave_together(self):
        e = self.env
        self.place(DOOR_OUT,DOOR_IN)
        e.step((3,TURN_LEFT))
        self.assertEqual([b.position for b in e.bodies],[DOOR_IN,DOOR_IN])
        self.assertEqual(e.passage_counters["shared_door_cell_ticks"],1)
        self.assertEqual(e.passage_counters["entered_peer_cell"],1)
        self.assertEqual(e.contact(0)[:2],(1,0))
        self.assertEqual(e.contact(1)[:2],(3,0))
        e.step((1,1))
        self.assertEqual([b.position for b in e.bodies],[DOOR_OUT,DOOR_OUT])
        self.assertEqual(e.passage_counters["door_crossings"],3)

    def test_door_swap(self):
        e = self.env
        self.place(DOOR_IN,DOOR_OUT)
        e.step((1,3))
        self.assertEqual([b.position for b in e.bodies],[DOOR_OUT,DOOR_IN])
        self.assertEqual(e.passage_counters["door_swaps"],1)

    def test_corpse_and_sleeper_do_not_block(self):
        e = self.env
        self.place(DOOR_OUT,DOOR_IN)
        e.bodies[1].fatigue = .8
        e.step((3,REST))
        self.assertTrue(e.bodies[1].sleeping)
        self.assertEqual(e.bodies[0].position,DOOR_IN)
        e.step((1,REST))
        e.bodies[1].health = 0.
        e.step((3,None))
        self.assertEqual(e.bodies[0].position,DOOR_IN)
        self.assertEqual(e.passage_counters["passed_corpse_cell"],1)

    def test_sprint_into_occupied_safe_cell(self):
        e = self.env
        self.place(DOOR_OUT,DOOR_IN)
        self.assertTrue(e.sprint_step(0,(3,1),0))
        self.assertEqual(e.bodies[0].position,DOOR_IN)
        self.assertEqual(e.bodies[1].position,DOOR_IN)

    def test_rest_surface_has_single_occupant(self):
        e = self.env
        self.place(e.bed.cell,e.bed.cell)
        for b in e.bodies:
            b.fatigue = .8
        e.step((REST,REST))
        self.assertTrue(all(b.sleeping for b in e.bodies))
        self.assertCountEqual([b.resting_on for b in e.bodies],["bed","ground"])
        e.step((REST,REST))
        self.assertCountEqual([c["sleep_ticks_on_bed"] for c in e.rest_counters],[0,2])
        self.assertCountEqual([c["sleep_ticks_on_ground"] for c in e.rest_counters],[0,2])

    def test_walls_rocks_ponds_still_solid(self):
        e = self.env
        self.place((1,0),DOOR_OUT)
        e.step((1,TURN_LEFT))
        self.assertEqual(e.bodies[0].position,(1,0))
        for cells in (e.boulder_cells,e.pond_cells):
            cell = next(iter(cells))
            for direction,(dx,dy) in enumerate(((0,-1),(1,0),(0,1),(-1,0))):
                origin = cell[0]-dx,cell[1]-dy
                if e.inside(origin) and origin not in cells:
                    self.assertEqual(e.neighbor(origin,direction),origin)
        self.assertFalse(clear_line((1,0),(2,0),e.door_half_width_cells))
        self.assertTrue(clear_line(DOOR_IN,DOOR_OUT,e.door_half_width_cells))

    def test_separate_visual_positions(self):
        e = self.env
        for cell in ((4,4),*SHELTER):
            a,b = (pedestrian_offset(i,cell,tuple(o.cell for o in e.beds),tuple(o.cell for o in e.chairs)) for i in range(2))
            self.assertNotEqual(a,b)
            self.assertGreater(abs(a[1]-b[1]),.6)
            self.assertTrue(all(abs(v)<1. for v in (*a,*b)))

    def test_v25_keeps_original_swap_rule(self):
        e = ResponseHabitat(10000)
        e.lion.health = e.cat.health = 0.
        e.bodies[0].position,e.bodies[1].position = DOOR_IN,DOOR_OUT
        e.step((1,3))
        self.assertEqual([b.position for b in e.bodies],[DOOR_IN,DOOR_OUT])


if __name__ == "__main__":
    unittest.main()
