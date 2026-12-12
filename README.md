# Medbatch 中药多釜合批保管

## 本机 Python

需要 Python 3.11，不需要安装任何包。在当前目录执行：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m medbatch demo
PYTHONPATH=src python3 -m medbatch bench --observations 2000 --runs 5
PYTHONPATH=src python3 -m medbatch fuzz --observations 80 --turns 20 --seed 17
```

`demo` 先导入 A、B 两釜的小样。A 釜已有两条有效观测，B 釜只有一条，
因此业务动作保持等待且不签发交割凭证。补入 B 釜第二条观测后，两釜均达到
两条样本门槛，产品签发 `42` 的整批凭证，下游只能以 `whole` 身份领取一次，
最后输出对账摘要。`--db ./custody.db` 可保留状态。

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
POST /v1/release
GET  /v1/audit?lot=LOT-H3
GET  /v1/snapshot?lot=LOT-H3
```

字段和状态说明见 [接口规范](docs/SPEC.md)，模块职责与一致条件见
[设计文档](docs/DESIGN.md)。样例请求在 `examples/`。

## 可选 Docker

```bash
docker compose up --build
```

