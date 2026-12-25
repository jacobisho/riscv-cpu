// Turns an instruction word into control signals. Anything not listed is illegal.
module decoder #(
    parameter MUL = 1
) (
    input  wire [31:0] instr,
    output reg  [31:0] imm,
    output reg         illegal,
    output reg         uses_rs1,
    output reg         uses_rs2,
    output reg         writes_rd,
    output reg         is_load,
    output reg         is_store,
    output reg         is_branch,
    output reg         is_jal,
    output reg         is_jalr,
    output reg         is_mul,
    output reg         is_ecall,
    output reg         is_ebreak,
    output reg         alu_b_imm,
    output reg         alu_alt,
    output wire [2:0]  alu_op,
    output reg  [1:0]  result_sel
);
    wire [6:0] opcode = instr[6:0];
    wire [2:0] f3 = instr[14:12];
    wire [6:0] f7 = instr[31:25];

    wire [31:0] imm_i = {{20{instr[31]}}, instr[31:20]};
    wire [31:0] imm_s = {{20{instr[31]}}, instr[31:25], instr[11:7]};
    wire [31:0] imm_b = {{19{instr[31]}}, instr[31], instr[7], instr[30:25], instr[11:8], 1'b0};
    wire [31:0] imm_u = {instr[31:12], 12'd0};
    wire [31:0] imm_j = {{11{instr[31]}}, instr[31], instr[19:12], instr[20], instr[30:21], 1'b0};

    assign alu_op = f3;

    always @* begin
        imm = imm_i;
        illegal = 1'b0;
        uses_rs1 = 1'b0;
        uses_rs2 = 1'b0;
        writes_rd = 1'b0;
        is_load = 1'b0;
        is_store = 1'b0;
        is_branch = 1'b0;
        is_jal = 1'b0;
        is_jalr = 1'b0;
        is_mul = 1'b0;
        is_ecall = 1'b0;
        is_ebreak = 1'b0;
        alu_b_imm = 1'b0;
        alu_alt = 1'b0;
        result_sel = 2'd0;

        case (opcode)
            7'b0110111: begin // lui
                imm = imm_u;
                writes_rd = 1'b1;
                result_sel = 2'd1;
            end
            7'b0010111: begin // auipc
                imm = imm_u;
                writes_rd = 1'b1;
                result_sel = 2'd2;
            end
            7'b1101111: begin // jal
                imm = imm_j;
                is_jal = 1'b1;
                writes_rd = 1'b1;
                result_sel = 2'd3;
            end
            7'b1100111: begin // jalr
                is_jalr = 1'b1;
                uses_rs1 = 1'b1;
                writes_rd = 1'b1;
                result_sel = 2'd3;
                illegal = f3 != 3'd0;
            end
            7'b1100011: begin // branches
                imm = imm_b;
                is_branch = 1'b1;
                uses_rs1 = 1'b1;
                uses_rs2 = 1'b1;
                illegal = f3 == 3'd2 || f3 == 3'd3;
            end
            7'b0000011: begin // loads
                is_load = 1'b1;
                uses_rs1 = 1'b1;
                writes_rd = 1'b1;
                illegal = f3 == 3'd3 || f3 == 3'd6 || f3 == 3'd7;
            end
            7'b0100011: begin // stores
                imm = imm_s;
                is_store = 1'b1;
                uses_rs1 = 1'b1;
                uses_rs2 = 1'b1;
                illegal = f3 > 3'd2;
            end
            7'b0010011: begin // register and immediate
                uses_rs1 = 1'b1;
                writes_rd = 1'b1;
                alu_b_imm = 1'b1;
                // only srai uses bit 30, for addi it is part of the constant
                alu_alt = f3 == 3'd5 && instr[30];
                illegal = (f3 == 3'd1 && f7 != 7'h00) ||
                          (f3 == 3'd5 && f7 != 7'h00 && f7 != 7'h20);
            end
            7'b0110011: begin // register and register
                uses_rs1 = 1'b1;
                uses_rs2 = 1'b1;
                writes_rd = 1'b1;
                alu_alt = instr[30];
                if (f7 == 7'h00)
                    illegal = 1'b0;
                else if (f7 == 7'h20)
                    illegal = f3 != 3'd0 && f3 != 3'd5;
                else if (f7 == 7'h01 && MUL != 0 && !f3[2])
                    is_mul = 1'b1;
                else
                    illegal = 1'b1;
            end
            7'b0001111: // fence does nothing here, memory is always in order
                illegal = f3 != 3'd0;
            7'b1110011: begin
                is_ecall = instr == 32'h00000073;
                is_ebreak = instr == 32'h00100073;
                illegal = !is_ecall && !is_ebreak;
            end
            default: illegal = 1'b1;
        endcase

        if (illegal) begin
            writes_rd = 1'b0;
            uses_rs1 = 1'b0;
            uses_rs2 = 1'b0;
        end
    end
endmodule
