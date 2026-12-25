#!/usr/bin/env bash
# Simulates the board wrapper with the committed demo image.   run_board.sh [RTL_DIR]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rtl=$(cd "${1:-$here/../rtl}" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
iverilog -g2012 -o "$out/tb_board.vvp" "$here/tb_board.v" "$rtl"/*.v
# the image paths in de10_top.v are relative to the quartus folder
cd "$here/../quartus"
vvp -n "$out/tb_board.vvp"
