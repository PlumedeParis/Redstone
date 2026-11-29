import sys
from PIL import Image, ImageDraw, ImageFont
from grid2 import *
N = 3
w = World(); f, tiles = build_board(w, N, seed_cell=(0, 1))
for r in range(N): build_ring_row(w, r*TD + RING_Z, 0, N, LANE_X0, N*TW - 1)
S = 7
xs = [p[0] for p in w.b]; zs = [p[2] for p in w.b]
X0, X1, Z0, Z1 = min(xs), max(xs), min(zs), max(zs)
COL = {'dust': (220, 20, 20), 'rep': (150, 60, 200), 'cmp': (90, 90, 90), 'torch': (255, 160, 0),
       'wtorch': (255, 160, 0), 'lamp': (255, 230, 120), 'bulb': (200, 120, 60), 'lever': (120, 90, 40)}
def kind(b): return b.kind
def colour(b):
    k = kind(b)
    if k in COL: return COL[k]
    m = (b.mat or '')
    if 'glass' in m: return (180, 220, 235)
    if 'lime' in m: return (110, 200, 60)
    if 'black' in m: return (30, 30, 30)
    if 'gray' in m: return (120, 120, 120)
    return (235, 235, 235)
def layer_img(ys, title, top_only=True):
    W_, H_ = (X1 - X0 + 1) * S, (Z1 - Z0 + 1) * S
    im = Image.new('RGB', (W_, H_ + 24), (40, 44, 52)); d = ImageDraw.Draw(im)
    for (x, y, z), b in w.b.items():
        if y not in ys: continue
        c = colour(b); px, pz = (x - X0) * S, (z - Z0) * S + 24
        d.rectangle([px, pz, px + S - 1, pz + S - 1], fill=c)
        if kind(b) == 'rep' and b.out:
            cx, cz = px + S // 2, pz + S // 2
            d.line([cx, cz, cx + b.out[0] * 3, cz + b.out[2] * 3], fill=(255, 255, 255))
    for r in range(N + 1):
        d.line([(0 - X0) * S, r * TD * S + 24 - Z0*S, (N * TW - X0) * S, r * TD * S + 24 - Z0*S], fill=(80, 160, 255))
    for c in range(N + 1):
        d.line([(c * TW - X0) * S, 24 - Z0*S, (c * TW - X0) * S, N * TD * S + 24 - Z0*S], fill=(80, 160, 255))
    d.text((6, 5), title, fill=(255, 255, 255))
    return im
ims = [layer_img({-1, -4}, 'Global lanes (y=-1) + food scanner ring (y=-4)'),
       layer_img({1}, 'Layer A (y=1): cell logic - latches, gates, repeaters'),
       layer_img({3}, 'Overhead (y=3): links between neighbouring cells'),
       layer_img({5}, 'Display (y=5): redstone lamps')]
Wt = sum(i.width for i in ims[:2]) + 10; Ht = ims[0].height * 2 + 10
out = Image.new('RGB', (Wt, Ht), (20, 22, 26))
out.paste(ims[0], (0, 0)); out.paste(ims[1], (ims[0].width + 10, 0))
out.paste(ims[2], (0, ims[0].height + 10)); out.paste(ims[3], (ims[0].width + 10, ims[0].height + 10))
out.save('/home/claude/snake/preview_board_3x3.png'); print(out.size, len(w.b))
