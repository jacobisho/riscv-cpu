// Runs a program on the RTL and on the instruction set simulator together.
// Every finished instruction is compared, and the whole data memory at the end.
//   Vsoc IMAGE_DIR [-c COVERAGE_FILE] [-m MAX_CYCLES] [-e EXPECTED_CAUSE] [-q]
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <memory>
#include <string>
#include <unistd.h>

#include "Vsoc.h"
#include "Vsoc___024root.h"
#include "iss.h"

#define CORE(name) (top->rootp->soc__DOT__cpu__DOT__##name)
#define SOC(name) (top->rootp->soc__DOT__##name)

static std::map<std::string, uint64_t> coverage;

static std::vector<uint32_t> read_hex(const std::string &path) {
    std::ifstream f(path);
    std::vector<uint32_t> v;
    std::string s;
    while (f >> s) v.push_back(uint32_t(std::stoul(s, nullptr, 16)));
    if (v.size() != Iss::MEM_BYTES / 4) {
        fprintf(stderr, "%s: expected %u entries, got %zu\n", path.c_str(), Iss::MEM_BYTES / 4, v.size());
        exit(2);
    }
    return v;
}

static const char *name_of(uint32_t w) {
    static const char *branch[] = {"beq", "bne", "?", "?", "blt", "bge", "bltu", "bgeu"};
    static const char *load[] = {"lb", "lh", "lw", "?", "lbu", "lhu", "?", "?"};
    static const char *store[] = {"sb", "sh", "sw", "?", "?", "?", "?", "?"};
    static const char *imm[] = {"addi", "slli", "slti", "sltiu", "xori", "srli", "ori", "andi"};
    static const char *reg[] = {"add", "sll", "slt", "sltu", "xor", "srl", "or", "and"};
    static const char *mul[] = {"mul", "mulh", "mulhsu", "mulhu", "?", "?", "?", "?"};
    const uint32_t f3 = w >> 12 & 7, f7 = w >> 25;
    switch (w & 127) {
    case 0x37: return "lui";
    case 0x17: return "auipc";
    case 0x6f: return "jal";
    case 0x67: return "jalr";
    case 0x63: return branch[f3];
    case 0x03: return load[f3];
    case 0x23: return store[f3];
    case 0x13: return f3 == 5 && f7 ? "srai" : imm[f3];
    case 0x33: return f7 == 1 ? mul[f3] : f7 == 32 ? (f3 ? "sra" : "sub") : reg[f3];
    case 0x0f: return "fence";
    case 0x73: return w == 0x73 ? "ecall" : "ebreak";
    }
    return "?";
}

// what kind of instruction is using a forwarded value
static const char *user_of(uint32_t w, int operand) {
    switch (w & 127) {
    case 0x63: return "branch";
    case 0x03: return operand == 1 ? "address" : nullptr;
    case 0x23: return operand == 1 ? "address" : "store_data";
    case 0x67: return operand == 1 ? "jalr" : nullptr;
    case 0x13: return operand == 1 ? "alu" : nullptr;
    case 0x33: return w >> 25 == 1 ? "mul" : "alu";
    }
    return nullptr;
}

static void sample_coverage(Vsoc *top) {
    if (CORE(ex_valid)) {
        const uint32_t w = CORE(ex_instr);
        for (int n = 1; n <= 2; n++) {
            const char *user = user_of(w, n);
            if (!user) continue;
            const bool m = n == 1 ? CORE(fwd1_mem) : CORE(fwd2_mem);
            const bool b = n == 1 ? CORE(fwd1_wb) : CORE(fwd2_wb);
            const std::string p = "forward_rs" + std::to_string(n) + "_";
            if (m) coverage[p + "from_mem_to_" + user]++;
            else if (b) coverage[p + "from_wb_to_" + user]++;
            if (m && b) coverage[p + "both_match_newest_wins"]++;
        }
        if ((w & 127) == 0x63 && CORE(ex_ok)) {
            const std::string b = name_of(w);
            coverage[b + (CORE(ex_taken) ? "_taken" : "_not_taken")]++;
            coverage[std::string("branch_guessed_") + (CORE(ex_pred_taken) ? "taken" : "not_taken") +
                     (CORE(ex_taken) == CORE(ex_pred_taken) ? "_right" : "_wrong")]++;
        }
        if (CORE(ex_redirect)) coverage["redirect_from_ex"]++;
    }
    if (CORE(id_valid)) {
        if (CORE(id_bypass1) && CORE(id_uses_rs1)) coverage["bypass_rs1_wb_to_id"]++;
        if (CORE(id_bypass2) && CORE(id_uses_rs2)) coverage["bypass_rs2_wb_to_id"]++;
        if (CORE(id_redirect)) coverage["redirect_from_id"]++;
    }
    if (CORE(stall)) {
        const std::string p = CORE(ex_is_load) ? "stall_load_" : "stall_mul_";
        if (CORE(stall1)) coverage[p + "rs1"]++;
        if (CORE(stall2)) coverage[p + "rs2"]++;
    }
}

