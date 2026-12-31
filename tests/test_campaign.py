import unittest, tempfile, sys, os, struct
sys.path.insert(0,'tools')
from transport import bank,decode

class Transport(unittest.TestCase):
    def test_10k_descriptor_bank(self):
        cwd=os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            try:
                os.chdir(td)
                b=bank('maximum',[(bytes(16384),{})],n=10000).read_bytes()
                self.assertEqual(struct.unpack('<8I',b[:32])[2:5],(10000,len(b),16))
                self.assertEqual(struct.unpack('<5I',b[32+20*9999:32+20*10000])[:3],(10000,499950000,200032))
                with self.assertRaises(ValueError):bank('over',[(bytes(16384),{})],n=10001)
                with self.assertRaises(ValueError):bank('bad',[(bytes(16384),{})],mode=5)
            finally:os.chdir(cwd)
    def test_bad_input(self):
        for item in ('BANK 1 1 1 4096','BANK 1 1 1 0'):
            with self.assertRaises(ValueError):decode('BOOT RC1 M4\n'+item+'\nS -1\nDONE RC1\n')


class Scores(unittest.TestCase):
    def test_false_track_includes_coasts_and_duplicate(self):
        from qualify import metrics,DR
        e=dict(tracks=[dict(id=k,r=10.,v=0.,miss=1) for k in (1,2)],peaks=[[10*32+16,5]],latency_us=1,mitigation=0,detector_mode=0)
        s=metrics([e],[dict(truth=[[10.,0.]])])
        self.assertEqual((s['false_frames'],s['false_tracks'],s['matched_tracks'],s['peak_hits']),(1,1,1,1))
        self.assertEqual(metrics([e],[dict(truth=[])])['false_tracks'],2)
    def test_recording_shape(self):
        from measured import adapt
        import numpy as np
        with self.assertRaises(ValueError):adapt(np.zeros((8,63)))
        with self.assertRaises(ValueError):adapt(np.full((8,64),np.nan))
        self.assertEqual(adapt(np.ones((8,64))),bytes(16384))
