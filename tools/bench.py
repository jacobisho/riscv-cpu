#!/usr/bin/env python3
"""Measures the C programs in simulation on every CPU version and writes
results/bench.csv and results/cycles.png."""
import csv
import os
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import build

ROOT = build.ROOT
WORK = os.path.join(ROOT, "build")
VERSIONS = [(0, 0, "no guess"), (1, 0, "backward taken"), (2, 0, "2-bit counters"),
            (2, 1, "counters + mul")]
PROGRAMS = ["sort", "crc", "strings", "matmul"]


def measure(sim, program, mul):
    folder = os.path.join(WORK, "bench", f"{program}_m{mul}")
    build.build([f"{ROOT}/sw/bench_main.c", f"{ROOT}/sw/{program}.c"], folder,
                "rv32i_zmmul" if mul else "rv32i")
    out = subprocess.run([sim, folder], check=True, capture_output=True, text=True).stdout
    values = dict(line.rsplit(" ", 1) for line in out.splitlines()[1:5])
    return [int(values[k]) for k in ("cycles", "instructions", "load stalls", "squashed")]


def main():
    rows = []
    for predict, mul, label in VERSIONS:
        out = os.path.join(WORK, f"bench_p{predict}_m{mul}")
        subprocess.run([f"{ROOT}/sim/build_sim.sh", str(predict), str(mul), out], check=True)
        for p in PROGRAMS:
            cycles, instructions, load, squashed = measure(f"{out}/Vsoc", p, mul)
            assert cycles == instructions + load + squashed
            rows.append([p, label, cycles, instructions, load, squashed, round(cycles / instructions, 3)])
    os.makedirs(f"{ROOT}/results", exist_ok=True)
    with open(f"{ROOT}/results/bench.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["program", "version", "cycles", "instructions", "load_use_stalls",
                    "squashed_slots", "cycles_per_instruction"])
        w.writerows(rows)
    for r in rows:
        print("{:8} {:15} {:7} cycles {:7} instructions {:5} load {:7} squashed  CPI {:.3f}".format(*r))

    # same instructions run on the first three versions, so cycles per instruction is a fair comparison
    fig, axes = plt.subplots(1, 4, figsize=(10, 3.6), sharey=True)
    for ax, p in zip(axes, PROGRAMS):
        for i, (_, _, label) in enumerate(VERSIONS[:3]):
            _, _, _, n, load, sq, cpi = next(r for r in rows if r[0] == p and r[1] == label)
            ax.bar(i, 1, 0.65, color="#c9ced6", label="instructions")
            ax.bar(i, load / n, 0.65, bottom=1, color="#d9822b", label="load stalls")
            ax.bar(i, sq / n, 0.65, bottom=1 + load / n, color="#2b6cb0", label="wrong path or taken jump")
            ax.text(i, cpi + 0.01, f"{cpi:.2f}", ha="center", fontsize=9)
        ax.set_title(p, fontsize=10)
        ax.set_xticks(range(3), ["none", "backward", "2-bit"], fontsize=9)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, 1.5)
    axes[0].set_ylabel("cycles per instruction (simulated)")
    fig.supxlabel("branch guess", fontsize=10)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles[:3], labels[:3], loc="upper center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(f"{ROOT}/results/cycles.png", dpi=130)


if __name__ == "__main__":
    main()
