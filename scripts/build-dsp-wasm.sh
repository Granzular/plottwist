#!/usr/bin/env sh
set -eu
CC=clang
"$CC" --target=wasm32-unknown-unknown -O3 -nostdlib \
  -Wl,--no-entry \
  -Wl,--stack-first \
  -Wl,--export=__heap_base \
  -Wl,--export=generate_signal \
  -Wl,--export=generate_sine_batch \
  -Wl,--export=scale_amplitude \
  -Wl,--export=shift_amplitude \
  -Wl,--export=binary_operation \
  -Wl,--export=shift_time \
  -Wl,--export=reverse_time \
  -Wl,--export=fir_lowpass \
  -Wl,--export-memory \
  -Wl,--initial-memory=131072 \
  -Wl,--max-memory=16777216 \
  -Wl,--allow-undefined \
  static/wasm/dsp-engine.c -o static/wasm/dsp-engine.wasm
chmod 644 static/wasm/dsp-engine.wasm
