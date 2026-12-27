# SPDX-License-Identifier: Apache-2.0
# SPI mode 0. A frame has 12 planes, LSB plane first. A plane is one bit of each input and a filler bit.
# The MSB plane is inverted. The outputs come LSB first, output 0 first.
import json
import os
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

VEC = json.loads(Path(__file__).with_name("vectors.json").read_text())
BITS = VEC["out_bits"]
HALF = 62500  # ps, SCK is 8 MHz


def frame(x):
    return [b for p in range(12) for b in [(v & 0xFFF ^ 0x800) >> p & 1 for v in x] + [0]]


async def spi(dut, bits, read=False):
    got = []
    dut.ui_in.value = 0
    await Timer(HALF, unit="ps")
    for i, bit in enumerate(bits):
        dut.ui_in.value = bit << 3
        await Timer(HALF, unit="ps")
        if read and i < 4 * BITS:
            got.append(int(dut.uio_out.value) & 1)
        dut.ui_in.value = bit << 3 | 1 << 2
        await Timer(HALF, unit="ps")
    dut.ui_in.value = 0
    await Timer(HALF, unit="ps")
    dut.ui_in.value = 1 << 7
    await Timer(4 * HALF, unit="ps")
    words = [sum(b << i for i, b in enumerate(got[k:k + BITS])) for k in range(0, len(got), BITS)]
    return [w - (w >> BITS - 1 << BITS) for w in words]


@cocotb.test()
async def test_mlp(dut):
    frames = 1 if os.environ.get("GATES") == "yes" else int(os.environ.get("FRAMES", len(VEC["x"])))
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 1 << 7
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 60)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 60)
    for x, y in list(zip(VEC["x"], VEC["y"]))[:frames]:
        # A broken frame must not start the core or move the next frame.
        await spi(dut, frame(x)[5:200])
        assert int(dut.uo_out.value) == 1, "the core started after a broken frame"
        await spi(dut, frame(x))
        clocks = 0
        assert int(dut.uo_out.value) == 0, "the core did not start"
        while not int(dut.uo_out.value) & 1:
            await ClockCycles(dut.clk, 100)
            clocks += 100
            assert clocks < VEC["busy"] + 300, "ready did not come"
        got = await spi(dut, [0] * 56, read=True)
        assert got == y, f"got {got}, expected {y}"
