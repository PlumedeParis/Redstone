from sim import *

ARROW = {N: '^', S: 'v', E: '>', W: '<'}
TOR = {N: 'n', S: 's', E: 'e', W: 'w'}

def render(w, y, x0, x1, z0, z1, state=False):
    lines = []
    hdr = '     ' + ''.join(str((x // 10) % 10) for x in range(x0, x1+1))
    hdr2 = '     ' + ''.join(str(x % 10) for x in range(x0, x1+1))
    lines += [hdr, hdr2]
    for z in range(z0, z1+1):
        row = []
        for x in range(x0, x1+1):
            b = w.b.get((x, y, z))
            if not b: c = '.'
            else:
                k = b.kind
                if k == 'solid': c = '#' if not (state and w.on((x,y,z))) else '@'
                elif k == 'glass': c = 'g'
                elif k == 'dust':
                    c = '+' if not state else ('*' if b.power else '+')
                elif k == 'rep':
                    c = ARROW[b.out]
                    if state and b.powered: c = {'^':'A','v':'V','>':')','<':'('}[c]
                elif k == 'cmp': c = 'c'
                elif k == 'torch': c = 't' if not (state and b.lit) else 'T'
                elif k == 'wtorch':
                    c = TOR[b.out]
                    if state and b.lit: c = c.upper()
                elif k == 'lamp': c = 'L' if not (state and b.lit) else 'O'
                elif k == 'bulb': c = 'b' if not (state and b.lit) else 'B'
                elif k == 'button': c = 'u'
                elif k == 'lever': c = 'l'
                else: c = '?'
            row.append(c)
        lines.append(f'{z:4d} ' + ''.join(row))
    return '\n'.join(lines)
