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
| `batch_closure` | 判断证据是否支持普通整批交割 | `POST /v1/close` | `src/medbatch/batch_closure/planner.py` | `tests/test_batch_closure.py` |
| `custody_ledger` | 保存观测、凭证、回执与批号配置 | SQLite | `src/medbatch/custody_ledger/store.py` | `tests/test_custody_ledger.py` |
| `release_gate` | 检查凭证身份并提交一次领取 | `POST /v1/release` | `src/medbatch/release_gate/policy.py` | `tests/test_release_gate.py` |
| `reconciliation` | 对账报告、凭证、回执和重开状态 | `/v1/audit`、`/v1/snapshot` | `src/medbatch/reconciliation/summary.py` | `tests/test_reconciliation.py` |

模块依赖为 `lot_intake` → `vessel_evidence` → `blend_math` →
`batch_closure` → `custody_ledger`；`release_gate` 和 `reconciliation`
使用保管账本公开契约，各模块只导入相邻模块的公开门面。

## 3. 关键边界

| 场景 | 风险 | 当前设计 |
|---|---|---|
| 同一观测重送 | 液量和溶质量重复计入 | 按 `key` 和修订选择一次 |
| 同修订冲突 | 后写静默覆盖事实 | 拒绝冲突并保留错误原因 |
| 掩码占位 | 哨兵值进入加权总量 | 接入阶段隔离，原因码可读 |
| 单釜样本不足 | 未校准物料提前进入整批 | 只累计达到门槛的釜 |
| 配方版本混入 | 不同配方证据相加 | 批号配置和观测版本联查 |
| 重复领取 | 同一凭证支付两次 | SQLite 事务内一次性状态迁移 |
| 进程重启 | 已领物料被误判可领 | 凭证、回执和批号配置持久化 |

## 4. 数值与身份不变式

- 溶质量按每条有效观测的液量乘浓度求和，再按釜和整批汇总。
- 十进制输入保持精确，不使用二进制浮点作为凭证金额。
- 观测加入顺序、微批切分和完全重送不改变规范报告。
- 凭证身份包含批号、类型、金额、关系、范围和配方版本。
- 领取目标必须落在凭证允许的物料身份集合内，成功后不可重复消费。

## 5. 当前范围

当前只支持完整证据等待和整批凭证交割。部分釜先行、补批关系及对应下游
分批领取属于后续业务能力，账本契约已保留凭证类型、关系和目标集合字段。
运行环境为 Python 3.11 标准库、单进程 SQLite 和可选单容器部署。

