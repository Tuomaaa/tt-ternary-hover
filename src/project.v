/*
 * Ternary MLP hover controller (time-multiplexed ROM, P = 1, layer 1 with 22 int8 columns).
 * Network [22, 32, 32, 4]: int8 inputs, ternary weights as logic constants,
 * requant to 0..127 after each hidden layer, raw 14-bit accumulators out.
 * About 3270 clock cycles from start to done.
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

module tt_um_ternary_mlp_hover (
    input  wire [7:0] ui_in,    // in_data: one input byte (int8)
    output wire [7:0] uo_out,   // one byte of the selected output
    input  wire [7:0] uio_in,   // [0] in_valid, [1] start, [3:2] out_sel, [4] hi byte
    output wire [7:0] uio_out,  // [5] busy, [6] done
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  // The host (for example the RP2040 of the TT demo board) is slow and not
  // synchronous to clk. in_valid and start are synchronized, and one rising
  // edge is one event. The host holds ui_in stable while in_valid is high.
  reg [2:0] vs, ss;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      vs <= 3'b000;
      ss <= 3'b000;
    end else begin
      vs <= {vs[1:0], uio_in[0]};
      ss <= {ss[1:0], uio_in[1]};
    end
  end
  wire in_valid = vs[1] & ~vs[2];
  wire start    = ss[1] & ~ss[2];

  wire busy, done;
  wire [20:0] od;
  tthov_mlp_top core (
      .clk(clk), .rst_n(rst_n),
      .in_valid(in_valid), .in_data(ui_in), .start(start),
      .busy(busy), .done(done),
      .out_sel(uio_in[3:2]), .out_data(od)
  );

  assign uo_out  = uio_in[4] ? {{2{od[13]}}, od[13:8]} : od[7:0];
  assign uio_out = {1'b0, done, busy, 5'b00000};
  assign uio_oe  = 8'b0110_0000;

  wire _unused = &{ena, uio_in[7:5], od[20:14], 1'b0};

endmodule
