import assert from 'node:assert/strict';
import test from 'node:test';

import { safeApkFileName } from '../src/apk.js';

test('APK 文件名保留中文与 .apk 后缀', () => {
  assert.equal(safeApkFileName('模拟城市 安装包.apk'), '模拟城市_安装包.apk');
});

test('APK 文件名剥离目录穿越片段', () => {
  assert.equal(safeApkFileName('../../evil/../app.apk'), 'app.apk');
});

test('非 APK 文件名被拒绝', () => {
  assert.throws(() => safeApkFileName('payload.zip'), /APK 文件名不合法/);
});
