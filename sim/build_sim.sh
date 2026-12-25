#!/usr/bin/env bash
# Builds the lockstep simulator.   build_sim.sh PREDICT MUL OUTDIR [RTL_DIR]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
predict=$1 mul=$2 out=$3 rtl=${4:-$here/../rtl}
clks=4   # clocks per UART bit, short so that printing does not dominate the run

mkdir -p "$out"
out=$(cd "$out" && pwd)
verilator --cc --exe --build -j 2 -O3 --top-module soc -Mdir "$out" \
    -GPREDICT="$predict" -GMUL="$mul" -GCLK_HZ=4000000 -GBAUD=$((4000000 / clks)) \
    -CFLAGS "-std=c++17 -O2 -I$here -DMUL_ON=$mul -DUART_CLKS=$clks" \
    "$here/public.vlt" "$rtl"/{soc,core,alu,decoder,regfile,imem,byte_ram,uart_tx}.v \
    "$here/lockstep.cpp" > "$out/build.log" 2>&1 || { cat "$out/build.log" >&2; exit 1; }
