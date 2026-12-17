"""Build the MCP server: one FastMCP object with the two price tools."""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from market.data import NOTE, GuaranteedPrice, WeeklyPrice, load_guaranteed, load_prices

INSTRUCTIONS = (
    "Weekly farm-gate paddy prices and the guaranteed price, for the varieties Nadu and Samba. "
    "All numbers are made-up teaching data. Prices are in Sri Lankan rupees (LKR) per kg of paddy."
)


def normalise(variety: str) -> str:
    """'Nadu rice', 'nadu' and ' NADU paddy ' all become 'nadu'."""
    words = [w for w in variety.lower().split() if w not in {"rice", "paddy"}]
    return " ".join(words)


def create_server(
    prices: list[WeeklyPrice] | None = None, guaranteed: list[GuaranteedPrice] | None = None
) -> FastMCP:
    prices = load_prices() if prices is None else prices
    guaranteed = load_guaranteed() if guaranteed is None else guaranteed
    varieties = sorted({row.variety for row in prices})
    mcp = FastMCP(name="AgriVibe Market (made-up data)", instructions=INSTRUCTIONS, mask_error_details=True)

    def weeks_of(variety: str) -> list[WeeklyPrice]:
        rows = [row for row in prices if normalise(row.variety) == normalise(variety)]
        if not rows:
            raise ToolError(f"UNKNOWN_VARIETY: no prices for {variety!r}. Known varieties: {', '.join(varieties)}.")
        return rows

    @mcp.tool
    def get_price(variety: str, weeks_ago: int = 0) -> dict:
        """The farm-gate paddy price for one variety in one week.

        Args:
            variety: Nadu or Samba.
            weeks_ago: 0 for the latest week in the data, 1 for the week before, and so on.
        """
        rows = weeks_of(variety)
        if not 0 <= weeks_ago < len(rows):
            raise ToolError(f"WEEK_OUT_OF_RANGE: weeks_ago must be between 0 and {len(rows) - 1}.")
        row = rows[-1 - weeks_ago]
        return {
            "variety": row.variety,
            "week_start": row.week_start,
            "weeks_ago": weeks_ago,
            "price_lkr_per_kg": row.price_lkr_per_kg,
            "unit": "LKR per kg of paddy",
            "note": NOTE,
        }

    @mcp.tool
    def get_guaranteed_price(variety: str) -> dict:
        """The guaranteed price for one variety this season.

        Args:
            variety: Nadu or Samba.
        """
        weeks_of(variety)  # the same error for an unknown variety
        row = next(r for r in guaranteed if normalise(r.variety) == normalise(variety))
        return {
            "variety": row.variety,
            "season": row.season,
            "guaranteed_price_lkr_per_kg": row.price_lkr_per_kg,
            "unit": "LKR per kg of paddy",
            "note": NOTE,
        }

    return mcp