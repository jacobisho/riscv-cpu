# Five-stage RISC-V processor

A 32-bit RISC-V CPU in plain Verilog-2005 for the DE10-Standard FPGA board, with its own test
setup. It runs C programs built with clang. It has only been simulated so far. It has not been
compiled in Quartus or run on the board.

## What it does

- Runs all 40 instructions of RV32I, the base 32-bit integer instruction set. It can also be built
  with the four multiply instructions (Zmmul).
- Five pipeline stages: fetch, decode, execute, memory, write back.
- Results are forwarded to later instructions that need them. The only data hazard that costs time is
  using a loaded value or a product in the very next instruction, which costs one cycle.
- Branches are resolved in the execute stage. A wrong guess costs two cycles.
- 16 KB of instruction memory and 16 KB of data memory with byte writes, both in block RAM.
- Peripherals at fixed addresses: UART transmitter, microsecond timer, switches, LEDs, hex digits, and
  counters for cycles, instructions, load stalls and squashed slots.

`rtl/core.v` is the pipeline, `rtl/soc.v` has the memory map, and `rtl/de10_top.v` is the board wrapper.

## How it is tested

`sim/iss.h` is a separate C++ model that runs one instruction at a time with no pipeline. The testbench
runs it beside the Verilog and compares every finished instruction: address, register write, memory
write, and the reason for stopping. At the end it compares all of data memory and checks that
cycles = instructions + stalls + squashed slots + 4.

- Directed tests with written-out expected values for every instruction, and 30 ways of stopping.
- Random programs full of hazards, with illegal code placed behind taken branches so that a missing
  flush gets noticed.
- 114 coverage goals: every instruction, each forwarding path into each kind of user, each stall, and
  every branch both taken and not taken.
- Four C programs whose results must match the same code run on a normal computer.
- A board test that decodes the serial pin at 115200 baud and reads the LEDs and digits.

A longer run of 400 random programs compared 1,113,673 instructions with no mismatch.

`tests/mutate.py` puts 21 bugs into copies of the Verilog, one at a time. The tests catch all 21.

## Results

All of these are simulated cycle counts, read from the CPU's own counters by the program.

| Program | Instructions | CPI, no guess | CPI, backward taken | CPI, 2-bit counters |
|---|---|---|---|---|
| sort, 256 numbers | 30,421 | 1.273 | 1.305 | 1.228 |
| CRC-32, 1 KB | 19,475 | 1.263 | 1.158 | 1.158 |
| word count | 30,860 | 1.188 | 1.279 | 1.149 |
| 16x16 matrix multiply | 630,375 | 1.278 | 1.165 | 1.165 |

CPI is cycles per instruction. Guessing "backward branches are taken" made two of the four programs
slower, because clang puts some rarely taken exits behind the loop. A table of 64 two-bit counters
was the best or tied, within a few cycles, on all four.

![Where the cycles go](results/cycles.png)

With multiply instructions the matrix program drops from 734,500 cycles to 23,843, about 31 times fewer. The
slow version uses a simple shift and add routine, so a better software multiply would narrow the gap.

Yosys estimate for the board design with everything on: 2,040 lookup tables, 884 flip-flops, 34 M10K
memory blocks and 4 multipliers. This is an estimate, not a Quartus result, and says nothing about
clock speed.

## Running it

Needs Verilator, Icarus Verilog, Python 3 and an LLVM clang with the riscv32 target. Set `LLVM` if clang is not in
`/opt/homebrew/opt/llvm/bin`.

```
./run_tests.sh                               # everything, over a minute
python3 tests/mutate.py                      # broken versions, several minutes
python3 tools/bench.py                       # the table and plot (needs matplotlib)
tools/synth.sh                               # Yosys estimate
python3 tools/build.py -o build/demo sw/demo.c
```

Homebrew's LLVM has no linker for RISC-V, so `tools/link.py` places the sections, fixes up the addresses
and writes the memory images. The Quartus project is `quartus/riscv.qpf`.

## Limits

- No control registers, traps or interrupts. `ecall`, `ebreak`, illegal instructions and bad addresses
  stop the CPU and set a reason code.
- No divide, compressed instructions or caches. Loads cannot read instruction memory.
- The official RISC-V compliance tests were not run.
- I wrote both the CPU and the model it is compared with, so a misreading of the spec could be in both.
- The reset button does not reload data memory. A program that changes its initialized variables needs
  the FPGA to be programmed again.
- `UART_TX` has no pin assigned yet.
