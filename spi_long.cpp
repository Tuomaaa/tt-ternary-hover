// Long random test of the SPI core with Verilator. The same source drives the RTL and the netlist of a layout.
//
//   test VECTORS FIRST STEP COUNT SEED SECONDS [LIMIT]
//
// Takes the vectors FIRST, FIRST+STEP, ... The host has a random SCK period, duty cycle, phase and jitter for each frame.
// Between the frames it sends traffic for other chips, broken frames, transfers during a run, transfers over the end of a run, and resets.
// Each 64 vectors a new chip starts with random values in all registers. Prints one line with PASS or FAIL.
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <chrono>
#include <map>
#include <memory>
#include <random>
#include <string>
#include <vector>
#include "Vtt_um_ternary_mlp_hover.h"
#include "verilated.h"
#ifdef FLIP
#include "Vtt_um_ternary_mlp_hover___024root.h"
#endif

static const int64_t CLK = 20000;   // ps. The logic only sees the ratio to SCK.
static const int RUN = getenv("RUN_CLOCKS") ? atoi(getenv("RUN_CLOCKS")) : 73284, OW = 13;
static std::mt19937_64 rng;
static int64_t pick(int64_t a, int64_t b) { return a+int64_t(rng()%uint64_t(b-a+1)); }
static bool chance(double p) { return (rng()>>11)*0x1p-53 < p; }

struct Vec { uint8_t frame[66]; int16_t y[4]; bool bit(int i) const { return frame[i>>3]>>(7-(i&7))&1; } };

static std::map<std::string,long> count;
static int bad = 0;
static void fail(const char* what, long id, long a = 0, long b = 0) {
    if (bad++ < 5) printf("FAIL %s, vector %ld, got %ld want %ld\n",what,id,a,b);
}

struct Chip {
    std::unique_ptr<VerilatedContext> ctx;
    std::unique_ptr<Vtt_um_ternary_mlp_hover> dut;
    int64_t t = 0, edge = 0, cycles = 0;
    int sck = 0, mosi = 0, cs = 1, rst = 0;
    uint8_t miso[16] = {};
    long busy = 0;          // length of the present or the last run
    bool ready = true;

    explicit Chip(int seed) : ctx(new VerilatedContext) {
        ctx->randReset(2);
        ctx->randSeed(seed);
        dut.reset(new Vtt_um_ternary_mlp_hover(ctx.get()));
#ifdef FLIP
        extern uint32_t flip_a, flip_c, flip_b;
        dut->rootp->tt_um_ternary_mlp_hover__DOT__core__DOT__flip_w = flip_a;
        dut->rootp->tt_um_ternary_mlp_hover__DOT__core__DOT__flip_c = flip_c;
        dut->rootp->tt_um_ternary_mlp_hover__DOT__core__DOT__flip_b = flip_b;
#endif
        dut->ena = 1; dut->uio_in = uint8_t(rng()); dut->clk = 0;
        drive(); dut->eval();
        wait(pick(2,40)*CLK+pick(0,CLK));
        reset(1);
        wait(pick(2,40)*CLK);
    }
    ~Chip() { dut->final(); }
    void drive() { dut->ui_in = uint8_t(cs<<7|mosi<<3|sck<<2|(noise&0x73)); dut->rst_n = rst; }
    int noise = 0;          // the unused input pins
    // The reset is asynchronous, so it must reach the chip between two clock edges.
    void reset(int v) { rst = v; drive(); dut->eval(); }
    void clock() {
        drive(); dut->eval();
        dut->clk = 1; dut->eval();
        bool now = dut->uo_out&1;
        if (!now) busy = ready ? 1 : busy+1;
        ready = now;
        miso[++cycles&15] = dut->uio_out&1;
        dut->clk = 0; dut->eval();
        if (!(cycles&255)) noise = int(rng());
    }
    // Clock edges are at multiples of CLK.
    void until(int64_t to) { while ((edge+1)*CLK <= to) { edge++; clock(); } t = to; }
    void wait(int64_t d) { until(t+d); }
    // The pin value that left the chip `trip` ago.
    int see(int64_t trip) { int64_t back = edge-(t-trip)/CLK; return back > 15 ? -1 : miso[(cycles-back)&15]; }
};

