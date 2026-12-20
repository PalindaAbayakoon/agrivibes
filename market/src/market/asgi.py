"""ASGI app for uvicorn: uv run uvicorn market.asgi:app --port 8002"""

from market.server import create_server

app = create_server().http_app(stateless_http=True, json_response=True)