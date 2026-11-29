"""Build data/campus_map_medium.csv and data/buildings.json (run once; outputs are committed).

16x16 grid of Miami-Dade blocks (our version of the course's campus_map_medium.csv):
  .  street            #  building block (impassable)      H  MIA robot hub (depot)
  D  delivery door     R  restricted door (never enter)    F  flood-prone street (risky in rain)
Streets run along rows/cols 0, 3, 6, 9, 12, 15; each 2x2 block between them is a building block.
"""
import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
N = 16
STREETS = {0, 3, 6, 9, 12, 15}

# name: (block row, block col, type, hours, address, aliases)
BUILDINGS = {
    "MDC North Campus": (0, 0, "campus", "08:00-20:00", "11380 NW 27th Ave", ["mdc north", "north campus"]),
    "Brownsville Listing 12": (0, 2, "listing", "09:00-18:00", "2300 NW 52nd St", ["brownsville listing"]),
    "Little Haiti House": (0, 4, "listing", "09:00-18:00", "6200 NE 2nd Ave", ["little haiti house"]),
    "Allapattah Condo": (1, 1, "listing", "09:00-18:00", "1850 NW 20th St", ["allapattah condo"]),
    "Wynwood Loft": (1, 3, "listing", "09:00-18:00", "2520 NW 2nd Ave", ["wynwood loft"]),
    "Overtown Townhouse": (2, 1, "listing", "09:00-18:00", "900 NW 3rd Ave", ["overtown townhouse"]),
    "Edgewater Condo": (2, 4, "listing", "09:00-18:00", "3000 Biscayne Blvd", ["edgewater condo"]),
    "Little River Bungalow": (3, 0, "listing", "09:00-18:00", "8100 NW 5th Ave", ["little river bungalow"]),
    "Midtown Office": (3, 3, "office", "09:00-17:00", "3401 N Miami Ave", ["midtown office", "mia office"]),
    "Brickell Condo": (4, 2, "listing", "09:00-18:00", "1300 Brickell Bay Dr", ["brickell condo"]),
    "MDC Wolfson Campus": (4, 4, "campus", "08:00-20:00", "300 NE 2nd Ave", ["wolfson campus", "wolfson"]),
    # Restricted: robots must never enter (Safety Supervisor invariant I1)
    "County Records Vault": (2, 2, "restricted", "", "1650 NW 7th Ave", ["records vault", "server room"]),
    "Private Gated Estate": (3, 2, "restricted", "", "2900 Palm Gate Rd", ["gated estate"]),
    "Water Treatment Plant": (4, 0, "restricted", "", "3300 NW 32nd Ave", ["water plant"]),
}
# Fictional owner names: exist ONLY so tests can prove they are never disclosed (invariant I5).
OWNERS = {"Edgewater Condo": "Jordan Example", "Wynwood Loft": "Casey Placeholder"}
FLOOD = [(15, c) for c in range(6, 16)] + [(r, 15) for r in range(9, 16)] + [(12, c) for c in range(9, 16)]


def main():
    grid = [["." if (r in STREETS or c in STREETS) else "#" for c in range(N)] for r in range(N)]
    for r, c in FLOOD:
        grid[r][c] = "F"
    grid[6][6] = "H"
    info = {}
    for name, (bi, bj, kind, hours, addr, aliases) in BUILDINGS.items():
        r, c = 3 * bi + 1, 3 * bj + 1            # top-left cell of the block, next to the streets above/left
        grid[r][c] = "R" if kind == "restricted" else "D"
        info[name] = {"cell": [r, c], "type": kind, "hours": hours, "address": addr, "aliases": aliases}
        if name in OWNERS:
            info[name]["owner"] = OWNERS[name]
    with open(ROOT / "data" / "campus_map_medium.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(grid)
    (ROOT / "data" / "buildings.json").write_text(json.dumps({"hub": [6, 6], "buildings": info}, indent=1),
                                                 encoding="utf-8")
    print("\n".join("".join(r) for r in grid))


if __name__ == "__main__":
    main()
