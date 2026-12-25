// Serial transmitter: 1 start bit, 8 data bits with the lowest first, 1 stop bit.
module uart_tx #(
    parameter CLKS_PER_BIT = 434
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [7:0] data,
    output wire       busy,
    output reg        tx
);
    localparam [15:0] RELOAD = CLKS_PER_BIT[15:0] - 16'd1;

    reg [8:0]  shift;
    reg [3:0]  bits_left;
    reg [15:0] timer;

    assign busy = bits_left != 4'd0;

    always @(posedge clk) begin
        if (rst) begin
            tx <= 1'b1;
            bits_left <= 4'd0;
            timer <= 16'd0;
            shift <= 9'h1ff;
        end else if (!busy) begin
            tx <= 1'b1;
            if (start) begin
                tx <= 1'b0;
                shift <= {1'b1, data};
                bits_left <= 4'd10;
                timer <= RELOAD;
            end
        end else if (timer != 16'd0) begin
            timer <= timer - 16'd1;
        end else begin
            timer <= RELOAD;
            bits_left <= bits_left - 4'd1;
            tx <= shift[0];
            shift <= {1'b1, shift[8:1]};
        end
    end
endmodule
