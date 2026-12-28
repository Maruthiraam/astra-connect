import { mkdir, copyFile, readdir, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
const root = fileURLToPath(new URL('../', import.meta.url));
const output = path.join(root, 'dist');
await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
for (const entry of await readdir(path.join(root, 'web'))) {
  if (/\.(html|css|mjs|svg|json)$/.test(entry)) {
    await copyFile(path.join(root, 'web', entry), path.join(output, entry));
  }
}
await copyFile(path.join(root, 'evidence/gazebo_estop_obstacle_20261227.png'), path.join(output, 'gazebo.png'));
await copyFile(path.join(root, 'docs/LIVE_SARVAM.md'), path.join(output, 'live-sarvam.txt'));
console.log('Built browser-only site in dist/; robotics files and credentials are not published.');
