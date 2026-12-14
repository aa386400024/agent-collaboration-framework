# 一人开发下的终审

> 规范层 · `reviewIndependence` / `soloAttestation` / `soloReviewFloor` 的语义、判定顺序与边界
> 相关：`docs/human-in-the-loop.md` §2｜`schemas/approval.schema.json` 1.2.0｜INV-29｜`conformance/fixtures/valid/bundle-r2-solo-review/`

---

## 1. 为什么需要这一层

终审要求「一个不参与产出的人签字」。这条规则在小团队里成立，在**一个人**身上直接失效：没有第二个人。

两条常见的错解：

- **一律禁止自签。** 结果不是更严，而是 R2 任务永远停在 `submitted`；接着出现两种规避：把该标 R2 的标成 R1，或者压根不写终审记录。**不可满足的约束不会被遵守，只会被绕过。**
- **允许自签但什么都不要求。** 这等于把终审降级成一个字段，比没有这条规则更糟：它让「有人签过字」看起来成立。

2.6.0 取第三条路：**允许自签，但必须显式声明、带补偿控制、且事后看得见降级**。自签不是「通过」，它是**较低保证等级**的一种合法状态。

---

## 2. 字段职责

| 字段 | 位置 | 职责 | 判定作用 |
| --- | --- | --- | --- |
| `reviewIndependence` | `approval` | `independent`（默认）/ `self` | 决定要不要检查补偿控制；`independent` 而实际自签 = 谎报 |
| `soloAttestation.coolingOffHours` | `approval` | 自宣的冷却期小时数 | 不得低于 `soloReviewFloor`；实际时间差不得小于它 |
| `soloAttestation.rerunAfterApproval` | `approval` | 签后是否重跑门禁 | 必须 `true` |
| `soloAttestation.rollbackPlanRef` | `approval` | 回滚方案引用 | R2 自签必填 |
| `soloReviewFloor` | `contract-enums` | 每个风险档的补偿下限 | 真相源，不写进 schema 枚举 |

`reviewIndependence` 缺省按 `independent` 判定——**默认取严**。真实场景里漏填比错填多，而漏填时唯一安全的默认是「你声称自己是独立复核，那就要经得起这条检查」。

---

## 3. 判定顺序

对每条 `final-review` 记录：

1. `approverKind` 不是 `human` → 失败（Agent 不得代签）。
2. `decision = approved-with-conditions` 但缺 `validUntil` → 失败（条件不能永久有效）。
3. `reviewIndependence` 不在词表内 → 失败（独立性必须可判）。
4. 签发人 ∈ 该任务 `verified` / `rejected` 的出具方（自签），且未声明 `self` → 失败（把自签写成独立复核）。
5. 自签且声明 `self`：
   - 缺 `soloAttestation` → 失败；
   - `coolingOffHours` 非数字，或低于风险档下限 → 失败；
   - `rerunAfterApproval ≠ true` → 失败；
   - R2 缺 `rollbackPlanRef` → 失败；
   - **实际间隔**（`approvedAt` − 最近一次结论事件 `at`）< 声明值 → 失败。
6. 独立签发（签发人 ≠ 结论出具方）→ 本条不再追加要求。

注意第 5 条最后一项：声明值与实际值**两个方向都查**。只查下限，「声明 24h、实际 10 分钟」就能过；只查实际值，声明就可以随便写大。

---

## 4. 这套机制证明不了什么

诚实边界，逐条写清楚，免得被当成合规结论引用：

- **冷却期只对齐时间戳。** 它拦得住「签了才想起来补冷却期」，拦不住「人确实等了 24 小时但期间没再看一眼」。
- **`rerunAfterApproval` 只是一个布尔值。** 它证明签发人声明了重跑，不证明重跑发生了、也没证明重跑的是同一份产物。要变成事实，需要把门禁执行结果（exit code、命令、时间）挂进同一事实集，由接入方实现。
- **`rollbackPlanRef` 只对齐引用存在。** 方案写得好不好、演练过没有，本仓不判。回滚演练属于接入方的发布工程。
- **谎报成本不为零，但也不高。** 一个人可以声明 `independent` 然后换个 `approvedBy` 名字签字。本仓能做的只是：让这种伪造需要**主动写一个假身份**，而不是靠默认值蒙混；以及让「谁和谁是同一主体」在 `verified`/`rejected` 事件的 `by` 字段上留下可对照的痕迹。
- **R0/R1 的自签不做强制。** R0 冷却下限为 0，R1 为 4 小时；低于这个等级的摩擦成本会推动人们绕开流程。真要全量强制，用策略包断言自行加严。

---

## 5. 一处常见误用

**把 `self` 当成「小团队的默认值」。** 两个人以上就不该用 `self`：`self` 的含义是「没有第二个人」，不是「懒得找人」。团队里用它，等于把独立复核偷偷降级，还留下一份看起来合规的记录——这比不写终审更难追责。

判断口径很简单：**签发人与结论出具方是不是同一个 `by`？** 是，用 `self` 并交代补偿控制；不是，写 `independent`。两者都不需要解释「我们团队很小」。

---

## 6. 接入方要做什么

1. 升级到 `approval` 1.2.0；已有 `final-review` 记录若签发人与结论出具方不同，行为不变。
2. 一人开发场景：在 CI/脚本里固化「结论事件 → 等够冷却期 → 签字 → 重跑门禁 → 记 `rerunAfterApproval: true`」的顺序，别靠记性。
3. R2 自签前先写 `rollbackPlanRef`，指向真实的回滚步骤（分支、命令、验证点），不是一句「回滚即可」。
4. 如果下游要按保证等级做决策（例如券商场景里的放行门槛），读 `reviewIndependence`，别读「有没有 `final-review` 记录」——后者对自签和独立复核是同一个形状。