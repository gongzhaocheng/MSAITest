/** 多点触控注入与 YAML 切分单测 */

import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  clampDurationMs,
  injectMultiTouchTap,
  normalizeTouchPoints,
} from '../src/multi_touch.js';
import { splitYamlForMultiTouch } from '../src/automation.js';

describe('normalizeTouchPoints', () => {
  it('接受 [x,y] 与 {x,y} 两种写法', () => {
    const pts = normalizeTouchPoints([[10, 20], { x: 30, y: 40 }]);
    assert.deepEqual(pts, [{ x: 10, y: 20 }, { x: 30, y: 40 }]);
  });

  it('少于 2 个或超过 5 个触点报错', () => {
    assert.throws(() => normalizeTouchPoints([[1, 2]]), /2-5/);
    assert.throws(
      () => normalizeTouchPoints([[1, 2], [3, 4], [5, 6], [7, 8], [9, 10], [11, 12]]),
      /2-5/,
    );
  });

  it('非法坐标报错', () => {
    assert.throws(() => normalizeTouchPoints([[1, 'x'], [3, 4]]), /非法坐标/);
  });
});

describe('clampDurationMs', () => {
  it('缺省 120，范围夹在 30-2000', () => {
    assert.equal(clampDurationMs(undefined), 120);
    assert.equal(clampDurationMs(1), 30);
    assert.equal(clampDurationMs(999999), 2000);
    assert.equal(clampDurationMs(150), 150);
  });
});

describe('injectMultiTouchTap', () => {
  it('先 2 指 Down、再逆序 Up，坐标按设备尺寸钳制', async () => {
    const calls: Array<Record<string, unknown>> = [];
    const controller = {
      injectTouch: async (message: Record<string, unknown>) => {
        calls.push(message);
      },
    };
    const agent = {
      page: {
        getScrcpyAdapter: () => ({
          isEnabled: () => true,
          manager: { scrcpyClient: { controller } },
        }),
        size: async () => ({ width: 1080, height: 2400 }),
      },
    };
    await injectMultiTouchTap(agent, {
      points: [
        [100, 200],
        [9999, -5],
      ],
      durationMs: 30,
    });
    assert.equal(calls.length, 4);
    assert.deepEqual(
      calls.map((c) => [c.action, c.pointerId, c.pointerX, c.pointerY]),
      [
        [0, 0n, 100, 200],
        [0, 1n, 1079, 0],
        [1, 1n, 1079, 0],
        [1, 0n, 100, 200],
      ],
    );
    assert.equal(calls[0]!.buttons, 1);
    assert.equal(calls[3]!.buttons, 0);
    assert.equal(calls[0]!.videoWidth, 1080);
  });

  it('拿不到 scrcpy 控制通道时报明确错误', async () => {
    await assert.rejects(
      injectMultiTouchTap({ page: { getScrcpyAdapter: () => undefined } }, {
        points: [
          [1, 2],
          [3, 4],
        ],
      }),
      /scrcpy/,
    );
  });
});

describe('splitYamlForMultiTouch', () => {
  it('按 multiTouchTap 位置切分，顺序保持：yaml → touch → yaml', () => {
    const yaml = [
      'tasks:',
      '  - name: 五指点击',
      '    flow:',
      '      - sleep: 100',
      '      - multiTouchTap:',
      '          points: [[100, 200], [300, 400], [500, 600]]',
      '          durationMs: 150',
      '      - sleep: 200',
      '',
    ].join('\n');
    const jobs = splitYamlForMultiTouch(yaml);
    assert.deepEqual(jobs.map((j) => j.kind), ['yaml', 'touch', 'yaml']);
    const touch = jobs[1]!;
    assert.equal(touch.kind, 'touch');
    if (touch.kind === 'touch') {
      assert.equal(touch.points.length, 3);
      assert.equal(touch.durationMs, 150);
    }
    const first = jobs[0]!;
    if (first.kind === 'yaml') assert.ok(first.text.includes('sleep: 100'));
    const last = jobs[2]!;
    if (last.kind === 'yaml') assert.ok(last.text.includes('sleep: 200'));
  });

  it('识别 aiWaitForRetry：切出 waitRetry 单元并保留 recovery', () => {
    const yaml = [
      'tasks:',
      '  - name: t',
      '    flow:',
      '      - sleep: 100',
      '      - aiWaitForRetry:',
      '          condition: "进入城市地图"',
      '          timeout: 180000',
      '          attempts: 3',
      '          restart: "com.ea.simcitymobile.huawei"',
      '          recovery:',
      '            - sleep: 3000',
      '      - sleep: 200',
      '',
    ].join('\n');
    const jobs = splitYamlForMultiTouch(yaml);
    assert.deepEqual(jobs.map((j) => j.kind), ['yaml', 'waitRetry', 'yaml']);
    const job = jobs[1]!;
    assert.equal(job.kind, 'waitRetry');
    if (job.kind === 'waitRetry') {
      assert.equal(job.condition, '进入城市地图');
      assert.equal(job.timeout, 180000);
      assert.equal(job.attempts, 3);
      assert.equal(job.restart, 'com.ea.simcitymobile.huawei');
      assert.equal(job.recovery?.length, 1);
    }
  });

  it('aiWaitForRetry 缺少 restart 时报错', () => {
    const yaml = 'tasks:\n  - name: t\n    flow:\n      - aiWaitForRetry:\n          condition: x\n';
    assert.throws(() => splitYamlForMultiTouch(yaml), /restart/);
  });

  it('不含 multiTouchTap 时原样透传', () => {
    const yaml = 'tasks:\n  - name: t\n    flow:\n      - sleep: 100\n';
    const jobs = splitYamlForMultiTouch(yaml);
    assert.equal(jobs.length, 1);
    assert.equal(jobs[0]!.kind, 'yaml');
    if (jobs[0]!.kind === 'yaml') assert.equal(jobs[0]!.text, yaml);
  });
});