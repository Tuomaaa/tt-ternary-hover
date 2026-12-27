"""Build and run spi_long.cpp with Verilator. This script runs on a GitHub runner, in the root of a test branch.

  spi_long_run.py rtl SHARD SHARDS SECONDS          all vectors on the RTL that goes to synthesis
  spi_long_run.py mutants SHARD SHARDS              break the RTL on purpose. The test must see each fault.
  spi_long_run.py flips N                           flip N single bits of the ROM
  spi_long_run.py gates SHARD SHARDS SECONDS        the netlist after place and route, from tt_submission/
"""
import json
import os
import random
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOP = 'tt_um_ternary_mlp_hover'
RTL = [ROOT/'src/project.v',ROOT/'src/mlp.v']
CPUS = os.cpu_count()
GATE = '''module sky130_fd_sc_hd__dlclkp_1 (input CLK, input GATE, output GCLK);
  reg held;
  always_latch if (!CLK) held = GATE;
  assign GCLK = CLK & held;
endmodule
'''
# Fault name, text of the RTL, faulty text.
FAULTS = [
    ('SPI ignores cs_n','!busy && !cs_s[1] && sck_s[1]','!busy && sck_s[1]'),
    ('SPI listens during a run','wire tick = !busy && ','wire tick = '),
    ('SPI uses the falling edge','sck_s[1] && !sck_s[2]','!sck_s[1] && sck_s[2]'),
    ('MOSI without synchronizer','busy ? x[0] : mosi_s[1]','busy ? x[0] : mosi'),
    ('cs_n does not clear the counters','!busy && (cs_s[1] || tail)','!busy && tail'),
    ('counters stay after the last bit','!busy && (cs_s[1] || tail)','!busy && cs_s[1]'),
    ('no cancel of the carry -1','add && n == 0 && col == 0 && acc[C-1]',"1'b0"),
    ('cancel of the carry in each plane','add && n == 0 && col == 0 && acc[C-1]','add && col == 0 && acc[C-1]'),
    ('weight without sign','{{SUM{weight[WB-1]}},weight}',"{{SUM{1'b0}},weight}"),
    ('accumulator without sign','{{SUM{acc[C-1]}},acc}',"{{SUM{1'b0}},acc}"),
    ('bias without sign','n < NB ? bias[n] : bias[NB-1]',"n < NB ? bias[n] : 1'b0"),
    ('bias carry','(bias_carry && (acc[0] || bias_bit))','(bias_carry && (acc[0] && bias_bit))'),
    ('no bias carry','(acc[0] && bias_bit) || (bias_carry && (acc[0] || bias_bit))',"1'b0"),
    ('sum bit without bias carry','acc[0] ^ bias_bit ^ bias_carry','acc[0] ^ bias_bit'),
    ('tie rounds up','guard_bit && (!hit || on || sticky || total[0])','guard_bit'),
    ('tie rounds down','guard_bit && (!hit || on || sticky || total[0])','guard_bit && (!hit || on || sticky)'),
    ('rounding without sticky','(!hit || on || sticky || total[0])','(!hit || on || total[0])'),
    ('no rounding','guard_bit && (!hit || on || sticky || total[0])',"1'b0"),
    ('rounding carry lost','guard_bit <= total[0] && carry;',"guard_bit <= 1'b0;"),
    ('sticky forgets the guard bit','sticky || guard_bit || (full && total[0])','sticky || (full && total[0])'),
    ('sticky forgets the old value','sticky || guard_bit || (full && total[0])','guard_bit || (full && total[0])'),
    ('no saturation above 255','sticky || guard_bit || (full && total[0])','sticky || guard_bit'),
    ('no saturation','(r | {7{sticky}})','r'),
    ('negative values pass','{7{!sum_bit}} & (r','(r'),
    ('result starts from 0',"clear ? 7'h40","clear ? 7'h00"),
    ('result never full','full <= r[0];',"full <= 1'b0;"),
    ('state not clear before a run','wire clear = save || !busy;','wire clear = save;'),
    ('shift too small by 1','wire hit = n == shift;','wire hit = n+1 == shift;'),
    ('T matrices exchanged','!first_layer && !final_layer && !layer[0]','!first_layer && !final_layer && layer[0]'),
    ('only one T matrix',"!first_layer && !final_layer && !layer[0]","1'b0"),
    ('activation rings exchanged','layer[0] ? a[0] : b[0]','layer[0] ? b[0] : a[0]'),
    ('input ring does not turn','busy ? x[0] : mosi_s[1]',"busy ? 1'b0 : mosi_s[1]"),
    ('last input ignored','col == (first_layer ? 43 : H)','col == (first_layer ? (busy ? 42 : 43) : H)'),
    ('last row skipped','final_layer ? 3 : H-1','final_layer ? 3 : H-2'),
    ('12 output bits','final_layer && n < OW)','final_layer && n < OW-1)'),
    ('reset does not clear the layer','            layer <= 0;\n            row <= 0;','            row <= 0;'),
    ('reset does not clear the row','            layer <= 0;\n            row <= 0;','            layer <= 0;'),
    ('product shifts during additions','product(clk,!add,',"product(clk,1'b1,"),
]
UDP = '''
module ihp_latch (output reg q, input v, clk, d); always_latch if (clk) q = d; endmodule
module ihp_dff (output reg q, input v, clk, d, xcr); always @(posedge clk) q <= d; endmodule
module ihp_dff_r (output reg q, input v, clk, d, r, xcr); always @(posedge clk or posedge r) if (r) q <= 0; else q <= d; endmodule
module ihp_dff_s (output reg q, input v, clk, d, s, xcr); always @(posedge clk or posedge s) if (s) q <= 1; else q <= d; endmodule
module ihp_mux2 (output z, input a, b, s); assign z = s ? b : a; endmodule
module ihp_mux4 (output z, input a, b, c, d, s0, s1); assign z = s1 ? (s0 ? d : c) : (s0 ? b : a); endmodule
module sky130_fd_sc_hd__udp_dff$P (output reg q, input d, clk); always @(posedge clk) q <= d; endmodule
module sky130_fd_sc_hd__udp_dff$PR (output reg q, input d, clk, r); always @(posedge clk or posedge r) if (r) q <= 0; else q <= d; endmodule
module sky130_fd_sc_hd__udp_dff$PS (output reg q, input d, clk, s); always @(posedge clk or posedge s) if (s) q <= 1; else q <= d; endmodule
module sky130_fd_sc_hd__udp_dlatch$P (output reg q, input d, gate); always_latch if (gate) q = d; endmodule
module sky130_fd_sc_hd__udp_mux_2to1 (output x, input a0, a1, s); assign x = s ? a1 : a0; endmodule
module sky130_fd_sc_hd__udp_mux_2to1_N (output y, input a0, a1, s); assign y = ~(s ? a1 : a0); endmodule
module sky130_fd_sc_hd__udp_mux_4to2 (output x, input a0, a1, a2, a3, s0, s1); assign x = s1 ? (s0 ? a3 : a2) : (s0 ? a1 : a0); endmodule
'''


