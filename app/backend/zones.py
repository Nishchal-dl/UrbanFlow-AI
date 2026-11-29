"""TLC taxi zone names and boroughs for the 50 modelled zones (from taxi_zone_lookup.csv)."""
QUEENS = {132, 138, 70}
NAMES = {
    132: "JFK Airport", 161: "Midtown Center", 237: "Upper East Side South",
    236: "Upper East Side North", 230: "Times Sq/Theatre District", 162: "Midtown East",
    186: "Penn Station/Madison Sq West", 142: "Lincoln Square East", 138: "LaGuardia Airport",
    170: "Murray Hill", 163: "Midtown North", 234: "Union Sq", 68: "East Chelsea",
    239: "Upper West Side South", 48: "Clinton East", 79: "East Village", 249: "West Village",
    164: "Midtown South", 141: "Lenox Hill West", 107: "Gramercy", 140: "Lenox Hill East",
    238: "Upper West Side North", 263: "Yorkville West", 246: "West Chelsea/Hudson Yards",
    229: "Sutton Place/Turtle Bay North", 90: "Flatiron", 100: "Garment District",
    114: "Greenwich Village South", 43: "Central Park", 113: "Greenwich Village North",
    231: "TriBeCa/Civic Center", 262: "Yorkville East", 148: "Lower East Side",
    233: "UN/Turtle Bay South", 143: "Lincoln Square West", 144: "Little Italy/NoLiTa",
    137: "Kips Bay", 158: "Meatpacking/West Village West", 211: "SoHo", 151: "Manhattan Valley",
    75: "East Harlem South", 50: "Clinton West", 87: "Financial District North",
    13: "Battery Park City", 261: "World Trade Center", 166: "Morningside Heights",
    125: "Hudson Sq", 41: "Central Harlem", 70: "East Elmhurst", 88: "Financial District South",
}


def info(zone_id: int) -> dict:
    return {"id": zone_id, "name": NAMES.get(zone_id, f"Zone {zone_id}"),
            "borough": "Queens" if zone_id in QUEENS else "Manhattan"}
