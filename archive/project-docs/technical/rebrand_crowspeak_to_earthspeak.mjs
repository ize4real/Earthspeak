#!/usr/bin/env node
/**
 * Rebrand script: CrowSpeak -> EarthSpeak (case-sensitive)
 * Usage:
 *   node rebrand_crowspeak_to_earthspeak.mjs [--dir .] [--dry-run]
 * Excludes: node_modules, .git, and common binary files.
 */
import fs from 'fs';
import path from 'path';

const args = new Set(process.argv.slice(2));
function getArg(flag, fallback=null){
  const i = process.argv.indexOf(flag);
  return i>0 ? process.argv[i+1] : fallback;
}

const ROOT = getArg('--dir', process.cwd());
const DRY = args.has('--dry-run');

const BIN_EXT = new Set(['.png','.jpg','.jpeg','.gif','.pdf','.zip','.tar','.gz','.mp3','.wav','.mp4','.mov','.webm']);
const EXCLUDE_DIR = new Set(['node_modules','.git','.next','dist','build','out','.vercel','.cache']);

let filesChanged = 0;
let replacements = 0;

function shouldSkipFile(p){
  const ext = path.extname(p).toLowerCase();
  return BIN_EXT.has(ext);
}
function shouldSkipDir(p){
  const base = path.basename(p);
  return EXCLUDE_DIR.has(base);
}

function walk(dir){
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })){
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()){
      if (!shouldSkipDir(full)) walk(full);
    } else {
      if (!shouldSkipFile(full)){
        const buf = fs.readFileSync(full);
        let text;
        try { text = buf.toString('utf8'); }
        catch { continue; }
        if (text.includes('CrowSpeak')){
          const next = text.split('CrowSpeak').join('EarthSpeak');
          if (!DRY){
            fs.writeFileSync(full, next);
          }
          filesChanged++;
          replacements += (text.match(/CrowSpeak/g)||[]).length;
          console.log((DRY?'[DRY] ':'[EDIT] ')+full);
        }
      }
    }
  }
}

walk(ROOT);
console.log(`\nDone. Files changed: ${filesChanged}, total replacements: ${replacements}${DRY?' (dry-run)':''}.`);
