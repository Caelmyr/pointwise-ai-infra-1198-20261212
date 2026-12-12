# Medbatch 中药多釜合批保管

## 本机 Python

需要 Python 3.11，不需要安装任何包。在当前目录执行：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m medbatch demo
PYTHONPATH=src python3 -m medbatch bench --observations 2000 --runs 5
PYTHONPATH=src python3 -m medbatch fuzz --observations 80 --turns 20 --seed 17
```

`demo` 用同一份业务小样演示两种交割策略：

- `LOT-H3`（`whole`，整批等待）：A 釜已有两条有效观测，B 釜只有一条，
  闭合只持久化等待关系（等待 B、配方版本 9、观测身份集合），不签发
  凭证；补入 B 釜第二条观测后签发 `42` 的整批凭证，下游只能以
  `whole` 身份领取一次。
- `LOT-H3P`（`partial`，分批先行）：同样的初始证据下，闭合先为已校准
  的 A 釜签发 `24` 的部分凭证（关系 `awaiting-B`，只允许领取 A 部分），
  等待关系同时落账；A 部分可先行领取。补批后原 A 凭证原样保留，另签发
  不重叠的 B 补充凭证 `18`。两部分各自领取后回执总额为 `42`。

两条链路都输出失败对照：错误物料身份、陈旧配方版本、补批前领取和重复
领取都会被拒绝。`--db ./custody.db` 可保留状态，重开后已领取和未领取
范围仍可区分。

## 命令行与 HTTP

```bash
PYTHONPATH=src python3 -m medbatch --db ./custody.db serve --port 24362
curl -fsS http://127.0.0.1:24362/healthz
curl -fsS http://127.0.0.1:24362/routes
```

主要业务端点：

```text
POST /v1/lots
POST /v1/observations
GET  /v1/report?lot=LOT-H3
POST /v1/close
GET  /v1/closure?lot=LOT-H3
POST /v1/release
GET  /v1/audit?lot=LOT-H3
GET  /v1/snapshot?lot=LOT-H3
```

`POST /v1/lots` 的 `settlement` 字段选择交割策略（`whole` 或
`partial`，缺省 `whole`），随批号配置冻结。`GET /v1/closure` 读取
持久化的等待或闭合状态。字段和状态说明见 [接口规范](docs/SPEC.md)，
模块职责与一致条件见 [设计文档](docs/DESIGN.md)。样例请求在
`examples/`。

## 可选 Docker

```bash
docker compose up --build
```
