## How it works

A small neural network with hardwired weights: H40, two T matrices, trial weights (seed 3), ROM in g4 blocks, SPI. It has 43 inputs of 12 bits,
int8 weights in the first layer, ternary weights in the other layers, and 4 outputs.
The core is bit-serial over the data and has one adder.

## How to test

Use SPI mode 0. SCK must be slower than clk/5. Send one frame of 528 bits (66 bytes) in 12 planes,
LSB plane first. Plane p has bit p of input 0 to input 42 and then one filler bit. Invert the bits of the
last plane. The core starts after the last bit, and uo[0] goes low. When uo[0] is high again,
the next transfer gives the outputs on MISO: output 0 to output 3, 13 bits each, LSB first.
A transfer of 7 bytes is sufficient to read them. It does not start the core.

## External hardware

A microcontroller that sends the inputs and reads the outputs.
