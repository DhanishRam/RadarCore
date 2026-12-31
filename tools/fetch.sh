#!/bin/sh
# For independent installations. Refuse to alter any existing checkout.
set -eu
mkdir -p .deps
fetch_source() {
    revision=$("${PYTHON:-python3}" -c 'import json,sys;print(json.load(open("deps.lock"))[sys.argv[1]])' "$1")
    dir=".deps/$2"
    if [ ! -e "$dir" ]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "$3"
        git -C "$dir" fetch --depth=1 origin "${4:-$revision}"
        git -C "$dir" checkout -q --detach FETCH_HEAD
    fi
    test "$(git -C "$dir" rev-parse HEAD)" = "$revision" || { echo "$dir revision mismatch" >&2; exit 1; }
}
fetch_source kernel FreeRTOS-Kernel https://github.com/FreeRTOS/FreeRTOS-Kernel.git refs/tags/V11.3.4:refs/tags/V11.3.4
fetch_source core CMSIS_6 https://github.com/zephyrproject-rtos/CMSIS_6.git
fetch_source dsp cmsis-dsp https://github.com/zephyrproject-rtos/cmsis-dsp.git
