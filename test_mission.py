import unittest,json
from mission import Fleet,astar,validate,WALLS,ZONES,BASES
from sarvam_client import Sarvam
def plan(kind='survey',zone='all'):return {'mission':kind,'zone':zone,'summary':'Test mission'}
class TestFleet(unittest.TestCase):
    def test_path(self):
        p=astar(BASES[0],ZONES['north'],WALLS)
        self.assertEqual(p[0],BASES[0]);self.assertEqual(p[-1],ZONES['north']);self.assertTrue(all(x not in WALLS for x in p))
    def check(self,f):
        for _ in range(100):
            f.tick();pos=[r['pos'] for r in f.robots];self.assertEqual(len(set(pos)),2);self.assertTrue(all(p not in f.blocks for p in pos))
            if f.status!='Running':break
        self.assertEqual(f.status,'Completed')
    def test_survey_and_return(self):
        f=Fleet();f.start(plan());self.check(f);f.start(plan('return'));self.check(f);self.assertEqual([r['pos'] for r in f.robots],list(BASES))
    def test_replan(self):
        f=Fleet();f.start(plan());f.tick();f.block_ahead();self.assertEqual(f.replans,1);self.check(f)
    def test_hold(self):
        f=Fleet();f.start(plan());f.tick();f.pause();old=[r['pos'] for r in f.robots];f.tick();self.assertEqual(old,[r['pos'] for r in f.robots]);f.resume();self.check(f)
    def test_invalid(self):
        for p in [{'mission':'drive','zone':'all','summary':'x'},plan('survey','roof'),{**plan(),'speed':100}]:
            with self.assertRaises(ValueError):validate(p)
    def test_single_zone(self):
        f=Fleet();f.start(plan('survey','center'));self.assertEqual(sum(r['goal'] is not None for r in f.robots),1);self.check(f)
    def test_round_trip_both_robots(self):
        f=Fleet();f.start(plan('round_trip'));visited=[set(),set()]
        for _ in range(200):
            previous=[r['pos'] for r in f.robots]
            f.tick()
            for i,r in enumerate(f.robots):
                visited[i].add(r['pos'])
                self.assertNotIn(r['pos'],f.blocks)
            self.assertNotEqual(f.robots[0]['pos'],f.robots[1]['pos'])
            self.assertFalse([r['pos'] for r in f.robots]==previous[::-1])
            if f.status!='Running':break
        self.assertEqual(f.status,'Completed')
        self.assertIn(ZONES['north'],visited[0]);self.assertIn(ZONES['south'],visited[1])
        self.assertEqual([r['pos'] for r in f.robots],list(BASES))
        self.assertTrue(all(r['phase']=='done' and r['steps']>0 for r in f.robots))
    def test_round_trip_non_base_origins(self):
        f=Fleet();f.start(plan());self.check(f)
        origins=[r['pos'] for r in f.robots]
        f.start(plan('round_trip','center'));assigned=next(r for r in f.robots if r['goal'])
        self.check(f)
        self.assertEqual([r['pos'] for r in f.robots],origins)
        self.assertTrue(any('destination visited' in e['message'] for e in f.events))
        self.assertEqual(assigned['origin'],assigned['pos'])
    def test_round_trip_obstacles_on_each_leg(self):
        f=Fleet();f.start(plan('round_trip'));f.tick();f.block_ahead()
        for _ in range(100):
            f.tick()
            if all(r['phase']=='returning' for r in f.robots):break
        self.assertTrue(all(r['phase']=='returning' for r in f.robots))
        f.block_ahead();self.check(f)
        self.assertEqual(f.replans,2)
        self.assertEqual([r['pos'] for r in f.robots],list(BASES))
    def test_obstacle_changes_next_step(self):
        f=Fleet();f.start(plan());f.tick()
        old_blocks=set(f.blocks);f.block_ahead();obstacle=(f.blocks-old_blocks).pop()
        self.assertTrue(all(not r['path'] for r in f.robots))
        f.tick()
        self.assertTrue(all(obstacle not in r['path'] and r['pos']!=obstacle for r in f.robots))
        self.check(f)
    def test_unreachable_then_resume(self):
        f=Fleet();f.blocks.update({(9,1),(11,1),(10,0),(10,2)})
        f.start(plan('round_trip','north'));f.tick()
        self.assertEqual(f.status,'Blocked')
        f.blocks.remove((9,1));f.resume();self.check(f)
    def test_hold_cancels_round_trip(self):
        f=Fleet();f.start(plan('round_trip'));f.tick();f.start(plan('hold'))
        old=[r['pos'] for r in f.robots]
        f.resume();f.tick()
        self.assertEqual(f.status,'Held');self.assertEqual(old,[r['pos'] for r in f.robots])
        self.assertTrue(all(r['goal'] is None for r in f.robots))
    def test_round_trip_pause_and_reset(self):
        f=Fleet();f.start(plan('round_trip'));f.tick();f.pause()
        old=f.snapshot();f.tick();self.assertEqual(old,f.snapshot())
        f.resume();self.check(f);f.reset()
        self.assertEqual(f.status,'Ready');self.assertEqual(f.replans,0)
        self.assertTrue(all(r['phase']=='idle' and r['steps']==0 for r in f.robots))
    def test_none_cannot_start_or_replace_mission(self):
        f=Fleet();f.start(plan());old=f.snapshot()
        with self.assertRaises(ValueError):f.start(plan('none'))
        self.assertEqual(old,f.snapshot())
    def test_astar_boundaries_and_no_route(self):
        self.assertEqual(astar((0,0),(0,0),set()),[(0,0)])
        self.assertEqual(astar((0,0),(1,0),{(1,0)}),[])
        self.assertEqual(astar((0,0),(2,0),{(1,0),(0,1)}),[])
        self.assertEqual(len(astar((0,0),(3,2),set())),6)
    def test_round_trip_obstacle_timing_matrix(self):
        for zone in ('all','north','south','center'):
            for obstacle_tick in range(35):
                with self.subTest(zone=zone,tick=obstacle_tick):
                    f=Fleet();f.start(plan('round_trip',zone))
                    for tick in range(200):
                        if tick==obstacle_tick and f.status=='Running':
                            try:f.block_ahead()
                            except ValueError:pass  # No eligible route cell near arrival.
                        previous=[r['pos'] for r in f.robots];f.tick()
                        positions=[r['pos'] for r in f.robots]
                        self.assertEqual(len(set(positions)),2)
                        self.assertNotEqual(positions,previous[::-1])
                        self.assertTrue(all(p not in f.blocks for p in positions))
                        if f.status!='Running':break
                    self.assertEqual(f.status,'Completed')
                    self.assertEqual(positions,list(BASES))
    def test_mock_sarvam(self):
        s=Sarvam('mock');s.call=lambda path,payload:{'choices':[{'message':{'content':json.dumps(plan('survey','north'))}}]};self.assertEqual(s.plan('வடக்கு பகுதிக்கு செல்','ta-IN')['zone'],'north')
    def test_resume_and_replan_missions(self):
        f=Fleet()
        with self.assertRaises(ValueError):f.start(plan('resume'))
        with self.assertRaises(ValueError):f.start(plan('replan'))
        f.start(plan('round_trip'));f.tick();f.pause()
        f.start(plan('resume'));self.assertEqual(f.status,'Running')
        f.block_ahead();f.start(plan('replan'));self.assertEqual(f.status,'Running')
        self.check(f);self.assertEqual([r['pos'] for r in f.robots],list(BASES))
    def test_estop_clears_active_mission(self):
        f=Fleet();f.start(plan('round_trip'));f.tick();f.estop()
        self.assertEqual(f.status,'Held')
        self.assertTrue(all(r['goal'] is None and r['status']=='Emergency stop' and r['phase']=='idle' for r in f.robots))
        with self.assertRaises(ValueError):f.start(plan('resume'))
    def test_trail_and_preview_assignments(self):
        f=Fleet()
        prev=f.preview_assignments(plan('round_trip','north'))
        self.assertIn('R1 (nearest)',prev);self.assertIn('north',prev)
        self.assertIn('returns to its position captured at approval',prev)
        f.start(plan('round_trip','north'));self.check(f)
        self.assertGreater(len(f.robots[0]['trail']),5)
        self.assertEqual(f.robots[0]['trail'][0],BASES[0])
        self.assertEqual(f.robots[0]['trail'][-1],BASES[0])
    def test_pause_replan_preserves_mission_and_origins(self):
        f=Fleet();f.start(plan('round_trip'));f.tick()
        origins=[r['origin'] for r in f.robots]
        goals=[r['goal'] for r in f.robots]
        f.start(plan('pause'));f.replan()
        self.assertEqual(f.status,'Paused')
        before=f.snapshot();f.tick();self.assertEqual(before,f.snapshot())
        self.assertEqual([r['origin'] for r in f.robots],origins)
        self.assertEqual([r['goal'] for r in f.robots],goals)
        f.start(plan('resume'));self.check(f)
        self.assertEqual([r['pos'] for r in f.robots],origins)
    def test_return_origin_and_reset(self):
        f=Fleet()
        with self.assertRaises(ValueError):f.start(plan('return_origin'))
        f.start(plan());self.check(f)
        origins=[r['pos'] for r in f.robots]
        f.start(plan('survey','center'));self.check(f)
        f.start(plan('return_origin'));self.check(f)
        self.assertEqual([r['pos'] for r in f.robots],origins)
        f.estop();f.start(plan('return_origin'));self.check(f)
        f.reset()
        with self.assertRaises(ValueError):f.start(plan('return_origin'))
    def test_paused_blocked_replan_does_not_resume(self):
        f=Fleet();f.start(plan());f.pause();f.blocks.update(ZONES.values())
        f.replan();self.assertEqual(f.status,'Paused')
        f.resume();f.tick();self.assertEqual(f.status,'Blocked')
    def test_validate_new_kinds_require_zone_all(self):
        for kind in ('resume','replan','pause','return_origin'):
            self.assertEqual(validate(plan(kind,'all'))['mission'],kind)
            with self.assertRaises(ValueError):validate(plan(kind,'north'))
    def test_explicit_robot_selection_round_trip_and_stationary_peer(self):
        for sel, active_idx, idle_idx in (('r1', 0, 1), ('r2', 1, 0)):
            with self.subTest(sel=sel):
                f=Fleet()
                idle_start=f.robots[idle_idx]['pos']
                p={'mission':'round_trip','zone':'north','robot_count':1,'robot_selection':sel,'return_to_origin':True,'summary':'Test'}
                prev=f.preview_assignments(p)
                self.assertIn(f'R{active_idx+1} (requested)',prev)
                self.assertIn(f'R{idle_idx+1} → standby (stays stationary)',prev)
                f.start(p)
                self.assertIsNotNone(f.robots[active_idx]['goal'])
                self.assertIsNone(f.robots[idle_idx]['goal'])
                f.tick(); f.pause(); f.replan(); f.resume()
                self.check(f)
                self.assertGreater(f.robots[active_idx]['steps'],0)
                self.assertEqual(f.robots[idle_idx]['steps'],0)
                self.assertEqual(f.robots[idle_idx]['pos'],idle_start)
                self.assertEqual(f.robots[active_idx]['pos'],BASES[active_idx])
    def test_single_robot_never_expands_and_active_return_origin(self):
        f=Fleet()
        with self.assertRaises(ValueError):
            validate({'mission':'round_trip','zone':'all','robot_count':1,'robot_selection':'nearest','return_to_origin':True,'summary':'bad'})
        with self.assertRaises(ValueError):
            validate({'mission':'round_trip','zone':'north','robot_count':2,'robot_selection':'both','return_to_origin':True,'summary':'bad'})
        # Run single-robot survey with R2 only, then active return_origin returns ONLY R2.
        f.start({'mission':'survey','zone':'north','robot_count':1,'robot_selection':'r2','return_to_origin':False,'summary':'R2 north'})
        self.check(f)
        self.assertEqual(f.robots[0]['steps'],0)
        self.assertEqual(f.robots[1]['pos'],ZONES['north'])
        f.start({'mission':'return_origin','zone':'all','robot_count':0,'robot_selection':'active','return_to_origin':True,'summary':'return'})
        self.check(f)
        self.assertEqual(f.robots[0]['steps'],0)
        self.assertEqual(f.robots[1]['pos'],BASES[1])
    def test_single_robot_hold_stops_only_selected_robot(self):
        f=Fleet()
        f.start({'mission':'round_trip','zone':'all','robot_count':2,'robot_selection':'both','return_to_origin':True,'summary':'both'})
        f.tick()
        f.start({'mission':'hold','zone':'all','robot_count':1,'robot_selection':'r1','return_to_origin':False,'summary':'hold R1'})
        r1_pos=f.robots[0]['pos']
        self.assertIsNone(f.robots[0]['goal'])
        self.assertIsNotNone(f.robots[1]['goal'])
        self.check(f)
        self.assertEqual(f.robots[0]['pos'],r1_pos)
        self.assertEqual(f.robots[1]['pos'],BASES[1])
if __name__=='__main__':unittest.main()
