"""
Steam Authentication Module for CS2 Tracker.

Provides Steam Web API integration for user authentication,
profile information, and owned games retrieval.

This module uses ONLY the `requests` library for HTTP calls
to the Steam Web API. Steam API data is returned as-is
and is stored/encrypted separately in your CS2 Tracker
database using the existing crypto module (crypto.py).

Steam Web API Documentation:
https://developer.valvesoftware.com/wiki/Steam_Web_API
https://steamcommunity.com/openid
"""

import time
import hashlib
import requests

# Steam Web API Constants
STEAM_WEB_API_BASE = "https://api.steampowered.com"
STEAM_OPENID_BASE = "https://steamcommunity.com/openid"

# Default timeout for Steam API requests (seconds)
STEAM_API_TIMEOUT = 15


class SteamAuthError(Exception):
    """Base exception for Steam auth errors."""
    pass


class SteamAPIError(SteamAuthError):
    """Raised when Steam API returns an error."""
    def __init__(self, error_code: int, message: str):
        self.error_code = error_code
        self.message = message
        super().__init__(f"Steam API error {error_code}: {message}")


class SteamRateLimitError(SteamAuthError):
    """Raised when rate limit is hit."""
    pass


class SteamAuth:
    """
    Main Steam Authentication class.

    Handles Steam Web API key-based authentication,
    OpenID verification, and user data retrieval.
    Uses only `requests` library - no external crypto dependencies.
    """

    def __init__(self, api_key: str = None):
        """
        Initialize Steam Auth.

        Args:
            api_key: Steam Web API key. If None, must be set before use.
        """
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "CS2-Tracker/1.0 (Steam Integration)"
        })
        self._cache = {}  # Simple in-memory cache for API responses
        self._cache_ttl = {}  # Cache expiration times

    def set_api_key(self, api_key: str):
        """Set or change the Steam Web API key."""
        self.api_key = api_key

    def _is_cached(self, key: str) -> bool:
        """Check if a cached response exists and is still valid."""
        if key in self._cache and key in self._cache_ttl:
            if time.time() < self._cache_ttl[key]:
                return True
            # Expired, remove
            del self._cache[key]
            del self._cache_ttl[key]
        return False

    def _cache_set(self, key: str, value, ttl: int = 300):
        """Cache a response with TTL (default: 5 minutes)."""
        self._cache[key] = value
        self._cache_ttl[key] = time.time() + ttl

    def _make_request(self, endpoint: str, params: dict = None) -> dict:
        """
        Make a request to the Steam Web API.

        Args:
            endpoint: API endpoint (without base URL)
            params: Query parameters dict

        Returns:
            Parsed JSON response

        Raises:
            SteamAPIError: If API returns an error
            SteamRateLimitError: If rate limited
        """
        if not self.api_key:
            raise SteamAPIError(0, "Steam API key not set")

        url = f"{STEAM_WEB_API_BASE}{endpoint}"
        params = params or {}
        params["key"] = self.api_key

        # Check cache first - create stable cache key from endpoint + params
        cache_input = f"{url}|{sorted(params.items()) if params else ''}"
        cache_key = hashlib.md5(cache_input.encode()).hexdigest()
        if self._is_cached(cache_key):
            return self._cache[cache_key]

        try:
            response = self.session.get(url, params=params, timeout=STEAM_API_TIMEOUT)
            response.raise_for_status()

            data = response.json()

            # Check for API errors
            if "error" in data:
                raise SteamAPIError(
                    data.get("error", 0),
                    data.get("message", "Unknown Steam API error")
                )

            # Cache successful response
            self._cache_set(cache_key, data)

            return data

        except requests.exceptions.Timeout:
            raise SteamAPIError(0, "Steam API request timed out")
        except requests.exceptions.ConnectionError:
            raise SteamAPIError(0, "Could not connect to Steam API")
        except requests.exceptions.HTTPError as e:
            if response.status_code == 429:
                raise SteamRateLimitError(429, "Steam API rate limit exceeded")
            raise SteamAPIError(response.status_code, str(e))

    def verify_steam_id(self, steam_id: str) -> dict:
        """
        Verify a Steam64ID exists and is valid.

        Args:
            steam_id: Steam64ID to verify

        Returns:
            dict with verification results
        """
        data = self._make_request("/ISteamUser/GetPlayerSummaries/v0/", {
            "steamids": steam_id
        })

        players = data.get("response", {}).get("players", [])
        if not players:
            raise SteamAPIError(0, f"No player found with Steam64ID: {steam_id}")

        player = players[0]
        return {
            "steam_id": steam_id,
            "personaname": player.get("personaname", ""),
            "profileurl": player.get("profileurl", ""),
            "avatar": player.get("avatar", ""),
            "avatarmedium": player.get("avatarmedium", ""),
            "avatarfull": player.get("avatarfull", ""),
            "profile_state": player.get("profilestate", 0),
            "personastate": player.get("personastate", 0),
            "realname": player.get("realname", ""),
            "primaryclanid": player.get("primaryclanid", ""),
            "timecreated": player.get("timecreated", 0),
        }

    def get_owned_games(self, steam_id: str, include_appinfo: bool = True,
                       include_played_free_games: bool = False) -> dict:
        """
        Get list of games owned by a Steam user.

        Args:
            steam_id: Steam64ID
            include_appinfo: Whether to include app details (name, appid, etc.)
            include_played_free_games: Whether to include games played for < 2 hours

        Returns:
            dict with owned games data
        """
        data = self._make_request("/IPlayerService/GetOwnedGames/v0/", {
            "steamid": steam_id,
            "include_appinfo": str(int(include_appinfo)),
            "include_played_free_games": str(int(include_played_free_games)),
            "format": "json"
        })

        return data.get("response", {})

    def get_player_bans(self, steam_id: str) -> dict:
        """
        Get ban status for a Steam user.

        Args:
            steam_id: Steam64ID

        Returns:
            dict with ban status information
        """
        data = self._make_request("/ISteamPlayer/GetPlayerBans/v1/", {
            "steamid": steam_id
        })

        return data.get("players", [{}])[0] if data.get("players") else {}

    def get_friend_list(self, steam_id: str, relationship: str = "friend") -> dict:
        """
        Get a user's friend list.

        Args:
            steam_id: Steam64ID
            relationship: Filter by relationship type (friend, pending, block, etc.)

        Returns:
            dict with friend list data
        """
        data = self._make_request("/ISteamFriends/GetFriendList/v1/", {
            "steamid": steam_id,
            "relationship": relationship
        })

        return data.get("friends", [])

    def convert_steam_id_format(self, steam_id: str) -> dict:
        """
        Convert between different Steam ID formats (SteamID, SteamID64, custom URL).

        Args:
            steam_id: Steam ID in any format

        Returns:
            dict with all format conversions
        """
        result = {
            "input": steam_id,
            "steamid": None,
            "steamid64": None,
            "custom_url": None,
            "success": False,
        }

        # If it's already a SteamID64 (starts with 76561197960...)
        if steam_id.startswith("76561197960"):
            result["steamid64"] = steam_id
            result["steamid"] = str(int(steam_id) - 76561197960265728)
            result["success"] = True
            return result

        # If it's a traditional SteamID (numeric)
        try:
            sid_int = int(steam_id)
            if sid_int > 76561197960265728:
                result["steamid64"] = steam_id
                result["steamid"] = str(sid_int - 76561197960265728)
                result["success"] = True
            else:
                result["steamid"] = steam_id
                result["steamid64"] = str(int(steam_id) + 76561197960265728)
                result["success"] = True
        except ValueError:
            result["custom_url"] = steam_id

        return result

    def test_connection(self) -> dict:
        """
        Test the connection to Steam API and verify API key validity.

        Returns:
            dict with connection test results
        """
        try:
            # Try a simpler endpoint first to test the key
            data = self._make_request("/ISteamUser/GetPlayerSummaries/v0/", {
                "steamids": "76561197960435530"
            })

            print(f"[DEBUG] Steam API response: {data}")  # Debug output

            if "response" in data and "players" in data["response"]:
                players = data["response"]["players"]
                if players and len(players) > 0:
                    return {
                        "success": True,
                        "message": "Steam API key is valid and connection works",
                        "test_player": players[0].get("personaname", "Unknown"),
                    }

            return {
                "success": False,
                "message": "API key appears invalid - no player data returned",
            }

        except SteamAPIError as e:
            return {
                "success": False,
                "message": f"Steam API error: {e.message}",
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Connection failed: {str(e)}",
            }


