/**
 * 多点触控注入（2-5 指同时点击）。
 *
 * Midscene 的 YAML 动作模型只有单指 tap/swipe 与双指 pinch，没有多指点击；
 * 但它的 Android 设备本身就是 @yume-chan/adb-scrcpy 之上的一层封装：
 *   agent.page (AndroidDevice) → getScrcpyAdapter() → manager.scrcpyClient.controller
 * controller 就是 ScrcpyControlMessageWriter，可直接发 InjectTouch 控制消息。
 *
 * scrcpy server 在指针表 >1 时会把客户端发来的 ACTION_DOWN/ACTION_UP 自动改写成
 * 带 index 的 ACTION_POINTER_DOWN/ACTION_POINTER_UP，所以每根手指都发 Down/Up 即可。
 */

export interface MultiTouchPoint {
  x: number;
  y: number;
}

export interface MultiTouchTapOptions {
  /** 坐标点：{x,y} 或 [x,y] */
  points: Array<MultiTouchPoint | [number, number]>;
  /** 按住时长（毫秒），30-2000，缺省 120 */
  durationMs?: number;
}

const ACTION_DOWN = 0;
const ACTION_UP = 1;
const BUTTON_PRIMARY = 1;
const MAX_POINTS = 5;
const MIN_POINTS = 2;

interface InjectTouchMessage {
  action: number;
  pointerId: bigint;
  pointerX: number;
  pointerY: number;
  videoWidth: number;
  videoHeight: number;
  pressure: number;
  actionButton: number;
  buttons: number;
}

export interface ScrcpyTouchController {
  injectTouch(message: InjectTouchMessage): Promise<void>;
}

const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

/** 校验并规范化坐标点：2-5 个，x/y 有限数值 */
export function normalizeTouchPoints(raw: unknown): MultiTouchPoint[] {
  if (!Array.isArray(raw)) throw new Error('multiTouchTap.points 必须是坐标数组');
  const points: MultiTouchPoint[] = [];
  for (const item of raw) {
    let x: unknown;
    let y: unknown;
    if (Array.isArray(item) && item.length >= 2) {
      [x, y] = item;
    } else if (item && typeof item === 'object') {
      x = (item as Record<string, unknown>).x;
      y = (item as Record<string, unknown>).y;
    }
    const nx = Number(x);
    const ny = Number(y);
    if (!Number.isFinite(nx) || !Number.isFinite(ny)) {
      throw new Error('multiTouchTap.points 含非法坐标（需为 [x, y] 或 {x, y}）');
    }
    points.push({ x: nx, y: ny });
  }
  if (points.length < MIN_POINTS || points.length > MAX_POINTS) {
    throw new Error(`multiTouchTap 需要 ${MIN_POINTS}-${MAX_POINTS} 个触点，当前 ${points.length} 个`);
  }
  return points;
}

export function clampDurationMs(raw: unknown): number {
  const n = Number(raw);
  if (!Number.isFinite(n)) return 120;
  return Math.min(2000, Math.max(30, Math.round(n)));
}

interface TouchTarget {
  controller: ScrcpyTouchController;
  size: { width: number; height: number };
}

/**
 * 从 Midscene agent 上取 scrcpy 控制通道；必要时先初始化连接。
 * agent.page 是 Midscene core Agent 暴露的设备接口（AndroidDevice）。
 */
export async function getScrcpyTouchTarget(agent: unknown): Promise<TouchTarget> {
  const page = (agent as { page?: any })?.page ?? (agent as { interface?: any })?.interface;
  if (!page) throw new Error('无法访问设备接口（agent.page 为空）');
  const adapter = page.getScrcpyAdapter?.();
  if (!adapter || adapter.isEnabled?.() === false) {
    throw new Error('设备 scrcpy 通道不可用，无法执行多点触控');
  }
  if (typeof page.getDevicePhysicalInfo === 'function' && typeof adapter.initialize === 'function') {
    // initialize 内部会 ensureManager + ensureConnected（失败记录在 adapter 状态里）
    await adapter.initialize(await page.getDevicePhysicalInfo());
  }
  const manager = adapter.manager ?? page.manager;
  const controller: ScrcpyTouchController | undefined = manager?.scrcpyClient?.controller;
  if (!controller) throw new Error('scrcpy 控制通道未就绪，无法执行多点触控');
  const rawSize = await page.size();
  const width = Number(rawSize?.width);
  const height = Number(rawSize?.height);
  if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
    throw new Error('无法获取设备分辨率，无法换算多点触控坐标');
  }
  return { controller, size: { width, height } };
}

/** 注入一次 2-5 指同时点击（坐标按设备当前朝向的像素坐标） */
export async function injectMultiTouchTap(agent: unknown, opts: MultiTouchTapOptions): Promise<void> {
  const points = normalizeTouchPoints(opts.points);
  const durationMs = clampDurationMs(opts.durationMs);
  const { controller, size } = await getScrcpyTouchTarget(agent);
  const clampX = (x: number) => Math.min(Math.max(Math.round(x), 0), size.width - 1);
  const clampY = (y: number) => Math.min(Math.max(Math.round(y), 0), size.height - 1);

  for (let i = 0; i < points.length; i += 1) {
    const p = points[i]!;
    await controller.injectTouch({
      action: ACTION_DOWN,
      pointerId: BigInt(i),
      pointerX: clampX(p.x),
      pointerY: clampY(p.y),
      videoWidth: size.width,
      videoHeight: size.height,
      pressure: 1,
      actionButton: 0,
      buttons: BUTTON_PRIMARY,
    });
  }

  await sleep(durationMs);

  // 后按下的先抬，先按下的最后抬：服务端最后一指自然成为 ACTION_UP
  for (let i = points.length - 1; i >= 0; i -= 1) {
    const p = points[i]!;
    await controller.injectTouch({
      action: ACTION_UP,
      pointerId: BigInt(i),
      pointerX: clampX(p.x),
      pointerY: clampY(p.y),
      videoWidth: size.width,
      videoHeight: size.height,
      pressure: 0,
      actionButton: 0,
      buttons: 0,
    });
  }
}