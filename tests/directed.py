"""Directed tests. Every expected value below is written out, not computed, so these check
the CPU and the instruction set simulator against a third source."""

# op, first operand, second operand (register or immediate), expected result
REG = [
    ("add", 0x00000001, 0x00000002, 0x00000003),
    ("add", 0xFFFFFFFF, 0x00000001, 0x00000000),
    ("add", 0x7FFFFFFF, 0x00000001, 0x80000000),
    ("sub", 0x00000005, 0x00000007, 0xFFFFFFFE),
    ("sub", 0x80000000, 0x00000001, 0x7FFFFFFF),
    ("sll", 0x00000001, 0x0000001F, 0x80000000),
    ("sll", 0x12345678, 0x00000024, 0x23456780),   # only the low 5 bits count, 0x24 shifts by 4
    ("slt", 0xFFFFFFFF, 0x00000001, 0x00000001),
    ("slt", 0x7FFFFFFF, 0x80000000, 0x00000000),
    ("slt", 0x00000003, 0x00000003, 0x00000000),
    ("sltu", 0xFFFFFFFF, 0x00000001, 0x00000000),
    ("sltu", 0x7FFFFFFF, 0x80000000, 0x00000001),
    ("xor", 0xFF00FF00, 0x0F0F0F0F, 0xF00FF00F),
    ("srl", 0x80000000, 0x00000004, 0x08000000),
    ("srl", 0x80000000, 0x0000003F, 0x00000001),
    ("sra", 0x80000000, 0x00000004, 0xF8000000),
    ("sra", 0x7FFFFFFF, 0x0000001E, 0x00000001),
    ("or", 0xF0F00000, 0x00000F0F, 0xF0F00F0F),
    ("and", 0xFF00FF00, 0x0FF00FF0, 0x0F000F00),
]
IMM = [
    ("addi", 0x00000000, -2048, 0xFFFFF800),
    ("addi", 0x00000001, 2047, 0x00000800),
    ("slti", 0xFFFFFFFE, -1, 0x00000001),
    ("slti", 0x00000000, -1, 0x00000000),
    ("sltiu", 0x00000005, -1, 0x00000001),          # -1 is sign extended, then unsigned
    ("sltiu", 0xFFFFFFFF, 1, 0x00000000),
    ("xori", 0x12345678, -1, 0xEDCBA987),
    ("ori", 0x00000F00, 0x0F0, 0x00000FF0),
    ("andi", 0xFFFFFFFF, -16, 0xFFFFFFF0),
    ("slli", 0x00000003, 30, 0xC0000000),
    ("srli", 0xC0000000, 30, 0x00000003),
    ("srai", 0xC0000000, 30, 0xFFFFFFFF),
    ("srai", 0x40000000, 30, 0x00000001),
]
MUL = [
    ("mul", 0x00000007, 0xFFFFFFFD, 0xFFFFFFEB),    # 7 * -3 = -21
    ("mul", 0x00010000, 0x00010000, 0x00000000),
    ("mulh", 0x80000000, 0x80000000, 0x40000000),
    ("mulh", 0xFFFFFFFF, 0x00000001, 0xFFFFFFFF),
    ("mulhu", 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFE),
    ("mulhu", 0x00010000, 0x00010000, 0x00000001),
    ("mulhsu", 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF),
    ("mulhsu", 0x7FFFFFFF, 0xFFFFFFFF, 0x7FFFFFFE),
]
# op, operands, taken
BRANCH = [
    ("beq", 5, 5, True), ("beq", 5, 6, False),
    ("bne", 5, 6, True), ("bne", 5, 5, False),
    ("blt", 0xFFFFFFFF, 0, True), ("blt", 0, 0xFFFFFFFF, False), ("blt", 4, 4, False),
    ("bge", 0, 0xFFFFFFFF, True), ("bge", 4, 4, True), ("bge", 0xFFFFFFFF, 0, False),
    ("bltu", 0, 0xFFFFFFFF, True), ("bltu", 0xFFFFFFFF, 0, False), ("bltu", 4, 4, False),
    ("bgeu", 0xFFFFFFFF, 0, True), ("bgeu", 4, 4, True), ("bgeu", 0, 0xFFFFFFFF, False),
]
# op, byte offset, expected value read from the bytes 80 7f 01 fe (lowest address first)
LOAD = [
    ("lb", 0, 0xFFFFFF80), ("lb", 1, 0x0000007F), ("lb", 2, 0x00000001), ("lb", 3, 0xFFFFFFFE),
    ("lbu", 0, 0x00000080), ("lbu", 1, 0x0000007F), ("lbu", 2, 0x00000001), ("lbu", 3, 0x000000FE),
    ("lh", 0, 0x00007F80), ("lh", 2, 0xFFFFFE01), ("lhu", 0, 0x00007F80), ("lhu", 2, 0x0000FE01),
    ("lw", 0, 0xFE017F80),
]
# op, byte offset, word afterwards when a5a5c3d4 is stored over 11223344
STORE = [
    ("sb", 0, 0x112233D4), ("sb", 1, 0x1122D444), ("sb", 2, 0x11D43344), ("sb", 3, 0xD4223344),
    ("sh", 0, 0x1122C3D4), ("sh", 2, 0xC3D43344), ("sw", 0, 0xA5A5C3D4),
]


