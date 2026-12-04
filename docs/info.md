## How it works

A small neural network controller for a nano quadrotor, trained to imitate a
nonlinear MPC (hover task). The network is [22, 32, 32, 4]: 22 int8 state inputs,
two hidden layers of 32, and 4 outputs (one per motor). Every weight is
ternary (-1, 0, +1) and is a constant in the logic. No weight memory exists.

Time-multiplexed: 1 ternary PE(s). A row counter addresses a constant case table that holds the weight codes (the table is logic, a ROM). Activations sit in circular shift buffers.

After each hidden layer a shared serial unit requantizes the accumulator to
0..127: y = clamp(((acc * m + 2^(n-1)) >> n) + b, 0, 127), with per-neuron
constants m, n, b in a small constant table. The output layer gives raw
14-bit signed accumulators. The host applies the output scale.

One inference takes about 3270 clock cycles (65.4 us at 50 MHz).

## How to test

1. Reset. Set uio[0] (in_valid) and uio[1] (start) low.
2. For each of the 22 inputs: put the int8 value on ui_in, then pulse
   in_valid (low, high, low). Hold ui_in while in_valid is high. Each pulse
   must last at least 3 clock cycles.
3. Pulse start. busy (uio[5]) goes high. Wait for done (uio[6]).
4. For each output k = 0..3: set out_sel (uio[3:2]) = k. With hi_byte
   (uio[4]) low, uo_out is bits 7..0. With hi_byte high, uo_out is the upper
   bits, sign extended.

The weights in this build are a random ternary network of the same shape
(35 % zeros). The trained hover weights replace them before submission.

## External hardware

None. The RP2040 on the demo board (or any MCU) drives the pins. For a
hardware-in-the-loop test, a PC simulates the quadrotor and sends the state
through the RP2040.
