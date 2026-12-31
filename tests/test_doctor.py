import os, subprocess, unittest
class Doctor(unittest.TestCase):
    def test_fail_closed(self):
        for name,value,label in [('FREERTOS_KERNEL_PATH','/missing','kernel'),('DSP_REV','000000','dsp')]:
            p=subprocess.run(['bash','tools/doctor.sh'],env={**os.environ,name:value},capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertIn(label,p.stderr.lower())
