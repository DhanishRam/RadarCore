import sys,tempfile,unittest,shutil
from pathlib import Path
sys.path.insert(0,'tools')
class Integrity(unittest.TestCase):
    def test_delete_and_mutate(self):
        from release import check_files,index
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            f=root/'uart.log';f.write_text('BOOT RC1 M4')
            expected=index([f],root)
            check_files(expected,root)
            f.write_text('BOOT RC1 X')
            with self.assertRaisesRegex(ValueError,'changed'):check_files(expected,root)
            f.unlink()
            with self.assertRaisesRegex(ValueError,'missing'):check_files(expected,root)
    def test_private_paths(self):
        from release import scan
        with self.assertRaises(ValueError):
            scan('log',b'log under /Users/'+b'example/source')
        with self.assertRaises(ValueError):
            scan('log',b'-----BEGIN '+b'PRIVATE KEY-----')

    def test_changed_negative_image(self):
        from release import stable_receipt
        ok=dict(elf='bad_image',bank='bank',exit=0,wall_s=1,command=['qemu'])
        self.assertNotEqual(stable_receipt(ok),stable_receipt(dict(ok,elf='release')))
        self.assertEqual(stable_receipt(ok),stable_receipt(dict(ok,wall_s=2)))
