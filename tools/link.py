#!/usr/bin/env python3
"""Small static linker for the riscv32 object files clang makes.

Homebrew's LLVM has no ld.lld, so this does the part of its job this project needs:
place sections, resolve symbols, patch relocations, write memory images.
Code goes to instruction memory at 0x00000000. Constants, data and bss go to data
memory at 0x10000000, because loads cannot reach instruction memory.

    link.py -o outdir start.o main.o ...

Compile with -mno-relax. Unknown relocations are an error.
"""
import argparse
import os
import struct
import sys

IMEM_BASE, DMEM_BASE = 0x00000000, 0x10000000
WORDS = 4096

SHT_SYMTAB, SHT_RELA, SHT_NOBITS = 2, 4, 8
SHF_ALLOC, SHF_EXEC = 2, 4
SHN_UNDEF, SHN_ABS, SHN_COMMON = 0, 0xFFF1, 0xFFF2

R_32, R_BRANCH, R_JAL, R_CALL, R_CALL_PLT = 1, 16, 17, 18, 19
R_PCREL_HI20, R_PCREL_LO12_I, R_PCREL_LO12_S = 23, 24, 25
R_HI20, R_LO12_I, R_LO12_S, R_RELAX = 26, 27, 28, 51


class LinkError(Exception):
    pass


class Section:
    def __init__(self, obj, index, name, kind, flags, size, align, data):
        self.obj, self.index, self.name, self.kind = obj, index, name, kind
        self.flags, self.size, self.align, self.data = flags, size, max(align, 1), data
        self.addr = None


class Symbol:
    def __init__(self, name, value, size, info, shndx):
        self.name, self.value, self.size, self.shndx = name, value, size, shndx
        self.bind, self.type = info >> 4, info & 15


class Obj:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            raw = f.read()
        if raw[:6] != b"\x7fELF\x01\x01":
            raise LinkError(f"{path}: not a 32-bit little-endian ELF file")
        e_type, machine = struct.unpack_from("<HH", raw, 16)
        if e_type != 1 or machine != 243:
            raise LinkError(f"{path}: not a RISC-V object file")
        shoff, = struct.unpack_from("<I", raw, 32)
        shentsize, shnum, shstrndx = struct.unpack_from("<HHH", raw, 46)
        heads = [struct.unpack_from("<10I", raw, shoff + i * shentsize) for i in range(shnum)]

        def text(table, off):
            start = heads[table][4] + off
            return raw[start:raw.index(b"\0", start)].decode()

        self.sections, self.symbols, self.relocs = [], [], []
        for i, (name, kind, flags, _, off, size, link, info, align, _) in enumerate(heads):
            data = b"" if kind == SHT_NOBITS else raw[off:off + size]
            self.sections.append(Section(self, i, text(shstrndx, name), kind, flags, size, align, data))
            if kind == SHT_SYMTAB:
                for p in range(off, off + size, 16):
                    n, value, sz, inf, _, shndx = struct.unpack_from("<IIIBBH", raw, p)
                    self.symbols.append(Symbol(text(link, n), value, sz, inf, shndx))
            elif kind == SHT_RELA:
                for p in range(off, off + size, 12):
                    where, inf, addend = struct.unpack_from("<IIi", raw, p)
                    self.relocs.append((info, where, inf >> 8, inf & 0xFF, addend))


def align_up(x, a):
    return (x + a - 1) & ~(a - 1)


def check(value, bits, what):
    if not -(1 << (bits - 1)) <= value < 1 << (bits - 1):
        raise LinkError(f"{what}: offset {value} does not fit in {bits} bits")
    if value & 1 and bits in (13, 21):
        raise LinkError(f"{what}: odd branch offset")


def hi20(v):
    # the low part is sign extended by the CPU, so round to compensate
    return (v + 0x800) & 0xFFFFF000


def put_i(ins, v):
    return ins & 0x000FFFFF | (v & 0xFFF) << 20


def put_s(ins, v):
    return ins & 0x01FFF07F | (v >> 5 & 0x7F) << 25 | (v & 0x1F) << 7


def put_b(ins, v):
    return (ins & 0x01FFF07F | (v >> 12 & 1) << 31 | (v >> 5 & 0x3F) << 25
            | (v >> 1 & 0xF) << 8 | (v >> 11 & 1) << 7)


def put_j(ins, v):
    return (ins & 0xFFF | (v >> 20 & 1) << 31 | (v >> 1 & 0x3FF) << 21
            | (v >> 11 & 1) << 20 | (v >> 12 & 0xFF) << 12)


