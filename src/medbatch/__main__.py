"""Command line entry point for herb extraction lot custody."""
import argparse
import json

from .demo import benchmark, fuzz, sample
from .http_api import serve
from .workbench import Workbench


def emit(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="medbatch")
    parser.add_argument("--db", default=":memory:")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    bench = commands.add_parser("bench")
    bench.add_argument("--observations", type=int, default=2000)
    bench.add_argument("--runs", type=int, default=5)
    replay = commands.add_parser("fuzz")
    replay.add_argument("--observations", type=int, default=80)
    replay.add_argument("--turns", type=int, default=20)
    replay.add_argument("--seed", type=int, default=17)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=24362)
    args = parser.parse_args(argv)
    if args.command == "demo":
        with Workbench(args.db) as workbench:
            emit(sample(workbench))
    elif args.command == "bench":
        emit(benchmark(args.observations, args.runs))
    elif args.command == "fuzz":
        emit(fuzz(args.observations, args.turns, args.seed))
    elif args.command == "serve":
        with Workbench(args.db) as workbench:
            serve(workbench, args.host, args.port)


if __name__ == "__main__":
    main()

