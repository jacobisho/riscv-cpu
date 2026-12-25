#!/usr/bin/env bash
# Yosys resource estimate for the Cyclone V. This is not a Quartus result: no placement,
# no timing. Prints ALM-level cell counts for the board top at each CPU version.
set -euo pipefail
cd "$(dirname "$0")/../quartus"
mkdir -p ../build
printf '%-10s %6s %6s %6s %12s\n' version LUTs flops M10K multipliers
for v in "0 0" "1 0" "2 0" "2 1"; do
    read -r p m <<< "$v"
    log=../build/synth_p${p}_m$m
    yosys -q -l "$log.log" -p "read_verilog -defer ../rtl/*.v
        chparam -set PREDICT $p -set MUL $m de10_top
        synth_intel_alm -top de10_top -family cyclonev
        tee -q -o $log.txt stat" > /dev/null
    awk -v v="P$p M$m" '
        # cell counts are "count name" pairs, the order depends on the Yosys version
        { for (i = 1; i <= NF; i++) if ($i ~ /^MISTRAL_/) { n = $1 ~ /^[0-9]+$/ ? $1 : $2; c[$i] = n } }
        END {
            for (k in c) {
                if (k ~ /ALUT|_NOT/) lut += c[k]
                else if (k ~ /MISTRAL_FF/) ff += c[k]
                else if (k ~ /M10K/) m10k += c[k]
                else if (k ~ /MUL/) mul += c[k]
            }
            printf "%-10s %6d %6d %6d %12d\n", v, lut, ff, m10k, mul
        }' "$log.txt"
done
