# SPDX-License-Identifier: Apache-2.0
# Each input is 12 bits in two bytes, low byte first. Each output is read as four bytes.
import json
import os
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

VEC = json.loads(Path(__file__).with_name("vectors.json").read_text())


async def pulse(dut, bit):
    dut.uio_in.value = 1 << bit
    await ClockCycles(dut.clk, 4)
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 4)


@cocotb.test()
async def test_mlp(dut):
    frames = 1 if os.environ.get("GATES") == "yes" else int(os.environ.get("FRAMES", len(VEC["x"])))
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 60)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 60)
    for x, y in list(zip(VEC["x"], VEC["y"]))[:frames]:
        for value in x:
            for byte in (value & 0xFF, value >> 8 & 0xFF):
                dut.ui_in.value = byte
                await pulse(dut, 0)
        await pulse(dut, 1)
        clocks = 0
        while not int(dut.uio_out.value) >> 6 & 1:
            await ClockCycles(dut.clk, 100)
            clocks += 100
            assert clocks < VEC["busy"] + 300, "done did not come"
        got = []
        for k in range(4):
            word = 0
            for b in range(4):
                dut.uio_in.value = k << 2 | (b & 1) << 4 | (b >> 1) << 7
                await Timer(1, unit="us")
                word |= int(dut.uo_out.value) << 8 * b
            got.append(word - (word >> 31 << 32))
        dut.uio_in.value = 0
        await ClockCycles(dut.clk, 4)
        assert got == y, f"got {got}, expected {y}"