struct Host {
    Chip& c;
    std::vector<int> got;
    int64_t high, low, trip; bool jitter;
    void speed() {
        trip = pick(5000,60000);
        int kind = int(pick(0,3));
        // Limit: 2 clocks high, 2 clocks low, and 3 clocks plus the delay for the way back.
        high = pick(2*CLK+200, kind == 0 ? 2*CLK+4000 : kind == 3 ? 12*CLK : 4*CLK);
        low = pick(2*CLK+200, kind == 0 ? 2*CLK+4000 : kind == 3 ? 12*CLK : 4*CLK);
        if (high+low < 3*CLK+trip+1000) low = 3*CLK+trip+1000-high;
        jitter = chance(.5);
    }
    template <class F> void frame(int bits, F data) {
        speed();
        got.clear();
        c.cs = 0;
        c.wait(pick(CLK+500,8*CLK));
        for (int i = 0; i < bits; i++) {
            c.mosi = data(i);
            c.wait(low+(jitter ? pick(0,CLK) : 0));
            c.sck = 1;
            if (i < 4*OW) got.push_back(c.see(trip));
            c.wait(high+(jitter ? pick(0,CLK) : 0));
            c.sck = 0;
        }
        c.wait(pick(0,6*CLK));
        c.cs = 1;
        c.mosi = int(rng()&1);
        c.wait(pick(2*CLK+500,20*CLK));
        if (chance(.2)) other();
    }
    void other() {                                      // SCK and MOSI of another chip on the bus, while cs is high
        speed();
        for (int i = int(pick(1,150)); i--;) {
            c.mosi = int(rng()&1);
            c.wait(low);
            c.sck = 1;
            c.wait(high);
            c.sck = 0;
        }
        c.wait(pick(2*CLK+500,9*CLK));
        count["bus traffic for another chip"]++;
    }
    void junk(int bits) { frame(bits,[](int) { return int(rng()&1); }); }
};

static void compare(const std::vector<int>& got, const Vec& v, long id) {
    for (int k = 0; k < 4; k++) {
        int r = 0;
        for (int i = 0; i < OW; i++) r |= (got[k*OW+i]&1)<<i;
        r = (r^4096)-4096;
        if (r != v.y[k]) fail("output",id,r,v.y[k]);
    }
    count["results"]++;
}

#ifdef FLIP
uint32_t flip_a = ~0u, flip_c = ~0u, flip_b = 0;
#endif

