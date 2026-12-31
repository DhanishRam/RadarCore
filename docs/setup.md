# Reproduce the experiments

## Independent installation

On a clean Linux machine install Git, Make, CMake ≥3.20, Ninja, Clang, Python 3.13, the bare-metal Arm GCC toolchain including newlib, GDB with Arm support, and QEMU with `mps2-an386`. The Linux workflow shows package names. On Apple Silicon standalone alternatives are the Arm GNU Toolchain for macOS Arm64 and QEMU. No Zephyr application or Simulink setup is required.

```sh
python3.13 -m venv .venv
export PYTHON="$PWD/.venv/bin/python"
"$PYTHON" -m pip install --only-binary=:all: numpy==2.6.0
bash tools/fetch.sh
export FREERTOS_KERNEL_PATH="$PWD/.deps/FreeRTOS-Kernel"
export CMSIS_CORE_PATH="$PWD/.deps/CMSIS_6"
export CMSIS_DSP_PATH="$PWD/.deps/cmsis-dsp"
export ARM_PREFIX=arm-none-eabi- QEMU_ARM=qemu-system-arm
# On Linux when using the distribution's multiarch debugger
export ARM_GDB=gdb-multiarch
make doctor test smoke vectors
"$PYTHON" -B tools/reference.py --numpy-only
```

The setup script fetches only the three revisions in `deps.lock` and refuses mismatches. Network access is needed only to acquire tools and these sources. Set `MATLAB` to the MATLAB executable when needed. For the full local reference use licensed base MATLAB with its JVM. If batch startup fails, see the [desktop command](signal-model.md#how-to-reproduce-the-check). A NumPy-only check cannot pass the full reference gate.


## Campaigns

Use one command at a time. On a configured Linux or macOS machine, use the following commands from the project root.

| Command | What it exercises |
| --- | --- |
| `make doctor` | Pins, tools, soft ABI, NumPy and MATLAB availability |
| `make build` | ELF, map, memory report and source hashes |
| `make smoke` | 100 IRQ handoffs, bin 13, broken IRQ control, private GDB pipe |
| `make vectors` | Three frozen, quantized clean frames and host truth |
| `make reference` | NumPy, MATLAB batch or verified matching desktop receipt |
| `make test` | Python tests, portable C tests, ASan and UBSan where supported |
| `make dsp-test` | Target map export, stage comparison, sign mutant |
| `make detect-test` | 200 signals, 256 noise frames, 40 tracked frames, 1,100 sweep frames |
| `make qualify` | 10,000 fresh noise frames, 500 signals, 1,000 continuous updates, 12 scenes × 5 modes |
| `make measured` | Replay 256 captured frames from three receivers against a direct DFT |
| `make regression` | 116 original audit banks, motion and interference extensions, assertions-on/off equivalence |
| `make field` | Two labelled CARRADA sessions at the CFAR input |
| `make hybrid` | Matched controls and injected paths on 256 recorded backgrounds |
| `make analyze-arm` | Cross-compiler static analysis of all project firmware C sources and a failing control |
| `make quality` | ASan, UBSan, Clang analyzer, deterministic fuzzing and LLVM branch coverage |
| `make instructions` | Count QEMU guest instruction dispatches in three modes |
| `make stress` | Two 10,000-release timing trials and 23 fault, overload or rollover cases |
| `make demo` / `make replay` | Capture fresh target data / print the offline path |
| `make clip` | Optional macOS JavaScriptCore playback test and 85-frame GIF export after demo |
| `make record` | Rerun the complete measurement suite and issue a new evidence index only on success |
| `make verify` | Audit the stored suite, MATLAB receipt, provenance and deletion control |
| `make package` | Verify, rebuild from a temporary extraction, validate ZIPs and emit SHA256SUMS |


The source checkout includes a recorded demo and selected reports. The full evidence index and raw UART logs are generated locally. Run `make record` before `make verify`. The full reference gate requires MATLAB or a validated receipt. For instruction counts, use plugin-enabled QEMU with matching qemu-plugin.h, GLib development headers and pkg-config. Set QEMU_INCLUDE to the directory with the header. The quality gate needs Clang, llvm-cov and llvm-profdata. Use `REQUIRE_LINT=1 make quality` to include both Cppcheck and clang-tidy.

The separate challenge suite checks for the exact hash of the recorded ELF. Other compiler versions may generate a different binary. The published challenge report records the original identity.
