# 适配层 CI 挂载：干净 clone 下的端到端模拟

**时间**：2026-12-14
**目的**：真实接入仓（`mofang-nestjs`）按 A8 要求新挂了 `.github/workflows/adapter-conformance.yml`，作业内容是「checkout 框架仓 tag → 装依赖 → 跑 `run_adapter`」。本机没有 GitHub runner，所以用**干净 clone + tag** 复现那条命令，把「这个 tag 能不能跑通、真实接入仓能不能拿绿」先证掉。

## 复现

```bash
git clone --depth 1 --branch v2.8.1 \
  https://github.com/aa386400024/agent-collaboration-framework.git /tmp/acf-ci-probe
cd /tmp/acf-ci-probe
python -m conformance.adapter.run_adapter \
  --manifest <接入仓>/docs/team/agent-orchestration/adapter-manifest.json \
  --root <接入仓> --level must --report-json ci-report.json
```

## 结果

```
总计：检查项 15，阻断 0，建议 0，warn 1
  WARN [A5] 29 张任务单使用了历史档位别名（light→fast …）：已按 gateProfileAliases 读时映射并计入，不计阻断
结果：PASS（清单可解析、事件结论齐备、任务单与索引自洽、策略断言无阻断项、CI 挂载可证）
```

- A9 角色分离：PASS（4 个角色已绑定，executor ≠ reviewer）
- A10 规则锚点：PASS（3 条锚点，3 条可达）
- A8 CI 挂载：PASS（`.github/workflows/adapter-conformance.yml` 调用 `run_adapter`，正文无吞失败写法）

同一份 clone 上再跑框架仓自身闸门，确认 tag 自洽：

```
python conformance/run.py   →   总计：检查项 1306，失败 0
```

## 这份证据证明了什么，没证明什么

- **证明了**：`v2.8.1` 这个标签能独立跑通（不依赖工作区的未提交文件）；A1–A10 在真实接入仓上判绿；A8 的判据对「专用 workflow」这种组织方式成立。
- **没证明**：workflow 的 YAML 语法、`permissions`、触发路径、`actions/checkout` 拉公共仓的额度——这些只有在 GitHub runner 上真跑一次才算。**首次合并后要去看那一跑的结论，而不是相信这份模拟。**
- 也没证明依赖版本一致：CI 装的是 `jsonschema>=4.21`、`PyYAML>=6.0`，本机是 4.26 / 6.0.4。