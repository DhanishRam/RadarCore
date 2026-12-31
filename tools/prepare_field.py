"""Convert the first and last CARRADA mirror archives into an offline private evaluation fixture."""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
from hashlib import sha256
import numpy as np
from scipy.io import loadmat

ROOT=Path('build/field')
SOURCES = {
    "100.zip": "78eb2a72948f57d985b37bad4aa92af37262a3af4ffef1c259c47b750896d406",
    "7193.zip": "e4c8fd3fde08d8c7845fc9679ffa8dfd22e0897853fbbd7ff51c7fed23a9be83",
    "labels.zip": "6f3dc0ce849ffa98bff7ad52c9b7df0ec3722162f6c4d991b538bfa0b58d7ef0"
}

def fixture():
    for path, expected in SOURCES.items():
        if sha256((ROOT/path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch in {path}")
    records, frame_id, seq, labels = [], [], [], []
    with ZipFile(ROOT / "labels.zip") as annotations:
        for source, frame_numbers, session in [
            ("100.zip", range(1,101), "2019-09-16-12-52-12"),
            ("7193.zip", range(7101,7194), "2020-02-28-13-15-36"),
        ]:
            with ZipFile(ROOT / source) as z:
                for i in frame_numbers:
                    mat = loadmat(BytesIO(z.read(f"{i}.mat")), variable_names=[f"rd_{i}"])
                    rd = mat[f"rd_{i}"]
                    if rd.shape != (256,64) or rd.dtype != np.float64 or not np.isfinite(rd).all():
                        raise ValueError(f"Invalid map {i}")
                    lines = annotations.read(f"labels/{i}.txt").splitlines()
                    target = np.zeros((2,5),dtype=np.float64)
                    target[:,0] = -1
                    for index, line in enumerate(lines):
                        raw = np.array([float(t) for t in line.split()])
                        if raw.shape != (5,) or raw[0] not in (0,1,2) or not ((raw[1:]>=0)&(raw[1:]<=1)).all():
                            raise ValueError(f"Invalid box {i}")
                        target[index] = raw * [1,64,256,64,256]
                    records.append(rd)
                    labels.append(target)
                    frame_id.append(i)
                    seq.append(session)
    return dict(rd=np.stack(records), frame_id=np.array(frame_id), seq=np.array(seq), labels=np.stack(labels))

def pool(a):
    # Max within contiguous 4 by 2 cells and round at 0.01 dB.
    rd=a['rd'].reshape(-1,64,4,32,2).max(axis=(2,4))
    db=np.rint(rd*100)
    assert db.min()>=-32768 and db.max()<=32767
    return dict(a,rd=db.astype('<i2'))

if __name__=="__main__":
    a=pool(fixture())
    np.savez_compressed("examples/carrada.npz",**a)
