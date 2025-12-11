"""
Multi-Game Server Relay Loader
Supports any game that follows the standardized relay JSON format.
"""
import json
import os
import random
from utils.resource_manager import ResourceManager
from models.app_logger import AppLogger


class GameServerLoader:
    """Loads game server relay information from standardized JSON files."""

    _cache = {}  # Cache per game: {"dota2": {...}, "cs2": {...}}

    # Game ID to filename mapping
    GAME_FILES = {
        "dota2": "dota2_relays.json",
        "cs2": "cs2_relays.json",
        "valorant": "valorant_relays.json",
        "apex": "apex_relays.json",
    }

    @staticmethod
    def load_game(game_id):
        """
        Loads relay data for a specific game.

        Args:
            game_id (str): Game identifier (e.g., "dota2", "cs2")

        Returns:
            dict: Region lookup dict {"sgp": ["ip1", "ip2"], ...}
        """
        # Check cache first
        if game_id in GameServerLoader._cache:
            return GameServerLoader._cache[game_id]

        # Get filename for this game
        filename = GameServerLoader.GAME_FILES.get(game_id)
        if not filename:
            AppLogger.log(f"Unknown game ID: {game_id}", category="ERROR")
            return {}

        # Load the JSON file
        path = ResourceManager.get_resource_path(filename)
        if not os.path.exists(path):
            AppLogger.log(f"Game relay file not found: {filename}", category="WARNING")
            return {}

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Validate structure
            if "regions" not in data:
                AppLogger.log(f"Invalid relay file structure: {filename}", category="ERROR")
                return {}

            # Transform list to dict for fast lookup
            lookup = {}
            for region in data["regions"]:
                code = region.get("code")
                ips = region.get("ips", [])
                if code and ips:
                    lookup[code] = ips

            # Cache and return
            GameServerLoader._cache[game_id] = lookup
            AppLogger.log(f"Loaded {len(lookup)} regions for {game_id}", category="SYSTEM")
            return lookup

        except json.JSONDecodeError as e:
            AppLogger.log(f"JSON parse error in {filename}: {e}", category="ERROR")
            return {}
        except Exception as e:
            AppLogger.log(f"Failed to load {filename}: {e}", category="ERROR")
            return {}

    @staticmethod
    def get_region_ips(game_id, region_code, count=3):
        """
        Get random IPs for a specific game region.

        Args:
            game_id (str): Game identifier (e.g., "dota2")
            region_code (str): Region code (e.g., "sgp", "tyo")
            count (int): Number of random IPs to return

        Returns:
            list: List of IP addresses
        """
        game_data = GameServerLoader.load_game(game_id)

        if not game_data or region_code not in game_data:
            return []

        ips = game_data[region_code]

        # Return random subset to load balance
        if len(ips) <= count:
            return ips
        return random.sample(ips, count)

    @staticmethod
    def get_available_regions(game_id):
        """
        Get list of all available regions for a game.

        Args:
            game_id (str): Game identifier

        Returns:
            list: List of dicts [{"code": "sgp", "name": "Singapore"}, ...]
        """
        filename = GameServerLoader.GAME_FILES.get(game_id)
        if not filename:
            return []

        path = ResourceManager.get_resource_path(filename)
        if not os.path.exists(path):
            return []

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            regions = []
            for region in data.get("regions", []):
                regions.append({
                    "code": region.get("code"),
                    "name": region.get("name")
                })
            return regions

        except Exception:
            return []

    @staticmethod
    def clear_cache():
        """Clear the cached game data (useful for hot-reload)."""
        GameServerLoader._cache.clear()
