// One byte lane of the data memory. Four of these make a word with byte enables.
module byte_ram #(
    parameter WORDS_LOG2 = 12,
    parameter FILE = "dmem0.hex"
) (
    input  wire                  clk,
    input  wire                  we,
    input  wire [WORDS_LOG2-1:0] addr,
    input  wire [7:0]            wdata,
    output reg  [7:0]            rdata
);
    reg [7:0] mem [0:(1 << WORDS_LOG2)-1];
    initial $readmemh(FILE, mem);

    always @(posedge clk) begin
        if (we)
            mem[addr] <= wdata;
        rdata <= mem[addr];
    end
endmodule
