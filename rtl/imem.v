// Instruction memory, 4 bytes wide. The output register keeps its value when en is low.
module imem #(
    parameter WORDS_LOG2 = 12,
    parameter FILE = "imem.hex"
) (
    input  wire                  clk,
    input  wire                  en,
    input  wire [WORDS_LOG2-1:0] addr,
    output reg  [31:0]           rdata
);
    reg [31:0] mem [0:(1 << WORDS_LOG2)-1];
    initial $readmemh(FILE, mem);

    always @(posedge clk)
        if (en)
            rdata <= mem[addr];
endmodule
