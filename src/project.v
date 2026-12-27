// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module tt_um_ternary_mlp_hover (
    input  wire [7:0] ui_in,    // [2] SCK, [3] MOSI, [7] CS_N
    output wire [7:0] uo_out,   // [0] ready: low during a run, high when the outputs can be read
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,  // [0] MISO
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  wire busy, miso;
  tthov_mlp_top core (
      .clk(clk), .rst_n(rst_n),
      .sck(ui_in[2]), .mosi(ui_in[3]), .cs_n(ui_in[7]),
      .busy(busy), .miso(miso)
  );

  assign uo_out  = {7'b0, ~busy};
  assign uio_out = {7'b0, miso};
  assign uio_oe  = 8'hFF;

  wire _unused = &{ena, uio_in, ui_in[6:4], ui_in[1:0], 1'b0};

endmodule
