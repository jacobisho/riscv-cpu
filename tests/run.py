#!/usr/bin/env python3
"""Runs the lockstep tests.

    run.py                 directed, stop and random tests on three CPU versions
    run.py --random 500    more random programs
    run.py --seed 1234     start the random programs from another seed
    run.py --rtl DIR       test another copy of the RTL (used by mutate.py)
"""
import argparse
import collections
import concurrent.futures
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests")]
import build  # noqa: E402
import directed  # noqa: E402
import random_program  # noqa: E402

VERSIONS = [(0, 0), (1, 0), (2, 1)]
BENCHES = ["sort", "matmul", "crc", "strings"]
MARCH = {0: "rv32i", 1: "rv32i_zmmul"}


class Failed(Exception):
    pass


def simulator(work, predict, mul, rtl):
    out = os.path.join(work, f"sim_p{predict}_m{mul}")
    subprocess.run([f"{ROOT}/sim/build_sim.sh", str(predict), str(mul), out, rtl], check=True)
    return os.path.join(out, "Vsoc")


def assemble(work, name, text, mul):
    folder = os.path.join(work, "programs", name)
    os.makedirs(folder, exist_ok=True)
    src = os.path.join(folder, "test.S")
    with open(src, "w") as f:
        f.write(text)
    build.build([src], folder, MARCH[mul])
    return folder


def run(sim, folder, name, expect=directed.EBREAK, cov=None):
    cmd = [sim, "-q", "-e", str(expect), "-m", "3000000"]
    if cov is not None:
        cmd += ["-c", "coverage.txt"]
    r = subprocess.run(cmd + [folder], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise Failed(f"{name} ({os.path.basename(os.path.dirname(sim))}):\n{r.stdout}{r.stderr}")
    if cov is not None:
        with open(os.path.join(folder, "coverage.txt")) as f:
            for line in f:
                key, count = line.split()
                cov[key] += int(count)
    return r.stdout


def goals():
    with open(os.path.join(ROOT, "tests", "coverage_goals.txt")) as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


def test_version(work, rtl, predict, mul, seeds):
    sim = simulator(work, predict, mul, rtl)
    cov = collections.Counter()

    text, checks = directed.program(mul)
    tag = f"p{predict}m{mul}"
    run(sim, assemble(work, f"directed_{tag}", text, mul), "directed", cov=cov)
    stops = directed.STOPS + ([] if mul else [("multiply", ".word 0x026283b3", directed.ILLEGAL)])
    for i, (name, body, cause) in enumerate(stops):
        folder = assemble(work, f"stop{i}_{tag}", directed.stop_program(body), 0)
        run(sim, folder, f"stop on {name}", cause, cov=cov)

    def one(seed):
        part = collections.Counter()
        folder = assemble(work, f"random{seed}_{tag}", random_program.make(seed, mul), mul)
        run(sim, folder, f"random program {seed}", cov=part)
        return part

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for part in pool.map(one, seeds):
            cov += part

    for b in BENCHES:
        folder = os.path.join(work, "programs", f"{b}_{tag}")
        build.build([f"{ROOT}/sw/bench_main.c", f"{ROOT}/sw/{b}.c"], folder, MARCH[mul])
        got = run(sim, folder, b).splitlines()[0]
        host = os.path.join(folder, "host")
        subprocess.run(["clang", "-O1", "-Wall", "-I", f"{ROOT}/sw", f"{ROOT}/sw/host_main.c",
                        f"{ROOT}/sw/{b}.c", "-o", host], check=True)
        want = subprocess.run([host], capture_output=True, text=True, check=True).stdout.strip()
        if got != want or "deadbeef" in got:
            raise Failed(f"{b}: CPU printed '{got}' but the same code on this computer printed '{want}'")

    done = sum(n for k, n in cov.items() if k.startswith("op_"))
    print(f"PREDICT={predict} MUL={mul}: {checks} directed checks, {len(stops)} stop tests, "
          f"{len(seeds)} random programs, {len(BENCHES)} C programs passed, "
          f"{done} instructions compared (C programs not counted)")
    return cov


def main():
    ap = argparse.ArgumentParser(description="lockstep tests")
    ap.add_argument("--random", type=int, default=40, help="random programs per CPU version")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rtl", default=os.path.join(ROOT, "rtl"))
    ap.add_argument("--work", default=os.path.join(ROOT, "build"))
    ap.add_argument("--only", help="one version, for example 2,1")
    args = ap.parse_args()
    versions = [tuple(map(int, args.only.split(",")))] if args.only else VERSIONS
    seeds = range(args.seed, args.seed + args.random)
    try:
        for predict, mul in versions:
            cov = test_version(args.work, args.rtl, predict, mul, seeds)
            if (predict, mul) == (2, 1):
                with open(os.path.join(args.work, "coverage.txt"), "w") as f:
                    f.writelines(f"{k} {cov[k]}\n" for k in sorted(cov))
                # a bad predictor only costs time, so comparing results cannot catch it
                right, wrong = (sum(cov[f"branch_guessed_{g}_{r}"] for g in ("taken", "not_taken"))
                                for r in ("right", "wrong"))
                if right < 4 * wrong:
                    raise Failed(f"branch guesses: {right} right and {wrong} wrong, expected 4 to 1 or better")
                want = goals()
                missed = [g for g in want if not cov[g]]
                if missed:
                    raise Failed("never exercised: " + ", ".join(missed))
                print(f"coverage: all {len(want)} goals hit, rarest is "
                      + "{} with {}".format(*min(((g, cov[g]) for g in want), key=lambda x: x[1]))
                      + f", {100 * right / (right + wrong):.0f}% of branch guesses right")
    except (Failed, build.link.LinkError, subprocess.SubprocessError) as e:
        sys.exit(f"FAILED {e}")


if __name__ == "__main__":
    main()
