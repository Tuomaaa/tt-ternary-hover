"""Find the first unknown values in a gate-level run. xtrace.py NETLIST VCD START_NS

Prints the flip-flops that are unknown at START_NS and the first nets that change from known to unknown after it,
each with its driver cell and the values at the inputs of that cell.
"""
import re
import sys
from collections import Counter

net_text = re.sub(r'//.*|\(\*.*?\*\)|/\*.*?\*/','',open(sys.argv[1]).read())
clean = lambda n:n.strip().lstrip('\\').replace(' ','')
OUT = ('Q','Q_N','X','Y','GCLK','L_HI','L_LO','HI','LO','COUT','SUM')
driver,loads = {},Counter()
for m in re.finditer(r'\b(sg13\w+|sky130\w+)\s+(\\\S+\s|\w+)\s*\((.*?)\);',net_text,re.S):
    pins = {p:clean(n) for p,n in re.findall(r'\.(\w+)\s*\(([^()]*)\)',m[3])}
    for p,n in pins.items():
        if p not in OUT: loads[n] += 1
    for p in OUT:
        if p in pins:
            driver[pins[p]] = (m[1].split('__')[-1].replace('sg13cmos5l_',''),clean(m[2]),{k:v for k,v in pins.items() if k not in OUT and k not in ('VDD','VSS','VPWR','VGND','VPB','VNB')})
seq = {n for n,d in driver.items() if re.match(r's?df|dl|lgcp|ed',d[0])}

names,value,unit,now = {},{},1.0,0.0
start,first = float(sys.argv[3]),[]
shown = False
def snapshot():
    x = [n for n in seq if value.get(n,'x') == 'x']
    group = Counter(re.sub(r'\[\d+\]','',n) for n in x)
    print(f'{len(driver)} cells, {len(seq)} flip-flops and gates, {len(x)} unknown at {start} ns')
    print('groups',dict(group.most_common(25)))
    # Nets that are unknown although all inputs of their driver are known, and nets without a driver cell.
    root = [n for n in loads if value.get(n) == 'x' and (n not in driver or (n not in seq and all(value.get(i) in ('0','1') for i in driver[n][2].values())))]
    print('roots',len(root),[(n,driver.get(n,('no driver',))[0],loads[n]) for n in root[:12]])
with open(sys.argv[2],errors='replace') as f:
    head = True
    for line in f:
        if head:
            if '$timescale' in line:
                t = line if '1' in line else next(f)
                m = re.search(r'(\d+)\s*(\w+)',t.replace('$timescale',''))
                unit = int(m[1])*{'ns':1,'ps':1e-3,'us':1e3}[m[2]]
            elif line.startswith('$var'):
                p = line.split()
                names.setdefault(p[3],[]).append(clean(''.join(p[4:-1])))
            elif '$enddefinitions' in line: head = False
            continue
        if line[0] == '#':
            now = int(line[1:])*unit
            if now > start and not shown:
                shown = True
                snapshot()
            if len(first) > 40: break
            continue
        if line[0] in '01xzXZ':
            v,k = line[0].lower(),line[1:].strip()
        elif line[0] == 'b':
            v,k = line[1:].split()
            v = 'x' if 'x' in v else v
        else: continue
        for n in names.get(k,()):
            if shown and v == 'x' and value.get(n) in ('0','1'): first.append((now,n))
            value[n] = v
for t,n in first[:14]:
    d = driver.get(n)
    print(f'{t:.2f} {n}',f'<- {d[0]} {d[1]} '+' '.join(f'{p}={v}:{value.get(v,"?")}' for p,v in d[2].items()) if d else '(no driver found)')