def say(text, kind='notice'):
    print(f'::{kind}::{text}',flush=True)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            f.write(f'- {text}\n')


def build(name, sources, *flags, opt='-O2'):
    dest = ROOT/'build'/name
    dest.mkdir(parents=True,exist_ok=True)
    cmd = ['verilator','--cc','--exe','--build','-j',str(CPUS),'--no-timing','-Wno-fatal','-Wno-lint','-Wno-style','--x-assign','unique',
           '--x-initial','unique','-O3','--top-module',TOP,'--Mdir',str(dest),'-CFLAGS',f'{opt} -std=c++20',*flags,
           *map(str,sources),str(ROOT/'spi_long.cpp'),'-o','test']
    r = subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode:
        sys.exit(f'{name}: {(r.stdout+r.stderr)[-6000:]}')
    return dest/'test'


def run(exe, *args):
    r = subprocess.run([str(exe),str(ROOT/'vectors.bin'),*map(str,args)],capture_output=True,text=True)
    return r.returncode,(r.stdout+r.stderr[-500:]).strip()


def shards(exe, label, shard, total, seconds, n=10**9):
    """Each processor takes its own part of the vectors."""
    step = total*CPUS
    with ThreadPoolExecutor(CPUS) as pool:
        rows = list(pool.map(lambda i:run(exe,shard*CPUS+i,step,n,1000+shard*CPUS+i,seconds),range(CPUS)))
    good = all(c == 0 for c,_ in rows)
    sums = {}
    for _,text in rows:
        for k,v in re.findall(r'\| ([a-z -]+?) (\d+)(?= \||$)',text):
            sums[k] = sums.get(k,0)+int(v)
        print(text,flush=True)
    say(f'{label} shard {shard}: {"PASS" if good else "FAIL"} '+', '.join(f'{k} {v}' for k,v in sorted(sums.items())),'notice' if good else 'error')
    if not good:
        say(' / '.join(t.replace('\n',' ; ')[:400] for c,t in rows if c),'error')
    return good


