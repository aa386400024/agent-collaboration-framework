#!/usr/bin/env node
/**
 * 看板数据块导出器 —— 参考实现（可分发、零外部依赖）。
 *
 * 契约：urn:agent-collaboration-framework:schema:dashboard-block:1.0.0
 * 真相源：任务状态索引（事件日志的投影）＋适配层清单的能力声明 ＋ 编排台账
 *
 * 三条纪律（见框架仓 docs/dashboard-contract.md §6）：
 *   1. 只读——本脚本只读状态面，只写数据块，不碰任何运行态文件；
 *   2. 区块由能力声明决定——能力为 unsupported 的区块整块不产出；
 *   3. 每个数字可溯源——数据块自带出生证明（仓 / 提交 / 索引摘要 / eventSeq 对账）。
 *
 * 欠账判定口径来自契约的 x-acf-debt-rules 段。解析顺序：框架契约文件 → 接入方固化的契约包 →
 * 内置副本。前两者是权威副本，最后一个是降级兜底。实际所用规则的摘要写进 provenance.rulesDigest，
 * 来源写进 provenance.rulesSource——口径漂移因此是可见的，而不是等到有人对不上账才发现。
 *
 * 可分发：本文件**零外部依赖**（只用 Node 内置模块），不 import 任何接入方内部模块，
 * 可复制到任意目录对任意接入仓运行。输入 = 接入仓根 + 该仓的适配层清单；输出 = 一份符合契约的数据块。
 *
 * 框架仓不提供页面：本文件产出数据块就收工，渲染由接入方负责（见框架仓 docs/dashboard-contract.md §7）。
 *
 * 用法：
 *   node dashboard-export.mjs --root <接入仓根> [--manifest <清单路径>] [--out <产物路径>]
 *                              [--framework <框架目录>] [--cadence-hours 168]
 *
 *   --root        接入仓根（缺省取进程 cwd）。清单、状态面、固化契约包都相对它解析。
 *   --manifest    适配层清单路径（缺省按契约文件名 adapter-manifest.json 在接入仓根下有界发现；
 *                 命中多份时报错并列出候选，不猜）。编排目录（改进台账 / 工具审计 / Agent Card /
 *                 工具契约 / 交付包）取清单所在目录。
 *   --out         产物路径（缺省 <root>/dashboard-block.json）。
 *   --framework   框架契约目录（含 schemas/）；缺省读 ORCH_FRAMEWORK_DIR，再缺省用接入方固化的契约包。
 */

import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const CONTRACT_REF = 'urn:agent-collaboration-framework:schema:dashboard-block:1.0.0';
const CONTRACT_VERSION = '1.0.0';

/** 能力键 → 区块名。与契约的 x-acf-debt-rules 同源。 */
const CAPABILITY_BLOCKS = {
  executorSession: 'agents',
  gateAssurance: 'gateEvidence',
  timing: 'timeline',
  dependencyResolution: 'dependencyTransfer',
  scopeAmendment: 'scopeAmendments',
  policyPacks: 'policyHits',
};

/**
 * 欠账判定规则的内置副本。
 *
 * 它是契约文件 x-acf-debt-rules.rules 的**逐字段镜像**——不是简写版。
 * 之所以连 scope / detect 这类说明字段一起复制：契约规定 rulesDigest 对整个 rules
 * 对象做规范序列化后取 sha256，副本少一个字段摘要就对不上，降级兜底就会被误判成漂移。
 *
 * 权威来源永远是契约文件。本副本只在框架仓不可达时兜底，且此时数据块会标
 * rulesSource=inline-fallback——摘要与契约必然不符，这正是要让人看见的信号。
 */
const INLINE_DEBT_RULES = {
  'TASK-MISSING-SUCCESS-CRITERIA': {
    severity: 'error',
    basis: 'INV-01',
    scope: 'tasks.items[]',
    detect: '任务的 successCriteria 缺失或为空数组',
  },
  'TASK-UNSPECIFIC-GATES': {
    severity: 'warn',
    basis: 'gate-evidence',
    scope: 'tasks.items[]',
    detect: '任务的全部门禁都只做通用判据，且没有任何门禁命中该任务 scope 内的文件',
    genericCheckTexts: ['静态检查', '单测', '类型检查', '零 error', '构建', '冒烟', '健康检查'],
    scopeHitRule: '门禁的 command 或 check 文本中出现该任务 scope.files 任一项的路径、文件名，或任务标识本身',
  },
  'CAPABILITY-NOT-SUPPORTED': {
    severity: 'warn',
    basis: 'adapter-manifest.capabilities',
    scope: 'capabilities',
    detect: 'capabilities 中取值为 unsupported 的能力键',
  },
  'CAPABILITY-PARTIAL': {
    severity: 'warn',
    basis: 'adapter-manifest.capabilities',
    scope: 'capabilities',
    detect: 'capabilities 中取值为 partial 的能力键',
  },
  'STALE-DATA': {
    severity: 'error',
    basis: 'compliance-ledger',
    scope: 'freshness',
    detect: '状态面末条事件的时刻距生成时刻超过 freshness.cadenceHours',
  },
};

