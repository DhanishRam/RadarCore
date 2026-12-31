"""Stage clean inputs for base MATLAB, then independently validate its receipt."""

import argparse
import datetime as dt
import json
from pathlib import Path
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

if __package__:
    from .fixtures import CLEAN, ROOT, VECTORS, map_numpy, sha, verify_vectors
else:
    from fixtures import CLEAN, ROOT, VECTORS, map_numpy, sha, verify_vectors

OUT = ROOT / "evidence" / "reference"
SOURCE = ROOT / "reference"
BATCH = "run(fullfile(pwd,'reference','run_radarcore.m'))"
LIMIT = 1e-9
DIMS = (64, 32)
MATLAB = os.getenv("MATLAB") or "/Applications/MATLAB_R2026b.app/bin/matlab"
if "MATLAB" not in os.environ and not Path(MATLAB).is_file():
    MATLAB = shutil.which("matlab") or "matlab"


def sanitize(text):
    return text.replace(str(ROOT), "$PROJECT").replace(str(Path.home()), "$HOME")


def require(ok, label):
    if not ok:
        raise ValueError(f"invalid {label}")


def identities(out):
    return dict(entry_sha256=sha((SOURCE / "run_radarcore.m").read_bytes()),
                radar_sha256=sha((SOURCE / "radar.m").read_bytes()),
                manifest_sha256=sha((out / "vectors" / "manifest.json").read_bytes()))


def numpy_maps(out, write=False):
    bank = out / "vectors"
    manifest = verify_vectors(bank)
    rows = []
    for item, (name, r, d) in zip(manifest["frames"], CLEAN, strict=True):
        raw = (bank / item["file"]).read_bytes()
        z = map_numpy(raw)
        idx = np.unravel_index(np.argmax(abs(z)), z.shape)
        require((idx[0], idx[1]-16) == (r, d), f"{name} NumPy peak")
        data = z.astype("<c16").tobytes(order="F")
        path = out / "numpy" / (name + ".c128")
        if write:
            path.write_bytes(data)
        require(path.read_bytes() == data, f"{name} NumPy map")
        rows.append(dict(scenario=name, input_sha256=item["sha256"], numpy_sha256=sha(data),
                         range_bin=int(idx[0]), doppler_bin=int(idx[1]-16)))
    short = out / "short.iq16"
    data = (bank / "stationary.iq16").read_bytes()[:-4]
    if write:
        short.write_bytes(data)
    require(short.read_bytes() == data, "truncation fixture")
    try:
        map_numpy(short.read_bytes())
    except ValueError:
        return rows
    raise ValueError("truncated input accepted")


def prepare(folder=VECTORS, out=OUT):
    manifest = verify_vectors(folder)
    bank = out / "vectors"
    bank.mkdir(parents=True, exist_ok=True)
    (out / "numpy").mkdir(exist_ok=True)
    for filename in ("manifest.json", "truth.json", *(row["file"] for row in manifest["frames"])):
        shutil.copyfile(folder / filename, bank / filename)
    return numpy_maps(out, write=True)


def compare(expected, actual):
    require(expected.shape == actual.shape == DIMS, "complex map shape")
    require(np.isfinite(expected).all() and np.isfinite(actual).all(), "nonfinite map")
    error = float(np.max(np.abs(expected - actual)))
    require(error <= LIMIT, f"complex error {error:.6g} exceeds {LIMIT}")
    return error


def check_version(packet):
    release = packet.get("release", "")
    version = packet.get("version", "")
    require(isinstance(release, str) and re.fullmatch(r"20\d{2}[ab]", release), "release")
    require(isinstance(version, str) and re.match(r"^\d+\.\d+\.\d+\.\d+", version)
            and f"(R{release})" in version, "version or release")
    info = Path(MATLAB).resolve().parent.parent / "VersionInfo.xml"
    if info.is_file():
        local = ET.parse(info)
        require("R" + release == local.findtext("release"), "release")
        require(version.split()[0] == local.findtext("version"), "version")


