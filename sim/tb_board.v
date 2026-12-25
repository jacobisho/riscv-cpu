// Runs the board wrapper with the committed demo image at the real 50 MHz and 115200 baud.
// Decodes the serial pin, checks the LEDs and digits, then presses reset and does it again.
`timescale 1ns/1ps
module tb_board;
    reg        clk = 0;
    reg  [3:0] key = 4'b1110;
    reg  [9:0] sw = 10'h2a5;
    wire [9:0] ledr;
    wire [6:0] hex0, hex1, hex2, hex3, hex4, hex5;
    wire       tx;

    de10_top dut (
        .CLOCK_50(clk), .KEY(key), .SW(sw), .LEDR(ledr), .HEX0(hex0), .HEX1(hex1),
        .HEX2(hex2), .HEX3(hex3), .HEX4(hex4), .HEX5(hex5), .UART_TX(tx)
    );

    always #10 clk = !clk;

    localparam real BIT_NS = 1.0e9 / 115200;
    localparam LEN = 26;
    reg [8*LEN-1:0] want = "Hello from RV32I\nrounds 1\n";
    reg [8*LEN-1:0] got;
    reg [7:0] c;
    integer n, i, run, errors;

    always @(negedge tx) if (ledr !== 10'bx && dut.rst === 1'b0) begin : receive
        #(BIT_NS / 2);
        if (tx !== 1'b0) errors = errors + 1;
        for (i = 0; i < 8; i = i + 1) begin
            #(BIT_NS) c[i] = tx;
        end
        #(BIT_NS);
        if (tx !== 1'b1) errors = errors + 1;
        got = {got[8*LEN-9:0], c};
        n = n + 1;
    end

    task check(input ok, input [8*24-1:0] what);
        if (!ok) begin
            $display("FAILED board test, run %0d: %0s", run, what);
            errors = errors + 1;
        end
    endtask

    initial begin
        errors = 0;
        for (run = 1; run <= 2; run = run + 1) begin
            n = 0;
            got = 0;
            key[0] = 0;
            #2000;
            check(ledr === 10'd0, "LEDs not off in reset");
            key[0] = 1;
            fork : wait_halt
                begin @(posedge ledr[9]); disable wait_halt; end
                begin #10_000_000; $display("FAILED board test: timed out"); $finish_and_return(1); end
            join
            #(12 * BIT_NS);
            check(n == LEN && got == want, "serial text");
            check(ledr === 10'h2a5, "LEDs");
            check(hex0 === 7'b1111001 && hex1 === 7'b1000000 && hex5 === 7'b1000000, "hex digits");
        end
        if (errors != 0) begin
            $display("FAILED board test: %0d errors", errors);
            $finish_and_return(1);
        end
        $display("board test: serial text, LEDs and digits right, and again after reset");
        $finish(0);
    end
endmodule
