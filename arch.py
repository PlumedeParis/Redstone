from PIL import Image, ImageDraw
im = Image.new('RGB', (1200, 820), (24, 26, 31)); d = ImageDraw.Draw(im)
def box(x0, y0, x1, y1, t, c, sub=''):
    d.rectangle([x0, y0, x1, y1], outline=c, width=3, fill=(34, 37, 44))
    d.text((x0 + 10, y0 + 8), t, fill=c)
    for i, s in enumerate(sub.split('\n')): d.text((x0 + 10, y0 + 28 + 15*i), s, fill=(200, 200, 200))
def arrow(a, b, c=(200, 200, 200)):
    d.line([a, b], fill=c, width=3); 
    import math; ang = math.atan2(b[1]-a[1], b[0]-a[0])
    for s in (-0.5, 0.5): d.line([b, (b[0]-12*math.cos(ang+s), b[1]-12*math.sin(ang+s))], fill=c, width=3)
d.text((20, 14), 'REDSTONE SNAKE - planned machine (vanilla Java 1.21.11, no commands)', fill=(255, 255, 255))
# board
bx, by, cs = 560, 120, 88
for r in range(6):
    for c in range(6):
        d.rectangle([bx+c*cs, by+r*cs, bx+(c+1)*cs-6, by+(r+1)*cs-6], outline=(80, 160, 255), width=2, fill=(30, 40, 55))
        d.text((bx+c*cs+8, by+r*cs+8), 'cell', fill=(120, 150, 200))
for (c, r, col) in [(1, 2, (255, 225, 110)), (2, 2, (255, 225, 110)), (3, 2, (255, 255, 200)), (4, 4, (255, 90, 90))]:
    d.rectangle([bx+c*cs+20, by+r*cs+20, bx+(c+1)*cs-26, by+(r+1)*cs-26], fill=col)
d.text((bx, by-40), 'GAME BOARD: 6x6 cells, each 32x44 blocks (lamps = snake / food)', fill=(80, 160, 255))
d.text((bx, by-24), 'every cell: head/tail tokens, occupancy + food latches, 4 neighbour links', fill=(170, 170, 170))
box(40, 80, 430, 190, 'CONTROLS (buttons)', (110, 220, 110), 'N / E / S / W direction buttons\nRESTART button\n-> direction register (latches)')
box(40, 220, 430, 350, 'SEQUENCER / GAME CLOCK', (255, 170, 60), 'repeater delay line, one pass per move\nphases: tail move -> food -> head move\n-> check eat / collision -> commit\nstops on game over')
box(40, 380, 430, 500, 'TAIL DIRECTION MEMORY (FIFO)', (190, 120, 255), '8-stage shift register of head moves\n+ one-hot length pointer (max length 8)\n-> tells the tail which way to follow')
box(40, 530, 430, 640, 'FOOD GENERATOR', (255, 90, 90), 'free-running scan pulse through every cell\nfood lands where the pulse is when\nfood is requested (pseudo-random)')
box(40, 670, 430, 790, 'SCORE + GAME OVER', (255, 225, 110), 'binary score counter on lamps\ngame-over latch: wall exit or\nhead hits own body')
for y in (135, 285, 440, 585):
    arrow((430, y), (555, min(max(y, 160), 600)))
arrow((555, 700), (430, 730), (255, 225, 110))
d.text((560, 680), 'global lanes (y=-1) carry phase + direction signals to every cell;', fill=(200, 200, 200))
d.text((560, 696), 'EAT / COLLISION / FOOD-PRESENT buses come back out.', fill=(200, 200, 200))
d.text((560, 730), 'status: cell grid DONE + verified in block-level simulator', fill=(110, 220, 110))
d.text((560, 746), '        left-side boxes = periphery, IN PROGRESS', fill=(255, 170, 60))
im.save('arch_plan.png')
