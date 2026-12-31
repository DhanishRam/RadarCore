#!/usr/bin/env bash
# Host tests use the actual project modules. No Arm ABI, ELF or emulator needed.
set -euo pipefail
cd "$(dirname "$0")/.."
t=$(mktemp -d "${TMPDIR:-/tmp}/radarcore.XXXXXX")
trap 'rm -rf "$t"' EXIT
cc=${HOST_CC:-clang}
flags=(-std=c11 -O2 -Wall -Wextra -Werror -Ifirmware)
san=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
if printf 'int main(void){return 0;}\n' | "$cc" -x c - "${san[@]}" -o "$t/probe" &&
   "$t/probe"; then
    echo 'Host C tests with AddressSanitizer and UndefinedBehaviorSanitizer'
else
    echo 'Sanitizers unavailable, running plain host tests' >&2
    san=()
fi
files=(tests/portable.c firmware/dsp/cfar.c firmware/tracking/kalman.c)
"$cc" "${flags[@]}" "${san[@]}" "${files[@]}" -lm -o "$t/portable"
"$t/portable"
