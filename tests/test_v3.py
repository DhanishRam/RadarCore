"""Independent control checks for the v3 scorer and input generators."""
import unittest,sys
sys.path.insert(0,'tools')
import regression as reg
from fixtures import DR,DV,decode
import numpy as np

class Regression(unittest.TestCase):
    def test_ambiguous(self):
        self.assertEqual(reg.independently_match([(DR,DV),(DR,DV)],[(DR,DV)]),1)
    def test_matched_noise(self):
        a=decode(reg.scene(0,1,'wide17')[0])-decode(reg.scene(0,1,'wide16')[0])
        self.assertEqual(np.count_nonzero(a),128)
    def test_stationary_return(self):
        f=reg.fresh(2,39,'reflector')[1]
        self.assertIn((24*DR,0),[tuple(x[:2]) for x in f['truth']])
    def test_confidence(self):
        self.assertAlmostEqual(reg.wilson(0,100)[1],.0369935,places=5)
        self.assertAlmostEqual(reg.wilson(100,100)[0],.9630065,places=5)
    def test_unconditional(self):
        row=dict(tracks=[dict(r=40,v=4)],peaks=[[40*32+16,1]])
        g=reg.unconditional([row,row,dict(tracks=[],peaks=[])],[dict(truth=[(40,0)])]*3)
        self.assertEqual(g['missing'],1)
        self.assertEqual(g['velocity_sse'],16)
        self.assertEqual(g['n'],1)
    def test_reverse(self):
        for name in ('reverse','mirror'):
            f=[reg.fresh(1,k,name)[1]['truth'][0][1] for k in range(40)]
            self.assertLess(min(f),0)
            self.assertGreater(max(f),0)