# Convenience functions for quick use

def get_player_summary(steam_id: str, api_key: str = None) -> dict:
    """
    Quick function to get player summary.

    Args:
        steam_id: Steam64ID
        api_key: Optional API key (uses module-level if not provided)

    Returns:
        dict with player summary info
    """
    auth = SteamAuth(api_key)
    return auth.verify_steam_id(steam_id)


def get_user_owned_games(steam_id: str, api_key: str = None,
                        include_appinfo: bool = True) -> dict:
    """
    Quick function to get owned games.

    Args:
        steam_id: Steam64ID
        api_key: Optional API key
        include_appinfo: Whether to include app details

    Returns:
        dict with owned games response
    """
    auth = SteamAuth(api_key)
    return auth.get_owned_games(steam_id, include_appinfo=include_appinfo)


# Example usage (commented out)
# if __name__ == "__main__":
#     auth = SteamAuth(api_key="YOUR_STEAM_API_KEY")
#     print("Testing connection...")
#     result = auth.test_connection()
#     print(f"Connection: {result['success']} - {result['message']}")
#
#     if result["success"]:
#         # Get player summary
#         summary = auth.verify_steam_id("76561198061666660")
#         print(f"Player: {summary['personaname']}")
#
#         # Get owned games
#         games = auth.get_owned_games("76561198061666660")
#         print(f"Owned games count: {len(games.get('games', []))}")