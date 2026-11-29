"""static hazard checks on a built world (before finalize)"""
from sim import *

def strong_sources(w, p):
    """list of things that can strongly power solid block p"""
    out = []
    for d in ALL6:
        n = add(p, d); b = w.b.get(n)
        if not b: continue
        if b.kind in ('rep', 'cmp') and add(n, b.out) == p: out.append(('rep', n))
        if b.kind in ('torch', 'wtorch') and add(n, U) == p: out.append(('torch', n))
    return out

def hazards(w):
    probs = []
    for p, b in w.b.items():
        if b.kind != 'dust': continue
        for d in ALL6:
            n = add(p, d); nb = w.b.get(n)
            if not nb: continue
            if nb.kind == 'solid' and strong_sources(w, n):
                if b.label and nb.label and b.label.split(':')[-1] == nb.label: continue
                probs.append(('dust-next-to-strong', p, b.label, n, nb.label))
            if nb.kind in ('torch', 'wtorch') and n != add(p, D):
                probs.append(('dust-next-to-torch', p, b.label, n, nb.label))
    return probs


def net_labels(w):
    """after finalize: list dust nets that contain more than one label family"""
    out = []
    for idx, members in enumerate(w.nets):
        labs = set()
        for p in members:
            l = w.b[p].label or '?'
            l = l.split(':')[-1]
            labs.add(l)
        if len(labs) > 1: out.append((sorted(labs), members[0]))
    return out
