/** APK 下载与 adb 安装。 */

import { execFile } from 'node:child_process';
import { createWriteStream } from 'node:fs';
import { mkdtemp, open, rm, stat } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { Readable, Transform } from 'node:stream';
import { pipeline } from 'node:stream/promises';

export const MAX_APK_BYTES = 1024 * 1024 * 1024;
const DOWNLOAD_TIMEOUT_MS = 10 * 60_000;
const INSTALL_TIMEOUT_MS = 15 * 60_000;

export interface InstallApkParams {
  serial: string;
  url: string;
  fileName: string;
  fileSize?: number;
}

export interface InstallApkDeps {
  adbPath: string;
  maxBytes?: number;
}

export function safeApkFileName(name: string): string {
  const base = path.basename(name || 'app.apk');
  const cleaned = base.replace(/[^\p{Letter}\p{Number}._-]+/gu, '_').replace(/^\.+/, '');
  if (!cleaned || !cleaned.toLowerCase().endsWith('.apk')) {
    throw new Error('APK 文件名不合法');
  }
  return cleaned.slice(-240);
}

export async function installApk(
  params: InstallApkParams,
  deps: InstallApkDeps,
): Promise<{ message: string; output: string }> {
  const url = new URL(params.url);
  if (!['http:', 'https:'].includes(url.protocol)) {
    throw new Error('APK 下载地址必须是 HTTP 或 HTTPS');
  }
  const fileName = safeApkFileName(params.fileName);
  const maxBytes = deps.maxBytes ?? MAX_APK_BYTES;
  const workDir = await mkdtemp(path.join(os.tmpdir(), 'aitest-apk-'));
  const apkPath = path.join(workDir, fileName);

  try {
    const resp = await fetch(url, { signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT_MS) });
    if (!resp.ok || !resp.body) {
      throw new Error(`APK 下载失败：HTTP ${resp.status}`);
    }
    const contentLength = Number(resp.headers.get('content-length') || 0);
    if (contentLength > maxBytes) {
      throw new Error(`APK 超过大小限制 ${Math.round(maxBytes / 1024 / 1024)} MB`);
    }

    let received = 0;
    const limiter = new Transform({
      transform(chunk: Buffer, _encoding, callback) {
        received += chunk.length;
        if (received > maxBytes) {
          callback(new Error(`APK 超过大小限制 ${Math.round(maxBytes / 1024 / 1024)} MB`));
          return;
        }
        callback(null, chunk);
      },
    });
    await pipeline(
      Readable.fromWeb(resp.body as never),
      limiter,
      createWriteStream(apkPath),
    );
    if (received === 0) throw new Error('APK 下载内容为空');

    const size = (await stat(apkPath)).size;
    if (params.fileSize && params.fileSize !== size) {
      throw new Error(`APK 下载大小不一致：期望 ${params.fileSize}，实际 ${size}`);
    }
    const fh = await open(apkPath, 'r');
    try {
      const magic = Buffer.alloc(2);
      await fh.read(magic, 0, 2, 0);
      if (magic.toString('binary') !== 'PK') {
        throw new Error('下载内容不是有效的 APK/ZIP');
      }
    } finally {
      await fh.close();
    }

    const output = await runAdbInstall(deps.adbPath, params.serial, apkPath);
    return { message: 'APK 安装成功', output };
  } finally {
    await rm(workDir, { recursive: true, force: true });
  }
}

function runAdbInstall(adbPath: string, serial: string, apkPath: string): Promise<string> {
  return new Promise((resolve, reject) => {
    execFile(
      adbPath,
      ['-s', serial, 'install', '-r', '-t', apkPath],
      { timeout: INSTALL_TIMEOUT_MS, maxBuffer: 4 * 1024 * 1024, encoding: 'utf8' },
      (err, stdout, stderr) => {
        const output = `${stdout || ''}\n${stderr || ''}`.trim();
        if (err) {
          reject(new Error(`adb install 失败：${output || err.message}`));
          return;
        }
        resolve(output.slice(-4000));
      },
    );
  });
}
