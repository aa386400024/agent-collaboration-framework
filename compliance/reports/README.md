# 报告收件箱

这个目录是**唯一入口**：把接入仓 CI 回传的 `adapter-report.json` 放进来，框架侧才算收到回传。

```bash
# 接入仓侧（CI 里跑，--level must 与合并门禁同口径）
python -m conformance.adapter.run_adapter \
  --manifest <清单> --root . --level must \
  --report-json acf-report.json

# 回传到框架仓（放在收件箱里，文件名随你）
cp acf-report.json compliance/reports/<owner>__<name>@<短sha>.json

# 框架仓侧：重算台账与看板
python conformance/collect_reports.py
```

几点口径：

- **文件名不参与判定**，归属只认报告里的 `provenance.repo`。改了文件名不影响结论，改了 `provenance` 就等于换了个仓。
- **同一仓多份报告按 `generatedAt` 取最新**，旧的保留在目录里（可追溯），台账里计为「已由新报告取代」。
- **不许手改报告内容**。它不是给人读的摘要，是证据；改一个数字就等于伪造证据。真跑一次的成本只有几秒。
- **报告必须带出生证明**（`provenance.repo` / `commit` / `frameworkVersion`）。缺了会被拒收并出现在看板的「被拒报告」里——这是故意的，宁可红一次也不要一份不知道来自哪里的通过。

细则见 `docs/compliance-ledger.md`。