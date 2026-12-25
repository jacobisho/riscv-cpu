"""Checks the linker against hand-worked encodings and makes sure it refuses bad input."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build  # noqa: E402
import link  # noqa: E402

work = os.path.join(ROOT, "build", "link")
os.makedirs(work, exist_ok=True)


def obj(name, text):
    src, out = os.path.join(work, name + ".S"), os.path.join(work, name + ".o")
    with open(src, "w") as f:
        f.write(text)
    build.compile_one(src, out)
    return out


def refuses(what, *objs):
    try:
        link.link(objs)
    except link.LinkError:
        return
    sys.exit(f"FAILED link: accepted {what}")


a = obj("a", """
    .globl _start
_start:
    lui x5, %hi(value)
    lw x6, %lo(value)(x5)
    sw x6, %lo(value)(x5)
    call far
    .reloc ., R_RISCV_BRANCH, far
    .word 0x00628063          # beq x5, x6 with the offset left for the linker
    j _start
    ebreak
    .data
    .space 0xffc
    .globl value
value: .word far
""")
b = obj("b", ".globl far\nfar: ret\n")
imem, dmem, symbols, _, _ = link.link([a, b])
got = [int.from_bytes(imem[i:i + 4], "little") for i in range(0, 36, 4)]
# value is at 0x10000ffc, so the high part rounds up to 0x10001 and the low part is -4
want = [0x100012B7, 0xFFC2A303, 0xFE62AE23, 0x00000097, 0x014080E7,
        0x00628663, 0xFE9FF06F, 0x00100073, 0x00008067]
if got != want:
    sys.exit("FAILED link:\n" + "\n".join(f"  {4 * i:02x} got {g:08x} want {w:08x}"
                                          for i, (g, w) in enumerate(zip(got, want))))
if symbols["far"] != 0x20 or int.from_bytes(dmem[0xFFC:0x1000], "little") != 0x20:
    sys.exit("FAILED link: address of far")

refuses("an undefined symbol", obj("undef", ".globl _start\n_start: call nowhere\n"))
refuses("two definitions", b, obj("twice", ".globl far\nfar: ret\n"))
refuses("a branch that is too far", obj(
    "distant", ".globl _start\n_start: .reloc ., R_RISCV_BRANCH, away\n.word 0x00208063\n.section .text.z,\"ax\"\n.space 5000\naway: ret\n"))
refuses("a program that is too big", obj("big", ".globl _start\n_start: .space 20000\n"))
print("linker: 9 encodings right, 4 bad inputs refused")
