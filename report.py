"""Print area by step, hold repair and congestion as one notice."""
import glob
import json
import re
import sys

steps = sorted(glob.glob('runs/wokwi/[0-9]*-*/state_out.json'),key=lambda p:int(p.split('/')[2].split('-')[0]))
out,last = [sys.argv[1]],None
for p in steps:
    m = json.load(open(p))['metrics']
    a = m.get('design__instance__area')
    if a is not None and a != last:
        out.append(f"{p.split('/')[2]} {a:.0f} {100*(m.get('design__instance__utilization') or 0):.1f}%")
        last = a
if steps:
    out += [f'{k} {m[k]}' for k in sorted(m) if re.match(r'timing__(hold|setup)__(ws|tns)(__corner:.*)?$|route__wirelength|global_route__',k)]
for p in sorted(glob.glob('runs/wokwi/*resizertimingpostcts*/*.log')):
    t = open(p,errors='ignore').read()
    out += re.findall(r'.*(?:[Ii]nserted|hold violation|endpoints).*',t)[-6:]
    t = [l for l in t.splitlines() if re.match(r'\s*(final|\d+\*?)\s*\|',l)]
    out += t[-2:]
for p in sorted(glob.glob('runs/wokwi/*-openroad-globalrouting*/*.log')+glob.glob('runs/wokwi/*repairantennaspostgrt*/*.log')):
    out.append(p.split('/')[2])
    out += [' '.join(l.split()) for l in open(p,errors='ignore') if re.match(r'(met\d|Metal\d|Total)\b.* / ',l.strip())][-5:]
logs = sorted(glob.glob('runs/wokwi/[0-9]*-*/*.log'),key=lambda p:int(p.split('/')[2].split('-')[0]))
if logs:
    out += [logs[-1]]+[l.rstrip()[:160] for l in open(logs[-1],errors='ignore')][-6:]
print('::notice title=probe::'+'%0A'.join(out))
for p in sorted(glob.glob('runs/wokwi/*detailedrouting*/*.log')):
    t = [l.rstrip()[:120] for l in open(p,errors='ignore') if re.search(r'violations = |elapsed time|Viol/Layer|^Short|^Metal Spacing|^Total wire length =|Start .* iter|ERROR',l)]
    print('::notice title=drt::'+'%0A'.join([p]+t[-60:]))
# Where the violations are: a map of 8 x 6 fields, the bottom row last, and the nets with the most.
for p in sorted(glob.glob('runs/wokwi/*detailedrouting*/*.drc'))[:1]:
    t = open(p,errors='ignore').read()
    grid,nets = [[0]*8 for _ in range(6)],{}
    for a,b in re.findall(r'bbox = \(([\d.]+), ([\d.]+)\)',t):
        grid[min(5,int(float(b)/37.7))][min(7,int(float(a)/41.9))] += 1
    for n in re.findall(r'net:(\S+)',t):
        nets[n] = nets.get(n,0)+1
    top = sorted(nets.items(),key=lambda x:-x[1])
    print('::notice title=map::'+'%0A'.join([' '.join(f'{v:5}' for v in g) for g in grid[::-1]]+[f'{len(nets)} nets']+[f'{n} {c}' for n,c in top[:25]]))
