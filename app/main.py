import csv
import datetime
from pathlib import Path

import httpx
from fastmcp import Context, FastMCP
from Levenshtein import distance as levenshtein_distance

mcp = FastMCP(
    name="ical2json Stuttgart",
    instructions="This server provides the next waste retrieval dates for the city of Stuttgart as json.",
    stateless_http=True,
)

# Load valid streets and numbers
VALID_STREETS = {}
csv_path = Path(__file__).parent / "stuttgart_streets.csv"
with open(csv_path, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        street_name = row["street_name"]
        numbers_str = row["numbers"]
        if numbers_str:
            # Parse the numbers string into a set for fast lookup
            numbers = {num.strip() for num in numbers_str.split(",")}
            VALID_STREETS[street_name] = numbers


def normalize_street_name(street: str) -> str:
    """Normalize street name by replacing common variations."""
    normalized = street.strip()

    # Replace long forms with abbreviated forms (mainly for Straße/Strasse)
    replacements = [
        ("straße", "str."),
        ("strasse", "str."),
    ]

    normalized_lower = normalized.lower()
    for long_form, short_form in replacements:
        if normalized_lower.endswith(long_form):
            # Preserve the original casing for the street name part
            prefix = normalized[: -(len(long_form))]
            normalized = prefix + short_form
            break

    return normalized


def find_closest_streets(
    street_name: str, max_suggestions: int = 5
) -> list[tuple[str, int]]:
    """Find the closest street names using Levenshtein distance."""
    normalized_input = normalize_street_name(street_name)

    distances = []
    for valid_street in VALID_STREETS.keys():
        # Compare both original and normalized versions
        dist_original = levenshtein_distance(street_name.lower(), valid_street.lower())
        dist_normalized = levenshtein_distance(
            normalized_input.lower(), valid_street.lower()
        )
        dist = min(dist_original, dist_normalized)
        distances.append((valid_street, dist))

    # Sort by distance and return top matches
    distances.sort(key=lambda x: x[1])
    return distances[:max_suggestions]


def parse(stream):
    ds = {}
    for line in stream.split("\n"):
        if line.strip() == "BEGIN:VEVENT" and ds:
            if "summary" in ds:
                yield ds
            ds = {}
        if line.startswith("DTSTART"):
            ds["date"] = str(
                datetime.datetime.strptime(
                    line.split(":")[-1].split("T")[0], "%Y%m%d"
                ).date()
            )
        if line.startswith("SUMMARY"):
            ds["summary"] = line.split(":")[-1].strip()


@mcp.tool(
    name="stuttgart_ical2json",
    description="Stuttgart waste dates",
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def ical2json(street: str, streetnr: str, ctx: Context):
    # valid example:
    # street=Rathausplatz
    # streetnr=1
    await ctx.info(f"Call for {street} {streetnr}")

    # Validate and correct street name if needed
    actual_street = street
    if street not in VALID_STREETS:
        # Try normalized version first
        normalized = normalize_street_name(street)
        if normalized in VALID_STREETS:
            actual_street = normalized
            await ctx.info(
                f"Normalized street name from '{street}' to '{actual_street}'"
            )
        else:
            # Fall back to fuzzy matching
            closest = find_closest_streets(street)
            if (
                closest and closest[0][1] <= 3
            ):  # Only auto-correct if distance is 3 or less
                actual_street = closest[0][0]
                await ctx.info(
                    f"Street '{street}' not found. Using closest match: '{actual_street}' (distance: {closest[0][1]})"
                )
            else:
                suggestions = ", ".join([f"'{s}' (distance: {d})" for s, d in closest])
                raise ValueError(
                    f"Invalid street name: '{street}'. Did you mean one of these? {suggestions}"
                )

    if streetnr not in VALID_STREETS[actual_street]:
        raise ValueError(
            f"Invalid street number: '{streetnr}' for street '{actual_street}'. Valid numbers: {', '.join(sorted(VALID_STREETS[actual_street], key=lambda x: (int(''.join(filter(str.isdigit, x)) or 0), x)))}"
        )

    async with httpx.AsyncClient() as client:
        r = await client.get(
            url="https://service.stuttgart.de/lhs-services/aws/api/ical",
            params={"street": actual_street, "streetnr": streetnr},
        )
        if r.status_code == 200:
            return {
                "street": actual_street,
                "streetnr": streetnr,
                "dates": list(sorted(parse(r.text), key=lambda x: x["date"])),
            }
    raise ValueError("Invalid street or street number.")


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
    )
