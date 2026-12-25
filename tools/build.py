#!/usr/bin/env python3
"""Compile a program for the CPU and write its memory images.

    build.py [--march rv32i_zmmul] [--opt 2] -o outdir file.c file.S ...

The C runtime in sw/ is added when any source is C.
"""
import argparse
import os
import re
import subprocess
import sys

import link

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LLVM = os.environ.get("LLVM", "/opt/homebrew/opt/llvm/bin")


def compile_one(src, obj, march="rv32i", opt="2"):
    subprocess.run(
        [f"{LLVM}/clang", "--target=riscv32-unknown-elf", f"-march={march}", "-mabi=ilp32",
         "-mno-relax", "-msmall-data-limit=0", "-ffreestanding", "-fno-common", "-fno-pic",
         "-nostdlibinc", "-Wall", "-Wextra", "-Werror", f"-O{opt}", "-I", f"{ROOT}/sw", "-c", src, "-o", obj],
        check=True)


def build(sources, outdir, march="rv32i", opt="2"):
    sources = list(sources)
    if any(s.endswith(".c") for s in sources):
        sources = [f"{ROOT}/sw/start.S"] + sources + [f"{ROOT}/sw/runtime.c"]
    os.makedirs(outdir, exist_ok=True)
    objs = []
    for s in sources:
        obj = os.path.join(outdir, os.path.basename(s) + ".o")
        compile_one(s, obj, march, opt)
        objs.append(obj)
    imem, dmem, symbols, code, data = link.link(objs)
    link.write_images(outdir, imem, dmem, symbols)
    for o in objs:
        os.remove(o)
    return code, data, symbols


def disassemble(outdir, code, symbols):
    """Write a listing by wrapping the linked code back up as an ELF file."""
    raw, elf = os.path.join(outdir, "code.bin"), os.path.join(outdir, "code.elf")
    with open(os.path.join(outdir, "imem.hex")) as f:
        words = [int(x, 16) for x in f.read().split()][:code // 4]
    with open(raw, "wb") as f:
        f.write(b"".join(w.to_bytes(4, "little") for w in words))
    subprocess.run([f"{LLVM}/llvm-objcopy", "-I", "binary", "-O", "elf32-littleriscv",
                    "--rename-section=.data=.text,code", raw, elf], check=True)
    out = subprocess.run([f"{LLVM}/llvm-objdump", "-D", "-j", ".text", "--mattr=+zmmul", elf],
                         check=True, capture_output=True, text=True).stdout
    labels = {a: n for n, a in symbols.items() if a < link.DMEM_BASE}
    with open(os.path.join(outdir, "listing.txt"), "w") as f:
        for line in out.splitlines():
            m = re.match(r"\s*([0-9a-f]+):\s+([0-9a-f]+)\s+(.*)", line)
            if not m:
                continue
            at = int(m[1], 16)
            if at in labels:
                f.write(f"{labels[at]}:\n")
            f.write(f"{at:6x}  {m[2]}  {re.sub(r' <.*>', '', m[3])}\n")
    os.remove(raw)
    os.remove(elf)


def main():
    ap = argparse.ArgumentParser(description="build a program for the CPU")
    ap.add_argument("-o", dest="outdir", required=True)
    ap.add_argument("--march", default="rv32i")
    ap.add_argument("--opt", default="2")
    ap.add_argument("sources", nargs="+")
    args = ap.parse_args()
    try:
        code, data, symbols = build(args.sources, args.outdir, args.march, args.opt)
    except (link.LinkError, subprocess.CalledProcessError) as e:
        sys.exit(f"build failed: {e}")
    disassemble(args.outdir, code, symbols)
    print(f"{args.outdir}: {code} bytes of code, {data} bytes of data")


if __name__ == "__main__":
    main()