def rtl_sources():
    (ROOT/'build').mkdir(exist_ok=True)
    gate = ROOT/'build/gate.v'
    gate.write_text(GATE)
    return gate


def mutants(shard, total):
    gate,text = rtl_sources(),RTL[1].read_text()
    todo = [(i,f) for i,f in enumerate(FAULTS)][shard::total]
    missed = []
    for i,(name,old,new) in todo:
        top = text.index('module tthov_mlp_top')
        assert text.count(old,top) >= 1,name
        src = ROOT/f'build/fault{i}.v'
        src.write_text(text[:top]+text[top:].replace(old,new))
        exe = build(f'fault{i}',[gate,RTL[0],src],'-DSYNTHESIS',opt='-O1')
        with ThreadPoolExecutor(CPUS) as pool:
            rows = list(pool.map(lambda k:run(exe,k,97,500,77+k,60),range(CPUS)))
        found = [t for c,t in rows if c]
        print(name,'|',(found or ['NOT FOUND '+rows[0][1]])[0].replace('\n',' ; ')[:230],flush=True)
        if not found:
            missed.append(name)
    say(f'faults shard {shard}: found {len(todo)-len(missed)} of {len(todo)}'+(f'. Missed: {", ".join(missed)}' if missed else ''),'warning' if missed else 'notice')


