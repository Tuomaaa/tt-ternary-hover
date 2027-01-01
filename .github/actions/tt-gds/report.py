"""Print the layout metrics of the last completed step and the routing history."""
import glob
import json
import re

KEYS = re.compile(r'design__instance__(area|count|utilization)(__stdcell)?$|design__core__area$|route__drc_errors$|'
                  r'route__wirelength$|route__antenna_violation__count$|antenna__violating__nets$|magic__drc_error__count$|'
                  r'klayout__drc_error__count$|design__lvs_error__count$|timing__(setup|hold)__(ws|tns|wns)$|'
                  r'timing__(setup|hold)__ws__corner:.*|power__total$|design__max_(slew|cap)_violation__count$')
steps = sorted(glob.glob('runs/wokwi/[0-9]*-*/state_out.json'),key=lambda p:int(p.split('/')[2].split('-')[0]))
last = steps[-1] if steps else ''
metrics = json.load(open(last))['metrics'] if steps else {}
text = [f'last step {last.split("/")[2] if last else "none"}']
text += [f'{k} {v}' for k,v in sorted(metrics.items()) if KEYS.match(k)]
print('::notice title=metrics::'+'%0A'.join(text))
area = []
for p in steps:
    a = json.load(open(p))['metrics'].get('design__instance__area')
    if a is not None and (not area or area[-1][1] != a):
        area.append((p.split('/')[2],a))
print('::notice title=area by step::'+'%0A'.join(f'{n} {a:.0f}' for n,a in area))
route = []
for p in sorted(glob.glob('runs/wokwi/*detailedrouting*/*.log')):
    route += re.findall(r'Start \d+\w* optimization iteration|Completing 100% with \d+ violations|number of violations = \d+',open(p).read(),re.I)
print('::notice title=detailed routing::'+'%0A'.join(route[-200:] or ['not reached']))
logs = sorted(glob.glob('runs/wokwi/[0-9]*-*/*.log'),key=lambda p:int(p.split('/')[2].split('-')[0]))
tail = [l.rstrip()[:200] for l in open(logs[-1],errors='ignore')][-25:] if logs else []
print('::notice title=last log::'+'%0A'.join(logs[-1:]+tail))
over = []
for p in sorted(glob.glob('runs/wokwi/*globalrouting*/*.log')):
    over += [' '.join(l.split()) for l in open(p) if re.match(r'\s*(met\d|li1|Metal\d|TopMetal\d|Total)\b.*\d',l)]
print('::notice title=global routing::'+'%0A'.join(over[-14:] or ['not reached']))
paths = []
for p in glob.glob('runs/wokwi/*stapostpnr*/*/max.rpt'):
    text = open(p,errors='ignore').read()
    slack = re.search(r'(-?\d+\.\d+)\s+slack',text)
    if slack:
        paths.append((float(slack[1]),p.split('/')[-2],text[:slack.end()]))
if paths:
    slack,corner,text = min(paths)
    # One line for each cell output: time, delay, pin, cell and the net if it has a name. An annotation holds 4,096 characters.
    lines = text.splitlines()
    path = [l for l in lines if l.startswith(('Startpoint','Endpoint'))]
    for l,after in zip(lines,lines[1:]+['']):
        cell = re.search(r'(\S+)\s+(\S+) [\^v] (\S+/[A-Z]+\d?(?:_N)?) \((\S+)\)$',l.rstrip())
        net = re.match(r'\s+(\S+) \(net\)',after)
        if cell and net:
            name = net[1] if '.' in net[1] else ''
            path.append(' '.join([f'{float(cell[2]):.2f} {float(cell[1]):.2f}',cell[3],re.sub(r'.*__','',cell[4]),name]))
        elif re.search(r'setup time|clock uncertainty|arrival|required|slack',l):
            path.append(' '.join(l.split()))
    print(f'::notice title=worst setup path::{corner} {slack}%0A'+'%0A'.join(path))
nets = sorted(glob.glob('runs/wokwi/[0-9]*-*/*.nl.v'),key=lambda p:int(p.split('/')[2].split('-')[0]))
cells = re.findall(r'^\s*(\w*(?:dly|buf)\w*)\s+\S+\s*\(',open(nets[-1]).read(),re.M) if nets else []
print('::notice title=buffers and delay cells::'+'%0A'.join(f'{c} {cells.count(c)}' for c in sorted(set(cells))))
errors = []
for p in ['runs/wokwi/error.log','runs/wokwi/flow.log']:
    try:
        errors += [l.strip()[:300] for l in open(p) if 'ERROR' in l or p.endswith('error.log')]
    except FileNotFoundError:
        pass
print('::notice title=errors::'+'%0A'.join(errors[-20:] or ['none']))
