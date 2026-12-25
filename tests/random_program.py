"""Makes random programs that always finish and are full of pipeline hazards.

Sources are picked from recently written registers most of the time, so forwarding and
stalls happen constantly. Code that must never run (illegal words, stores, ebreak) sits
right behind taken branches and jumps, so a missing flush shows up as a mismatch.
"""
import random

POOL = [f"x{i}" for i in range(5, 13)]
LOOP, INNER, BASE, PTR = "x28", "x27", "x29", "x30"
RR = ["add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
RI = ["addi", "slti", "sltiu", "xori", "ori", "andi"]
SHIFT = ["slli", "srli", "srai"]
MULS = ["mul", "mulh", "mulhsu", "mulhu"]
BRANCHES = ["beq", "bne", "blt", "bge", "bltu", "bgeu"]
CORNERS = [0, 1, 2, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, 0x55555555, 0xAAAAAAAA, 31, 32]


class Generator:
    def __init__(self, seed, mul):
        self.r = random.Random(seed)
        self.mul = mul
        self.lines, self.recent, self.labels = [], [], 0

    def emit(self, text):
        self.lines.append("    " + text)

    def label(self):
        self.labels += 1
        return f"L{self.labels}"

    def src(self):
        if self.r.random() < 0.05:
            return "x0"
        if self.recent and self.r.random() < 0.7:
            return self.r.choice(self.recent[-3:])
        return self.r.choice(POOL)

    def dst(self):
        rd = "x0" if self.r.random() < 0.05 else self.r.choice(POOL)
        self.recent.append(rd)
        return rd

    def poison(self):
        for _ in range(self.r.randint(1, 3)):
            self.emit(self.r.choice([
                ".word 0", ".word 0xffffffff", "ebreak", "ecall", f"sw {BASE}, 0({BASE})",
                f"lw {self.r.choice(POOL)}, 1({BASE})", f"li {self.r.choice(POOL)}, -1",
                f"add {BASE}, {BASE}, {BASE}", f"jalr {BASE}, 0(x0)", "j _start"]))

    def alu(self):
        r, kind = self.r, self.r.random()
        if kind < 0.5:
            a, b = self.src(), self.src()
            self.emit(f"{r.choice(RR + (MULS * 2 if self.mul else []))} {self.dst()}, {a}, {b}")
        elif kind < 0.75:
            a = self.src()
            self.emit(f"{r.choice(RI)} {self.dst()}, {a}, {r.randint(-2048, 2047)}")
        elif kind < 0.9:
            a = self.src()
            self.emit(f"{r.choice(SHIFT)} {self.dst()}, {a}, {r.randint(0, 31)}")
        else:
            self.emit(f"{r.choice(['lui', 'auipc'])} {self.dst()}, {r.randint(0, 0xFFFFF)}")

    def memory(self):
        r, kind = self.r, self.r.random()
        size = r.choice([1, 2, 4])
        base, lo, hi = BASE, -2048, 2000
        if kind < 0.3:      # address worked out just before it is used
            self.emit(f"andi {PTR}, {self.src()}, 0x3fc")
            self.emit(f"add {PTR}, {PTR}, {BASE}")
            base, lo, hi = PTR, -1024, 900
        elif kind < 0.45:   # address loaded from memory just before it is used
            self.emit(f"lw {PTR}, 2044({BASE})")
            base = PTR
        off = r.randrange(lo // size, hi // size) * size
        if r.random() < 0.55:
            op = {1: r.choice(["lb", "lbu"]), 2: r.choice(["lh", "lhu"]), 4: "lw"}[size]
            self.emit(f"{op} {self.dst()}, {off}({base})")
        else:
            self.emit(f"{ {1: 'sb', 2: 'sh', 4: 'sw'}[size]} {self.src()}, {off}({base})")

    def peripheral(self):
        r = self.r
        self.emit(f"li {PTR}, 0x20000000")
        if r.random() < 0.5:
            self.emit(f"sw {self.src()}, {r.choice([8, 12])}({PTR})")
        self.emit(f"lw {self.dst()}, {r.choice([4, 8, 12, 16, 20, 24, 28, 32, 36, 40])}({PTR})")

    def skip_forward(self, depth):
        target = self.label()
        a = self.src()
        b = a if self.r.random() < 0.3 else self.src()
        self.emit(f"{self.r.choice(BRANCHES)} {a}, {b}, {target}")
        for _ in range(self.r.randint(1, 4)):
            self.step(depth + 1)
        self.lines.append(f"{target}:")

    def jump(self):
        r, target = self.r, self.label()
        kind = r.random()
        if kind < 0.35:
            self.emit(f"jal {self.dst()}, {target}")
        elif kind < 0.55:
            self.emit(f"beq x0, x0, {target}")
        else:
            self.emit(f"la {PTR}, {target}")
            if kind < 0.75:   # through memory, so jalr waits for a load
                self.emit(f"sw {PTR}, 2040({BASE})")
                self.emit(f"lw {PTR}, 2040({BASE})")
            self.emit(f"jalr {self.dst()}, 0({PTR})")
        self.poison()
        self.lines.append(f"{target}:")

    def step(self, depth=0):
        kind = self.r.random()
        if kind < 0.5:
            self.alu()
        elif kind < 0.78:
            self.memory()
        elif kind < 0.9 and depth < 2:
            self.skip_forward(depth)
        elif kind < 0.97:
            self.jump()
        elif kind < 0.98:
            self.emit("fence")
        else:
            self.peripheral()

    def loop(self, counter, count, body):
        top, out = self.label(), self.label()
        self.emit(f"li {counter}, {count}")
        self.lines.append(f"{top}:")
        body()
        self.emit(f"addi {counter}, {counter}, -1")
        if self.r.random() < 0.6:
            self.emit(f"bnez {counter}, {top}")
        else:
            self.emit(f"beqz {counter}, {out}")
            self.emit(f"j {top}")
        self.lines.append(f"{out}:")

    def program(self):
        r = self.r
        self.lines = ["    .globl _start", "_start:"]
        self.emit(f"la {BASE}, middle")
        self.emit(f"sw {BASE}, 2044({BASE})")
        for reg in POOL:
            self.emit(f"li {reg}, {r.choice(CORNERS) if r.random() < 0.5 else r.getrandbits(32):#x}")

        def block(n):
            for _ in range(n):
                self.step()

        for _ in range(4):
            def body():
                block(r.randint(8, 16))
                if r.random() < 0.7:
                    self.loop(INNER, r.randint(1, 5), lambda: block(r.randint(3, 8)))
                block(r.randint(4, 10))
            self.loop(LOOP, r.randint(5, 20), body)
        self.emit("ebreak")
        self.lines += ["    .data", "    .balign 4"]
        self.lines += [f"    .word {r.getrandbits(32):#x}" for _ in range(512)]
        self.lines.append("middle:")
        self.lines += [f"    .word {r.getrandbits(32):#x}" for _ in range(512)]
        return "\n".join(self.lines) + "\n"


def make(seed, mul):
    return Generator(seed, mul).program()
