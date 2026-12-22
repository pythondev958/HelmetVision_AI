import unittest
from helmetvision.core import *

class TestCore(unittest.TestCase):
    def setUp(self):
        self.cal=Calibration([[.2,.3],[.8,.3],[.8,.8],[.2,.8]],10)
    def test_gate_speed_both_directions(self):
        for points in [[.2,.3,.4,.5,.6,.7,.8,.9],[.9,.8,.7,.6,.5,.4,.3,.2]]:
            tr=Track(1,0,0)
            for i,y in enumerate(points): tr.observe(i*.2,(.5,y),self.cal)
            self.assertAlmostEqual(tr.speed_kmh,36,places=1)
    def test_uncalibrated_no_speed(self):
        tr=Track(1,0,0)
        for i in range(8): tr.observe(i*.2,(.5,.2+i*.1))
        self.assertIsNone(tr.speed_kmh)
    def test_gap_does_not_create_speed(self):
        tr=Track(1,0,0)
        tr.observe(0,(.5,.2),self.cal); tr.observe(.2,(.5,.4),self.cal)
        tr.observe(8,(.5,.9),self.cal)
        self.assertIsNone(tr.speed_kmh)
    def test_outside_corridor(self):
        tr=Track(1,0,0)
        for i in range(8): tr.observe(i*.2,(.95,.2+i*.1),self.cal)
        self.assertIsNone(tr.speed_kmh)
    def test_bad_calibration(self):
        with self.assertRaises(ValueError): Calibration([[0,0],[1,1],[0,1],[1,0]],10)
    def test_match_and_unknown(self):
        bike=Detection((100,100,220,200),"motorcycle",.9,7)
        rider=Detection((130,35,180,175),"person",.8,3)
        a=assign_riders([bike],[rider])
        self.assertEqual(len(a[7]),1)
        self.assertEqual(helmet_evidence(a,[])[7],UNKNOWN)
        self.assertEqual(helmet_evidence(a,[Detection((135,35,170,65),HELMET)])[7],HELMET)
        self.assertEqual(helmet_evidence(a,[Detection((135,35,170,65),BARE)])[7],BARE)
        self.assertEqual(helmet_evidence(a,[Detection((135,35,170,65),BARE),Detection((135,35,170,65),HELMET)])[7],UNKNOWN)
    def test_temporal_vote(self):
        tr=Track(1,0,0)
        for _ in range(2): tr.vote(BARE)
        self.assertEqual(tr.status(),UNKNOWN)
        tr.vote(BARE); self.assertEqual(tr.status(),BARE)
        tr.vote(HELMET); tr.vote(HELMET); self.assertEqual(tr.status(),UNKNOWN)
    def test_summary_denominators(self):
        rows=[{"helmet_status":HELMET,"estimated_speed_kmh":30},{"helmet_status":BARE,"estimated_speed_kmh":60},{"helmet_status":UNKNOWN,"estimated_speed_kmh":None}]
        s=summarize(rows,50)
        self.assertEqual((s["helmet_rate_pct"],s["speed_measured"],s["mean_speed_kmh"],s["above_reference"]),(50,2,45,1))
if __name__=="__main__": unittest.main()
