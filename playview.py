from PIL import Image, ImageDraw, ImageFilter
W, H = 1400, 900
im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
for y in range(H):  # sky
    t = y / H; d.line([(0, y), (W, y)], fill=(int(120+60*t), int(170+50*t), 255))
# camera: player on a control tower south of the board, looking north & down
import math
cam = (96, 190, 390); pitch = math.radians(47); f = 800
def proj(x, y, z):
    dx, dy, dz = x - cam[0], y - cam[1], cam[2] - z
    yy = dy*math.cos(pitch) + dz*math.sin(pitch)
    zz = dz*math.cos(pitch) - dy*math.sin(pitch)
    return (W/2 + f*dx/zz, H*0.50 - f*yy/zz)
def quad(pts, fill, outline=None):
    d.polygon([proj(*p) for p in pts], fill=fill, outline=outline)
N, TW, TD = 6, 32, 44
# ground / board slab
quad([(-40, 0, -30), (N*TW+40, 0, -30), (N*TW+40, 0, N*TD+30), (-40, 0, N*TD+30)], (95, 140, 70))
quad([(0, 5, 0), (N*TW, 5, 0), (N*TW, 5, N*TD), (0, 5, N*TD)], (60, 60, 64))
for c in range(N + 1): d.line([proj(c*TW, 5, 0), proj(c*TW, 5, N*TD)], fill=(90, 90, 96), width=1)
for r in range(N + 1): d.line([proj(0, 5, r*TD), proj(N*TW, 5, r*TD)], fill=(90, 90, 96), width=1)
snake = [(1, 2), (2, 2), (3, 2), (3, 3)]; head = (3, 3); food = (5, 1)
def lampcell(c, r, col, glow):
    x0, z0 = c*TW + 4, r*TD + 5; x1, z1 = (c+1)*TW - 4, (r+1)*TD - 5
    quad([(x0, 5.1, z0), (x1, 5.1, z0), (x1, 5.1, z1), (x0, 5.1, z1)], col)
    if glow:
        for i in range(4):
            xa, za = x0 + i*(x1-x0)/4, z0
            d.line([proj(xa, 5.2, z0), proj(xa, 5.2, z1)], fill=tuple(max(0, v-40) for v in col))
for r in range(N):
    for c in range(N):
        if (c, r) == head: lampcell(c, r, (255, 250, 200), 1)
        elif (c, r) in snake: lampcell(c, r, (250, 205, 90), 1)
        elif (c, r) == food: lampcell(c, r, (255, 110, 80), 1)
        else: lampcell(c, r, (110, 72, 50), 0)
# control panel (foreground, at the bottom of the screen, flat UI-ish)
px0, py0 = 330, 640
d.rectangle([px0, py0, px0+740, H], fill=(128, 128, 128), outline=(70, 70, 70), width=4)
for i in range(0, 740, 32): d.line([(px0+i, py0), (px0+i, H)], fill=(118, 118, 118))
def button(cx, cy, label):
    d.rectangle([cx-26, cy-26, cx+26, cy+26], fill=(60, 60, 60))
    d.rectangle([cx-16, cy-14, cx+16, cy+14], fill=(160, 160, 160), outline=(90, 90, 90), width=3)
    d.text((cx-4, cy+32), label, fill=(20, 20, 20))
bx, by = px0+150, py0+140
button(bx, by-80, "N"); button(bx, by+10, "S"); button(bx-80, by-35, 'W'); button(bx+80, by-35, 'E')
d.text((bx-80, py0+12), 'DIRECTION BUTTONS', fill=(20, 20, 20))
button(px0+400, by-35, 'R'); d.text((px0+355, py0+12), 'RESTART', fill=(20, 20, 20))
# score lamps (binary) and game over
d.text((px0+520, py0+12), 'SCORE (binary lamps)', fill=(20, 20, 20))
score = 3
for i in range(5):
    on = (score >> (4-i)) & 1
    x = px0+520 + i*40
    d.rectangle([x, py0+40, x+32, py0+72], fill=(255, 220, 120) if on else (110, 72, 50), outline=(60, 40, 30), width=2)
    d.text((x+10, py0+78), str(2**(4-i)), fill=(20, 20, 20))
d.text((px0+520, py0+110), 'GAME OVER', fill=(20, 20, 20))
d.rectangle([px0+520, py0+128, px0+552, py0+160], fill=(110, 72, 50), outline=(60, 40, 30), width=2)
d.text((px0+560, py0+138), '(lights when you die)', fill=(40, 40, 40))
# hotbar-ish + crosshair
d.line([(W/2-10, H*0.50), (W/2+10, H*0.50)], fill=(255, 255, 255), width=2)
d.line([(W/2, H*0.50-10), (W/2, H*0.50+10)], fill=(255, 255, 255), width=2)
# labels
def tag(xyz, text, off=(20, -30)):
    p = proj(*xyz); q = (p[0]+off[0], p[1]+off[1])
    d.line([p, q], fill=(255, 255, 255), width=2)
    d.rectangle([q[0]-4, q[1]-16, q[0]+8*len(text)+4, q[1]+2], fill=(0, 0, 0))
    d.text((q[0], q[1]-14), text, fill=(255, 255, 255))
tag((3*TW+16, 5, 3*TD+22), 'head', (60, -20))
tag((2*TW+16, 5, 2*TD+22), 'snake body (lit lamps)', (-260, -60))
tag((5*TW+16, 5, 1*TD+22), 'food', (40, -40))
tag((0, 5, 0), 'game screen = the cell grid seen from above (6x6, ~190x260 blocks)', (-60, -50))
d.rectangle([0, 0, W, 34], fill=(0, 0, 0))
d.text((14, 10), "Player's view (illustration): you stand on a control platform south of the board, ~65 blocks up, press buttons, watch the lamps", fill=(255, 255, 255))
im.save('play_view.png')
