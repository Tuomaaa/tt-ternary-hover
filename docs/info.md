## How it works

A small neural network with hardwired weights: H32, two T matrices, weights spliced from other seeds, ROM in g4 blocks. It has 43 inputs of 12 bits,
int8 weights in the first layer, ternary weights in the other layers, and 4 outputs.
The core is bit-serial over the data and has one adder.

## How to test

Send each input as two bytes (low byte first) on ui with a pulse on uio[0].
Pulse uio[1] to start. Wait for uio[6]. Select an output with uio[3:2] and a byte
with uio[7] and uio[4].

## External hardware

A microcontroller that sends the inputs and reads the outputs.
