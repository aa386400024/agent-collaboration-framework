# 安全策略

## 这个仓的安全面是什么

本仓是**规范 + 机读契约 + 闸门**，没有服务、没有数据库、不接收外部输入、不执行接入方代码。
它的安全面因此很窄，但很具体：

1. **契约被绕过**：有人用一份形状合法但结论伪造的报告换到「绿」——`compliance/` 的台账只证明「某提交上存在一份形状合法的通过结论」，不证明报告未被伪造（见 `docs/compliance-ledger.md` §6）。
2. **门禁被静默关掉**：workflow 被改名、被加 `continue-on-error`、被注释掉；本地闸门被 `--report-only` 之类的开关自我豁免。
3. **凭证泄漏**：workflow 里 `persist-credentials` 未关闭、报告里带 token、`compliance/reports/` 被塞进带凭据的日志。
4. **供应链**：GitHub Actions 用可变 tag（`@v4` 而非 `@<sha>`）时，上游被改写即等于本仓被改写。

## 怎么报

- 一般问题走 issue，标题加 `[security]` 前缀。
- **不要在 issue 里贴可利用细节**（具体绕过路径、伪造报告样例、凭证）。需要私密渠道时用 GitHub 的 Security Advisory（`Security` → `Advisories` → `Report a vulnerability`）。
- 期望节奏：确认收到 ≤3 个工作日；给出「修 / 不修 + 理由」≤10 个工作日。不修也会写进 `NON-GOALS.md`，不留悬空承诺。

## 已知的、故意的安全取舍

- **报告可信度靠来源，不靠签名**：当前没有对 `adapter-report` 做签名或校验和。也就是说，能写 `compliance/reports/` 的人可以放一份自己造的报告。这条是可接受的**因为**收件箱改动走 PR 评审（见 `CODEOWNERS`），而不是因为「没人会这么干」。
- **Actions 仍用版本 tag**：`@v4` / `@v5` 是浮动引用。固定到 40 位 SHA 需要在联网环境下逐条核实，凭记忆写一个 SHA 比不写更坏（写错指向未知提交）。当前策略是以 `dependabot` 承接升级提醒，待核验后再固定。
- **单人维护**：`CODEOWNERS` 里的规则不产生「第二个人看过」。R2 交付的自签降级见 `docs/solo-review.md`——降级是**显式**的，不是默认。

## 支持与不支持的版本

框架版本：`schemas/versions.json` 的 `compatibility` 区间内的接入方才被承认；区间外的接入方必须显式声明 `unknownEnumPolicy`。
运行环境：python `>=3.11, <3.14`；超出区间的 python 上做出来的结论不作为证据。