# Medbatch 设计文档

## 1. 项目定位与目标

- 应用领域：AI Infra 与底层算法 - 分布式训练 / 批处理数值对齐。
- 工程定位：面向中药提取多釜供液，按观测身份做确定性归约，以釜级样本
  门槛决定可采用范围，把合批决定落实到持久化凭证和物料领取回执。
- 目标用户：提取车间记录员、合批值班员和成品库接管员。

## 2. 模块划分

| 模块 | 核心职责 | 对外入口 | 核心实现 | 测试 |
|---|---|---|---|---|
| `lot_intake` | 校验批内观测、选择修订、隔离掩码 | `POST /v1/observations` | `src/medbatch/lot_intake/service.py` | `tests/test_lot_intake.py` |
| `vessel_evidence` | 计算每釜样本数、液量与溶质量 | 报告 | `src/medbatch/vessel_evidence/service.py` | `tests/test_vessel_evidence.py` |
| `blend_math` | 对可采用釜做精确加权归约 | `GET /v1/report` | `src/medbatch/blend_math/reducer.py` | `tests/test_blend_math.py` |
| `batch_closure` | 按落账策略决定等待、部分或整批交割 | `POST /v1/close` | `src/medbatch/batch_closure/planner.py` | `tests/test_batch_closure.py` |
| `custody_ledger` | 保存观测、凭证、回执、闭合记录与批号配置 | SQLite | `src/medbatch/custody_ledger/store.py` | `tests/test_custody_ledger.py` |
| `release_gate` | 检查凭证身份并提交一次领取 | `POST /v1/release` | `src/medbatch/release_gate/policy.py` | `tests/test_release_gate.py` |
| `reconciliation` | 对账报告、凭证、回执、闭合记录和重开状态 | `/v1/audit`、`/v1/snapshot` | `src/medbatch/reconciliation/summary.py` | `tests/test_reconciliation.py` |

模块依赖为 `lot_intake` → `vessel_evidence` → `blend_math` →
`batch_closure` → `custody_ledger`；`release_gate` 和 `reconciliation`
使用保管账本公开契约，各模块只导入相邻模块的公开门面。两种交割策略的
端到端行为由 `tests/test_settlement.py` 覆盖。

## 3. 交割策略

策略在批号配置时选定并随配置冻结（`lots.settlement`），闭合入口、
持久化状态、可领取凭证和下游领取结果都与落账策略一致。

- `whole`（整批等待）：证据不齐时闭合只持久化等待关系（等待哪个釜、
  配方版本、观测身份集合），不签发凭证；证据完整后等待记录被完整结果
  取代，签发一张覆盖全部釜的 `whole` 凭证。
- `partial`（分批先行）：闭合时为尚未被凭证覆盖的已校准釜签发
  `partial` 凭证，金额固定为当时的可校准溶质量，关系记录待补釜；
  补批完成后为新进入整批范围的釜签发 `supplement` 凭证。规划器按釜范围
  去重，已被覆盖的釜不会再次签发，两部分不重叠支付。若首次闭合时证据
  已完整，直接签发整批凭证。

闭合记录持久化在 `closures` 表，包含状态、待补釜、配方版本、观测身份
集合、报告指纹、关系和关联凭证，进程重启后可原样读回。

## 4. 关键边界

| 场景 | 风险 | 当前设计 |
|---|---|---|
| 同一观测重送 | 液量和溶质量重复计入 | 按 `key` 和修订选择一次 |
| 同修订冲突 | 后写静默覆盖事实 | 拒绝冲突并保留错误原因 |
| 掩码占位 | 哨兵值进入加权总量 | 接入阶段隔离，原因码可读 |
| 单釜样本不足 | 未校准物料提前进入整批 | 只累计达到门槛的釜 |
| 配方版本混入 | 不同配方证据相加 | 批号配置和观测版本联查 |
| 部分凭证越权 | A 部分凭证领取 B 或整批物料 | 领取目标必须落在凭证接受集合内 |
| 补充凭证重叠 | 补批凭证重复支付已覆盖物料 | 规划器排除已覆盖釜，对账检查身份范围重叠 |
| 重复领取 | 同一凭证支付两次 | SQLite 事务内一次性状态迁移 |
| 进程重启 | 已领物料被误判可领 | 凭证、回执、闭合记录和批号配置持久化 |
| 策略变更 | 同一批前后交割口径不一致 | `settlement` 随批号配置冻结 |

## 5. 数值与身份不变式

- 溶质量按每条有效观测的液量乘浓度求和，再按釜和整批汇总。
- 十进制输入保持精确，不使用二进制浮点作为凭证金额。
- 观测加入顺序、微批切分和完全重送不改变规范报告。
- 凭证身份包含批号、类型、金额、关系、范围和配方版本。
- 部分与补充凭证的釜范围和观测身份范围互不重叠，合计等于整批溶质量。
- 领取目标必须落在凭证允许的物料身份集合内，成功后不可重复消费。
- 报告查询和闭合执行都不消耗已有凭证。

## 6. 当前范围

支持整批等待与分批先行两种交割策略，策略随批号配置冻结；部分釜先行、
补批关系和对应下游分批领取均已落到持久化凭证。运行环境为
Python 3.11 标准库、单进程 SQLite 和可选单容器部署。
