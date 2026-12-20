# Market MCP server

A small FastMCP server for AgriVibe's Market Agent (extension Case 1).

**All prices here are MADE UP for teaching. They are not real market data.**

- `src/market/data/prices.csv`: weekly paddy prices, 2 varieties (Nadu, Samba) x 6 weeks.
- `src/market/data/guaranteed_prices.csv`: the guaranteed price per variety, 2026/27 Maha.

Tools: `get_price(variety, weeks_ago=0)` (0 = latest week) and `get_guaranteed_price(variety)`.

Run locally: `uv sync`, then `uv run market --port 8002`. The endpoint is http://127.0.0.1:8002/mcp.
Tests: `uv run pytest`.