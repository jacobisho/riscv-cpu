// DE10-Standard wrapper. KEY0 is reset. LEDR9 comes on when the program has halted,
// the other LEDs, the hex digits and the switches belong to the program.
module de10_top #(
    parameter PREDICT = 2,
    parameter MUL = 1,
    parameter BAUD = 115200,
    // paths are relative to the quartus folder
    parameter IMEM_FILE = "../images/demo/imem.hex",
    parameter DMEM0_FILE = "../images/demo/dmem0.hex",
    parameter DMEM1_FILE = "../images/demo/dmem1.hex",
    parameter DMEM2_FILE = "../images/demo/dmem2.hex",
    parameter DMEM3_FILE = "../images/demo/dmem3.hex"
) (
    input  wire       CLOCK_50,
    input  wire [3:0] KEY,
    input  wire [9:0] SW,
    output wire [9:0] LEDR,
    output wire [6:0] HEX0,
    output wire [6:0] HEX1,
    output wire [6:0] HEX2,
    output wire [6:0] HEX3,
    output wire [6:0] HEX4,
    output wire [6:0] HEX5,
    output wire       UART_TX
);
    // counts up while KEY0 is released, so reset also covers power-up and button bounce
    reg [1:0]  key_sync = 2'b00;
    reg [15:0] rst_count = 16'd0;
    reg [9:0]  sw_a = 10'd0, sw_b = 10'd0;
    wire       rst = !rst_count[15];

    always @(posedge CLOCK_50) begin
        key_sync <= {key_sync[0], KEY[0]};
        sw_a <= SW;
        sw_b <= sw_a;
        if (!key_sync[1])
            rst_count <= 16'd0;
        else if (rst)
            rst_count <= rst_count + 16'd1;
    end

    wire [9:0]  led;
    wire [23:0] hex;
    wire        halted;

    soc #(
        .PREDICT(PREDICT), .MUL(MUL), .BAUD(BAUD),
        .IMEM_FILE(IMEM_FILE), .DMEM0_FILE(DMEM0_FILE), .DMEM1_FILE(DMEM1_FILE),
        .DMEM2_FILE(DMEM2_FILE), .DMEM3_FILE(DMEM3_FILE)
    ) soc_i (
        .clk(CLOCK_50), .rst(rst), .sw(sw_b), .led(led), .hex(hex), .uart_txd(UART_TX),
        .halted(halted), .halt_cause(),
        .rt_valid(), .rt_pc(), .rt_instr(), .rt_rd_we(), .rt_rd(), .rt_rd_data(),
        .rt_mem_re(), .rt_mem_we(), .rt_mem_addr(), .rt_mem_be(), .rt_mem_wdata(), .rt_cause()
    );

    assign LEDR = {halted, led[8:0]};
    hex7seg h0 (.d(hex[3:0]), .seg(HEX0));
    hex7seg h1 (.d(hex[7:4]), .seg(HEX1));
    hex7seg h2 (.d(hex[11:8]), .seg(HEX2));
    hex7seg h3 (.d(hex[15:12]), .seg(HEX3));
    hex7seg h4 (.d(hex[19:16]), .seg(HEX4));
    hex7seg h5 (.d(hex[23:20]), .seg(HEX5));
endmodule
