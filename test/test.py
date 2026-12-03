# SPDX-License-Identifier: Apache-2.0
# cocotb test for the ternary MLP hover controller (RTL and gate level).
# Drives the pins the way a slow host does: data on ui_in, then a pulse on
# in_valid; a pulse on start; wait for done; read 4 outputs byte by byte.
# Expected outputs come from the Python integer model (vectors.json).

import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

HERE = os.path.dirname(os.path.abspath(__file__))


async def pulse(dut, bit):
    await ClockCycles(dut.clk, 2)
    dut.uio_in.value = int(dut.uio_in.value) | (1 << bit)
    await ClockCycles(dut.clk, 4)
    dut.uio_in.value = int(dut.uio_in.value) & ~(1 << bit) & 0xFF


def to_signed(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


@cocotb.test()
async def test_mlp(dut):
    with open(os.path.join(HERE, "vectors.json")) as f:
        vec = json.load(f)
    ow = vec["OW"]
    timeout = 4 * vec["cycles"] + 100

    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())   # 50 MHz
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)

    for v, (x, y) in enumerate(zip(vec["x"], vec["y"])):
        for xi in x:
            dut.ui_in.value = xi & 0xFF
            await pulse(dut, 0)
        await pulse(dut, 1)
        n = 0
        while not (int(dut.uio_out.value) >> 6) & 1:
            await ClockCycles(dut.clk, 1)
            n += 1
            assert n < timeout, f"vector {v}: done did not come"
        for k in range(4):
            dut.uio_in.value = (k << 2)
            await ClockCycles(dut.clk, 1)
            lo = int(dut.uo_out.value)
            dut.uio_in.value = (k << 2) | (1 << 4)
            await ClockCycles(dut.clk, 1)
            hi = int(dut.uo_out.value)
            got = to_signed(((hi << 8) | lo) & 0xFFFF, 16)
            assert got == y[k], f"vector {v} output {k}: got {got}, expected {y[k]}"
            assert -(1 << (ow - 1)) <= got < (1 << (ow - 1))
        dut.uio_in.value = 0
        dut._log.info(f"vector {v} ok, {n} cycles after start")