int main(int argc, char** argv) {
    if (argc < 7) return 2;
    long first = atol(argv[2]), step = atol(argv[3]), n = atol(argv[4]), seed = atol(argv[5]);
    double seconds = atof(argv[6]);
#ifdef FLIP
    if (argc > 9) { flip_a = strtoul(argv[7],0,0); flip_c = strtoul(argv[8],0,0); flip_b = strtoul(argv[9],0,0); }
#endif
    std::vector<Vec> all;
    FILE* f = fopen(argv[1],"rb");
    if (!f) return 2;
    for (uint8_t raw[74]; fread(raw,1,74,f) == 74;) {
        Vec v;
        for (int i = 0; i < 66; i++) v.frame[i] = raw[i];
        for (int k = 0; k < 4; k++) v.y[k] = int16_t(raw[66+2*k]|raw[67+2*k]<<8);
        all.push_back(v);
    }
    fclose(f);
    rng.seed(seed*1000003+first);
    auto start = std::chrono::steady_clock::now();
    std::unique_ptr<Chip> chip;
    long waiting = -1, done = 0;     // the vector whose result is still in the chip
    for (long id = first; done < n && id < long(all.size()) && bad < 5; id += step) {
        if (std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count() > seconds) break;
        const Vec& v = all[id];
        if (done%64 == 0) { chip.reset(new Chip(int(rng()%2147483646+1))); waiting = -1; count["power-ups"]++; }
        Host host{*chip};
        for (bool sent = false; !sent;) {
            if (waiting >= 0 && chance(.5)) {           // read alone, with 7 bytes or exactly 52 bits
                host.junk(chance(.7) ? 56 : 52);
                compare(host.got,all[waiting],waiting);
                waiting = -1;
                count["short reads"]++;
            }
            if (waiting < 0) while (chance(.15)) {      // broken frames must not start the core
                host.junk(int(pick(1,527)));
                chip->wait(8*CLK);
                if (!chip->ready) fail("start after a broken frame",id);
                count["broken frames"]++;
            }
            if (chance(.02)) {                          // reset while the host is idle or in a frame
                bool inside = chance(.5);
                if (inside) { chip->cs = 0; chip->wait(3*CLK); for (int i = int(pick(1,400)); i--;) { chip->sck ^= 1; chip->wait(3*CLK); } }
                chip->reset(0); chip->wait(pick(2000,2*CLK));
                chip->sck = 0; chip->cs = 1; chip->wait(pick(CLK,9*CLK));
                chip->reset(1); chip->wait(pick(3*CLK,9*CLK));
                waiting = -1;
                count["resets outside a run"]++;
            }
            host.frame(528,[&](int i) { return int(v.bit(i)); });
            if (waiting >= 0) { compare(host.got,all[waiting],waiting); waiting = -1; count["reads in the next frame"]++; }
            chip->wait(4*CLK);
            if (chip->ready) { fail("no start",id); break; }
            sent = true;
            if (chance(.02)) {                          // reset during a run, then the same vector again
                chip->wait(pick(0,72000)*CLK);
                chip->reset(0); chip->wait(pick(2000,9*CLK));
                chip->reset(1); chip->wait(pick(CLK,9*CLK));
                if (!chip->ready) fail("busy after a reset",id);
                sent = false;
                count["resets during a run"]++;
            }
        }
        if (bad) break;
        bool lost = false;
        while (!chip->ready && chance(.25)) {           // transfers during a run have no effect
            chip->wait(pick(0,20000)*CLK);
            if (chip->busy > 58000) break;
            host.junk(int(pick(1,chance(.5) ? 60 : 528)));
            count["transfers during a run"]++;
        }
        if (chance(.15) && chip->busy < RUN-1400) {     // a transfer in the last layer (1244 clocks), which gives the output bits
            chip->wait((RUN-chip->busy-pick(320,1300))*CLK);
            host.junk(int(pick(1,8)));
            count["transfers during the last layer"]++;
        }
        if (chance(.02) && chip->busy < RUN-200) {      // a transfer over the end destroys the result, but not the next run
            chip->wait((RUN-chip->busy-pick(5,150))*CLK);
            host.junk(int(pick(200,500)));
            lost = true;
            count["transfers over the end"]++;
        }
        int64_t limit = chip->t+80000*CLK;
        while (!chip->ready && chip->t < limit) chip->wait(CLK);
        if (!chip->ready) fail("no end",id);
        if (chip->busy != RUN) fail("length of a run",id,chip->busy,RUN);
        if ((chip->dut->uo_out&0xfe) || (chip->dut->uio_out&0xfe) || chip->dut->uio_oe != 0xff) fail("pins",id);
        waiting = lost ? -1 : id;
        if (chance(.2)) { chip->wait(pick(1,9*CLK)); host.other(); }     // the result must stay
        chip->wait(pick(0,chance(.1) ? 3000 : 60)*CLK+pick(0,CLK));
        done++;
        count["runs"]++;
    }
    if (waiting >= 0 && !bad) { Host host{*chip}; host.junk(56); compare(host.got,all[waiting],waiting); }
    printf("%s",bad ? "FAIL" : "PASS");
    for (auto& [k,v] : count) printf(" | %s %ld",k.c_str(),v);
    printf(" | %.0f s\n",std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count());
    return bad ? 1 : 0;
}
