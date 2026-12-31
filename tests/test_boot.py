import sys, unittest
from pathlib import Path
sys.path.insert(0,'tools')

def check(log):
    assert 'BOOT RC1 M4' in log and 'STATIC 2 TICK 24999' in log
    assert [int(l[4:]) for l in log.splitlines() if l.startswith('IRQ ')]==list(range(1,101))
    assert 'PEAK 13' in log and 'DONE RC1' in log

class Boot(unittest.TestCase):
    def test_incomplete(self):
        with self.assertRaises(AssertionError): check('BOOT RC1 M4\nIRQ 1\nPEAK 13\nDONE RC1')

if __name__=='__main__':
    import bench, build
    check(bench.run('smoke'))
    build.make('broken')
    bench.run('broken',variant='broken',timeout=1,negative=True)
    bench.debug()
    print('100 ordered IRQ handoffs, bin 13, GDB receive breakpoint and interrupt timeout control passed')
