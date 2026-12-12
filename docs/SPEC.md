# 合批保管接口规范

## 1. 批号配置

`POST /v1/lots` 登记批号、配方版本、每釜最低样本数和预期釜号。
配置首次写入后不可静默变更。

```json
{
  "lot": "LOT-H3",
  "recipe_version": 9,
  "minimum_samples": 2,
  "expected_vessels": ["A", "B"]
}
```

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

## 4. 闭合与领取

`POST /v1/close` 只读当前证据并保存本次业务决定。完整证据的当前基线签发
`kind=whole` 的凭证，金额为各已校准釜液量乘浓度后的精确总和。未完整时
返回等待，不产生可领取凭证。

`POST /v1/release` 接收 `claim_id`、`target_lot` 和 `recipe_version`。
凭证必须未领取、配方版本一致、物料身份在凭证范围内。当前整批凭证只接受
`target_lot=whole`。领取成功后写入一条回执，并把凭证状态持久化为
`released`。

## 5. 对账与快照

`GET /v1/audit?lot=...` 检查凭证与回执是否一致。`GET /v1/snapshot?lot=...`
返回报告指纹、观测身份、凭证、回执和 SQLite 可读状态，用于重启后的复核。

