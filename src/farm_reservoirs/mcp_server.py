"""An MCP server, so an AI assistant can ask the same questions: farm-reservoirs-mcp"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__, tool

server = MCPServer(
    "farm-reservoirs-england",
    version=__version__,
    instructions="Outlook for winter pumping from rivers in England into farm reservoirs, from Environment Agency river records. Ask the user for the "
    "gauge and the hands-off flow in their licence; never guess them. Give the likely range with every middle figure, and say that the licence and the "
    "Environment Agency's notices decide, not this outlook. The rain cases are what-ifs, not forecasts: pass on their sentences whole, with their note, "
    "give no chance for any of them, and do not fill in a case that is not shown.",
)


def _told(ask, *args, **more):
    """The answer, or the reason there is none in words the assistant can pass on."""
    try:
        return ask(*args, **more)
    except ValueError as e:  # NotFound is one too
        raise ToolError(str(e)) from e


@server.tool()
def find_river_gauges(place: str) -> list[dict]:
    """River gauges near an English postcode or a "latitude, longitude", or by the name of the gauge or river."""
    return _told(tool.find, place)


@server.tool()
def winter_pumping_outlook(gauge: str, hands_off_flow: float, unit: str = "m3s", pump_m3_a_day: float | None = None, still_needed_m3: float | None = None, flow_now: float | None = None) -> dict:
    """Days left before 31 March with the river above a licence's hands-off flow, against a usual winter, and the chance of filling a reservoir.

    unit is "m3s" (cubic metres a second) or "mld" (megalitres a day) and holds for hands_off_flow and flow_now, the lowest daily flow of the last ten
    days. Leave flow_now out to use the Environment Agency's latest figures.
    """
    return _told(tool.outlook, gauge, hands_off_flow, unit, pump_m3_a_day, still_needed_m3, flow_now=flow_now)


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
