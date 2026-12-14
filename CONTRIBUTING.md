# 参与本仓

本仓是**规范与闸门**，不是运行时。改动它的门槛比改业务代码高，原因很简单：接入方会按这里的条款
自证合规。一条写松的护栏不会当场报错，它会让后来所有的「绿」都变便宜。

## 三条不可协商的顺序

1. **先反例，后条款**：新增或修改一条判定，必须先登记一条会失败的反例（`conformance/fixtures/invalid/`
   + `conformance/expected.json` 的预期错误码），再写实现，最后写文档表格。反例不触发 = 护栏失效，
   `run.py` 会直接判它失效。
2. **改真相源，再重生成**：`schemas/versions.json`、`contract-enums.json`、`invariants.yaml`、
   `guard-registry.json` 是真相源；`CONFORMANCE.md`、`llms.txt`、`llms-full.txt` 是生成物。
   改完真相源跑 `python conformance/gen_docs.py`（两遍：第二遍应报「0 份更新」）。
   手改生成物会被 V18 抓。
3. **带 CHANGELOG 提交**：改了契约面或规范面就必须有 CHANGELOG 条目；CI 用
   `--changelog-base` 比对基线，本地用 `--changelog-gate`。

## 本地验收（提交前）

```bash
python -m unittest discover -s conformance/tests        # 判据回归
python conformance/run.py --profile fast                # 文档/注释改动
python conformance/run.py --profile standard            # 普通实现与修复
python conformance/run.py                               # 高风险或发版前（full）
python conformance/run.py --with-adapter                # 顺带跑适配层
```

档位由任务风险决定下限（`gateProfileFloor`，INV-32），**不要用降档换取通过**：降档只减少阶段，
不降低每阶段的判定强度，但一份「跳过 12 个阶段」的 PASS 与一份「全跑了」的 PASS 不是同一个结论。

## 提交信息

`<type>(<scope>): <一句话结论>`，例如 `fix(2.7.0/B1): 闸门不再毒化自己`。
类型用 `feat` / `fix` / `docs` / `refactor` / `test` / `chore`；scope 用批次或模块名。
**一条提交只做一件事**，让拒绝与回滚都不必连带别的改动。

## 不要做的事

- 不要把项目特定取值（目录名、命令、真实任务标识、接入方名称）写进通用层。
- 不要自称接好了：唯一凭证是 `run_adapter` 的报告。
- 不要为了让某个数字好看而改判据；宁可把限制写进 `NON-GOALS.md`。
- 不要在文档里硬写会漂的条数——会漂的数字要么由生成物承载，要么由 V21 的 `DOC_NUMBER_CLAIMS` 钉住。

## 分支与发布

- 主干 `main`；改动走分支 + PR，`CODEOWNERS` 指定评审人。
- 版本三轴见 `schemas/versions.json`；发版同时打 tag，并在 `CHANGELOG.md` 里写清「为什么这一版存在」。
- 破坏性变更走 `CONTRACTS.md` 的 RFC 流程，不允许「先合了再说」。