int main(int argc, char **argv) {
    std::string cov_file;
    uint64_t max_cycles = 20000000;
    int expected = EBREAK;
    bool quiet = false;
    int opt;
    while ((opt = getopt(argc, argv, "c:m:e:q")) != -1) {
        if (opt == 'c') cov_file = optarg;
        else if (opt == 'm') max_cycles = strtoull(optarg, nullptr, 0);
        else if (opt == 'e') expected = atoi(optarg);
        else if (opt == 'q') quiet = true;
        else return 2;
    }
    if (optind >= argc) {
        fprintf(stderr, "usage: %s [-q] [-c file] [-m cycles] [-e cause] image_dir\n", argv[0]);
        return 2;
    }
    // the RTL loads imem.hex and dmem0..3.hex from the current directory
    if (chdir(argv[optind])) {
        perror(argv[optind]);
        return 2;
    }

    auto top = std::make_unique<Vsoc>();
    Iss iss(MUL_ON);
    const auto code = read_hex("imem.hex");
    for (size_t i = 0; i < code.size(); i++)
        for (int k = 0; k < 4; k++) iss.code[4 * i + k] = uint8_t(code[i] >> 8 * k);
    for (int k = 0; k < 4; k++) {
        const auto lane = read_hex("dmem" + std::to_string(k) + ".hex");
        for (size_t i = 0; i < lane.size(); i++) iss.data[4 * i + k] = uint8_t(lane[i]);
    }

    const uint32_t switches = 0x2a5;
    uint32_t led = 0, hex = 0, io_from_rtl = 0;
    iss.io_read = [&](uint32_t reg) -> uint32_t {
        switch (reg) {
        case 0x08: return led;
        case 0x0c: return hex;
        case 0x10: return switches;
        // these depend on timing, which the simulator does not know, so copy the RTL
        case 0x04: case 0x14: case 0x18: case 0x1c: case 0x20: case 0x24: return io_from_rtl;
        default: return 0;
        }
    };

    std::string sent, received;
    int uart_wait = -1, uart_bits = 0;
    uint32_t uart_shift = 0;
    uint64_t cycle = 0, retired = 0;
    bool halted = false;

    auto tick = [&] {
        top->clk = 0;
        top->eval();
        top->clk = 1;
        top->eval();
    };
    // listens to the serial pin the way a PC would, sampling mid-bit
    auto listen = [&] {
        if (uart_wait < 0) {
            if (!top->uart_txd) {
                uart_wait = UART_CLKS + UART_CLKS / 2 - 1;
                uart_bits = 0;
                uart_shift = 0;
            }
        } else if (uart_wait-- == 0) {
            if (uart_bits < 8) {
                uart_shift |= uint32_t(top->uart_txd) << uart_bits++;
                uart_wait = UART_CLKS - 1;
            } else {
                if (!top->uart_txd) received += "<bad stop bit>";
                received += char(uart_shift);
            }
        }
    };

    top->sw = switches;
    top->rst = 1;
    for (int i = 0; i < 4; i++) tick();
    top->rst = 0;
    top->clk = 0;
    top->eval();

    while (!halted && cycle < max_cycles) {
        // signals here belong to the current clock cycle, before its closing edge
        sample_coverage(top.get());
        cycle++;
        if (top->rt_valid) {
            retired++;
            io_from_rtl = top->rt_rd_data;
            const Retired r = iss.step();
            uint32_t lanes = 0;
            for (int k = 0; k < 4; k++)
                if (r.be >> k & 1) lanes |= 0xffu << 8 * k;
            bool ok = top->rt_pc == r.pc && int(top->rt_cause) == r.cause &&
                      bool(top->rt_rd_we) == r.rd_we && bool(top->rt_mem_re) == r.load &&
                      bool(top->rt_mem_we) == r.store;
            // a fetch outside memory has no instruction word to compare
            if (r.pc < Iss::MEM_BYTES) ok = ok && top->rt_instr == r.instr;
            if (r.rd_we) ok = ok && top->rt_rd == r.rd && top->rt_rd_data == r.rd_data;
            if (r.load || r.store) ok = ok && top->rt_mem_addr == r.addr;
            if (r.store) ok = ok && top->rt_mem_be == r.be && (top->rt_mem_wdata & lanes) == r.wdata;
            if (!ok) {
                printf("MISMATCH at instruction %llu, cycle %llu (%s)\n"
                       "        pc       instr    rd  value    load store address  bytes data     halt\n"
                       "  rtl   %08x %08x %2d%c %08x %d    %d     %08x %x     %08x %d\n"
                       "  model %08x %08x %2d%c %08x %d    %d     %08x %x     %08x %d\n",
                       (unsigned long long)retired, (unsigned long long)cycle, name_of(r.instr),
                       top->rt_pc, top->rt_instr, top->rt_rd, top->rt_rd_we ? 'w' : '-', top->rt_rd_data,
                       top->rt_mem_re, top->rt_mem_we, top->rt_mem_addr, top->rt_mem_be,
                       top->rt_mem_wdata & lanes, top->rt_cause,
                       r.pc, r.instr, r.rd, r.rd_we ? 'w' : '-', r.rd_data,
                       r.load, r.store, r.addr, r.be, r.wdata, r.cause);
                return 1;
            }
            if (r.cause == NONE || r.cause == EBREAK || r.cause == ECALL)
                coverage[std::string("op_") + name_of(r.instr)]++;
            if (r.load || r.store) coverage["align_" + std::string(name_of(r.instr)) + "_" + std::to_string(r.addr & 3)]++;
            if (r.cause) {
                coverage["halt_" + std::to_string(r.cause)]++;
                halted = true;
                if (r.cause != expected) {
                    printf("stopped with cause %d at pc %08x, expected cause %d, a0=%u\n",
                           r.cause, r.pc, expected, iss.x[10]);
                    return 1;
                }
            }
            if (r.store && r.addr == Iss::IO + 0x00) sent += char(r.wdata);
            if (r.store && r.addr == Iss::IO + 0x08) led = r.wdata & 0x3ff;
            if (r.store && r.addr == Iss::IO + 0x0c) hex = r.wdata & 0xffffff;
        }
        tick();
        listen();
        top->clk = 0;
        top->eval();
    }
    if (!halted) {
        printf("no halt after %llu cycles, pc %08x\n", (unsigned long long)cycle, top->rt_pc);
        return 1;
    }

    // after the halt nothing else may finish or change memory
    for (int i = 0; i < 12 * UART_CLKS; i++) {
        if (top->rt_valid) {
            printf("an instruction finished after the halt\n");
            return 1;
        }
        tick();
        listen();
        top->clk = 0;
        top->eval();
    }
    if (!top->halted || int(top->halt_cause) != expected || top->led != led || top->hex != hex) {
        printf("halt, LED or hex outputs are wrong\n");
        return 1;
    }
    if (sent != received) {
        printf("UART pin carried \"%s\" but the program sent \"%s\"\n", received.c_str(), sent.c_str());
        return 1;
    }
    for (uint32_t i = 0; i < Iss::MEM_BYTES; i++) {
        const uint8_t v = i % 4 == 0 ? SOC(lane0__DOT__mem)[i / 4] : i % 4 == 1 ? SOC(lane1__DOT__mem)[i / 4]
                        : i % 4 == 2 ? SOC(lane2__DOT__mem)[i / 4] : SOC(lane3__DOT__mem)[i / 4];
        if (v != iss.data[i]) {
            printf("data memory differs at %08x: rtl %02x, model %02x\n", Iss::DMEM + i, v, iss.data[i]);
            return 1;
        }
    }
    // every cycle is an instruction, a load stall, a squashed slot or one of 4 to fill the pipeline
    const uint64_t explained = uint64_t(SOC(instret)) + SOC(load_stalls) + SOC(squashed) + 4;
    // a jal that stops on a bad target may already have squashed the slot behind it in ID
    const bool early = expected == JUMP_ALIGN && explained == cycle + 1;
    if (SOC(instret) != retired || SOC(cycles) != cycle || (explained != cycle && !early)) {
        printf("counters do not add up: %llu cycles, counted %u = %u + %u + %u + 4\n", (unsigned long long)cycle,
               SOC(cycles), SOC(instret), SOC(load_stalls), SOC(squashed));
        return 1;
    }

    if (!cov_file.empty()) {
        std::ofstream f(cov_file);
        for (auto &c : coverage) f << c.first << " " << c.second << "\n";
    }
    fputs(received.c_str(), stdout);
    if (!quiet)
        printf("ok: %llu instructions matched in %llu cycles, %u load stalls, %u squashed slots\n",
               (unsigned long long)retired, (unsigned long long)cycle, SOC(load_stalls), SOC(squashed));
    return 0;
}
