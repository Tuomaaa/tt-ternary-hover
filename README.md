# Ternary MLP hover controller (Tiny Tapeout, sky130)

A hardwired ternary 2x32 MLP that maps quadrotor state to 4 motor commands.
Branches: `main` and `ser-4x2` are the fully unrolled bit-serial version
(6x2 and 4x2 tiles). `rom` and `rom-2x2` are the time-multiplexed version with
the weights in a constant table (3x2 and 2x2 tiles).

See [docs/info.md](docs/info.md) for the pinout and the test procedure.
Built from the [Tiny Tapeout sky130 Verilog template](https://github.com/TinyTapeout/ttsky-verilog-template)
(Apache-2.0). The GitHub Actions in `.github/workflows` run the Tiny Tapeout
flow (LibreLane) and the cocotb tests.
