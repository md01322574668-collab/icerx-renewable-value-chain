import { cp, rm, mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const src = fileURLToPath(new URL('../dist/', import.meta.url));
const target = fileURLToPath(new URL('../../src/icerx_renewable/assets/web_dist/', import.meta.url));
await rm(target, {recursive:true, force:true});
await mkdir(target, {recursive:true});
await cp(src,target,{recursive:true});
