// Core, memories and peripherals.
//   0x0000_0000  instruction memory, 16 KB, fetch only
//   0x1000_0000  data memory, 16 KB
//   0x2000_0000  peripherals, 32-bit accesses only:
//     00 UART data (w)   04 UART busy (r)    08 LEDs (rw)       0c hex digits (rw)
//     10 switches (r)    14 timer, counts microseconds down to 0 (rw)
//     18 cycles (r)      1c instructions finished (r)
//     20 load stalls (r) 24 squashed instruction slots (r)
module soc #(
    parameter PREDICT = 2,
    parameter MUL = 1,
    parameter CLK_HZ = 50000000,
    parameter BAUD = 115200,
    parameter WORDS_LOG2 = 12,
    parameter IMEM_FILE = "imem.hex",
    parameter DMEM0_FILE = "dmem0.hex",
    parameter DMEM1_FILE = "dmem1.hex",
    parameter DMEM2_FILE = "dmem2.hex",
    parameter DMEM3_FILE = "dmem3.hex"
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [9:0]  sw,
    output reg  [9:0]  led,
    output reg  [23:0] hex,
    output wire        uart_txd,
    output wire        halted,
    output wire [2:0]  halt_cause,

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
    localparam TOP = WORDS_LOG2 + 2;
    localparam CLKS_PER_US = CLK_HZ / 1000000;
    localparam [31:0] LAST_US_CLK = CLKS_PER_US - 1;
    localparam [31:0] DMEM_BASE = 32'h10000000;

    wire [31:0] imem_addr, imem_rdata;
    wire        imem_en;
    wire        dmem_valid, dmem_we;
    wire [31:0] dmem_addr, dmem_wdata;
    wire [3:0]  dmem_be;
    wire        ev_load_stall;
    wire [1:0]  ev_squashed;

    wire sel_ram = dmem_addr[31:TOP] == DMEM_BASE[31:TOP];
    wire sel_io = dmem_addr[31:8] == 24'h200000 && dmem_be == 4'b1111;
    wire imem_fault = imem_addr[31:TOP] != 0;

    reg         m_is_io, m_io_we;
    reg  [5:0]  m_reg;
    reg  [31:0] m_wdata;
    reg  [31:0] io_rdata;
    wire [31:0] ram_rdata;

    core #(.PREDICT(PREDICT), .MUL(MUL)) cpu (
        .clk(clk), .rst(rst),
        .imem_addr(imem_addr), .imem_en(imem_en), .imem_rdata(imem_rdata), .imem_fault(imem_fault),
        .dmem_valid(dmem_valid), .dmem_we(dmem_we), .dmem_addr(dmem_addr), .dmem_be(dmem_be),
        .dmem_wdata(dmem_wdata), .dmem_rdata(m_is_io ? io_rdata : ram_rdata),
        .dmem_fault(!sel_ram && !sel_io),
        .halted(halted), .halt_cause(halt_cause),
        .ev_load_stall(ev_load_stall), .ev_squashed(ev_squashed),
        .rt_valid(rt_valid), .rt_pc(rt_pc), .rt_instr(rt_instr), .rt_rd_we(rt_rd_we),
        .rt_rd(rt_rd), .rt_rd_data(rt_rd_data), .rt_mem_re(rt_mem_re), .rt_mem_we(rt_mem_we),
        .rt_mem_addr(rt_mem_addr), .rt_mem_be(rt_mem_be), .rt_mem_wdata(rt_mem_wdata),
        .rt_cause(rt_cause)
    );

    imem #(.WORDS_LOG2(WORDS_LOG2), .FILE(IMEM_FILE)) imem_i (
        .clk(clk), .en(imem_en), .addr(imem_addr[TOP-1:2]), .rdata(imem_rdata)
    );

    wire [3:0] lane_we = {4{dmem_valid && dmem_we && sel_ram}} & dmem_be;
    wire [WORDS_LOG2-1:0] word = dmem_addr[TOP-1:2];
    byte_ram #(.WORDS_LOG2(WORDS_LOG2), .FILE(DMEM0_FILE)) lane0 (
        .clk(clk), .we(lane_we[0]), .addr(word), .wdata(dmem_wdata[7:0]), .rdata(ram_rdata[7:0]));
    byte_ram #(.WORDS_LOG2(WORDS_LOG2), .FILE(DMEM1_FILE)) lane1 (
        .clk(clk), .we(lane_we[1]), .addr(word), .wdata(dmem_wdata[15:8]), .rdata(ram_rdata[15:8]));
    byte_ram #(.WORDS_LOG2(WORDS_LOG2), .FILE(DMEM2_FILE)) lane2 (
        .clk(clk), .we(lane_we[2]), .addr(word), .wdata(dmem_wdata[23:16]), .rdata(ram_rdata[23:16]));
    byte_ram #(.WORDS_LOG2(WORDS_LOG2), .FILE(DMEM3_FILE)) lane3 (
        .clk(clk), .we(lane_we[3]), .addr(word), .wdata(dmem_wdata[31:24]), .rdata(ram_rdata[31:24]));

    // peripherals see the access one clock later than the RAM, in the MEM stage
    always @(posedge clk) begin
        m_is_io <= sel_io;
        m_io_we <= dmem_valid && dmem_we && sel_io && !rst;
        m_reg <= dmem_addr[7:2];
        m_wdata <= dmem_wdata;
    end

    reg [31:0] cycles, instret, load_stalls, squashed, timer;
    reg [7:0]  us_div;
    wire       uart_busy;

    uart_tx #(.CLKS_PER_BIT(CLK_HZ / BAUD)) uart (
        .clk(clk), .rst(rst), .start(m_io_we && m_reg == 6'd0), .data(m_wdata[7:0]),
        .busy(uart_busy), .tx(uart_txd)
    );

    always @(posedge clk) begin
        if (rst) begin
            led <= 10'd0;
            hex <= 24'd0;
            timer <= 32'd0;
            us_div <= 8'd0;
            cycles <= 32'd0;
            instret <= 32'd0;
            load_stalls <= 32'd0;
            squashed <= 32'd0;
        end else begin
            if (!halted) begin
                cycles <= cycles + 32'd1;
                instret <= instret + {31'd0, rt_valid};
                load_stalls <= load_stalls + {31'd0, ev_load_stall};
                squashed <= squashed + {30'd0, ev_squashed};
            end

            if (us_div == LAST_US_CLK[7:0]) begin
                us_div <= 8'd0;
                if (timer != 32'd0)
                    timer <= timer - 32'd1;
            end else begin
                us_div <= us_div + 8'd1;
            end

            if (m_io_we) begin
                case (m_reg)
                    6'd2: led <= m_wdata[9:0];
                    6'd3: hex <= m_wdata[23:0];
                    6'd5: begin
                        timer <= m_wdata;
                        us_div <= 8'd0;
                    end
                    default: ;
                endcase
            end
        end
    end

    always @* begin
        case (m_reg)
            6'd1:    io_rdata = {31'd0, uart_busy};
            6'd2:    io_rdata = {22'd0, led};
            6'd3:    io_rdata = {8'd0, hex};
            6'd4:    io_rdata = {22'd0, sw};
            6'd5:    io_rdata = timer;
            6'd6:    io_rdata = cycles;
            6'd7:    io_rdata = instret;
            6'd8:    io_rdata = load_stalls;
            6'd9:    io_rdata = squashed;
            default: io_rdata = 32'd0;
        endcase
    end
endmodule