/**
 * 契约 x-acf-debt-rules.canonicalization 规定的规范序列化：
 * 对象键按 Unicode 码点升序、数组保持原序、字符串按 RFC 8259 最小转义（JS 的 JSON.stringify
 * 即为此行为）、无多余空白、UTF-8 编码。任何语言按这五步都应算出同一摘要。
 */
function canonicalJson(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(',')}]`;
  const keys = Object.keys(value).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`).join(',')}}`;
}

/** 规则的规范摘要，形如 sha256:<64 位小写十六进制>。 */
function rulesDigest(rules) {
  return `sha256:${createHash('sha256').update(canonicalJson(rules), 'utf8').digest('hex')}`;
}


function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function readJsonIfExists(file, fallback) {
  try {
    return readJson(file);
  } catch {
    return fallback;
  }
}

function sha256File(file) {
  return `sha256:${createHash('sha256').update(fs.readFileSync(file)).digest('hex')}`;
}

/** 读取事件日志末条事件：只取文件尾部，避免把十几 MB 全部读进内存。 */
function readLastEvent(journalPath) {
  const stat = fs.statSync(journalPath);
  const take = Math.min(stat.size, 256 * 1024);
  const fd = fs.openSync(journalPath, 'r');
  const buf = Buffer.alloc(take);
  fs.readSync(fd, buf, 0, take, stat.size - take);
  fs.closeSync(fd);
  const lines = buf.toString('utf8').split('\n').filter((l) => l.trim());
  // 读的是文件尾部时，首行可能是被截断的半行，必须丢掉。
  const usable = take < stat.size ? lines.slice(1) : lines;
  const last = usable[usable.length - 1];
  return last ? JSON.parse(last) : null;
}

/**
 * 周期时间（timing）的投影口径。
 *
 * 口径来自 ACF 契约，不是本页自创：
 *   - 字段语义：`schemas/task-state-index.schema.json` 的 `timing` 段
 *     （queuedAt=进入 ready 队列 / dispatchedAt=派发投递确认 / firstProgressAt=执行器首次心跳
 *      / receiptAt=回执落盘 / verifiedAt=验收完成 / mergedAt=合并发布完成）
 *   - 观测点来源：`docs/state-machine.md` 的「观测点」表与 `docs/reliability.md` 的分段耗时表
 *
 * 本仓事件日志能测到的段只有两端都落在日志里的那些：
 *   queuedAt       ← 首个 `to === 'ready'` 的事件（promoted: backlog→ready，或 created: backlog→ready）
 *   dispatchedAt   ← 首个 `claimed`（ready→submitted，即派发确认）
 *   firstProgressAt ← 恒为 null：事件日志没有心跳 / 进度上报事件
 *   receiptAt      ← 恒为 null：回执落盘不记事件日志
 *   verifiedAt     ← 首个 `verified`（submitted→completed，即终态闭合）
 *   mergedAt       ← 首个 `archived`（终态→归档，本仓无独立合并步骤，归档终态即末段确认）
 *
 * 测不到的段一律留空，不猜：填一个编出来的耗时，慢任务归因就会失真（INV-20）。
 */
const TIMELINE_FIELD_BY_EVENT = {
  claimed: 'dispatchedAt',
  verified: 'verifiedAt',
  archived: 'mergedAt',
};

/** 分段耗时：只算两端都测到的段。键名沿用 ACF reliability.md 的分段名。 */
const TIMELINE_STAGE_SPANS = [
  { key: 'queue', from: 'queuedAt', to: 'dispatchedAt', label: '排队等待派发' },
  { key: 'execute', from: 'dispatchedAt', to: 'verifiedAt', label: '派发到验收' },
];

function msBetween(from, to) {
  if (!from || !to) return null;
  const a = Date.parse(from);
  const b = Date.parse(to);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  return Math.max(0, b - a);
}

function percentile(sorted, p) {
  if (!sorted.length) return null;
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil(sorted.length * p) - 1));
  return sorted[idx];
}

function median(sorted) {
  if (!sorted.length) return null;
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : Math.round((sorted[mid - 1] + sorted[mid]) / 2);
}

/**
 * 从事件日志投影周期时间。
 *
 * 单遍扫描：只留时间点，不留事件体——事件体带整份任务快照，全留会白吃几十 MB 内存。
 *
 * 返回 { items, daily, stageSummary, coverage, eventCount, unparsable }。
 */
function projectTimeline(journalPath) {
  const text = fs.readFileSync(journalPath, 'utf8');
  const byTask = new Map();
  const daily = new Map();
  let eventCount = 0;
  let unparsable = 0;

  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (!line) continue;
    eventCount += 1;
    let e;
    try {
      e = JSON.parse(line);
    } catch {
      unparsable += 1;
      continue;
    }
    const taskId = e && e.taskId;
    const at = e && e.at;
    if (!taskId || !at) continue;
    const type = e.type;

    let t = byTask.get(taskId);
    if (!t) {
      t = { taskId, queuedAt: null, dispatchedAt: null, verifiedAt: null, mergedAt: null, lastAt: null };
      byTask.set(taskId, t);
    }
    if (!t.lastAt || at > t.lastAt) t.lastAt = at;

    // 进入 ready 队列：第一个 to === 'ready' 的事件。
    if (!t.queuedAt && e.to === 'ready') t.queuedAt = at;
    const field = TIMELINE_FIELD_BY_EVENT[type];
    if (field && !t[field]) t[field] = at;

    // 日聚合（按 UTC 日期，与事件时间戳同一时基，不做时区偏移）。
    const day = at.slice(0, 10);
    let d = daily.get(day);
    if (!d) {
      d = { date: day, created: 0, ready: 0, verified: 0, archived: 0 };
      daily.set(day, d);
    }
    if (type === 'created') d.created += 1;
    else if (type === 'verified') d.verified += 1;
    else if (type === 'archived') d.archived += 1;
    if (e.to === 'ready') d.ready += 1;
  }

  const items = [];
  const coverage = { tasks: 0, withQueued: 0, withDispatched: 0, withVerified: 0, withMerged: 0, withTotal: 0 };
  for (const t of byTask.values()) {
    const stageDurationsMs = {};
    for (const span of TIMELINE_STAGE_SPANS) {
      const ms = msBetween(t[span.from], t[span.to]);
      if (ms !== null) stageDurationsMs[span.key] = ms;
    }
    // 未归档的任务以末条事件为右端点，totalMs 表示「到目前为止花了多久」。
    const end = t.mergedAt || t.lastAt;
    const totalMs = msBetween(t.queuedAt, end);
    items.push({
      taskId: t.taskId,
      queuedAt: t.queuedAt,
      dispatchedAt: t.dispatchedAt,
      firstProgressAt: null,
      receiptAt: null,
      verifiedAt: t.verifiedAt,
      mergedAt: t.mergedAt,
      totalMs,
      stageDurationsMs,
    });
    coverage.tasks += 1;
    if (t.queuedAt) coverage.withQueued += 1;
    if (t.dispatchedAt) coverage.withDispatched += 1;
    if (t.verifiedAt) coverage.withVerified += 1;
    if (t.mergedAt) coverage.withMerged += 1;
    if (totalMs !== null) coverage.withTotal += 1;
  }
  // 新的在前；没进过 ready 队列的排在最后。
  items.sort((a, b) => {
    if (a.queuedAt && b.queuedAt) return a.queuedAt < b.queuedAt ? 1 : a.queuedAt > b.queuedAt ? -1 : 0;
    if (a.queuedAt) return -1;
    if (b.queuedAt) return 1;
    return String(a.taskId).localeCompare(String(b.taskId));
  });

  // 日聚合补齐空日：趋势线不能因为某天没事件就断一格。
  const days = [...daily.keys()].sort();
  const dailyOut = [];
  if (days.length) {
    const start = Date.parse(`${days[0]}T00:00:00.000Z`);
    const end = Date.parse(`${days[days.length - 1]}T00:00:00.000Z`);
    for (let t = start; t <= end; t += 86400000) {
      const key = new Date(t).toISOString().slice(0, 10);
      dailyOut.push(daily.get(key) || { date: key, created: 0, ready: 0, verified: 0, archived: 0 });
    }
  }

  const stageSummary = {};
  for (const span of TIMELINE_STAGE_SPANS) {
    const values = items.map((i) => i.stageDurationsMs[span.key]).filter((v) => typeof v === 'number').sort((a, b) => a - b);
    if (!values.length) continue;
    stageSummary[span.key] = {
      label: span.label,
      count: values.length,
      medianMs: median(values),
      p95Ms: percentile(values, 0.95),
      maxMs: values[values.length - 1],
    };
  }
  const totals = items.map((i) => i.totalMs).filter((v) => typeof v === 'number').sort((a, b) => a - b);
  if (totals.length) {
    stageSummary.total = {
      label: '进入就绪到归档（或至今）',
      count: totals.length,
      medianMs: median(totals),
      p95Ms: percentile(totals, 0.95),
      maxMs: totals[totals.length - 1],
    };
  }

  return { items, daily: dailyOut, stageSummary, coverage, eventCount, unparsable };
}

/**
 * 取 dashboard-block 契约文件。
 *
 * 解析顺序与契约 §5 一致：**框架契约文件 → 接入仓固化的契约包 → 内置副本**。
 * 本函数自带解析（不依赖任何接入仓内部模块），因此本文件可以复制到任意目录运行：
 *   ① --framework 指定的目录 → ② ORCH_FRAMEWORK_DIR → ③ <root>/contracts/agent-collaboration-framework/
 *      下**带该契约的最大版本目录** → ④ 内置副本（降级兜底，由调用方标 rulesSource=inline-fallback）。
 *
 * 返回 { file, kind, rules, frameworkVersion }；kind ∈ framework-contract | vendored-contract。
 */
function loadContractDebtRules(root, frameworkOverride) {
  const candidates = [];
  const explicit = frameworkOverride || process.env.ORCH_FRAMEWORK_DIR;
  if (explicit) {
    candidates.push({
      file: path.join(path.resolve(explicit), 'schemas', 'dashboard-block.schema.json'),
      kind: 'framework-contract',
    });
  }

  const contractsRoot = path.join(root, 'contracts', 'agent-collaboration-framework');
  if (fs.existsSync(contractsRoot)) {
    const versions = fs
      .readdirSync(contractsRoot)
      .filter((v) => fs.existsSync(path.join(contractsRoot, v, 'schemas', 'dashboard-block.schema.json')))
      .sort()
      .reverse();
    for (const v of versions) {
      candidates.push({ file: path.join(contractsRoot, v, 'schemas', 'dashboard-block.schema.json'), kind: 'vendored-contract' });
    }
  }

  for (const c of candidates) {
    if (!fs.existsSync(c.file)) continue;
    let schema;
    try {
      schema = readJson(c.file);
    } catch {
      continue;
    }
    const rules = schema['x-acf-debt-rules']?.rules;
    if (!rules || typeof rules !== 'object') continue;
    return { file: c.file, kind: c.kind, rules, frameworkVersion: readFrameworkVersion(path.dirname(c.file)) };
  }
  return null;
}

/**
 * 框架版本实读：契约文件同目录的 versions.json 的 framework.version。
 * 读不到就是 'unknown'——**不猜、不硬编码**，否则框架升版后出生证明会悄悄过期而无人察觉。
 */
function readFrameworkVersion(schemaDir) {
  const file = path.join(schemaDir, 'versions.json');
  if (!fs.existsSync(file)) return 'unknown';
  try {
    return readJson(file)?.framework?.version ?? 'unknown';
  } catch {
    return 'unknown';
  }
}

/** 接入仓当前提交：GIT_COMMIT 环境变量优先，其次 <root> 的 git HEAD；读不到记 'unknown'。 */
function readRepoCommit(root) {
  if (process.env.GIT_COMMIT) return process.env.GIT_COMMIT;
  try {
    const out = execFileSync('git', ['-C', root, 'rev-parse', 'HEAD'], {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    });
    return out.trim() || 'unknown';
  } catch {
    return 'unknown';
  }
}

/** 相对接入仓根的路径（跨盘符或越出根目录时退回绝对路径）。 */
function relPath(root, target) {
  const rel = path.relative(root, target);
  return rel && !rel.startsWith('..') ? rel.split(path.sep).join('/') : target;
}

/**
 * 门禁是否只是通用项：
 * 通用 = 判据文本落在通用集合里，且门禁文本没有命中该任务的 scope 文件或任务标识。
 */
function gatesAreOnlyGeneric(task, genericCheckTexts) {
  const gates = Array.isArray(task.gates) ? task.gates : [];
  if (!gates.length) return true;
  const scopeFiles = (task.scope && task.scope.files) || [];
  const needles = [];
  for (const f of scopeFiles) {
    needles.push(f);
    const base = String(f).split('/').pop();
    // 只有带扩展名的才当文件名用；目录前缀与 glob 不参与文件名匹配。
    if (base && base.includes('.')) needles.push(base);
  }
  needles.push(task.taskId);
  for (const gate of gates) {
    const text = `${gate.command || ''} ${gate.check || ''}`;
    if (needles.some((n) => n && text.includes(n))) return false;
  }
  return gates.every((gate) => {
    const text = `${gate.command || ''} ${gate.check || ''}`;
    return genericCheckTexts.some((g) => text.includes(g));
  });
}

function detectDebts({ tasks, capabilities, rules, cadenceHours, lastEventAt, now }) {
  const items = [];
  const genericCheckTexts = rules['TASK-UNSPECIFIC-GATES']?.genericCheckTexts || [];

  for (const task of tasks) {
    const missing = rules['TASK-MISSING-SUCCESS-CRITERIA'];
    if (!Array.isArray(task.successCriteria) || task.successCriteria.length === 0) {
      items.push({
        code: 'TASK-MISSING-SUCCESS-CRITERIA',
        severity: missing.severity,
        title: `${task.taskId} 缺验收标准`,
        detail: 'successCriteria 为空数组，任务单无法被验收',
        basis: missing.basis,
        refs: [task.taskId],
      });
    }
    const generic = rules['TASK-UNSPECIFIC-GATES'];
    if (gatesAreOnlyGeneric(task, genericCheckTexts)) {
      items.push({
        code: 'TASK-UNSPECIFIC-GATES',
        severity: generic.severity,
        title: `${task.taskId} 门禁只有通用项`,
        detail: '全部门禁都是通用静态检查，没有指向本任务范围的判据',
        basis: generic.basis,
        refs: [task.taskId],
      });
    }
  }

  for (const [key, state] of Object.entries(capabilities || {})) {
    const block = CAPABILITY_BLOCKS[key];
    if (state === 'unsupported') {
      items.push({
        code: 'CAPABILITY-NOT-SUPPORTED',
        severity: rules['CAPABILITY-NOT-SUPPORTED'].severity,
        title: `能力未支持：${key}`,
        detail: `对应区块 ${block} 不渲染`,
        basis: rules['CAPABILITY-NOT-SUPPORTED'].basis,
        refs: [key],
      });
    } else if (state === 'partial') {
      items.push({
        code: 'CAPABILITY-PARTIAL',
        severity: rules['CAPABILITY-PARTIAL'].severity,
        title: `能力部分支持：${key}`,
        detail: `对应区块 ${block} 渲染并标注「部分」`,
        basis: rules['CAPABILITY-PARTIAL'].basis,
        refs: [key],
      });
    }
  }

  if (lastEventAt) {
    const ageMs = now - Date.parse(lastEventAt);
    if (Number.isFinite(ageMs) && ageMs > cadenceHours * 3600 * 1000) {
      items.push({
        code: 'STALE-DATA',
        severity: rules['STALE-DATA'].severity,
        title: '状态面长时间没有新事件',
        detail: `末条事件距今 ${Math.round(ageMs / 3600000)} 小时，超过周期 ${cadenceHours} 小时`,
        basis: rules['STALE-DATA'].basis,
        refs: [lastEventAt],
      });
    }
  }
  return items;
}

function buildTaskView(task, genericCheckTexts) {
  const scope = task.scope || {};
  const history = Array.isArray(task.history) ? task.history : [];
  const last = history[history.length - 1] || {};
  return {
    taskId: task.taskId,
    contextId: task.contextId ?? null,
    type: task.type ?? null,
    title: task.title ?? null,
    status: task.status,
    verdict: last.verdict ?? last.payload?.verdict ?? null,
    verdictRationale: last.verdictRationale ?? last.payload?.rationale ?? null,
    riskClass: task.riskClass ?? null,
    riskRationale: task.riskRationale ?? null,
    gateProfile: task.gateProfile ?? null,
    agentRole: task.agentRole ?? null,
    createdAt: task.createdAt ?? null,
    deadline: task.deadline ?? null,
    dependsOn: Array.isArray(task.dependsOn) ? task.dependsOn : [],
    objective: task.objective ?? null,
    successCriteria: Array.isArray(task.successCriteria) ? task.successCriteria : [],
    scopeFiles: Array.isArray(scope.files) ? scope.files : [],
    scopeExclusions: Array.isArray(scope.exclusions) ? scope.exclusions : [],
    gates: (Array.isArray(task.gates) ? task.gates : []).map((g) => ({
      command: g.command,
      check: g.check ?? null,
      threshold: g.threshold ?? null,
      scope: gatesAreOnlyGeneric(task, genericCheckTexts) ? 'general' : 'task',
    })),
    artifacts: task.artifacts && typeof task.artifacts === 'object' ? task.artifacts : {},
    manualReview: Array.isArray(task.manualReview) ? task.manualReview : [],
    history,
  };
}

/**
 * 解析命令行参数。--root 缺省取进程 cwd——工具被复制到任意目录后，
 * 在接入仓根目录下执行即可，不必额外传参。
 */
function parseArgs(argv) {
  const out = { cadenceHours: 168, root: process.cwd() };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--cadence-hours') out.cadenceHours = Number(argv[i + 1]);
    else if (argv[i] === '--out') out.out = argv[i + 1];
    else if (argv[i] === '--root') out.root = argv[i + 1];
    else if (argv[i] === '--manifest') out.manifest = argv[i + 1];
    else if (argv[i] === '--framework') out.framework = argv[i + 1];
  }
  out.root = path.resolve(out.root);
  return out;
}

/**
 * 按契约文件名发现适配层清单（未显式给 --manifest 时用）。
 *
 * 只认契约里的文件名 adapter-manifest.json——这是框架级的文件名，接入仓把它放在哪由它自己定，
 * 本文件不写死任何目录布局。查找有界：最多四层，跳过依赖目录与构建产物目录；
 * 命中多份就报错并列出候选，绝不猜一份。
 */
const MANIFEST_FILENAME = 'adapter-manifest.json';
const MANIFEST_SEARCH_MAX_DEPTH = 4;
const MANIFEST_SKIP_DIRS = new Set(['node_modules', '.git', 'dist', 'build', 'coverage', '.next', 'out', 'vendor']);

function discoverManifest(root) {
  const candidates = [];
  const walk = (dir, depth) => {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (entry.isDirectory()) {
        if (MANIFEST_SKIP_DIRS.has(entry.name)) continue;
        if (depth < MANIFEST_SEARCH_MAX_DEPTH) walk(path.join(dir, entry.name), depth + 1);
      } else if (entry.isFile() && entry.name === MANIFEST_FILENAME) {
        candidates.push(path.join(dir, entry.name));
      }
    }
  };
  walk(root, 0);
  candidates.sort();
  if (candidates.length === 0) {
    throw new Error(`未找到适配层清单（${MANIFEST_FILENAME}）：请用 --manifest 显式指定路径`);
  }
  if (candidates.length > 1) {
    throw new Error(`找到多份适配层清单，请用 --manifest 指定其中一份：${candidates.join('、')}`);
  }
  return candidates[0];
}

export function main(argv) {
  const args = parseArgs(argv);
  const root = args.root;
  const manifestPath = args.manifest ? path.resolve(args.manifest) : discoverManifest(root);
  // 编排目录 = 清单所在目录：改进台账 / 工具审计 / Agent Card / 工具契约 / 交付包都从它下面找。
  const orchDir = path.dirname(manifestPath);
  const manifest = readJson(manifestPath);
  const indexPath = path.join(root, manifest.directories.stateIndex);
  const journalPath = path.join(root, manifest.statePlane.journal);
  const index = readJson(indexPath);

  const loaded = loadContractDebtRules(root, args.framework);
  const rules = loaded ? loaded.rules : INLINE_DEBT_RULES;
  const rulesSource = loaded ? loaded.kind : 'inline-fallback';
  const rulesFile = loaded ? loaded.file : null;
  const digest = rulesDigest(rules);
  // 内置副本与契约文件不一致 = 副本已过期。降级时它会直接变成兜底口径，判定跟着漂。
  const inlineStale = loaded ? rulesDigest(INLINE_DEBT_RULES) !== digest : false;

  const now = Date.now();
  const generatedAt = new Date(now).toISOString();
  const capabilities = manifest.capabilities || {};

  const lastEvent = readLastEvent(journalPath);
  const journalLastEventSeq = lastEvent ? (lastEvent.eventSeq ?? lastEvent.seq ?? null) : null;
  const lastEventAt = lastEvent ? (lastEvent.at ?? null) : null;
  const indexLastEventSeq = index.projection?.lastEventSeq ?? null;

  // 周期时间投影：单遍扫事件日志，既出逐任务生命周期，也出日聚合。
  const timeline = projectTimeline(journalPath);
  if (timeline.unparsable > 0) {
    console.warn(`  ！事件日志有 ${timeline.unparsable} 行无法解析，已跳过（周期时间投影不猜它们的时刻）。`);
  }

  const tasks = Array.isArray(index.tasks) ? index.tasks : [];
  const archived = Array.isArray(index.archivedTasks) ? index.archivedTasks : [];

  const statusCounts = {};
  for (const t of tasks) statusCounts[t.status] = (statusCounts[t.status] || 0) + 1;

  const improvementLog = readJsonIfExists(path.join(orchDir, 'improvement-log.json'), { improvements: [] });
  const improvements = Array.isArray(improvementLog.improvements) ? improvementLog.improvements : [];
  const byStatus = {};
  const byType = {};
  const bySource = {};
  let activeCount = 0;
  for (const item of improvements) {
    byStatus[item.status] = (byStatus[item.status] || 0) + 1;
    if (item.type) byType[item.type] = (byType[item.type] || 0) + 1;
    if (item.source) bySource[item.source] = (bySource[item.source] || 0) + 1;
    if (['candidate', 'queued', 'accepted'].includes(item.status)) activeCount += 1;
  }

  const auditLog = readJsonIfExists(path.join(orchDir, 'tool-audit-log.json'), []);
  // tool-audit-log.json 的顶层是 {schemaVersion, updatedAt, audits:[...]}，条目数组在 audits 键下；
  // events/entries 是历史形态，一并兼容，避免换形态就静默变 0。
  const auditEntries = Array.isArray(auditLog)
    ? auditLog
    : (auditLog.audits || auditLog.events || auditLog.entries || []);
  const auditByResult = {};
  const auditByTool = {};
  for (const e of auditEntries) {
    const result = e.result || 'allowed';
    auditByResult[result] = (auditByResult[result] || 0) + 1;
    if (e.toolId) auditByTool[e.toolId] = (auditByTool[e.toolId] || 0) + 1;
  }

  const agentCardDir = path.join(orchDir, 'agent-cards');
  const agentCards = fs.existsSync(agentCardDir)
    ? fs
        .readdirSync(agentCardDir)
        .filter((f) => f.endsWith('.json'))
        .map((f) => readJson(path.join(agentCardDir, f)))
    : [];

  const toolDir = path.join(orchDir, 'tools');
  const toolContracts = fs.existsSync(toolDir)
    ? fs
        .readdirSync(toolDir)
        .filter((f) => f.endsWith('.json'))
        .map((f) => readJson(path.join(toolDir, f)))
    : [];

  const packDir = path.join(orchDir, 'delivery-packs');
  const deliveryPacks = fs.existsSync(packDir)
    ? fs
        .readdirSync(packDir)
        .filter((f) => f.endsWith('.json'))
        .map((f) => readJson(path.join(packDir, f)))
    : [];

  const genericCheckTexts = rules['TASK-UNSPECIFIC-GATES']?.genericCheckTexts || [];
  const debtItems = detectDebts({
    tasks,
    capabilities,
    rules,
    cadenceHours: args.cadenceHours,
    lastEventAt,
    now,
  });
  const debtCounts = { error: 0, warn: 0 };
  for (const d of debtItems) debtCounts[d.severity] = (debtCounts[d.severity] || 0) + 1;

  const blocks = {
    freshness: {
      generatedAt,
      indexDigest: sha256File(indexPath),
      lastEventSeq: indexLastEventSeq,
      journalLastEventSeq,
      eventSeqMatch: journalLastEventSeq !== null && journalLastEventSeq === indexLastEventSeq,
      cadenceHours: args.cadenceHours,
      sources: {
        index: manifest.directories.stateIndex,
        journal: manifest.statePlane.journal,
        improvementLog: relPath(root, path.join(orchDir, 'improvement-log.json')),
        toolAuditLog: relPath(root, path.join(orchDir, 'tool-audit-log.json')),
        manifest: relPath(root, manifestPath),
      },
    },
    debts: { items: debtItems, counts: debtCounts },
    queue: {
      statusCounts,
      activeCount: tasks.length,
      archivedCount: archived.length,
      eventCount: timeline.eventCount,
      highRiskCount: tasks.filter((t) => t.riskClass === 'R2').length,
    },
    tasks: { items: tasks.map((t) => buildTaskView(t, genericCheckTexts)) },
    exceptions: {
      deadLetters: tasks.filter((t) => t.deadLetter === true),
      reworkProposals: [],
      pendingApprovals: [],
    },
    improvements: {
      total: improvements.length,
      activeCount,
      byStatus,
      byType,
      bySource,
      items: improvements.map((i) => ({
        improvementId: i.improvementId,
        status: i.status,
        title: i.title,
        type: i.type ?? null,
        layer: i.layer ?? null,
        source: i.source ?? null,
        relatedTaskId: i.relatedTaskId ?? null,
      })),
    },
    capabilityGaps: {
      declared: capabilities,
      unsupported: Object.keys(capabilities).filter((k) => capabilities[k] === 'unsupported'),
      partial: Object.keys(capabilities).filter((k) => capabilities[k] === 'partial'),
      missingBlocks: [],
    },
  };

  // 能力区块：只产出声明为 supported / partial 的；unsupported 的整块不产出。
  if (capabilities.executorSession !== 'unsupported') {
    blocks.agents = {
      items: agentCards.map((c) => ({
        agentId: c.agentId,
        role: c.role,
        availability: c.availability ?? null,
        skills: Array.isArray(c.skills) ? c.skills : [],
        note: c.note ?? null,
      })),
    };
  }
  if (capabilities.gateAssurance !== 'unsupported') {
    blocks.gateEvidence = {
      commands: (manifest.gates || []).map((g) => ({
        command: g.command,
        check: g.check ?? null,
        threshold: g.threshold ?? null,
      })),
      declared: (manifest.gates || []).map((g) => g.command),
    };
  }
  if (capabilities.scopeAmendment !== 'unsupported') {
    blocks.scopeAmendments = {
      items: tasks
        .filter((t) => (t.scopeAmendmentCount || 0) > 0)
        .map((t) => ({ taskId: t.taskId, count: t.scopeAmendmentCount || 0, amendments: [] })),
    };
  }
  if (capabilities.timing !== 'unsupported') {
    // 周期时间区块：逐任务生命周期 + 日聚合 + 分段耗时摘要 + 观测覆盖率。
    // 覆盖率是刻意暴露的：能测到的段与测不到的段必须分开说，不能让人以为全量可测。
    blocks.timeline = {
      items: timeline.items,
      daily: timeline.daily,
      stageSummary: timeline.stageSummary,
      coverage: timeline.coverage,
    };
  }
  if (capabilities.dependencyResolution !== 'unsupported') {
    blocks.dependencyTransfer = {
      items: tasks.flatMap((t) => (t.dependencyResolutions || []).map((d) => ({ taskId: t.taskId, ...d }))),
    };
  }
  if (capabilities.policyPacks !== 'unsupported') {
    blocks.policyHits = { items: [] };
  }

  // 声明为 supported 却没产出对应区块 = 数据块自身不完整，显式暴露而不是静默。
  blocks.capabilityGaps.missingBlocks = Object.keys(capabilities)
    .filter((k) => capabilities[k] === 'supported' && !blocks[CAPABILITY_BLOCKS[k]])
    .map((k) => CAPABILITY_BLOCKS[k]);

  const payload = {
    contractRef: CONTRACT_REF,
    version: CONTRACT_VERSION,
    generatedAt,
    provenance: {
      repo: manifest.projectId,
      commit: readRepoCommit(root),
      frameworkVersion: loaded ? loaded.frameworkVersion : 'unknown',
      indexPointer: manifest.directories.stateIndex,
      journalPointer: manifest.statePlane.journal,
      lastEventSeq: indexLastEventSeq,
      indexDigest: blocks.freshness.indexDigest,
      rulesDigest: digest,
      rulesSource,
    },
    capabilities,
    blocks,
  };

  // 审计与交付包不进契约区块，但页面的「工具与审计」区要用——挂到 provenance 之外的扩展字段。
  payload.blocks.tooling = {
    auditSummary: { total: auditEntries.length, byResult: auditByResult, byTool: auditByTool },
    toolContracts: toolContracts.map((t) => ({
      toolId: t.toolId,
      category: t.category,
      sideEffect: t.sideEffect,
      allowedRoles: t.allowedRoles || [],
      description: t.description ?? null,
    })),
    deliveryPacks: deliveryPacks.map((p) => ({
      packageId: p.packageId ?? null,
      fileName: p.fileName ?? null,
      generatedAt: p.generatedAt ?? null,
      counts: p.counts ?? {},
    })),
  };

  // 缺省输出：接入仓根下的 dashboard-block.json。接入方要放到别处就传 --out。
  const outPath = args.out ? path.resolve(root, args.out) : path.join(root, 'dashboard-block.json');
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');

  console.log(`看板数据块已生成：${relPath(root, outPath)}`);
  console.log(`  在途 ${blocks.queue.activeCount} ｜ 归档 ${blocks.queue.archivedCount} ｜ 事件 ${blocks.queue.eventCount}`);
  console.log(`  欠账 error ${debtCounts.error} ｜ warn ${debtCounts.warn}`);
  if (blocks.timeline) {
    const c = blocks.timeline.coverage;
    console.log(
      `  周期时间：任务 ${c.tasks} ｜ 测到入队 ${c.withQueued} ｜ 测到派发 ${c.withDispatched} ｜ 测到验收 ${c.withVerified} ｜ 测到归档 ${c.withMerged}`,
    );
    console.log(`  日聚合 ${blocks.timeline.daily.length} 天（UTC 日界）｜ 段摘要 ${Object.keys(blocks.timeline.stageSummary).join(' / ') || '无'}`);
  }
  console.log(`  eventSeq 对账：索引 ${indexLastEventSeq} / 日志 ${journalLastEventSeq} → ${blocks.freshness.eventSeqMatch ? '一致' : '不一致'}`);
  console.log(`  判定规则来源：${rulesSource}${rulesFile ? `（${relPath(root, rulesFile)}）` : '（框架仓不可达，用内置副本兜底）'}`);
  console.log(`  判定规则摘要：${digest}`);
  if (rulesSource === 'inline-fallback') {
    console.warn('  ！降级告警：本次判定用的是内置副本口径，摘要与契约必然不符，消费方应把此数据块标为「非契约版口径」。');
  }
  if (inlineStale) {
    console.warn('  ！副本漂移告警：内置副本与契约文件的规则摘要不一致，副本已过期——框架升级后请同步本工具内置的 INLINE_DEBT_RULES。');
  }
  console.log('  提醒：本脚本只读状态面，不推进任何状态；页面是构建期静态产物。');
}

/** 直接执行时跑一次；被 import 时只导出函数，由调用方决定何时跑。 */
function isDirectRun() {
  try {
    const entry = process.argv[1];
    if (!entry) return false;
    return path.resolve(entry) === path.resolve(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (isDirectRun()) main(process.argv.slice(2));
