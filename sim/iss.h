// Instruction set simulator: runs one instruction at a time with no pipeline at all.
// Written from the RISC-V unprivileged spec and does not share code with the RTL.
#pragma once
#include <cstdint>
#include <functional>
#include <vector>

struct Retired {
    uint32_t pc = 0, instr = 0;
    bool rd_we = false;
    uint32_t rd = 0, rd_data = 0;
    bool load = false, store = false;
    uint32_t addr = 0, be = 0, wdata = 0;
    int cause = 0;
};

enum Halt { NONE, EBREAK, ECALL, ILLEGAL, DATA_ALIGN, JUMP_ALIGN, ACCESS };

class Iss {
public:
    static constexpr uint32_t MEM_BYTES = 16384, DMEM = 0x10000000, IO = 0x20000000;

    uint32_t x[32] = {};
    uint32_t pc = 0;
    std::vector<uint8_t> code, data;
    bool has_mul;
    // value of a peripheral register, which can depend on time
    std::function<uint32_t(uint32_t)> io_read;

    explicit Iss(bool mul) : code(MEM_BYTES), data(MEM_BYTES), has_mul(mul) {}

    Retired step() {
        Retired r;
        r.pc = pc;
        if (pc >= MEM_BYTES) {
            r.cause = ILLEGAL;
            return r;
        }
        const uint32_t w = code[pc] | code[pc + 1] << 8 | code[pc + 2] << 16 | uint32_t(code[pc + 3]) << 24;
        r.instr = w;
        const uint32_t rd = w >> 7 & 31, f3 = w >> 12 & 7, f7 = w >> 25;
        const uint32_t a = x[w >> 15 & 31], b = x[w >> 20 & 31];
        const int32_t s = int32_t(w);
        const int32_t imm_i = s >> 20;
        const int32_t imm_s = (s >> 25) * 32 + int32_t(rd);
        const int32_t imm_b = (s < 0 ? -4096 : 0) + int32_t((w >> 7 & 1) * 2048 + (w >> 25 & 63) * 32 + (w >> 8 & 15) * 2);
        const int32_t imm_j = (s < 0 ? -1048576 : 0) +
                              int32_t((w >> 12 & 255) * 4096 + (w >> 20 & 1) * 2048 + (w >> 21 & 1023) * 2);
        uint32_t next = pc + 4, out = 0;
        bool write = false;

        switch (w & 127) {
        case 0x37: out = w & ~0xfffu; write = true; break;
        case 0x17: out = pc + (w & ~0xfffu); write = true; break;
        case 0x6f: next = pc + imm_j; out = pc + 4; write = true; break;
        case 0x67:
            if (f3) return halt(r, ILLEGAL);
            next = (a + imm_i) & ~1u; out = pc + 4; write = true;
            break;
        case 0x63: {
            bool t;
            switch (f3) {
            case 0: t = a == b; break;
            case 1: t = a != b; break;
            case 4: t = int32_t(a) < int32_t(b); break;
            case 5: t = int32_t(a) >= int32_t(b); break;
            case 6: t = a < b; break;
            case 7: t = a >= b; break;
            default: return halt(r, ILLEGAL);
            }
            if (t) next = pc + imm_b;
            break;
        }
        case 0x03: {
            if (f3 == 3 || f3 > 5) return halt(r, ILLEGAL);
            const uint32_t size = 1u << (f3 & 3), at = a + imm_i;
            if (at % size) return halt(r, DATA_ALIGN);
            uint32_t v = 0;
            if (at - DMEM < MEM_BYTES) {
                for (uint32_t i = 0; i < size; i++) v |= uint32_t(data[at - DMEM + i]) << 8 * i;
            } else if (at - IO < 256 && size == 4) {
                v = io_read(at - IO);
            } else {
                return halt(r, ACCESS);
            }
            if (f3 == 0) v = uint32_t(int32_t(int8_t(v)));
            if (f3 == 1) v = uint32_t(int32_t(int16_t(v)));
            r.load = true; r.addr = at;
            out = v; write = true;
            break;
        }
        case 0x23: {
            if (f3 > 2) return halt(r, ILLEGAL);
            const uint32_t size = 1u << f3, at = a + imm_s;
            if (at % size) return halt(r, DATA_ALIGN);
            if (at - DMEM < MEM_BYTES) {
                for (uint32_t i = 0; i < size; i++) data[at - DMEM + i] = uint8_t(b >> 8 * i);
            } else if (!(at - IO < 256 && size == 4)) {
                return halt(r, ACCESS);
            }
            r.store = true; r.addr = at;
            r.be = ((1u << size) - 1) << at % 4;
            r.wdata = size == 4 ? b : (b & ((1u << 8 * size) - 1)) << 8 * (at % 4);
            break;
        }
        case 0x13: {
            const uint32_t sh = w >> 20 & 31, i = uint32_t(imm_i);
            write = true;
            switch (f3) {
            case 0: out = a + i; break;
            case 1: if (f7) return halt(r, ILLEGAL); out = a << sh; break;
            case 2: out = int32_t(a) < imm_i; break;
            case 3: out = a < i; break;
            case 4: out = a ^ i; break;
            case 5:
                if (f7 == 0) out = a >> sh;
                else if (f7 == 32) out = uint32_t(int32_t(a) >> sh);
                else return halt(r, ILLEGAL);
                break;
            case 6: out = a | i; break;
            case 7: out = a & i; break;
            }
            break;
        }
        case 0x33:
            write = true;
            switch (f7 << 3 | f3) {
            case 0: out = a + b; break;
            case 1: out = a << (b & 31); break;
            case 2: out = int32_t(a) < int32_t(b); break;
            case 3: out = a < b; break;
            case 4: out = a ^ b; break;
            case 5: out = a >> (b & 31); break;
            case 6: out = a | b; break;
            case 7: out = a & b; break;
            case 0x100: out = a - b; break;
            case 0x105: out = uint32_t(int32_t(a) >> (b & 31)); break;
            case 8: out = a * b; if (!has_mul) return halt(r, ILLEGAL); break;
            case 9: out = uint64_t(int64_t(int32_t(a)) * int32_t(b)) >> 32; if (!has_mul) return halt(r, ILLEGAL); break;
            case 10: out = uint64_t(int64_t(int32_t(a)) * int64_t(b)) >> 32; if (!has_mul) return halt(r, ILLEGAL); break;
            case 11: out = uint64_t(a) * b >> 32; if (!has_mul) return halt(r, ILLEGAL); break;
            default: return halt(r, ILLEGAL);
            }
            break;
        case 0x0f:
            if (f3) return halt(r, ILLEGAL);
            break;
        case 0x73:
            if (w == 0x00000073) return halt(r, ECALL);
            if (w == 0x00100073) return halt(r, EBREAK);
            return halt(r, ILLEGAL);
        default:
            return halt(r, ILLEGAL);
        }

        if (next % 4) return halt(r, JUMP_ALIGN);
        if (write && rd) {
            x[rd] = out;
            r.rd_we = true; r.rd = rd; r.rd_data = out;
        }
        pc = next;
        return r;
    }

private:
    static Retired halt(Retired r, int cause) {
        r.cause = cause;
        return r;
    }
};
