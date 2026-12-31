# Dependencies and attribution

No licence is selected here for the owner's original source. Third-party material retains its own terms. The dependency revisions are fixed in `deps.lock`.

| Component | Role | Included notice |
| --- | --- | --- |
| FreeRTOS-Kernel V11.3.4, Amazon.com and contributors | Scheduler, static tasks, lists and Cortex-M context port linked into the evidence ELF | MIT, [FreeRTOS.md](licenses/FreeRTOS.md) |
| CMSIS-Core and CMSIS-DSP, Arm and contributors | Headers, Q15 transforms and constant tables linked into the evidence ELF | [Apache License 2.0](licenses/Apache-2.0.txt) |
| GNU Arm cross compiler and libgcc | Compiler and linked software arithmetic routines | [GPLv3](licenses/COPYING3) and [GCC runtime exception](licenses/COPYING.RUNTIME) |
| Picolibc and incorporated newlib code | Linked memory routines from the installed multilib | [Picolibc](licenses/COPYING.picolibc) and [newlib](licenses/COPYING.NEWLIB) notices |

The QEMU, GDB, Python, NumPy, CMake, Ninja, Clang, Swift and MATLAB installations are external tools. No emulator distribution, SDK, MATLAB runtime, third-party checkout or virtual environment is bundled. The MATLAB output arrays are measurements from the local reference. Generated scenes are synthetic. The included receiver sample is a separate recording. Upstream URLs are in `tools/fetch.sh`.

The prerecorded Infineon BGT60TR13C data and device profile are from M Zharfan Wiranata, distributed under the [included MIT notice](licenses/BGT60TR13C.txt). The [provenance note](examples/receiver.md) pins the original Git object. They are used for numerical replay and as a background for separately labelled injected tracks. No Zenodo data is redistributed.

The host-side QEMU dispatch counter in tests/count.c uses the QEMU plugin interface under GPL-2.0-or-later. The included GPLv3 text is in licenses/COPYING3. This counter is built separately and is never linked into either firmware image.

The derived CARRADA fixture in `examples/carrada.npz` contains pooled and rounded range–Doppler maps and converted boxes. The fixture and corresponding derived data are shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Original work by Arthur Ouaknine, Alasdair Newson, Julien Rebut, Florence Tupin and Patrick Pérez, with the preprocessed mirror by paulchen2713. See [attribution, changes, sources and pinned revisions](examples/carrada.md). No endorsement is implied. Review the noncommercial and share-alike terms before any wider distribution.