def link(paths):
    objs = [Obj(p) for p in paths]
    alloc = [s for o in objs for s in o.sections if s.flags & SHF_ALLOC]
    code = [s for s in alloc if s.flags & SHF_EXEC]
    data = [s for s in alloc if not s.flags & SHF_EXEC and s.kind != SHT_NOBITS]
    bss = [s for s in alloc if not s.flags & SHF_EXEC and s.kind == SHT_NOBITS]
    # the first object holds _start, and execution begins at address 0
    code.sort(key=lambda s: (s.obj is not objs[0], ".text.start" != s.name))

    def place(sections, addr):
        for s in sections:
            addr = align_up(addr, s.align)
            s.addr = addr
            addr += s.size
        return addr

    code_end = place(code, IMEM_BASE)
    data_end = place(data, DMEM_BASE)
    bss_start = align_up(data_end, 4)
    bss_end = align_up(place(bss, bss_start), 4)
    if code_end - IMEM_BASE > WORDS * 4 or bss_end - DMEM_BASE > WORDS * 4:
        raise LinkError("program does not fit in memory")

    names = {"__bss_start": bss_start, "__bss_end": bss_end,
             "__stack_top": DMEM_BASE + WORDS * 4}
    weak = set()

    def sym_addr(obj, sym):
        if sym.shndx == SHN_ABS:
            return sym.value
        base = obj.sections[sym.shndx].addr
        if base is None:
            raise LinkError(f"{obj.path}: symbol {sym.name} is in a section that is not loaded")
        return base + sym.value

    for o in objs:
        for s in o.symbols:
            if s.bind == 0 or s.shndx == SHN_UNDEF:
                continue
            if s.shndx == SHN_COMMON:
                raise LinkError(f"{o.path}: common symbol {s.name}, compile with -fno-common")
            if s.name in names and s.name not in weak:
                if s.bind == 2:
                    continue
                raise LinkError(f"{o.path}: {s.name} is defined twice")
            names[s.name] = sym_addr(o, s)
            weak.discard(s.name)
            if s.bind == 2:
                weak.add(s.name)

    def value(obj, index):
        s = obj.symbols[index]
        if s.shndx != SHN_UNDEF:
            return names[s.name] if s.bind else sym_addr(obj, s)
        if s.name in names:
            return names[s.name]
        raise LinkError(f"{obj.path}: undefined symbol {s.name}")

    imem, dmem = bytearray(WORDS * 4), bytearray(WORDS * 4)
    for s in code:
        imem[s.addr - IMEM_BASE:s.addr - IMEM_BASE + s.size] = s.data
    for s in data:
        dmem[s.addr - DMEM_BASE:s.addr - DMEM_BASE + s.size] = s.data

    for o in objs:
        pcrel_hi = {}
        relocs = [r for r in o.relocs if o.sections[r[0]].addr is not None]
        for sec, where, sym, kind, addend in relocs:
            if kind == R_PCREL_HI20:
                at = o.sections[sec].addr + where
                pcrel_hi[at] = value(o, sym) + addend - at
        for sec, where, sym, kind, addend in relocs:
            if kind == R_RELAX:
                continue
            section = o.sections[sec]
            at = section.addr + where
            mem, off = (imem, at - IMEM_BASE) if section.flags & SHF_EXEC else (dmem, at - DMEM_BASE)
            what = f"{o.path}: {section.name}+{where:#x} to {o.symbols[sym].name}"
            target = value(o, sym) + addend
            word, = struct.unpack_from("<I", mem, off)
            rel = target - at
            if kind == R_32:
                word = target & 0xFFFFFFFF
            elif kind == R_BRANCH:
                check(rel, 13, what)
                word = put_b(word, rel)
            elif kind == R_JAL:
                check(rel, 21, what)
                word = put_j(word, rel)
            elif kind in (R_CALL, R_CALL_PLT):
                word = word & 0xFFF | hi20(rel)
                low, = struct.unpack_from("<I", mem, off + 4)
                struct.pack_into("<I", mem, off + 4, put_i(low, rel))
            elif kind == R_PCREL_HI20:
                word = word & 0xFFF | hi20(rel)
            elif kind in (R_PCREL_LO12_I, R_PCREL_LO12_S):
                # the symbol names the auipc, not the final target
                if target not in pcrel_hi:
                    raise LinkError(f"{what}: no matching high part")
                word = (put_i if kind == R_PCREL_LO12_I else put_s)(word, pcrel_hi[target])
            elif kind == R_HI20:
                word = word & 0xFFF | hi20(target)
            elif kind == R_LO12_I:
                word = put_i(word, target)
            elif kind == R_LO12_S:
                word = put_s(word, target)
            else:
                raise LinkError(f"{what}: relocation type {kind} is not supported")
            struct.pack_into("<I", mem, off, word & 0xFFFFFFFF)

    symbols = dict(names)
    for o in objs:
        for s in o.symbols:
            if s.type == 2 and s.shndx not in (SHN_UNDEF, SHN_ABS):
                symbols.setdefault(s.name, sym_addr(o, s))
    return imem, dmem, symbols, code_end - IMEM_BASE, bss_end - DMEM_BASE


def write_images(outdir, imem, dmem, symbols):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "imem.hex"), "w") as f:
        f.writelines(f"{w:08x}\n" for w, in struct.iter_unpack("<I", imem))
    for lane in range(4):
        with open(os.path.join(outdir, f"dmem{lane}.hex"), "w") as f:
            f.writelines(f"{b:02x}\n" for b in dmem[lane::4])
    with open(os.path.join(outdir, "symbols.txt"), "w") as f:
        f.writelines(f"{a:08x} {n}\n" for n, a in sorted(symbols.items(), key=lambda x: (x[1], x[0])))


def main():
    ap = argparse.ArgumentParser(description="link riscv32 objects into memory images")
    ap.add_argument("-o", dest="outdir", required=True)
    ap.add_argument("objects", nargs="+")
    args = ap.parse_args()
    try:
        imem, dmem, symbols, code, data = link(args.objects)
    except LinkError as e:
        sys.exit(f"link error: {e}")
    write_images(args.outdir, imem, dmem, symbols)
    print(f"{args.outdir}: {code} bytes of code, {data} bytes of data")


if __name__ == "__main__":
    main()
