#!/usr/bin/env python3
"""Breaks the RTL on purpose, one bug at a time, and checks that the tests notice.
Takes a few minutes. Works on copies in build/mutants, never on rtl/."""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# description, file, text to find (must appear once), replacement
BUGS = [
    ("no forwarding from MEM to operand 1", "core.v", "wire fwd1_mem = mem_rd_we &&", "wire fwd1_mem = 1'b0 &&"),
    ("no forwarding from WB to operand 2", "core.v", "wire fwd2_wb = wb_rd_we &&", "wire fwd2_wb = 1'b0 &&"),
    ("WB beats MEM when both match", "core.v",
     "fwd1_mem ? mem_result : fwd1_wb ? wb_data : ex_a", "fwd1_wb ? wb_data : fwd1_mem ? mem_result : ex_a"),
    ("no bypass around the register file", "core.v", "wire id_bypass2 = wb_rd_we &&", "wire id_bypass2 = 1'b0 &&"),
    ("no stall for operand 2", "core.v", "wire stall2 = id_uses_rs2 &&", "wire stall2 = 1'b0 &&"),
    ("no stall after multiply", "core.v", "(ex_is_load || ex_is_mul)", "(ex_is_load)"),
    ("forwarding from x0", "core.v", "id_writes_rd && id_instr[11:7] != 5'd0", "id_writes_rd"),
    ("ID not flushed on a wrong guess", "core.v",
     "ex_valid <= id_valid && !stall && !ex_redirect &&", "ex_valid <= id_valid && !stall &&"),
    ("fetch not flushed on a taken jump", "core.v",
     "if (rst || stopped || ex_halt || ex_redirect || id_redirect)", "if (rst || stopped || ex_halt || ex_redirect)"),
    ("bltu compares as signed", "core.v", "wire ltu = ex_op1 < ex_op2;", "wire ltu = $signed(ex_op1) < $signed(ex_op2);"),
    ("jalr keeps bit 0", "core.v", "{ex_addr[31:1], 1'b0}", "ex_addr"),
    ("lhu sign extends", "core.v", "load_data = {16'd0, shifted[15:0]}", "load_data = {{16{shifted[15]}}, shifted[15:0]}"),
    ("faulting load still writes its register", "core.v", "mem_rd_we <= ex_valid && ex_rd_we && ex_ok &&", "mem_rd_we <= ex_valid && ex_rd_we &&"),
    ("mulhsu treats both as signed", "core.v", "ex_op2[31] && !ex_instr[13]", "ex_op2[31] && ex_instr[13:12] != 2'd3"),
    ("sra shifts in zeros", "alu.v", "sa >>> b[4:0]", "sa >> b[4:0]"),
    ("addi treats bit 30 as subtract", "decoder.v", "alu_alt = f3 == 3'd5 && instr[30]", "alu_alt = instr[30]"),
    ("jal offset bit 11 dropped", "decoder.v", "instr[19:12], instr[20], instr[30:21]", "instr[19:12], 1'b0, instr[30:21]"),
    ("branch counters count the wrong way", "core.v", "assign id_guess = count[id_pc[7:2]][1];", "assign id_guess = !count[id_pc[7:2]][1];"),
    ("byte lane 2 always written", "soc.v", ".we(lane_we[2])", ".we(dmem_valid && dmem_we && sel_ram)"),
    ("UART sends 9 bits", "uart_tx.v", "bits_left <= 4'd10;", "bits_left <= 4'd9;"),
    ("squashed slots counted once", "soc.v", "squashed + {30'd0, ev_squashed}", "squashed + {31'd0, |ev_squashed}"),
]


def main():
    caught = 0
    only = sys.argv[1] if len(sys.argv) > 1 else ""   # part of a description, to run a few
    chosen = [b for b in BUGS if only in b[0]]
    for i, (what, name, old, new) in enumerate(chosen):
        rtl = os.path.join(ROOT, "build", "mutants", f"rtl{i}")
        shutil.rmtree(rtl, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "rtl"), rtl)
        path = os.path.join(rtl, name)
        with open(path) as f:
            text = f.read()
        if text.count(old) != 1:
            sys.exit(f"'{old}' should appear once in {name}, found {text.count(old)}")
        with open(path, "w") as f:
            f.write(text.replace(old, new))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "run.py"), "--only", "2,1",
                            "--random", "10", "--rtl", rtl,
                            "--work", os.path.join(ROOT, "build", "mutants", f"work{i}")],
                           capture_output=True, text=True)
        if r.returncode == 0:   # not seen in lockstep, so try the board test
            r = subprocess.run([os.path.join(ROOT, "sim", "run_board.sh"), rtl], capture_output=True, text=True)
            r.stderr += r.stdout
        found = r.returncode != 0 and "FAILED" in r.stderr
        if r.returncode != 0 and not found:
            sys.exit(f"{what}: did not run\n{r.stderr}")
        caught += found
        first = r.stderr.split("FAILED ", 1)[1].splitlines()[0] if found else ""
        shutil.rmtree(os.path.join(ROOT, "build", "mutants"))
        print(f"{'caught' if found else 'MISSED'}  {what}   {first}", flush=True)
    print(f"{caught} of {len(chosen)} bugs caught")
    sys.exit(caught != len(chosen))


if __name__ == "__main__":
    main()