def program(mul):
    out = ["    .globl _start", "_start:"]
    n = 0

    def check(body, reg, expected):
        nonlocal n
        n += 1
        out.extend("    " + b for b in body)
        out.extend([f"    li x30, {expected:#x}", f"    li a0, {n}", f"    bne {reg}, x30, fail"])

    for op, a, b, want in REG + (MUL if mul else []):
        # straight after the second operand is loaded, then two instructions later
        check([f"li x5, {a:#x}", f"li x6, {b:#x}", f"{op} x7, x5, x6"], "x7", want)
        check([f"li x6, {b:#x}", f"li x5, {a:#x}", "nop", "nop", f"{op} x5, x5, x6"], "x5", want)
        check([f"li x5, {a:#x}", f"li x6, {b:#x}", f"{op} x0, x5, x6"], "x0", 0)
    for op, a, b, want in IMM:
        check([f"li x5, {a:#x}", f"{op} x7, x5, {b}"], "x7", want)
    check(["lui x7, 0xfffff"], "x7", 0xFFFFF000)
    check(["1: auipc x7, 0x12345", "la x8, 1b", "sub x7, x7, x8"], "x7", 0x12345000)
    for op, a, b, taken in BRANCH:
        check([f"li x5, {a:#x}", f"li x6, {b:#x}", "li x7, 0", f"{op} x5, x6, 1f",
               "addi x7, x7, 1", "1: addi x7, x7, 2"], "x7", 2 if taken else 3)
        # same branch pointing backwards
        check([f"li x5, {a:#x}", f"li x6, {b:#x}", "li x7, 0", "j 2f", "1: addi x7, x7, 4", "j 3f",
               f"2: {op} x5, x6, 1b", "addi x7, x7, 1", "3:"], "x7", 4 if taken else 1)
    out.append("    la x9, bytes")
    for op, off, want in LOAD:
        check([f"{op} x7, {off}(x9)"], "x7", want)
    out.append("    la x9, scratch")
    for op, off, want in STORE:
        check(["li x5, 0x11223344", "sw x5, 0(x9)", "li x6, 0xa5a5c3d4",
               f"{op} x6, {off}(x9)", "lw x7, 0(x9)"], "x7", want)
    check(["1: jal x7, 2f", "2: la x8, 1b", "sub x7, x7, x8"], "x7", 4)
    check(["la x8, 2f + 1", "1: jalr x7, 0(x8)", "li x7, 99", "2: la x8, 1b", "sub x7, x7, x8"],
          "x7", 4)   # jalr clears bit 0 of its target
    check(["la x8, 2f", "jalr x8, 0(x8)", "2: la x7, 2b", "sub x7, x7, x8"], "x7", 0)
    check(["li x7, 5", "fence", "addi x7, x7, 1"], "x7", 6)
    check(["li x5, 0x20000000", "li x6, 0x155", "sw x6, 8(x5)", "lw x7, 8(x5)"], "x7", 0x155)
    check(["li x6, 0xabcdef", "sw x6, 12(x5)", "lw x7, 12(x5)"], "x7", 0xABCDEF)
    check(["lw x7, 16(x5)"], "x7", 0x2A5)     # switch setting wired into the testbench
    # a 3 us wait at the simulated 4 MHz clock has to take 8 to 40 cycles
    check(["li x6, 3", "lw x10, 24(x5)", "sw x6, 20(x5)", "1: lw x7, 20(x5)", "bnez x7, 1b",
           "lw x11, 24(x5)", "sub x7, x11, x10", "sltiu x8, x7, 8", "sltiu x7, x7, 40",
           "sub x7, x7, x8"], "x7", 1)
    out += ["    ebreak", "fail:", "    ecall", "    .data", "    .balign 4",
            "bytes: .byte 0x80, 0x7f, 0x01, 0xfe", "scratch: .word 0"]
    return "\n".join(out) + "\n", n


