// Five-stage RV32I pipeline: IF, ID, EX, MEM, WB.
// Branches and jumps are resolved in EX.
//   PREDICT=0  fetch always continues at pc+4, a taken branch costs 2 cycles
//   PREDICT=1  ID follows jal and guesses backward branches taken, a right guess costs 1
//   PREDICT=2  ID follows jal and guesses branches from 64 two-bit counters
//   MUL=1      adds mul, mulh, mulhsu, mulhu (the Zmmul subset of M, no divide)
module core #(
    parameter PREDICT = 2,
    parameter MUL = 1
) (
    input  wire        clk,
    input  wire        rst,

    // instruction memory: address now, data after the next clock edge if imem_en
    output wire [31:0] imem_addr,
    output wire        imem_en,
    input  wire [31:0] imem_rdata,
    input  wire        imem_fault,

    // data memory: address and write data in EX, read data in MEM
    output wire        dmem_valid,
    output wire        dmem_we,
    output wire [31:0] dmem_addr,
    output wire [3:0]  dmem_be,
    output wire [31:0] dmem_wdata,
    input  wire [31:0] dmem_rdata,
    input  wire        dmem_fault,

    output reg         halted,
    output reg  [2:0]  halt_cause,

    // for the performance counters
    output wire        ev_load_stall,
    output wire [1:0]  ev_squashed,

    // one line per finished instruction, used by the testbench
    output wire        rt_valid,
    output wire [31:0] rt_pc,
    output wire [31:0] rt_instr,
    output wire        rt_rd_we,
    output wire [4:0]  rt_rd,
    output wire [31:0] rt_rd_data,
    output wire        rt_mem_re,
    output wire        rt_mem_we,
    output wire [31:0] rt_mem_addr,
    output wire [3:0]  rt_mem_be,
    output wire [31:0] rt_mem_wdata,
    output wire [2:0]  rt_cause
);
    localparam HALT_NONE = 3'd0, HALT_EBREAK = 3'd1, HALT_ECALL = 3'd2, HALT_ILLEGAL = 3'd3,
               HALT_DATA_ALIGN = 3'd4, HALT_JUMP_ALIGN = 3'd5, HALT_ACCESS = 3'd6;

    localparam R_ALU = 2'd0, R_IMM = 2'd1, R_TARGET = 2'd2, R_LINK = 2'd3;

    wire        stall;
    wire        ex_redirect;
    wire [31:0] ex_next_pc;
    wire        ex_halt;
    wire        id_redirect;
    wire [31:0] id_target;

    // IF: fetch
    reg [31:0] pc;
    reg        stopped;

    assign imem_addr = pc;
    assign imem_en = !stall;

    always @(posedge clk) begin
        if (rst) begin
            pc <= 32'd0;
            stopped <= 1'b0;
        end else begin
            if (ex_halt)
                stopped <= 1'b1;
            if (ex_redirect)
                pc <= ex_next_pc;
            else if (id_redirect)
                pc <= id_target;
            else if (!stall)
                pc <= pc + 32'd4;
        end
    end

    // ID: decode and read registers
    // the block RAM output register holds the instruction, so it is not copied here
    reg        id_valid;
    reg        id_fault;
    reg [31:0] id_pc;

    always @(posedge clk) begin
        if (rst || stopped || ex_halt || ex_redirect || id_redirect)
            id_valid <= 1'b0;
        else if (!stall)
            id_valid <= 1'b1;
        if (!stall) begin
            id_pc <= pc;
            id_fault <= imem_fault;
        end
    end

    wire [31:0] id_instr = imem_rdata;
    wire [31:0] id_imm;
    wire        id_illegal, id_uses_rs1, id_uses_rs2, id_writes_rd;
    wire        id_is_load, id_is_store, id_is_branch, id_is_jal, id_is_jalr, id_is_mul;
    wire        id_is_ecall, id_is_ebreak;
    wire        id_alu_b_imm, id_alu_alt;
    wire [2:0]  id_alu_op;
    wire [1:0]  id_result_sel;

    decoder #(.MUL(MUL)) dec (
        .instr(id_instr), .imm(id_imm), .illegal(id_illegal),
        .uses_rs1(id_uses_rs1), .uses_rs2(id_uses_rs2), .writes_rd(id_writes_rd),
        .is_load(id_is_load), .is_store(id_is_store), .is_branch(id_is_branch),
        .is_jal(id_is_jal), .is_jalr(id_is_jalr), .is_mul(id_is_mul),
        .is_ecall(id_is_ecall), .is_ebreak(id_is_ebreak),
        .alu_b_imm(id_alu_b_imm), .alu_alt(id_alu_alt), .alu_op(id_alu_op),
        .result_sel(id_result_sel)
    );

    wire [4:0]  id_rs1 = id_instr[19:15];
    wire [4:0]  id_rs2 = id_instr[24:20];
    wire [31:0] rf_a, rf_b;

    reg         wb_valid, wb_rd_we;
    reg  [4:0]  wb_rd;
    reg  [31:0] wb_data;

    regfile rf (
        .clk(clk), .we(wb_rd_we), .waddr(wb_rd), .wdata(wb_data),
        .raddr1(id_rs1), .rdata1(rf_a), .raddr2(id_rs2), .rdata2(rf_b)
    );

    // the register file is written at the end of WB, so an instruction in ID
    // at the same time has to take the value straight from WB
    wire id_bypass1 = wb_rd_we && wb_rd == id_rs1;
    wire id_bypass2 = wb_rd_we && wb_rd == id_rs2;
    wire [31:0] id_a = id_bypass1 ? wb_data : rf_a;
    wire [31:0] id_b = id_bypass2 ? wb_data : rf_b;

    assign id_target = id_pc + id_imm;

    wire id_guess;
    wire id_pred_taken = (PREDICT != 0) && !id_fault && !id_illegal &&
                         (id_is_jal || (id_is_branch && id_guess));
    assign id_redirect = id_valid && !stall && id_pred_taken;

    reg         ex_valid, ex_illegal, ex_rd_we;
    reg         ex_is_load, ex_is_store, ex_is_branch, ex_is_jal, ex_is_jalr, ex_is_mul;
    reg         ex_is_ecall, ex_is_ebreak, ex_alu_b_imm, ex_alu_alt, ex_pred_taken;
    reg  [2:0]  ex_alu_op;
    reg  [1:0]  ex_result_sel;
    reg  [4:0]  ex_rs1, ex_rs2, ex_rd;
    reg  [31:0] ex_pc, ex_instr, ex_a, ex_b, ex_imm, ex_target;

    // load data and products only exist at the end of MEM, too late for the next instruction
    wire ex_late = ex_valid && ex_rd_we && (ex_is_load || ex_is_mul);
    wire stall1 = id_uses_rs1 && id_rs1 == ex_rd;
    wire stall2 = id_uses_rs2 && id_rs2 == ex_rd;
    assign stall = id_valid && ex_late && (stall1 || stall2);

    // EX: calculate, compare, resolve branches
    always @(posedge clk) begin
        ex_valid <= id_valid && !stall && !ex_redirect && !ex_halt && !rst;
        ex_illegal <= id_illegal || id_fault;
        ex_rd_we <= id_writes_rd && id_instr[11:7] != 5'd0;
        ex_is_load <= id_is_load;
        ex_is_store <= id_is_store;
        ex_is_branch <= id_is_branch;
        ex_is_jal <= id_is_jal;
        ex_is_jalr <= id_is_jalr;
        ex_is_mul <= id_is_mul;
        ex_is_ecall <= id_is_ecall;
        ex_is_ebreak <= id_is_ebreak;
        ex_alu_b_imm <= id_alu_b_imm;
        ex_alu_alt <= id_alu_alt;
        ex_alu_op <= id_alu_op;
        ex_result_sel <= id_result_sel;
        ex_pred_taken <= id_pred_taken;
        ex_rs1 <= id_rs1;
        ex_rs2 <= id_rs2;
        ex_rd <= id_instr[11:7];
        ex_pc <= id_pc;
        ex_instr <= id_instr;
        ex_a <= id_a;
        ex_b <= id_b;
        ex_imm <= id_imm;
        ex_target <= id_target;
    end

    reg         mem_valid, mem_rd_we, mem_is_load, mem_is_mul;
    reg  [4:0]  mem_rd;
    reg  [31:0] mem_result;

    // the newest value wins, so MEM is checked before WB
    wire fwd1_mem = mem_rd_we && mem_rd == ex_rs1;
    wire fwd1_wb = wb_rd_we && wb_rd == ex_rs1;
    wire fwd2_mem = mem_rd_we && mem_rd == ex_rs2;
    wire fwd2_wb = wb_rd_we && wb_rd == ex_rs2;
    wire [31:0] ex_op1 = fwd1_mem ? mem_result : fwd1_wb ? wb_data : ex_a;
    wire [31:0] ex_op2 = fwd2_mem ? mem_result : fwd2_wb ? wb_data : ex_b;

    wire [31:0] alu_y;
    alu alu_i (
        .op(ex_alu_op), .alt(ex_alu_alt), .a(ex_op1),
        .b(ex_alu_b_imm ? ex_imm : ex_op2), .y(alu_y)
    );

    wire [31:0] ex_link = ex_pc + 32'd4;
    reg  [31:0] ex_result;
    always @* begin
        case (ex_result_sel)
            R_ALU:    ex_result = alu_y;
            R_IMM:    ex_result = ex_imm;
            R_TARGET: ex_result = ex_target;
            default:  ex_result = ex_link;
        endcase
    end

    wire eq = ex_op1 == ex_op2;
    wire lt = $signed(ex_op1) < $signed(ex_op2);
    wire ltu = ex_op1 < ex_op2;
    // funct3[2:1] picks the comparison and funct3[0] inverts it
    wire cond = (ex_instr[14] ? (ex_instr[13] ? ltu : lt) : eq) ^ ex_instr[12];
    wire ex_taken = ex_is_jal || ex_is_jalr || (ex_is_branch && cond);

    // loads, stores and jalr share one adder
    wire [31:0] ex_addr = ex_op1 + ex_imm;
    wire [31:0] ex_jump = ex_is_jalr ? {ex_addr[31:1], 1'b0} : ex_target;
    wire [31:0] ex_real_pc = ex_taken ? ex_jump : ex_link;

    wire [1:0] ex_size = ex_instr[13:12];
    wire ex_is_mem = ex_is_load || ex_is_store;
    wire ex_unaligned = (ex_size == 2'd1 && ex_addr[0]) || (ex_size == 2'd2 && ex_addr[1:0] != 2'd0);

    reg [2:0] ex_cause;
    always @* begin
        ex_cause = HALT_NONE;
        if (ex_illegal)                          ex_cause = HALT_ILLEGAL;
        else if (ex_is_ebreak)                   ex_cause = HALT_EBREAK;
        else if (ex_is_ecall)                    ex_cause = HALT_ECALL;
        else if (ex_is_mem && ex_unaligned)      ex_cause = HALT_DATA_ALIGN;
        else if (ex_is_mem && dmem_fault)        ex_cause = HALT_ACCESS;
        else if (ex_taken && ex_jump[1])         ex_cause = HALT_JUMP_ALIGN;
    end
    wire ex_ok = ex_cause == HALT_NONE;
    assign ex_halt = ex_valid && !ex_ok;

    // a wrong guess in either direction is fixed here
    wire ex_wrong_path = ex_is_jalr || (ex_taken != ex_pred_taken);
    assign ex_redirect = ex_valid && ex_ok && ex_wrong_path;
    assign ex_next_pc = ex_real_pc;

    generate
        if (PREDICT == 2) begin : g_counters
            // 0 and 1 mean not taken, 2 and 3 mean taken
            reg [1:0] count [0:63];
            integer i;
            initial for (i = 0; i < 64; i = i + 1) count[i] = 2'd1;

            assign id_guess = count[id_pc[7:2]][1];
            // read again here, the count may have changed since ID
            wire [1:0] now = count[ex_pc[7:2]];
            always @(posedge clk)
                if (ex_valid && ex_ok && ex_is_branch) begin
                    if (cond && now != 2'd3)
                        count[ex_pc[7:2]] <= now + 2'd1;
                    else if (!cond && now != 2'd0)
                        count[ex_pc[7:2]] <= now - 2'd1;
                end
        end else begin : g_static
            // imm[31] is the sign of the offset, set for a backward branch
            assign id_guess = id_imm[31];
        end
    endgenerate

    reg [3:0]  ex_be;
    reg [31:0] ex_wdata;
    always @* begin
        case (ex_size)
            2'd0:    begin ex_be = 4'b0001 << ex_addr[1:0]; ex_wdata = {4{ex_op2[7:0]}}; end
            2'd1:    begin ex_be = 4'b0011 << ex_addr[1:0]; ex_wdata = {2{ex_op2[15:0]}}; end
            default: begin ex_be = 4'b1111; ex_wdata = ex_op2; end
        endcase
    end

    // valid must not depend on dmem_fault, the memory side does that check itself
    assign dmem_valid = ex_valid && ex_is_mem && !ex_illegal && !ex_unaligned && !rst;
    assign dmem_we = ex_is_store;
    assign dmem_addr = ex_addr;
    assign dmem_be = ex_be;
    assign dmem_wdata = ex_wdata;

    // slots lost behind an instruction that stops the CPU do not cost any time
    assign ev_load_stall = stall && !ex_halt;
    assign ev_squashed = ex_halt ? 2'd0 : ex_redirect ? (id_valid ? 2'd2 : 2'd1) : id_redirect ? 2'd1 : 2'd0;

    // MEM: load data and products
    reg         mem_is_store;
    reg  [2:0]  mem_funct3, mem_cause;
    reg  [3:0]  mem_be;
    reg  [31:0] mem_pc, mem_instr, mem_addr, mem_wdata;

    always @(posedge clk) begin
        mem_valid <= ex_valid && !rst;
        mem_rd_we <= ex_valid && ex_rd_we && ex_ok && !rst;
        mem_is_load <= ex_is_load && ex_ok;
        mem_is_store <= ex_is_store && ex_ok;
        mem_is_mul <= ex_is_mul;
        mem_rd <= ex_rd;
        mem_result <= ex_result;
        mem_funct3 <= ex_instr[14:12];
        mem_cause <= ex_cause;
        mem_be <= ex_be;
        mem_addr <= ex_addr;
        mem_wdata <= ex_wdata;
        mem_pc <= ex_pc;
        mem_instr <= ex_instr;
    end

    wire [31:0] shifted = dmem_rdata >> {mem_addr[1:0], 3'b000};
    reg  [31:0] load_data;
    always @* begin
        case (mem_funct3)
            3'd0:    load_data = {{24{shifted[7]}}, shifted[7:0]};
            3'd1:    load_data = {{16{shifted[15]}}, shifted[15:0]};
            3'd4:    load_data = {24'd0, shifted[7:0]};
            3'd5:    load_data = {16'd0, shifted[15:0]};
            default: load_data = dmem_rdata;
        endcase
    end

    wire [31:0] mul_y;
    generate
        if (MUL != 0) begin : g_mul
            // one extra sign bit lets a single signed multiply cover all four versions
            reg signed [32:0] ma, mb;
            always @(posedge clk) begin
                ma <= {ex_op1[31] && ex_instr[13:12] != 2'd3, ex_op1};
                mb <= {ex_op2[31] && !ex_instr[13], ex_op2};
            end
            wire signed [65:0] product = ma * mb;
            assign mul_y = mem_funct3[1:0] == 2'd0 ? product[31:0] : product[63:32];
        end else begin : g_no_mul
            assign mul_y = 32'd0;
        end
    endgenerate

    // WB: write the register file
    reg         wb_is_load, wb_is_store;
    reg  [2:0]  wb_cause;
    reg  [3:0]  wb_be;
    reg  [31:0] wb_pc, wb_instr, wb_addr, wb_wdata;

    always @(posedge clk) begin
        wb_valid <= mem_valid && !rst;
        wb_rd_we <= mem_rd_we && !rst;
        wb_rd <= mem_rd;
        wb_data <= mem_is_load ? load_data : mem_is_mul ? mul_y : mem_result;
        wb_is_load <= mem_is_load;
        wb_is_store <= mem_is_store;
        wb_cause <= mem_cause;
        wb_be <= mem_be;
        wb_addr <= mem_addr;
        wb_wdata <= mem_wdata;
        wb_pc <= mem_pc;
        wb_instr <= mem_instr;
        if (rst) begin
            halted <= 1'b0;
            halt_cause <= HALT_NONE;
        end else if (wb_valid && wb_cause != HALT_NONE) begin
            halted <= 1'b1;
            halt_cause <= wb_cause;
        end
    end

    assign rt_valid = wb_valid;
    assign rt_pc = wb_pc;
    assign rt_instr = wb_instr;
    assign rt_rd_we = wb_rd_we;
    assign rt_rd = wb_rd;
    assign rt_rd_data = wb_data;
    assign rt_mem_re = wb_is_load;
    assign rt_mem_we = wb_is_store;
    assign rt_mem_addr = wb_addr;
    assign rt_mem_be = wb_be;
    assign rt_mem_wdata = wb_wdata;
    assign rt_cause = wb_cause;
endmodule
