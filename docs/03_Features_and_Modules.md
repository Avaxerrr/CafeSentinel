# Features and Modules

## Game Server Monitoring

### GameServerLoader (models/game_server_loader.py) **[NEW]**

Centralized loader for game server relay IP addresses with caching and game-agnostic design.

**Responsibilities:**
- Loads region-based relay IPs from JSON files in `data/relays/` directory
- Supports multiple games: Dota 2, CS2, VALORANT, Apex Legends
- Caches relay data per-game to avoid repeated file I/O
- Returns random sample of IPs for distributed testing
- Provides discovery methods to list available games and regions

**Architecture:**
- Game-agnostic: Adding new games requires only JSON file + filename mapping
- No hardcoded IP addresses in code
- Standardized JSON schema across all game files
- Thread-safe with internal caching

**JSON Schema:**
```
{
  "game": "dota2",
  "regions": {
    "sgp": {
      "name": "Singapore",
      "relays": ["103.28.54.1", "103.28.54.2", "..."]
    },
    "usw": {
      "name": "US West",
      "relays": ["192.69.96.1", "192.69.96.2", "..."]
    }
  }
}
```

**Key Methods:**
- `load_game(game_id)`: Loads relay data for specific game
- `get_region_ips(game_id, region, count)`: Returns random sample of IPs for region
- `get_available_games()`: Lists all supported games
- `get_game_regions(game_id)`: Lists regions for specific game
- `clear_cache()`: Clears cached relay data (used during hot-reload)

**Supported Games:**
- **Dota 2** (`dota2`): 18 regions, 200+ relay IPs
- **Counter-Strike 2** (`cs2`): 15 regions, 150+ relay IPs
- **VALORANT** (`valorant`): 25 regions, 300+ relay IPs
- **Apex Legends** (`apex`): 20 regions, 250+ relay IPs

**Usage Example:**
```
# Get 3 random Singapore Dota 2 servers
ips = GameServerLoader.get_region_ips("dota2", "sgp", count=3)
# Returns: ['103.28.54.15', '103.28.54.8', '103.28.54.22']
```

**Error Handling:**
- Returns empty list if game/region not found
- Logs errors with `[GAME]` category
- Does not crash monitoring loop on invalid configuration

### Game Server Monitoring (NEW)

The system now supports real-time latency monitoring for major competitive titles.

**Logic Flow:**
1. **Config Check:** Worker checks `game_monitoring.enabled`.
2. **IP Selection:** Calls `GameServerLoader` to get `N` random IPs for the selected game/region (e.g., 3 Dota 2 Singapore servers).
3. **Pinging:** Pings each IP sequentially.
4. **Aggregation:** Calculates average latency, jitter, and packet loss across the sample.
5. **Reporting:**
   - Updates `game_latency` shared variable.
   - Emits signal to update System Tray Icon.
   - Logs results to `info.log` (Category: `[GAME]`).

**Sample Count:**
Configurable via `sample_count` (Default: 3). Higher counts provide more accuracy but increase scan duration.
- Recommended: 3-5 servers
- Max: 10 servers

## System Monitoring

CafeSentinel provides deep visibility into the Timer PC's health and performance.

- **Real-time Telemetry:** Granular monitoring of CPU usage, RAM, Disk I/O, and Network throughput.
- **Hardware Profiling:**
  - **CPU:** Usage per core, frequency, and temperature (via LibreHardwareMonitor).
  - **GPU:** Real-time usage %, VRAM, and temperature (Supports NVIDIA via `py3nvml` and AMD via `LibreHardwareMonitor`).
  - **Network:** Link speed detection (1Gbps/100Mbps), detailed interface stats, and bandwidth usage.
- **Network Diagnostics:** On-demand extraction of DNS servers, DHCP status, Gateway IP, and public IP detection.
- **Smart Caching:** Static hardware info (BIOS, Motherboard, USB devices) is cached to minimize system load (~0.1% CPU overhead).

## Screenshot System

### Capture Process

Uses `mss` (Multiple Screen Shot) library for high-performance cross-platform screen capture.

**Optimization:**
- Captures only the primary monitor by default
- Resizes image before saving to reduce disk usage (configurable ratio)
- Compresses using WebP format (90% smaller than PNG with similar quality)
- Runs in background thread to prevent UI freezes

**File Naming:**
`screenshot_YYYY-MM-DD_HH-MM-SS.webp`

**Storage:**
Saved temporarily in `temp/` folder before upload, then deleted.

#### Asynchronous Uploads

Screenshot uploading is decoupled from the capture process to ensure the monitoring loop remains tight and responsive.

- **Capture:** Happens immediately in the main worker loop.
- **Upload:** The image file path is passed to `DiscordNotifier.send_screenshot_async()`, which spawns a dedicated thread.
- **Benefit:** If the internet is slow or Discord is unreachable, the monitoring loop continues running without delay. The upload thread handles the timeout/retry logic independently.

### Capture Triggers

1. **Routine Interval:** Takes a screenshot every `interval_minutes` (e.g., every 60 mins).
2. **On-Demand:** Triggered manually via API or GUI button.
3. **Incident Start:** (Optional) Captures screen when network goes down.
4. **Incident End:** (Optional) Captures screen when network is restored.

### Settings
- **Quality:** 1-100 (Default: 80)
- **Resize Ratio:** 0.1-1.0 (Default: 1.0)
- **Enabled:** Master toggle

### Discord Upload
Screenshots are sent to a dedicated Discord webhook (`webhook_screenshots`). If the webhook is not configured, screenshots are saved locally but not uploaded.

## Discord Integration

### Webhook Configuration

The application supports three separate webhooks for granular channel management:

1. **Alerts Webhook:** Critical failures (Router DOWN, Server DOWN).
2. **Occupancy Webhook:** PC usage reports (Session Start/End).
3. **Screenshots Webhook:** Image uploads.

**Benefit:** Allows separating noisy logs (occupancy) from critical alerts (outages) into different Discord channels.

### Notification Types

**1. Incident Alert (Red/Green Embeds):**
- **DOWN:** Red border. "Router Unreachable! Duration: 0s". Mentions `@here` if configured.
- **UP:** Green border. "Router Restored. Downtime: 2m 15s".

**2. Occupancy Log (Blue Embeds):**
- **Session Start:** "PC-05 is now ACTIVE. (Session started at 14:00)".
- **Session End:** "PC-05 is now FREE. Duration: 2h 15m".

**3. Hourly Snapshot (Gray Embed):**
- Summary table of all currently active PCs.
- "Active Sessions: 12 / 20".

### Error Handling
- **Rate Limits:** Respects Discord's `Retry-After` header.
- **Timeouts:** 5-second timeout for webhook requests.
- **Failure:** Logs `[DISCORD] Failed to send` but does not crash application.