def flips(n):
    text = RTL[1].read_text()
    top = text.index('module tthov_mlp_top')
    head,body = text[:top],text[top:]
    w_addr,c_addr = re.search(r'tthov_weights wr\((\{.*?\}),weight\);',body)[1],re.search(r'tthov_constants cr\((\{.*?\}),\{shift,mult,bias\}\);',body)[1]
    body = body.replace(f'tthov_weights wr({w_addr},weight);',f'''reg [31:0] flip_w /*verilator public_flat_rw*/, flip_c /*verilator public_flat_rw*/, flip_b /*verilator public_flat_rw*/;
    wire [WB-1:0] weight_rom;
    tthov_weights wr({w_addr},weight_rom);
    assign weight = weight_rom ^ ({{18'b0,{w_addr}}} == flip_w ? WB'(1) << flip_b : WB'(0));''')
    body = body.replace(f'tthov_constants cr({c_addr},{{shift,mult,bias}});',f'''wire [SW+MW+NB-1:0] const_rom;
    tthov_constants cr({c_addr},const_rom);
    assign {{shift,mult,bias}} = const_rom ^ ({{24'b0,{c_addr}}} == flip_c ? (SW+MW+NB)'(1) << flip_b : (SW+MW+NB)'(0));''')
    assert body.count('flip_c ?') == 1 and body.count('flip_w ?') == 1
    src = ROOT/'build/flip.v'
    gate = rtl_sources()
    src.write_text(head+body)
    exe = build('flip',[gate,RTL[0],src],'-DSYNTHESIS','-DFLIP','-CFLAGS','-DFLIP')
    ok,out = run(exe,0,1,40,5,60)
    assert ok == 0,out
    rng = random.Random(1227)
    jobs = []
    for _ in range(n):
        kind = rng.choice(['L1','T first','T second','W4'])
        row,col,bit = rng.randrange(40),rng.randrange(40),rng.randrange(2)
        sel = {'L1':2,'T first':0,'T second':3,'W4':1}[kind]
        if kind == 'L1':
            col,bit = rng.randrange(43),rng.randrange(8)
        if kind == 'W4':
            row = rng.randrange(4)
        jobs.append((kind,sel<<12|row<<6|col,0xffffffff,bit))
    for _ in range(n//4):
        # Shift, multiplier and bias. The low multiplier bits change the result very seldom.
        layer,bit = rng.choice([2,0,3]),rng.randrange(43)
        kind = 'bias' if bit < 22 else 'multiplier, high half' if bit >= 30 and bit < 38 else 'multiplier, low half' if bit < 30 else 'shift'
        jobs.append((kind,0xffffffff,layer<<6|rng.randrange(40),bit))

    def one(job):
        kind,a,c,b = job
        for part in range(3):
            code,_ = run(exe,part*331,7,150,part,60,a,c,b)
            if code:
                return kind,True,job
        return kind,False,job
    with ThreadPoolExecutor(CPUS) as pool:
        rows = list(pool.map(one,jobs))
    kinds = sorted({r[0] for r in rows})
    say('single ROM bits, seen within 450 runs: '+', '.join(f'{k} {sum(r[1] for r in rows if r[0]==k)} of {sum(r[0]==k for r in rows)}' for k in kinds))
    for r in rows:
        if not r[1]:
            print('not seen',r,flush=True)


def gates():
    pdk = json.loads((ROOT/'tt_submission/pdk.json').read_text())['PDK']
    lib = Path(os.environ['PDK_ROOT'])/pdk/'libs.ref'
    lib = lib/('sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v' if 'sky130' in pdk else f'{pdk[4:]}_stdcell/verilog/{pdk[4:]}_stdcell.v')
    net = next(iter((ROOT/'tt_submission').glob('*.v'))).read_text()
    net = re.sub(r'\.(VPWR|VGND|VPB|VNB|VDD|VSS|VDPWR)\s*\(\s*\w*\s*\)\s*,?','',net)
    net = re.sub(r',(\s*\))',r'\1',net)
    (ROOT/'build').mkdir(exist_ok=True)
    pre = subprocess.run(['verilator','-E','-P','-DFUNCTIONAL','-DUNIT_DELAY=',str(lib)],capture_output=True,text=True)
    if pre.returncode:
        sys.exit(pre.stderr[-3000:])
    text = re.sub(r'//.*','',pre.stdout)
    models = {m[1]:m[0] for m in re.finditer(r'\bmodule\s+([\w$]+).*?\bendmodule',text,re.S)}
    need,todo = set(),{w for w in set(re.findall(r'^\s*([\w$]+)\s+[\\\w]',net,re.M)) if w in models}
    cells = len(re.findall(r'^\s*(?:sky130_fd_sc_hd__|sg13cmos5l_)\w+\s+\S+',net,re.M))
    while todo:
        name = todo.pop()
        need.add(name)
        todo |= {w for w in set(re.findall(r'[\w$]+',models[name])) if w in models}-need
    out = []
    for name in sorted(need):
        body = re.sub(r'\bspecify\b.*?\bendspecify\b','',models[name],flags=re.S)
        n = iter(range(99))
        body = re.sub(r'\b(ihp_\w+)\s*\(',lambda m:f'{m[1]} u{next(n)} (',body)   # a module needs an instance name
        pins = sorted(set(re.findall(r'\bdelayed_(\w+)',body)))
        body = body.replace('endmodule',''.join(f'  assign delayed_{p} = {p};\n' for p in pins)+'endmodule')
        out.append(body)
    (ROOT/'build/cells.v').write_text('\n'.join(out)+UDP)
    (ROOT/'build/net.v').write_text(net)
    print(pdk,cells,'cells,',len(need),'cell models',flush=True)
    return pdk,build('gates',[ROOT/'build/cells.v',ROOT/'build/net.v'])


def main():
    mode,*args = sys.argv[1:]
    print(subprocess.run(['verilator','--version'],capture_output=True,text=True).stdout.strip(),CPUS,'processors',flush=True)
    if mode == 'mutants':
        return mutants(*map(int,args))
    if mode == 'flips':
        return flips(int(args[0]))
    t = time.time()
    if mode == 'gates':
        label,exe = gates()
    else:
        label,exe = 'RTL',build('rtl',[rtl_sources(),*RTL],'-DSYNTHESIS')
    print(f'built in {time.time()-t:.0f} s',flush=True)
    code,out = run(exe,0,1,2,1,300)
    print('smoke test:',out,flush=True)
    sys.exit(not shards(exe,label,int(args[0]),int(args[1]),float(args[2])))


if __name__ == '__main__':
    main()
