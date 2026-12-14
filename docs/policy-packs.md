# 策略包（Policy Packs，v2.2.0）

## 0. 为什么需要可执行断言

`policyRefs` 从 v2.0.0 起就有，但它只是一串锚点，指向"某份文档的某一节"。真实效果是：规则写在文档里，人偶尔读，守卫事后在 pre-commit 拦一次，然后为了过闸临时改改动范围。

这类失败有个共同形状——**它总是同一类东西漏了第二次**：

- 改了 schema，没改校验器与样例；
- 迁移改了策略，没改镜像目录；
- 新任务只登记了一处，另一处登记点漏了；
- 重签发单没写范围关系，谁也说不出新单比旧单多了什么。

这些都能被"任务单字段"直接判定，不需要人读。策略包就是把它们变成断言。

## 1. 形状

```json
{
  "fileKind": "policy-pack",
  "packId": "POLPACK-<项目标识>",
  "version": "1.0.0",
  "frameworkVersionRange": ">=2.2.0 <3.0.0",
  "rules": [
    {
      "id": "POL-01",
      "description": "改 schema 必须同时改校验器与样例",
      "severity": "error",
      "when": { "taskType": ["implementation", "fix"], "scopeTouches": ["schemas/*.json"] },
      "require": {
        "scopeMustInclude": [
          { "pattern": "conformance/checks.py", "reason": "只改 schema 不改校验器，新契约无人执行" }
        ]
      },
      "message": "改 schema 必须把校验器与样例纳入范围。"
    }
  ]
}
```

契约见 `schemas/policy-pack.schema.json`。完整样例：`examples/example-policy-pack.json`。

## 2. 匹配（`when`）

全部条件同时满足才触发；`when: {}` 表示对所有任务生效。

| 条件 | 语义 |
| --- | --- |
| `taskType` | 任务类型白名单 |
| `contextId` | 上下文白名单 |
| `riskClass` | 风险等级白名单（缺省按 `R1`） |
| `scopeTouches` | 任务范围是否接触某区域（glob）；追加的条目也计入 |
| `hasSupersedes` | `true` 只匹配重签发单，`false` 只匹配普通单 |

## 3. 断言（`require`）

至少一条，可组合：

| 断言 | 判定 | 典型用途 |
| --- | --- | --- |
| `scopeMustInclude[]` | 每条 `pattern` 必须被某条范围条目按 `scope.match` 语义覆盖 | 迁移双登记点、记录包目录、同源 spec、契约校验器 |
| `gatesMustInclude[]` | 每条子串必须出现在某条 `gates[].command` 里 | R2 必须挂契约校验门禁 |
| `fieldsMustBePresent[]` | 点号路径必须有非空值 | 重签发必须写 `supersedeScope` |
| `riskClassAtLeast` | 风险等级不低于该值 | 会改状态面的任务不得自评 R0 |

## 4. 处置与归属

- `severity: error`：阻断 `ready`（或按适配层策略阻断交付），必须补范围或补字段；
- `severity: warn`：只记录，用于"提醒但不拦"；
- 清单 `policies[].severity` 可以把某包整体降级为 warn，但**不得把 error 规则升成通过**；
- `owner` 写规则维护方；没有 owner 的 error 规则，第一次被拦时就会有人主张"这规则早该删"。

## 4.1 豁免（`exemptions`，2.8.0 起）

命中是事实，但有时「这次先过」是合理决策。合理决策和静音的区别，全在登记里：

| 字段 | 要求 |
| --- | --- |
| `ruleId` | 必须是包里**真实存在**的规则；引用不存在的规则判 error——豁免一个不存在的规则只是自我安慰 |
| `reason` | 为什么这次允许命中；不接受空串 |
| `owner` | 到期前负责处置的人。没有 owner 的豁免，等于没有人会去处置 |
| `expiresAt` | 到期时间（date-time）。**过期按原级别阻断**，不是降级、不是忽略 |
| `scope` | 可选，缺省视为整个包 |

三条纪律：

1. **豁免不是关规则**：规则照旧求值、照旧计数，只是命中被记成 warn 并标注到期时间；
2. **没有到期的豁免等于永久静音**，和删掉规则没有区别——所以 `expiresAt` 是必填；
3. **续期要留痕**：续期就改 `expiresAt` 并写清为什么还没处置，别把它当例行公事。

## 5. 编写纪律

1. **一条规则只拦一件事**：`require` 里塞三条不同性质的要求，命中时无法判断该补什么。
2. **`message` 必须能直接指导动作**：写"补 `docs/runbooks/` 到 scope"，不写"范围不完整"。
3. **先 warn 再 error**：新规则先跑一周 warn，确认命中都是真阳性再升级——否则第一次上线就会被绕过。
4. **规则要有退出条件**：某条断言的目标将来被工具化（例如登记点合并为一处）时，删规则要连同理由一起删，别留一条永远不再命中的规则占着编号。2.8.0 起 A7 会给从未匹配到任何任务单的规则一条 warn（僵尸策略）——它没死，但它也没在把关。
5. **不得写业务实体**：策略包属于适配层，通用层不出现项目取值。框架仓内只提供契约与样例。