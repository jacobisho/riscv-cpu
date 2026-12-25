#!/usr/bin/env bash
# Runs every check. Stops with a nonzero exit code at the first failure.
# Needs verilator, iverilog, python3 and an LLVM clang with the riscv32 target.
set -euo pipefail
cd "$(dirname "$0")"

iverilog -g2005 -Wall -t null -s de10_top rtl/*.v
verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM \
    -Wno-PINCONNECTEMPTY -Wno-PROCASSINIT --top-module de10_top rtl/*.v > /dev/null
echo "lint: clean as Verilog-2005"

python3 tests/test_link.py
python3 tests/run.py "$@"

python3 tools/build.py -o build/demo sw/demo.c > /dev/null
for f in imem dmem0 dmem1 dmem2 dmem3; do
    cmp "build/demo/$f.hex" "images/demo/$f.hex"
done
echo "demo image: rebuild matches images/demo"

sim/run_board.sh
echo "all tests passed"
