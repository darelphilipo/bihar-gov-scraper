import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, '..');
const repoRoot = path.resolve(webRoot, '..');
const pubData = path.join(webRoot, 'public', 'data');

fs.mkdirSync(path.join(pubData, 'geo'), { recursive: true });
fs.mkdirSync(path.join(pubData, 'twin'), { recursive: true });

const copies = [
  ['data/geo/bihar_districts.geojson', 'geo/bihar_districts.geojson'],
  ['data/twin/districts.json', 'twin/districts.json'],
  ['data/twin/projects.geojson', 'twin/projects.geojson'],
  ['data/twin/flags.json', 'twin/flags.json'],
  ['data/twin/leaderboard.json', 'twin/leaderboard.json'],
  ['data/twin/summary.json', 'twin/summary.json'],
];

for (const [srcRel, dstRel] of copies) {
  const src = path.join(repoRoot, srcRel);
  const dst = path.join(pubData, dstRel);
  if (fs.existsSync(src)) {
    fs.copyFileSync(src, dst);
  }
}
console.log('Synced OpenBihar 3D data -> web/public/data/');
