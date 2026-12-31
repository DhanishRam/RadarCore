import sys,unittest
import numpy as np
sys.path.insert(0,'tools')
import field

class Field(unittest.TestCase):
    def test_pair_once(self):
        target=[(20,54,4,2)]
        self.assertEqual(field.hits(target,[(20,54),(20,55)]),1)
        self.assertEqual(field.hits(target*2,[(20,54)]),1)
        self.assertEqual(field.hits(target,[(24.01,54)]),0)
    def test_edge(self):
        self.assertEqual(field.hits([(20,0,4,2)],[(20,63)]),1)
    def test_holdout_isolation(self):
        x=np.ones((193,64,32))
        a=field.adapt(x,True)
        x[101:]=80
        b=field.adapt(x,True)
        np.testing.assert_array_equal(a[:101],b[:101])
    def test_data(self):
        x,y,ids,seq=field.load()
        self.assertEqual(len(set(seq)),2)
        self.assertTrue(set(seq[:100]).isdisjoint(seq[100:]))
        self.assertEqual(sum(map(len,y)),215)
        self.assertEqual((ids[0],ids[-1]),(1,7193))
        self.assertEqual(x.shape,(193,64,32))

