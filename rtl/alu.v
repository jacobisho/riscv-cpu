// op is funct3 from the instruction. alt picks sub over add and sra over srl.
module alu (
    input  wire [2:0]  op,
    input  wire        alt,
    input  wire [31:0] a,
    input  wire [31:0] b,
    output reg  [31:0] y
);
    wire signed [31:0] sa = a;
    wire [31:0] sra = sa >>> b[4:0];

    always @* begin
        case (op)
            3'd0:    y = alt ? a - b : a + b;
            3'd1:    y = a << b[4:0];
            3'd2:    y = {31'd0, $signed(a) < $signed(b)};
            3'd3:    y = {31'd0, a < b};
            3'd4:    y = a ^ b;
            3'd5:    y = alt ? sra : a >> b[4:0];
            3'd6:    y = a | b;
            default: y = a & b;
        endcase
    end
endmodule
