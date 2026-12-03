"""Pick tiles from a PMTiles file (own reader), write a list for the JS check, run the official Python reader,
and draw a preview of the Tasmania area at zoom 8."""
import io, random, sys, numpy as np
from PIL import Image
sys.path.insert(0, 'scripts'); import gebco_tiles as g
p, listfile, preview = sys.argv[1:4]
buf = open(p, 'rb').read()
want = [(8, x, y) for x in range(228, 236) for y in range(157, 165)]           # Tasmania / Bass Strait at z8
rnd = random.Random(1); want += [(z, rnd.randrange(2 ** z), rnd.randrange(2 ** z)) for z in (6, 7, 8) for _ in range(300)]
lines = []; found = 0
for z, x, y in want:
    b = g.read_tile(buf, z, x, y); found += b is not None
    lines.append(f'{z} {x} {y} {b.hex()[:64] if b else "none"}')
open(listfile, 'w').write('\n'.join(lines) + '\n')
print(f'{found} of {len(want)} sampled tiles present')
from pmtiles.reader import Reader, MmapSource
with open(p, 'r+b') as f:
    r = Reader(MmapSource(f)); bad = 0
    for z, x, y in want:
        a, b = r.get(z, x, y), g.read_tile(buf, z, x, y)
        bad += (a or None) != b
print('official Python reader:', 'all match' if not bad else f'{bad} differ'); assert not bad
mos = Image.new('RGBA', (8 * 256, 8 * 256), (40, 40, 40, 255))
for x in range(228, 236):
    for y in range(157, 165):
        b = g.read_tile(buf, 8, x, y)
        if b: mos.alpha_composite(Image.open(io.BytesIO(b)).convert('RGBA'), ((x - 228) * 256, (y - 157) * 256))
mos.save(preview)
