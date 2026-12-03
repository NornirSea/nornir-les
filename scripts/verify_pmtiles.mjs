// Read tiles back with the official PMTiles JavaScript reader (the same code the map uses) and compare.
import fs from 'fs';
import { PMTiles } from 'pmtiles';
const [file, list] = process.argv.slice(2);
const buf = fs.readFileSync(file);
const src = { getKey: () => file, getBytes: async (o, l) => ({ data: buf.buffer.slice(buf.byteOffset + o, buf.byteOffset + o + l) }) };
const pm = new PMTiles(src);
const h = await pm.getHeader();
console.log('header', JSON.stringify({ minZoom: h.minZoom, maxZoom: h.maxZoom, tileType: h.tileType, entries: h.numTileEntries }));
console.log('metadata', JSON.stringify(await pm.getMetadata()).slice(0, 300));
let ok = 0, bad = 0;
for (const line of fs.readFileSync(list, 'utf8').trim().split('\n')) {
  const [z, x, y, hex] = line.split(' ');
  const t = await pm.getZxy(+z, +x, +y);
  const got = t ? Buffer.from(t.data).toString('hex').slice(0, 64) : 'none';
  if (got === hex) ok++; else { bad++; console.log('MISMATCH', z, x, y, got, hex); }
}
console.log(`official JS reader: ${ok} match, ${bad} differ`);
if (bad) process.exit(1);
