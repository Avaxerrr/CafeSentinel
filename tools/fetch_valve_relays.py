"""
Valve Game Server Relay Scraper
Supports Dota 2, CS2, and other Steam games.
"""
import requests
import json
import argparse
from datetime import datetime

# ===== GAME CONFIGURATIONS =====
GAMES = {
    "dota2": {
        "appid": 570,
        "name": "Dota 2",
        "output": "dota2_relays.json"
    },
    "cs2": {
        "appid": 730,
        "name": "Counter-Strike 2",
        "output": "cs2_relays.json"
    },
    "tf2": {
        "appid": 440,
        "name": "Team Fortress 2",
        "output": "tf2_relays.json"
    }
}

STEAM_API_KEY = "YOUR_API_KEY_HERE"  # <-- Replace with your key YOUR_API_KEY_HERE


def fetch_valve_data(appid):
    """Fetches raw JSON from Valve API."""
    url = f"https://api.steampowered.com/ISteamApps/GetSDRConfig/v1?appid={appid}&key={STEAM_API_KEY}"
    print(f"[1/3] Fetching data from Valve API...")
    print(f"      URL: {url[:70]}...")

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        print(f"      ✓ Response received ({len(response.text)} bytes)")
        return data
    except requests.exceptions.RequestException as e:
        print(f"      ✗ Network Error: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"      ✗ Invalid JSON: {e}")
        return None


def parse_relays(raw_data):
    """Extracts and cleans relay data."""
    print(f"[2/3] Parsing relay clusters...")

    if not raw_data or "pops" not in raw_data:
        print(f"      ✗ Invalid data structure (missing 'pops' key)")
        return []

    pops = raw_data["pops"]
    regions = []
    skipped = 0

    for code, details in pops.items():
        name = details.get("desc", code.upper())
        raw_relays = details.get("relays", [])

        if not raw_relays:
            skipped += 1
            continue

        clean_ips = []
        for relay in raw_relays:
            ip = relay.get("ipv4", "")
            if ip:
                clean_ips.append(ip)

        if clean_ips:
            regions.append({
                "code": code,
                "name": name,
                "ips": clean_ips
            })

    print(f"      ✓ Parsed {len(regions)} regions ({skipped} skipped)")
    return regions


def save_to_file(regions, game_config):
    """Saves cleaned data to JSON file."""
    output_file = game_config["output"]
    print(f"[3/3] Saving to {output_file}...")

    output_data = {
        "metadata": {
            "source": "Valve SDR Config API",
            "game": game_config["name"],
            "appid": game_config["appid"],
            "fetched_at": datetime.now().isoformat(),
            "region_count": len(regions)
        },
        "regions": sorted(regions, key=lambda x: x["name"])
    }

    try:
        with open(output_file, "w", encoding='utf-8') as f:
            json.dump(output_data, f, indent=2)
        print(f"      ✓ File saved successfully!")
        return True
    except Exception as e:
        print(f"      ✗ File write error: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Fetch game server relays from Valve API")
    parser.add_argument(
        "--game",
        choices=list(GAMES.keys()),
        default="dota2",
        help="Game to fetch (default: dota2)"
    )
    args = parser.parse_args()

    game_config = GAMES[args.game]

    print("="*60)
    print(f"Valve {game_config['name']} Relay Fetcher")
    print("="*60)

    # Step 1: Fetch
    raw_data = fetch_valve_data(game_config["appid"])
    if not raw_data:
        print("\n❌ Fetch failed. Check API key or network.")
        return

    # Step 2: Parse
    regions = parse_relays(raw_data)
    if not regions:
        print("\n❌ No valid regions found.")
        return

    # Step 3: Save
    if save_to_file(regions, game_config):
        print(f"\nSUCCESS! {game_config['name']} relay list updated.")
        print(f"   File: {game_config['output']}")
        print(f"   Regions: {len(regions)}")
    else:
        print("\n❌ Failed to save file.")

    print("="*60)


if __name__ == "__main__":
    main()
