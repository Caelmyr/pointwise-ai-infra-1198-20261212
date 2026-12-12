# 合批保管接口规范

## 1. 批号配置

`POST /v1/lots` 登记批号、配方版本、每釜最低样本数、预期釜号和交割策略。
配置首次写入后不可静默变更，再次写入不同配置（含 `settlement`）会被拒绝。

```json
{
  "lot": "LOT-H3",
  "recipe_version": 9,
  "minimum_samples": 2,
  "expected_vessels": ["A", "B"],
  "settlement": "partial"
}
```

`settlement` 缺省为 `whole`：

| 取值 | 含义 |
|---|---|
| `whole` | 整批等待：证据不齐时不签发任何可领取凭证，只持久化等待关系 |
| `partial` | 分批先行：已校准釜先签发部分凭证，补批后签发不重叠的补充凭证 |

策略随批号配置冻结，闭合、凭证签发和下游领取都按落账的策略执行。

## 2. 观测接入

`POST /v1/observations` 的 `observations` 是数组。每条记录包含：

| 字段 | 类型 | 说明 |
|---|---|---|
| `key` | string | 同一批内的逻辑观测身份 |
| `lot` | string | 批号 |
| `vessel` | string | 提取釜号，保存为大写 |
| `volume` | decimal text | 本微批液量 |
| `concentration` | decimal text | 本微批浓度观测 |
| `revision` | positive integer | 修订号 |
| `recipe_version` | positive integer | 配方版本 |
| `valid` | boolean | 缺省为 true；false 表示占位或掩码槽 |

同一 `key` 的新修订替换旧修订；同修订内容不同则拒绝。完全相同的重送
只保留一次。无效槽位以原因码返回，不参与液量和溶质量。

## 3. 报告

`GET /v1/report?lot=LOT-H3` 返回指定釜的样本数、液量、溶质量、校准状态，
以及当前可采用的釜和待补样本。只有达到门槛的釜进入 `calibrated` 和
`calibrated_solute`。所有预期釜都达到门槛时 `whole_lot` 为 true。
`vessel_keys` 给出每釜纳入归约的观测身份范围。报告是只读的，不消耗任何
凭证。

## 4. 闭合、等待与领取

`POST /v1/close` 只读当前证据，按该批落账的策略保存本次业务决定，并把
等待或闭合状态持久化（重开后可读）。闭合本身不消耗已有凭证。

- `whole` 策略：证据不齐时返回等待、不签发凭证；证据完整时签发一张
  `kind=whole` 的凭证，金额为各已校准釜液量乘浓度后的精确总和，
  只接受 `target_lot=whole`。
- `partial` 策略：存在已校准但尚未被凭证覆盖的釜时，为这些釜签发
  `kind=partial` 的凭证，金额固定为当时的可校准溶质量，关系记录为
  `awaiting-<待补釜>`，`accepted_targets` 只含本次覆盖的釜；补批完成后
  为新进入整批范围的釜签发 `kind=supplement` 的补充凭证。各凭证的釜范围
  和观测身份范围互不重叠。若首次闭合时证据已完整，直接签发整批凭证。

`GET /v1/closure?lot=LOT-H3` 返回持久化的闭合记录：`status`
（`waiting`/`closed`）、`waiting_for`、`recipe_version`、`observed_keys`、
`relation`、`settlement` 和已关联的凭证标识。补批完成后等待状态被完整
结果取代。

`POST /v1/release` 接收 `claim_id`、`target_lot` 和 `recipe_version`。
依次检查：凭证存在、未领取、配方版本一致、物料身份在凭证
`accepted_targets` 范围内。整批凭证只接受 `target_lot=whole`；部分或补充
凭证只接受其覆盖的釜号，拒绝 `whole` 和其他釜。领取成功后写入一条回执，
并把凭证状态持久化为 `released`；重复领取被拒绝。

## 5. 对账与快照

`GET /v1/audit?lot=...` 检查凭证与回执是否一致、凭证范围是否重叠、闭合
记录与报告是否相符。`GET /v1/snapshot?lot=...` 返回报告指纹、观测身份、
闭合记录、凭证、回执和 SQLite 可读状态，用于重启后的复核。
