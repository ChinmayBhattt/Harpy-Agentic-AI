import { NextRequest, NextResponse } from 'next/server';
import { execFile } from 'child_process';
import { promisify } from 'util';
import path from 'path';
import fs from 'fs';

const execFileAsync = promisify(execFile);

export const dynamic = 'force-dynamic';
export const maxDuration = 60;

const IGNORED_DIRS = new Set([
  '.git',
  'node_modules',
  '.next',
  'dist',
  'build',
  '.turbo',
  '.cache',
  'coverage',
  '__pycache__',
  '.venv',
]);

const BINARY_EXTS = new Set([
  '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.pdf',
  '.zip', '.tar', '.gz', '.woff', '.woff2', '.ttf', '.eot',
  '.mp4', '.mp3', '.webm', '.mov', '.exe', '.dll', '.so', '.dylib',
]);

function collectTextFiles(
  rootDir: string,
  relPrefix = '',
  out: Array<{ path: string; content: string; lines: number }> = [],
  limit = 60
) {
  if (out.length >= limit) return out;
  const entries = fs.readdirSync(rootDir, { withFileTypes: true });
  for (const entry of entries) {
    if (out.length >= limit) break;
    if (IGNORED_DIRS.has(entry.name)) continue;
    const full = path.join(rootDir, entry.name);
    const rel = relPrefix ? `${relPrefix}/${entry.name}` : entry.name;

    if (entry.isDirectory()) {
      collectTextFiles(full, rel, out, limit);
    } else if (entry.isFile()) {
      const ext = path.extname(entry.name).toLowerCase();
      if (BINARY_EXTS.has(ext)) continue;
      try {
        const stat = fs.statSync(full);
        if (stat.size > 120 * 1024) continue;
        const raw = fs.readFileSync(full, 'utf-8');
        if (raw.includes('\0')) continue;
        out.push({
          path: rel,
          content: raw,
          lines: raw.split('\n').length,
        });
      } catch {}
    }
  }
  return out;
}

export async function POST(req: NextRequest) {
  let targetDir = '';
  try {
    const body = await req.json();
    const rawUrl = String(body?.url || '').trim();

    if (!rawUrl || !/^(https?:\/\/|git@)/i.test(rawUrl)) {
      return NextResponse.json(
        { success: false, error: 'Please enter a valid HTTPS or SSH Git repository URL.' },
        { status: 400 }
      );
    }

    const baseTemp = '/tmp/harpy-clones';
    fs.mkdirSync(baseTemp, { recursive: true });
    targetDir = path.join(baseTemp, `repo-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`);

    await execFileAsync('git', ['clone', '--depth', '1', rawUrl, targetDir], {
      timeout: 35000,
      maxBuffer: 1024 * 1024 * 8,
    });

    let branch = 'main';
    try {
      const { stdout } = await execFileAsync('git', ['rev-parse', '--abbrev-ref', 'HEAD'], {
        cwd: targetDir,
        timeout: 5000,
      });
      if (stdout.trim()) branch = stdout.trim();
    } catch {}

    const repoSlug = rawUrl
      .replace(/\.git$/i, '')
      .split(/[/:]/)
      .filter(Boolean)
      .pop() || 'cloned-project';

    const files = collectTextFiles(targetDir);

    return NextResponse.json({
      success: true,
      projectName: repoSlug,
      branch,
      files,
    });
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : 'Repository clone failed';
    return NextResponse.json({ success: false, error: msg }, { status: 500 });
  } finally {
    if (targetDir && fs.existsSync(targetDir)) {
      try {
        fs.rmSync(targetDir, { recursive: true, force: true });
      } catch {}
    }
  }
}
