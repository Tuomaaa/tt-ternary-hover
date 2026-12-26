// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module tt_um_ternary_mlp_hover (
    input  wire [7:0] ui_in,    // in_data: one input byte (int12 in two bytes, little endian)
    output wire [7:0] uo_out,   // one byte of the selected output
    input  wire [7:0] uio_in,   // [0] in_valid, [1] start, [3:2] out_sel, [7,4] byte selector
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
  wire [31:0] od;
  tthov_mlp_top core (
      .clk(clk), .rst_n(rst_n),
      .in_valid(in_valid), .in_data(ui_in), .start(start),
      .busy(busy), .done(done),
      .out_sel(uio_in[3:2]), .out_data(od)
  );

  assign uo_out  = od[{uio_in[7],uio_in[4]}*8+:8];
  assign uio_out = {1'b0, done, busy, 5'b00000};
  assign uio_oe  = 8'b0110_0000;

  wire _unused = &{ena, uio_in[6:5], 1'b0};

endmodule