EBREAK, ECALL, ILLEGAL, DATA_ALIGN, JUMP_ALIGN, ACCESS = 1, 2, 3, 4, 5, 6

# name, body, expected reason to stop
STOPS = [
    ("ecall", "ecall", ECALL),
    ("ebreak", "ebreak", EBREAK),
    ("csr read", ".word 0xc0002573", ILLEGAL),
    ("mret", ".word 0x30200073", ILLEGAL),
    ("fence.i", ".word 0x0000100f", ILLEGAL),
    ("divide", ".word 0x0262c3b3", ILLEGAL),
    ("all zeros", ".word 0", ILLEGAL),
    ("all ones", ".word 0xffffffff", ILLEGAL),
    ("16-bit instruction", ".word 0x00010001", ILLEGAL),
    ("slli with bit 30", ".word 0x40129293", ILLEGAL),
    ("slli by 32", ".word 0x02029293", ILLEGAL),
    ("srli with bit 28", ".word 0x1012d293", ILLEGAL),
    ("xor with bit 30", ".word 0x4062c3b3", ILLEGAL),
    ("load size 3", ".word 0x0002b283", ILLEGAL),
    ("store size 3", ".word 0x0062b023", ILLEGAL),
    ("branch type 2", ".word 0x0062a463", ILLEGAL),
    ("jalr type 1", ".word 0x00029067", ILLEGAL),
    ("lh at odd address", "lh x7, 1(x9)", DATA_ALIGN),
    ("lw at address 2", "lw x7, 2(x9)", DATA_ALIGN),
    ("sh at address 3", "sh x7, 3(x9)", DATA_ALIGN),
    ("sw at address 1", "sw x7, 1(x9)", DATA_ALIGN),
    ("load below data memory", "lw x7, -4(x9)", ACCESS),
    ("load above data memory", "li x8, 0x10004000\n lw x7, 0(x8)", ACCESS),
    ("store into code", "sw x7, 0(x0)", ACCESS),
    ("byte store to a peripheral", "li x8, 0x20000000\n sb x7, 8(x8)", ACCESS),
    ("jal to address ending in 2", ".word 0x0060006f", JUMP_ALIGN),
    ("taken branch to address ending in 2", ".word 0x00000363", JUMP_ALIGN),
    ("jalr to address ending in 2", "la x8, _start\n jalr x7, 2(x8)", JUMP_ALIGN),
    ("jump past the end of code", "li x8, 0x4000\n jr x8", ILLEGAL),
    ("branch not taken to address ending in 2", ".word 0x00001363\n ebreak", EBREAK),
]


def stop_program(body):
    # the store and register writes after the stop must not happen
    return f"""    .globl _start
_start:
    li x9, 0x10000000
    li x7, 0x1234
    lw x5, 0(x9)
    {body}
    sw x9, 0(x9)
    addi x7, x7, 1
    sw x7, 4(x9)
    ebreak
    .data
    .word 0x55555555, 0x66666666
"""
