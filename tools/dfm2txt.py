"""Carve RCDATA resources (ranges from REA inspect-pe-resources evidence) and dump Delphi binary DFMs as text."""
import json, struct, sys, os
exe, evidence, outdir = sys.argv[1:4]
data = open(exe, 'rb').read()
res = json.load(open(evidence))['normalized_result']['resources']

class R:
    def __init__(s, b): s.b = b; s.p = 0
    def u8(s): v = s.b[s.p]; s.p += 1; return v
    def take(s, n): v = s.b[s.p:s.p+n]; s.p += n; return v
    def sstr(s): return s.take(s.u8()).decode('latin-1')
    def i32(s): return struct.unpack('<i', s.take(4))[0]

def value(r, ind):
    t = r.u8()
    if t == 0: return None
    if t == 1:
        items = []
        while r.b[r.p] != 0: items.append(value(r, ind))
        r.p += 1; return '(' + ', '.join(map(str, items)) + ')'
    if t == 2: return struct.unpack('<b', r.take(1))[0]
    if t == 3: return struct.unpack('<h', r.take(2))[0]
    if t == 4: return r.i32()
    if t == 5: r.take(10); return '<ext>'
    if t in (6, 7): return (repr if t == 6 else str)(r.sstr())
    if t == 8: return False
    if t == 9: return True
    if t == 10: n = r.i32(); r.take(n); return f'<binary {n}>'
    if t == 11:
        items = []
        while True:
            s = r.sstr()
            if not s: break
            items.append(s)
        return '[' + ','.join(items) + ']'
    if t == 12: return repr(r.take(r.i32()).decode('latin-1'))
    if t == 13: return 'nil'
    if t == 14:
        out = []
        while r.b[r.p] != 0:
            if r.b[r.p] in (2, 3, 4): value(r, ind)
            assert r.u8() == 1
            out.append('item ' + props(r, ind + 2, inline=True))
        r.p += 1; return '<' + ' | '.join(out) + '>'
    if t == 15: return struct.unpack('<f', r.take(4))[0]
    if t in (16, 17, 19): return struct.unpack('<q' if t != 17 else '<d', r.take(8))[0]
    if t == 18: return repr(r.take(r.i32() * 2).decode('utf-16-le'))
    if t == 20: return repr(r.take(r.i32()).decode('utf-8', 'replace'))
    if t == 21: return struct.unpack('<d', r.take(8))[0]
    raise ValueError(f'type {t} at {r.p}')

def props(r, ind, inline=False):
    out = []
    while True:
        name = r.sstr()
        if not name: break
        out.append(f'{name} = {value(r, ind)}')
    return '; '.join(out) if inline else ''.join(' ' * ind + l + '\n' for l in out)

def obj(r, ind):
    if r.b[r.p] & 0xF0 == 0xF0:
        if r.u8() & 2: value(r, ind)
    cls = r.sstr(); name = r.sstr()
    s = ' ' * ind + f'object {name}: {cls}\n' + props(r, ind + 2)
    while r.b[r.p] != 0: s += obj(r, ind + 2)
    r.p += 1
    return s + ' ' * ind + 'end\n'

for x in res:
    if x['type'].get('id') != 10: continue
    loc = x['payload']['location']; b = data[loc['offset']:loc['offset'] + loc['bytes']]
    name = x['name'].get('name') or str(x['name'].get('id'))
    if b[:4] != b'TPF0': continue
    try: txt = obj(R(b[4:]), 0)
    except Exception as e: txt = f'PARSE ERROR {e}\n'
    open(os.path.join(outdir, name + '.dfm.txt'), 'w').write(txt)
    print(name, len(b), txt.count('\n'))