def validate(out=OUT):
    rows = numpy_maps(out)
    packet = json.loads((out / "matlab.json").read_text())
    require(isinstance(packet, dict), "receipt")
    for key, value in dict(schema=1, dimensions=list(DIMS), short_rejected=True, **identities(out)).items():
        require(packet.get(key) == value and type(packet[key]) is type(value), key)
    check_version(packet)
    require(packet.get("status") == "PASS", "MATLAB status")
    dt.datetime.strptime(packet["run_utc"], "%Y-%m-%dT%H:%M:%SZ")
    frames = packet["frames"]
    require(isinstance(frames, list) and len(frames) == len(rows), "frame count")
    errors = []
    for expected, row in zip(rows, frames, strict=True):
        name = expected["scenario"]
        for key, value in expected.items():
            require(row[key] == value, f"{name} {key}")
        files = [out / method / (name + ".c128") for method in ("numpy", "matlab")]
        require(sha(files[1].read_bytes()) == row["matlab_sha256"], f"{name} MATLAB map hash")
        a, b = (np.fromfile(path, dtype="<c16").reshape(DIMS, order="F") for path in files)
        error = compare(a, b)
        r, d = np.unravel_index(np.argmax(abs(b)), DIMS)
        require((r, d-16) == (row["range_bin"], row["doppler_bin"]), f"{name} MATLAB peak")
        reported = row["max_abs_error"]
        require(0 <= reported <= LIMIT and abs(reported - error) <= 1e-24, f"{name} reported error")
        errors.append(error)
    return dict(version=packet["version"], run_utc=packet["run_utc"],
                frames=frames, max_abs_error=max(errors), **identities(out))


def batch_status(code, diagnostic):
    if code == 0:
        return "PASS"
    if b"neon" in diagnostic.lower() or b"license manager error" in diagnostic.lower():
        return "BLOCKED"
    return "FAIL"


def batch(out=OUT, exe=MATLAB):
    timeout = 90
    lines = [f'{exe} -batch "{BATCH}"', f"timeout_s={timeout}"]
    try:
        proc = subprocess.Popen([exe, "-batch", BATCH], start_new_session=True, cwd=ROOT,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        lines.append(str(exc))
        status = "BLOCKED"
    else:
        try:
            data = proc.communicate(timeout=timeout)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            data = proc.communicate()[0]
            lines.append("MATLAB batch timeout")
            status = "BLOCKED"
        else:
            status = batch_status(proc.returncode, data)
        lines.extend([f"exit={proc.returncode}", data.decode(errors="replace")])
    (out / "batch.log").write_text(sanitize("\n".join(lines)))
    return status


def check(out=OUT):
    summary = json.loads((out / "summary.json").read_text())
    require(summary.get("status") == "PASS", "M2 status")
    require(summary["matlab"] == validate(out), "MATLAB summary")
    require(summary["numpy_frames"] == numpy_maps(out), "NumPy summary")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--numpy-only", action="store_true", help="CI check only, never passes M2")
    group.add_argument("--check", action="store_true", help="audit existing evidence, read-only")
    group.add_argument("--batch", action="store_true", help="fresh MATLAB run, bypass valid receipt")
    args = parser.parse_args()
    if args.check:
        print("M2 PASS", check()["matlab"]["max_abs_error"])
        return 0
    if args.numpy_only:
        with tempfile.TemporaryDirectory() as temp:
            rows = prepare(out=Path(temp))
        print("NumPy PASS", [(r["range_bin"], r["doppler_bin"]) for r in rows])
        print("MATLAB NOT RUN. M2 requires make reference.")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    summary = dict(schema=1, status="FAIL", command="make reference", threshold=LIMIT,
                   date=dt.datetime.now(dt.timezone.utc).isoformat(), numpy_version=np.__version__)
    try:
        summary["numpy_frames"] = prepare()
        print("NumPy PASS", [(r["range_bin"], r["doppler_bin"]) for r in summary["numpy_frames"]])
        if not args.batch and (OUT / "matlab.json").is_file():
            try:
                summary["matlab"] = validate()
            except (ValueError, KeyError, OSError, TypeError) as exc:
                print("Rejected stale or invalid receipt:", sanitize(str(exc)))
            else:
                summary["route"] = "verified receipt"
        if "matlab" not in summary:
            summary["route"] = "batch"
            status = batch()
            if status != "PASS":
                summary["status"] = status
                raise ValueError("MATLAB batch unavailable or failed. See evidence/reference/batch.log")
            summary["matlab"] = validate()
        summary["status"] = "PASS"
    except (ValueError, KeyError, OSError, TypeError) as exc:
        summary["diagnostic"] = sanitize(str(exc))
        print(summary["diagnostic"], file=sys.stderr)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    if summary["status"] == "PASS":
        print("M2 PASS", summary["matlab"]["max_abs_error"])
        return 0
    print("M2", summary["status"])
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, TypeError) as exc:
        sys.exit(sanitize(str(exc)))
