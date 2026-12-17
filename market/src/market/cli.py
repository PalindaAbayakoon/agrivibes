"""Command line entry point: serve the market tools over HTTP."""

import argparse

from market.server import create_server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="market", description="Serve made-up paddy prices over MCP.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args(argv)
    create_server().run(transport="http", host=args.host, port=args.port)