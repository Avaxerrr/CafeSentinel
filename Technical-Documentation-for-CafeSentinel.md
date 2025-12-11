# CafeSentinel - Technical Documentation

## Overview

CafeSentinel is a network monitoring and occupancy tracking application for internet cafes. It monitors network infrastructure (router, server, internet gateway), tracks client PC activity, **monitors game server latency**, captures screenshots, and sends notifications to Discord channels.

The application uses a dual-process self-healing architecture where two executables monitor each other and automatically restart on failure. All sensitive configuration and credential data is encrypted and stored in disguised file formats for security.

## Architecture

### Dual-Process System

```
CafeSentinel.exe (Main Application)
├─ PySide6 GUI (system tray + main window)
├─ Network monitoring worker thread
├─ Game server latency monitoring
├─ Screenshot capture service
├─ Discord notification service
├─ Flask REST API server (port 5000)
└─ Monitors SentinelService.exe (5-second heartbeat)

SentinelService.exe (Watchdog)
├─ Monitors CafeSentinel.exe process
├─ Restarts main app on crash/termination
├─ Logs lifecycle events to info.log
└─ Runs with elevated privileges
```

### Mutual Monitoring
- Each process checks if the other is running every 5 seconds
- If either process terminates, the other restarts it within 2 seconds
- Only stoppable via password-protected shutdown from main app
- Uses process name detection via Windows tasklist command

### Security Layer
- Configuration stored encrypted as `cscf.dll` (not plaintext JSON)
- Passwords stored encrypted as `cron.dll` 
- Encryption uses machine-specific keys derived from hardware fingerprint
- Log files sanitized to prevent revealing internal file structure
- All sensitive files disguised with .dll extension to avoid casual inspection

## Project Structure

```
CafeSentinel/
├── controllers/
│   └── system_tray_app.py           # System tray controller, starts all services
├── models/
│   ├── app_logger.py                # Daily rotating log system with retention
│   ├── config_manager.py            # Encrypted config singleton manager
│   ├── discord_notifier.py          # Discord webhook client
│   ├── event_logger.py              # CSV incident logging
│   ├── game_server_loader.py        # Multi-game relay IP loader (NEW)
│   ├── network_tools.py             # ICMP ping implementation
│   ├── screen_capture.py            # Screenshot capture (mss library)
│   ├── security_manager.py          # Password vault with Fernet encryption
│   ├── sentinel_worker.py           # Main monitoring worker thread
│   └── session_manager.py           # PC occupancy tracking
├── data/
│   └── relays/                      # Game server relay IP databases (NEW)
│       ├── dota2_relays.json        # Dota 2 regional relay IPs
│       ├── cs2_relays.json          # Counter-Strike 2 relay IPs
│       ├── valorant_relays.json     # VALORANT relay IPs
│       └── apex_relays.json         # Apex Legends relay IPs
├── utils/
│   └── resource_manager.py          # Path resolution for compiled/script mode
├── views/
│   ├── main_window.py               # GUI dashboard
│   ├── setup_wizard.py              # First-run password setup
│   ├── settings_dialog.py           # Local configuration editor
│   └── settings_pages/
│       ├── network_page.py          # Network settings tab
│       ├── monitoring_page.py       # Monitoring settings tab
│       ├── discord_page.py          # Discord settings tab
│       └── system_page.py           # System settings tab (stealth, tray, retention)
├── assets/icons/                    # Icon resources
├── api_server.py                    # Flask REST API server
├── interface.py                     # Main application entry point
├── watchdog_service.py              # Watchdog process entry point
├── startup_manager.py               # Windows startup registration
├── resources.qrc                    # Qt resource file
├── build.py                         # Nuitka build script
├── cscf.dll                         # Encrypted configuration (auto-generated)
├── cron.dll                         # Encrypted password vault (first-run)
├── info.log                         # Current day log file
├── probes/                          # Archived log files folder
└── config_backups/                  # Encrypted config backup folder
```

## Technical Stack

- **GUI Framework:** PySide6 (Qt for Python)
- **Network Monitoring:** Raw ICMP sockets (requires admin privileges)
- **Screenshot Capture:** mss library, output as WebP format
- **HTTP Server:** Flask with CORS support (REST API for remote management)
- **Encryption:** cryptography library (Fernet symmetric encryption)
- **Notifications:** Discord webhooks via requests library
- **Compilation:** Nuitka with optional LTO optimization
- **Platform:** Windows only (uses Windows-specific process management)

## Core Components

### SentinelWorker (models/sentinel_worker.py)

Main monitoring thread that performs continuous network surveillance.

**Responsibilities:**
- Runs in separate QThread to avoid blocking GUI
- Performs network scans every N seconds (configurable, default 2 seconds)
- **Monitors game server latency for supported titles (Dota 2, CS2, VALORANT, Apex Legends)**
- Manages screenshot scheduling based on interval settings
- Coordinates with SessionManager for PC occupancy tracking
- Emits Qt signals to update system tray icons and GUI
- Implements hot-reload configuration updates without restart

**Hot-Reload Mechanism:**
- Worker polls ConfigManager's dirty flag each monitoring cycle
- When flag is set (config updated via API or local settings), worker reloads configuration
- Updates internal state variables and reinitializes submodules
- Changes take effect within 2 seconds without application restart
- Uses thread-safe polling to avoid cross-thread signal issues

**Monitoring Loop:**
1. Check config dirty flag and reload if needed
2. Scan network targets (router, server, internet)
3. **Load game server IPs if game monitoring enabled**
4. **Ping game servers and calculate latency/jitter/packet loss**
5. Scan PC range for occupancy tracking
6. Process state changes and trigger notifications
7. Handle routine screenshot capture if interval elapsed
8. Sleep for configured interval and repeat

#### Startup Configuration Snapshot

On monitoring start, the worker logs a concise snapshot of its active configuration, including the monitoring interval in seconds and the number of PC targets in the current scan range. This `[SYSTEM]` log entry appears once per process start and helps correlate historical logs with the exact runtime settings that were in effect at the time (for example, changes to scan interval or PC count).

**Example Log:**
```
[2025-12-09 19:27:28] [SYSTEM] Settings Loaded: Interval=2s, Targets=100 PCs
```

#### Screenshot Optimization

The screenshot capture system now includes performance optimizations to eliminate unnecessary work:

**Early Return Check:**
- Before checking elapsed time, the worker first verifies `screenshot_enabled` flag from configuration
- If screenshots are disabled, function returns immediately (< 1 microsecond)
- Prevents CPU-intensive image capture attempts when feature is turned off
- Eliminates "Monitor off?" errors in logs when screenshots are intentionally disabled

**Decoupled Architecture:**
- Screenshot capture remains independent of Discord notification system
- Screenshots are taken regardless of Discord webhook configuration
- Allows future platform integrations (Telegram, Email, Local Storage) without code changes
- DiscordNotifier decides whether to send based on its own configuration

**Performance Impact:**
- Disabled screenshots no longer contribute to loop timing
- Eliminates false positive "Slow Scan Loop" warnings from failed capture attempts
- Reduces disk I/O from error logging when screenshots are disabled

#### Smart Slow Loop Detection

The monitoring loop now intelligently distinguishes between intentional delays and actual performance problems:

**Verification Tracking:**
- Worker tracks when verification retries occur (network target double-checking)
- Sets `verification_occurred` flag when `_verify_component()` is called
- Verification includes intentional sleep period (`retry_delay_seconds`)

**Adaptive Warning Logic:**
- If loop duration exceeds `(interval + 1.0)` seconds **AND** no verification occurred → Log warning
- If loop duration exceeds threshold **BUT** verification occurred → Suppress warning
- Prevents false positive alerts during normal retry operations

**Benefits:**
- Reduces log noise during network instability
- "Slow Scan Loop" warnings now indicate real performance issues (bugs, hung threads)
- Verification delays are expected behavior, not performance problems
- Helps identify actual bottlenecks that need investigation

**Example Scenarios:**
```
# Scenario 1: Network flicker triggers verification (1s sleep)
# Old: Logs "Slow Loop" warning (false positive)
# New: Silently continues (expected behavior)

# Scenario 2: Screenshot capture hangs for 5 seconds
# Old: Logs "Slow Loop" warning (correct)
# New: Logs "Slow Loop" warning (correct, no change)
```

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
```json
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
```python
# Get 3 random Singapore Dota 2 servers
ips = GameServerLoader.get_region_ips("dota2", "sgp", count=3)
# Returns: ['103.28.54.15', '103.28.54.8', '103.28.54.22']
```

**Error Handling:**
- Returns empty list if game/region not found
- Logs errors with `[GAME]` category
- Does not crash monitoring loop on invalid configuration

### SentinelService.exe (Watchdog)

Monitors the main CafeSentinel application and ensures continuous operation.

**Core Responsibilities:**
- Detects when CafeSentinel.exe terminates
- Automatically restarts the main application on unexpected termination
- Runs with elevated admin privileges
- Operates independently of the main application

#### Process Lifecycle Logging

The watchdog now writes lightweight lifecycle events directly to the main `info.log` file using a raw append strategy instead of the primary logging class. Each time the main application is started, stopped, or restarted, a `[WATCHDOG]` log line is emitted with a timestamp and description of the event.

Exit codes are interpreted to distinguish user‑initiated shutdowns from abnormal terminations. A clean exit (`code 0`) and setup cancellation (`code 100`) are logged as intentional stops, and the watchdog terminates itself without relaunching the main app. Any other non‑zero exit code is treated as an unexpected termination, logged with the code value, and triggers an automatic restart after a short delay.

**Exit Code Behavior:**
- **Code 0 (Clean Exit):** User closed the app intentionally with admin password → Watchdog stops, no restart
- **Code 100 (Setup Cancelled):** User cancelled first-run setup → Watchdog stops, no restart
- **Other Codes:** Application crashed or was forcibly terminated → Watchdog logs the exit code and restarts the app after 2 seconds

**Example Logs:**
```
[2025-12-09 19:00:01] [WATCHDOG] Starting CafeSentinel process (spawn mode).
[2025-12-09 19:00:03] [WATCHDOG] CafeSentinel exited cleanly (Code 0). Stopping watchdog.
[2025-12-09 19:15:22] [WATCHDOG] CafeSentinel terminated unexpectedly (Exit Code -1073741819). Restarting...
```

### SystemTrayController (controllers/system_tray_app.py)

Application controller that initializes and coordinates all services.

**Responsibilities:**
- Creates **5 system tray icons: router, server, internet, game servers, active clients**
- Starts SentinelWorker in background QThread
- Starts Flask API server in daemon thread (port 5000)
- Monitors watchdog process health via 5-second timer
- Handles password-protected exit via SecurityManager
- Manages system tray context menu including settings dialog access
- Initializes logging system and executes retention cleanup on startup

**System Tray Architecture:**

The tray controller uses a strict `TrayItem` dataclass to manage icon lifecycle and state:

```python
@dataclass
class TrayItem:
    """Represents a single system tray icon with lifecycle management."""
    name: str                           # Identifier (router, server, internet, game, clients)
    default_icon: str                   # Resource path for default/green icon
    alert_icon: str                     # Resource path for red/alert icon
    tooltip_base: str                   # Base tooltip text
    icon_obj: QSystemTrayIcon = None    # Qt tray icon instance
    visible: bool = True                # Visibility state
```

**Benefits of TrayItem Dataclass:**
- Type safety: IDE autocomplete and type checking work correctly
- Clear structure: All tray icon properties grouped together
- Lifecycle management: Tracks Qt object references safely
- Eliminates dictionary key typos that cause runtime errors
- Makes code more maintainable and refactor-safe

**Tray Icon Layout:**

Icons are spawned in **reverse order** so they appear left-to-right in the system tray:

```
Visual Order (Left to Right):
[Clients] [Game] [Internet] [Router] [Server] [System Arrow →]

Spawn Sequence (Reverse):
1. Server
2. Router
3. Internet
4. Game (NEW - dynamic latency icon)
5. Clients (spawned last, appears leftmost)
```

**Rationale for Reversed Layout:**
- Windows system tray displays newest icons on the left
- Client count changes most frequently (dynamic information)
- Game latency provides real-time performance feedback for gamers
- Placing clients/game leftmost makes active information immediately visible
- Infrastructure icons (router/server/internet) are less dynamic, positioned right

**Game Server Tray Icon (NEW):**

Dynamic icon that displays game server latency with color-coded visual feedback.

**Icon States:**
- **Disabled:** Shows `--` in gray when game monitoring disabled
- **Active:** Shows latency value (e.g., `42`) with color coding:
  - **Green** (< 50ms): Excellent connection quality
  - **Yellow** (50-100ms): Good connection quality
  - **Orange** (> 100ms): Poor connection quality
  - **Gray** (`?`): No data available

**Tooltip Information:**
```
Game Server: DOTA2
Region: SGP
Latency: 42 ms
Jitter: 2.5 ms
Packet Loss: 0.0%
Last Scan: 14:25:30
```

**Technical Implementation:**
- Icon text dynamically generated with latency value
- Background thread updates icon every monitoring cycle
- Connected to `worker.sig_status_update` signal
- Updates immediately on config hot-reload (game/region changes)

**Stealth Mode (Headless Operation):**

- **Implementation:** Configurable via `env_state` boolean in `system_settings`.
- **Behavior:**
  - **Enabled (`True`):** Application runs normally but hides all system tray icons.
  - **Disabled (`False`):** Icons displayed based on individual visibility settings.
- **Persistence:** App is configured with `setQuitOnLastWindowClosed(False)` to ensure the process continues running even without visible UI elements.
- **Toggle Mechanism:** Can be toggled remotely via API (Manager App) or locally via Settings Dialog (if accessible). Updates apply immediately via hot-reload.
- **Override Priority:** Stealth Mode is a master switch that overrides individual icon visibility settings.

**Granular Tray Icon Visibility:**

Users can now control which specific icons appear in the system tray independently:

**Individual Icon Toggles:**
- **Router Icon:** Show/hide router connection status
- **Server Icon:** Show/hide server connection status
- **Internet Icon:** Show/hide ISP connection status
- **Game Icon:** Show/hide game server latency
- **Clients Icon:** Show/hide active client PC count

**Configuration Location:**
```json
"system_settings": {
  "tray_visibility": {
    "router": true,
    "server": true,
    "internet": true,
    "game": true,
    "clients": true
  }
}
```

**Visibility Hierarchy:**
1. **Stealth Mode (Master Override):** If `env_state = true`, ALL icons hidden regardless of individual settings
2. **Individual Toggles:** If `env_state = false`, each icon respects its own `tray_visibility` setting

**Validation Rule:**
- At least one icon must remain visible when Stealth Mode is disabled
- Enforced by ConfigManager validation and Settings Dialog UI
- Prevents "ghost app" state where application runs but has no visible interface
- API and local settings both enforce this rule

**Use Cases:**
- Minimize tray clutter by hiding less critical icons
- Focus on specific monitoring aspects (e.g., only show game latency + clients)
- Customize per-location deployment (different shops need different visibility)
- Gamers may prefer only game latency icon visible
- Maintain awareness of app status without overwhelming tray area

**Hot-Reload Support:**
- Visibility changes apply immediately without restart
- SystemTrayController listens to ConfigManager signals
- Icons show/hide dynamically based on new settings
- Smooth transition without application flicker

**System Tray Icons:**
- Router: green (online) / red (offline)
- Server: green (online) / red (offline)  
- Internet: green (online) / red (offline)
- **Game: dynamic latency value with color coding (green/yellow/orange)**
- Clients: displays active PC count with dynamic icon generation

### ConfigManager (models/config_manager.py)

Singleton class that manages all configuration access with encryption and thread-safety.

**Architecture:**
- Singleton pattern ensures single config instance across application
- Thread-safe operations using threading.Lock
- Emits Qt signal when config changes for same-thread listeners
- Uses dirty flag for cross-thread polling (worker thread compatibility)

**File Handling:**
- Primary config: `cscf.dll` (encrypted with Fernet)
- Legacy support: migrates old `config.json` to encrypted format on first detection
- Backup system: creates timestamped encrypted backups before updates
- Keeps last 10 backups, auto-deletes older files

**Encryption:**
- Uses machine-specific key generated from hardware fingerprint
- Fernet symmetric encryption (AES-128 in CBC mode with timestamp)
- Config stored as encrypted JSON string
- Decryption happens in-memory only, never written as plaintext

**Configuration Validation:**

ConfigManager enforces strict validation rules to prevent invalid states:

**Tray Visibility Validation:**
- Checks if at least one icon is enabled when `env_state` is False
- Validation occurs in `_validate_config()` method before saving
- Protects both API and local Settings Dialog from creating invalid configs
- Returns error message if all icons would be disabled: *"At least one tray icon must be enabled!"*

**Game Monitoring Validation (NEW):**
- Auto-populates missing `game_monitoring` section with defaults
- Sets `enabled: false` if key missing
- Defaults to `dota2` game and `sgp` region if not specified
- Sets `sample_count: 3` if not specified
- Prevents crashes from incomplete game configuration

**Validation Flow:**
1. User/API submits new configuration
2. ConfigManager calls `_validate_config()`
3. If validation fails, update is rejected with error message
4. If validation passes, config is encrypted and saved
5. Hot-reload signal emitted to apply changes

**Protected Endpoints:**
- POST `/api/config` → Returns 400 error if validation fails
- Local Settings Dialog → Shows warning and prevents save

**Hot-Reload Support:**
- Exposes `check_and_clear_dirty()` method for worker thread polling
- Emits `sig_config_changed` signal for same-thread GUI updates
- Updates take effect immediately without file system monitoring

### SessionManager (models/session_manager.py)

Tracks PC occupancy state changes and manages Discord notifications.

**State Tracking:**
- Maintains online/offline status for each PC in monitored range
- Applies stability period before confirming state changes (prevents flicker)
- Freezes state during network outages to avoid false notifications
- Tracks session start time for minimum duration enforcement

**Notification Logic:**
- Batches multiple state changes to avoid notification spam
- Sends individual notifications for session start/end events
- Generates hourly occupancy snapshots if enabled
- Includes session duration in end notifications

**Configuration:**
- Minimum session duration filter (ignore very short sessions)
- Batch delay between grouped notifications
- Hourly snapshot enable/disable toggle
- Mode setting (currently only 'session' mode implemented)

### Flask API Server (api_server.py)

REST API server for remote configuration management and log access.

**Server Configuration:**
- Runs in daemon thread (terminates with main application)
- Binds to 0.0.0.0:5000 (accessible from network)
- CORS enabled for cross-origin requests
- Thread-safe config access via ConfigManager singleton

**Endpoint Reference:**

| Endpoint | Method | Purpose | Response |
|----------|--------|---------|----------|
| `/api/status` | GET | Health check | Service status and timestamp |
| `/api/config` | GET | Retrieve configuration | Complete config object |
| `/api/config` | POST | Update configuration | Success/error with validation message |
| `/api/config/backups` | GET | List backup files | Array of backup filenames |
| `/api/logs` | GET | Today's logs (smart RAM/Disk) | Array of log strings (max 5000 lines, query: ?lines=N) |
| `/api/logs/archive` | GET | List archived logs | Array of archived log filenames |
| `/api/logs/archive/<filename>` | GET | Retrieve specific archive | Complete archived log content |
| `/api/logs/archive/<filename>` | DELETE | Permanently delete archive | Success/error confirmation |

**Request/Response Flow:**
- All responses use JSON format
- Config updates validated before applying (required keys, value ranges, tray visibility rules, game monitoring defaults)
- Automatic backup created before each config modification
- Errors return appropriate HTTP status codes (400, 403, 404, 500)

**Generic Config Handling:**
- API does not inspect specific config fields
- Accepts any valid JSON payload and passes to ConfigManager
- ConfigManager handles all validation logic centrally
- This design allows new config fields (like `game_monitoring`) to work automatically without API changes

**Security Considerations:**
- No authentication currently implemented (relies on network isolation)
- Path traversal protection in archive access endpoints
- Filename validation to prevent arbitrary file access
- Permanent deletion bypasses Windows recycle bin

## Configuration System

### File Structure

Configuration stored as encrypted file `cscf.dll` in application directory.

**Encryption Details:**
- Format: Fernet encrypted JSON string
- Key: Derived from machine-specific hardware fingerprint via SecurityManager
- Migration: Automatically converts legacy `config.json` to encrypted format
- Backup: Encrypted backups stored in `config_backups/` subdirectory

### Configuration Schema

```json
{
  "targets": {
    "router": "192.168.1.1",
    "server": "192.168.1.200",
    "internet": "8.8.8.8"
  },
  "monitor_settings": {
    "interval_seconds": 2,
    "pc_subnet": "192.168.1",
    "pc_start_range": 110,
    "pc_count": 20
  },
  "verification_settings": {
    "retry_delay_seconds": 1.0,
    "secondary_target": "1.1.1.1",
    "min_incident_duration_seconds": 10
  },
  "screenshot_settings": {
    "enabled": true,
    "interval_minutes": 60,
    "quality": 80,
    "resize_ratio": 1.0
  },
  "occupancy_settings": {
    "enabled": true,
    "mode": "session",
    "min_session_minutes": 3,
    "batch_delay_seconds": 30,
    "hourly_snapshot_enabled": true
  },
  "discord_settings": {
    "enabled": false,
    "shop_name": "My Internet Cafe",
    "webhook_alerts": "",
    "webhook_occupancy": "",
    "webhook_screenshots": ""
  },
  "game_monitoring": {
    "enabled": false,
    "active_game": "dota2",
    "selected_region": "sgp",
    "sample_count": 3
  },
  "system_settings": {
    "env_state": false,
    "log_retention_days": 30,
    "tray_visibility": {
      "router": true,
      "server": true,
      "internet": true,
      "game": true,
      "clients": true
    }
  }
}
```

**Game Monitoring Section (NEW):**

- **enabled:** Boolean toggle to enable/disable game server monitoring
- **active_game:** Game identifier string (`"dota2"`, `"cs2"`, `"valorant"`, `"apex"`)
- **selected_region:** Region code (e.g., `"sgp"`, `"usw"`, `"euw"`, `"sea"`)
- **sample_count:** Number of relay IPs to ping per cycle (1-10 recommended, default: 3)

**Supported Games and Regions:**

| Game | ID | Example Regions |
|------|-----|-----------------|
| Dota 2 | `dota2` | sgp, usw, use, euw, sea, aus, dubai, peru, chile |
| CS2 | `cs2` | sgp, usw, use, euw, brazil, southafrica, india, japan |
| VALORANT | `valorant` | sgp, usw, euw, br, latam, kr, jp, apac, oce |
| Apex Legends | `apex` | sgp, usw, use, euw, brazil, hongkong, tokyo, sydney |

**Configuration Example (Dota 2 Singapore):**
```json
{
  "game_monitoring": {
    "enabled": true,
    "active_game": "dota2",
    "selected_region": "sgp",
    "sample_count": 3
  }
}
```

**System Settings Section:**

- **env_state:** Boolean toggle for Stealth Mode (master icon visibility override)
- **log_retention_days:** Integer (1-365) specifying how long to keep archived logs
- **tray_visibility:** Dictionary of boolean flags for each icon type
  - **router:** Show/hide router status icon
  - **server:** Show/hide server status icon
  - **internet:** Show/hide internet status icon
  - **game:** Show/hide game server latency icon **(NEW)**
  - **clients:** Show/hide active client count icon

**Field Validation:**
- All tray_visibility booleans cannot be False simultaneously (unless env_state is True)
- log_retention_days must be between 1 and 365
- Missing tray_visibility fields default to True (visible)
- Missing game_monitoring section auto-populated with defaults

### Configuration Access Methods

**Remote Configuration (via API):**
- CafeSentinel-Manager application connects to Flask API
- Sends POST request to `/api/config` with complete config object
- ConfigManager validates, backs up, encrypts, and saves
- Hot-reload mechanism detects change and applies within 2 seconds

**Local Configuration (via Settings Dialog):**
- Accessible from system tray context menu
- Requires admin password for access
- Four-tab interface: Network, Monitoring, Discord, System
- Saves via same ConfigManager.update_config() method as API
- Changes apply immediately via hot-reload

### Validation Rules

- Screenshot interval: 1-1440 minutes
- Screenshot quality: 1-100
- Monitor interval: 1-60 seconds
- Log retention: 1-365 days
- At least one tray icon must be visible (when Stealth Mode disabled)
- **Game sample count: 1-10 servers recommended**
- All required sections must be present
- Invalid configurations rejected with error message

### Backup System

- Automatic backup before each configuration update
- Filename format: `backup_YYYYMMDD_HHMMSS.cscf.dll`
- Stored in `config_backups/` subdirectory
- Backups are encrypted with same method as main config
- Automatic cleanup: keeps last 10 backups, deletes older

### Hot-Reload Implementation

Configuration changes apply without application restart through two mechanisms:

**Mechanism 1: Qt Signals (Same-Thread)**
- ConfigManager emits `sig_config_changed` signal when config updates
- GUI components connected to this signal update immediately
- Used for components running in main Qt thread (e.g., SystemTrayController for tray icon visibility updates)

**Mechanism 2: Dirty Flag Polling (Cross-Thread)**
- Worker thread polls ConfigManager.check_and_clear_dirty() each cycle
- When flag is True, worker fetches fresh config and reinitializes
- Thread-safe operation using internal lock
- Used because Qt signals don't work reliably across threads
- **GameServerLoader cache cleared on config change to reload game/region data**

**Update Propagation:**
1. Config update arrives (API or local settings)
2. ConfigManager validates and saves encrypted config
3. Sets internal dirty flag to True
4. Emits Qt signal to same-thread listeners
5. Worker thread detects dirty flag on next cycle
6. Worker reloads config and updates submodules
7. **GameServerLoader fetches new relay IPs for updated game/region**
8. Changes take effect within 2 seconds

## Security System

### Encryption Architecture

All sensitive data encrypted using Fernet symmetric encryption from cryptography library.

**Machine-Specific Key Generation:**
- SecurityManager generates key from hardware fingerprint
- Uses motherboard serial number and processor ID (Windows WMI)
- SHA-256 hash converted to base64 for Fernet compatibility
- Key never stored on disk, regenerated on each application start
- Config encrypted on one machine cannot be decrypted on another

**File Disguising Strategy:**
- Configuration: `cscf.dll` (not `config.json`)
- Password vault: `cron.dll` (not `passwords.json`)
- Backups: `backup_TIMESTAMP.cscf.dll` 
- Appears as system library files to casual inspection
- Prevents easy identification of sensitive data

### Password Management

**SecurityManager (models/security_manager.py):**

Manages two password types stored in encrypted vault file `cron.dll`.

**Password Types:**
- Admin Password: Required for application exit and settings access
- Privacy Password: Required to toggle screenshot capture mode

**Vault Structure:**
- Single encrypted file containing both passwords
- Fernet encryption with machine-specific key
- Created during first-run setup wizard
- Passwords stored as bcrypt hashes (not plaintext)

**First-Run Setup:**
- Application detects missing `cron.dll` vault file
- Displays setup wizard requiring both passwords
- Validates password strength (minimum length, confirmation match)
- Creates encrypted vault with hashed passwords
- Application cannot start without completing setup

**Password Verification Flow:**
1. User enters password in dialog
2. SecurityManager loads and decrypts vault
3. Compares input against stored bcrypt hash
4. Returns boolean verification result
5. Application grants or denies access

### Log Sanitization

All log messages sanitized to prevent information disclosure.

**Sanitization Rules:**
- Never log file paths or filenames
- Use generic category labels: SYSTEM, CONFIG, NETWORK, GAME, etc.
- Error messages omit exception details that reveal structure
- Success messages confirm action without specifics
- Example: "[CONFIG] Updated successfully" not "[CONFIG] Saved to cscf.dll"

**Purpose:**
- Prevents attackers from identifying critical files
- Obscures application architecture from log analysis
- Reduces attack surface by limiting exposed information

### Admin Requirements

- Application requires administrator privileges to run
- Required for raw ICMP socket creation (network monitoring)
- Self-elevates on startup if not running as admin
- Watchdog service also runs with elevated privileges
- API server inherits admin privileges from main process

## Logging System

### Architecture

Professional 4-phase logging system with rotation, retention, and structured categorization.

**Active Log:**
- File: `info.log` (current day only)
- Updated continuously during application runtime
- Contains only today's activity
- Automatically rotated at midnight or when size exceeds 5MB
- Served via API for real-time monitoring

**Archive:**
- Directory: `probes/` subdirectory
- Contains historical logs from previous days
- Files automatically deleted based on retention policy
- Organized by date: `info-YYYY-MM-DD.log`
- Manual deletion also available via API

**Memory Buffer:**
- In-memory circular buffer of last 500 log lines
- Used for fast API serving without disk I/O
- Populated as logs are written
- Provides real-time log access to Manager application

### Log Rotation

**Daily Rotation:**
- Occurs at midnight when date changes
- On application startup if date changed while offline
- Current `info.log` renamed to `probes/info-YYYY-MM-DD.log`
- Fresh `info.log` created for new day
- No data loss during rotation process

**Size-Based Rotation:**
- Triggered when `info.log` exceeds 5MB
- File moved to `probes/info-YYYY-MM-DD-HHMMSS.log`
- Fresh `info.log` created immediately
- Part number appended if multiple rotations same day
- Prevents runaway log growth from error loops

**Rotation Process:**
1. AppLogger detects rotation condition (date change or size limit)
2. Current `info.log` renamed with timestamp
3. Moved to `probes/` archive directory
4. New empty `info.log` created
5. Logging continues without interruption
6. Rotation event logged in new file

### Log Retention & Cleanup

**Automatic Cleanup:**
- Configurable retention period via `log_retention_days` setting (default: 30 days)
- Cleanup executes automatically on application startup
- Files in `probes/` folder older than retention period permanently deleted
- Deletion bypasses Windows recycle bin (immediate destruction)
- Cleanup event logged with count of deleted files

**Retention Configuration:**
- Located in `system_settings.log_retention_days`
- Range: 1-365 days recommended
- Default: 30 days
- Configurable via Settings Dialog (System tab) or API
- Changes take effect on next application restart

**Cleanup Process:**
1. Application starts, reads `log_retention_days` from config
2. AppLogger.initialize() called by SystemTrayController
3. AppLogger.cleanup_old_logs() executes
4. Scans `probes/` directory for .log files
5. Checks file modification timestamp against cutoff date
6. Deletes files older than retention period
7. Logs cleanup summary to current day log

**Example Cleanup Log:**
```
[2025-12-09 17:00:00] [LOGGER] Cleaned up 15 old log files (Retention: 30 days)
```

### Log Format

Each log line follows structured categorized format:

```
[YYYY-MM-DD HH:MM:SS] [CATEGORY] Message text
```

**Components:**
- **Timestamp:** Full date and time in 24-hour format, local timezone
- **Category:** Structured tag for filtering and color-coding
- **Message:** Sanitized text without sensitive file paths or internal structure details

**Standard Categories:**

| Category | Usage |
|----------|-------|
| `SYSTEM` | Application startup, shutdown, initialization, API server events, configuration snapshots |
| `CONFIG` | Configuration loading, saving, validation, hot-reload events |
| `NETWORK` | Network scanning, connectivity checks, target validation, jitter detection |
| `GAME` | Game server monitoring, relay IP loading, latency measurements **(NEW)** |
| `ALERT` | Network outages, failures, incidents started |
| `RECOVERY` | Network restoration, incident resolution |
| `DISCORD` | Discord webhook notifications, delivery status |
| `DAEMON` | Monitoring loop lifecycle events |
| `TASK` | Scheduled tasks (screenshots, snapshots) |
| `SETTINGS` | Settings dialog operations, local configuration changes |
| `STEALTH` | Stealth mode toggle events |
| `LOGGER` | Log rotation, retention cleanup, archive operations |
| `WATCHDOG` | Watchdog process lifecycle events, exit code interpretation, restart operations |
| `ERROR` | Exceptions, failures, error conditions |
| `WARNING` | Non-critical issues, degraded functionality |
| `ARCHIVE` | Archive file operations (API deletion, retrieval) |

**Example Log Lines:**
```
[2025-12-10 14:30:15] [SYSTEM] Kernel thread attached (Singleton Mode)
[2025-12-10 14:30:15] [SYSTEM] Settings Loaded: Interval=2s, Targets=100 PCs
[2025-12-10 14:30:16] [CONFIG] Updated successfully
[2025-12-10 14:30:16] [GAME] Game Monitor: DOTA2 | sgp | Pinging 3 servers
[2025-12-10 14:30:45] [ALERT] Router DOWN | Timer Started
[2025-12-10 14:30:50] [NETWORK] Router jitter detected (4.2s) - Below threshold (10s).
[2025-12-10 14:31:12] [RECOVERY] Router Restored | Duration: 0:00:27
[2025-12-10 14:32:00] [TASK] Capturing Routine Screenshot (60m)
[2025-12-10 14:32:01] [ERROR] Screenshot Capture Failed: No image data returned (Monitor off?)
[2025-12-10 14:35:10] [WARNING] Game Monitor: No IPs found for cs2/invalid_region
[2025-12-10 15:00:00] [LOGGER] Cleaned up 5 old log files (Retention: 30 days)
[2025-12-10 15:30:15] [STEALTH] Entering Stealth Mode. Tray icons hidden.
[2025-12-10 19:00:01] [WATCHDOG] Starting CafeSentinel process (spawn mode).
[2025-12-10 19:00:03] [WATCHDOG] CafeSentinel exited cleanly (Code 0). Stopping watchdog.
```

### Smart API Log Serving

**Intelligent Serving Strategy:**
- API endpoint `/api/logs` uses smart switching based on request size
- Requests ≤500 lines: Served from memory buffer (fast, no disk I/O)
- Requests >500 lines: Read from disk `info.log` (complete history)
- Provides optimal balance between speed and visibility

**Memory Buffer Serving (Fast Path):**
- Query: `GET /api/logs?lines=200`
- Source: In-memory circular buffer (last 500 lines)
- Response time: <10ms
- Use case: Real-time monitoring, live log tail

**Disk Serving (Deep History):**
- Query: `GET /api/logs?lines=2000`
- Source: Current day `info.log` file on disk
- Response time: 50-200ms depending on file size
- Use case: Complete daily history, incident investigation

**Query Parameters:**
- `?lines=N`: Request N lines (default: 500, min: 10, max: 5000)
- Clamped to safe range to prevent excessive memory usage
- Returns actual line count in response (may be less than requested)

**Response Format:**
```json
{
  "status": "success",
  "lines": 2000,
  "source": "disk",
  "logs": ["[2025-12-09 00:00:15] [SYSTEM] ...", "..."]
}
```

**Fallback Behavior:**
- If disk read fails, automatically falls back to memory buffer
- Errors logged but service continues
- Manager application always receives some data

### API Access

**Real-Time Logs (GET /api/logs):**
- Returns today's log lines with smart RAM/Disk switching
- Query parameter: `?lines=500` (default 500, max 5000)
- Fast response for small requests (<500 lines)
- Complete history for large requests (>500 lines)
- Used by Manager for live monitoring and history review

**Archive List (GET /api/logs/archive):**
- Returns array of archived log filenames
- Sorted newest first
- Filenames only (content not included)
- Used by Manager for archive browser

**Archive Retrieval (GET /api/logs/archive/<filename>):**
- Returns complete content of specific archived log
- Filename from archive list
- Path traversal protection enforced
- Used by Manager to view historical logs

**Archive Deletion (DELETE /api/logs/archive/<filename>):**
- Permanently deletes archived log file
- No recycle bin, immediate destruction
- Requires exact filename from archive list
- Returns error if file in use or not found
- Security: Only allows deletion of files matching `info-*.log` pattern

## Network Monitoring

### Ping Implementation

Uses raw ICMP sockets implemented in `network_tools.py`.

**Technical Details:**
- Creates raw ICMP Echo Request packets
- Requires administrator privileges (raw socket access)
- Concurrent scanning using multithreading
- Default timeout: 1 second per host
- Returns list of responsive IP addresses
- **Returns detailed results with latency measurements**

**Scan Targets:**
- Router: Local network gateway
- Server: Internet cafe server or critical infrastructure
- Internet: Public DNS (default 8.8.8.8)
- **Game Servers: Random sample of relay IPs from selected game/region**
- PC Range: All client computers in configured subnet

**Detailed Scan Results (NEW):**
```python
{
  "192.168.1.1": {
    "is_alive": True,
    "latency_ms": 1.5
  },
  "103.28.54.15": {
    "is_alive": True,
    "latency_ms": 42.3
  }
}
```

### Game Server Monitoring (NEW)

Real-time latency monitoring for popular online games.

**Supported Games:**
- Dota 2 (18 regions, 200+ relay IPs)
- Counter-Strike 2 (15 regions, 150+ relay IPs)
- VALORANT (25 regions, 300+ relay IPs)
- Apex Legends (20 regions, 250+ relay IPs)

**Monitoring Process:**
1. Load relay IPs from `data/relays/{game}_relays.json`
2. Select random sample based on `sample_count` setting
3. Add game IPs to infrastructure scan targets
4. Ping all targets concurrently (infrastructure + game servers)
5. Extract game server results from scan response
6. Calculate aggregate statistics (latency, jitter, packet loss)
7. Update game tray icon with color-coded latency display
8. Include stats in GUI status update signal

**Aggregate Statistics:**

**Average Latency:**
- Mean latency across all responsive game servers
- Example: 3 servers respond with 40ms, 45ms, 42ms → Average: 42.3ms

**Jitter (Spatial Variance):**
- Standard deviation of latencies between different servers
- Measures routing consistency to game infrastructure
- Formula: `sqrt(sum((x - avg)²) / count)`
- Example: Latencies  → Jitter: 2.1ms[1][2][3]

**Packet Loss:**
- Percentage of game servers that failed to respond
- Example: 1 out of 3 servers timeout → Loss: 33.3%

**Performance Implications:**
- Game IPs added to same concurrent scan as infrastructure
- No additional delay to monitoring loop
- Minimal overhead (<10ms per cycle)
- Failed game server lookups don't crash monitoring

**Configuration Example:**
```json
{
  "game_monitoring": {
    "enabled": true,
    "active_game": "dota2",
    "selected_region": "sgp",
    "sample_count": 3
  }
}
```

**Tray Icon Display:**
- Latency < 50ms: Green (Excellent)
- Latency 50-100ms: Yellow (Good)
- Latency > 100ms: Orange (Poor)
- No data: Gray question mark

**Use Cases:**
- Gamers verify connection quality before starting matches
- Cafe owners diagnose routing issues affecting gaming experience
- ISP quality monitoring for gaming traffic
- Regional server performance comparison

### Verification Logic

Multi-stage verification prevents false positive alerts.

**Internet Verification:**
1. Primary target fails (e.g., 8.8.8.8)
2. Wait configured retry delay (default 1 second)
3. Test secondary target (default 1.1.1.1)
4. If both fail, declare internet outage
5. If either succeeds, no alert generated

**Incident Duration Filter:**
- Initial failure starts incident timer
- Continuous monitoring during incident
- Alert generated only if outage exceeds minimum duration
- Default minimum: 10 seconds
- Prevents alerts for momentary network glitches

**Cascading Failure Detection:**
- If router fails, expect server and internet to also fail
- If only internet fails, router/server failures ignored
- Distinguishes local network issues from ISP problems
- Reduces notification spam during major outages

#### Jitter Visibility Below Incident Threshold

Short‑lived connectivity drops that recover before the configured `min_incident_duration_seconds` are now explicitly logged as jitter events instead of being silently ignored. When a component such as the router, server, or ISP target goes down and then recovers within this threshold, the system records a `[NETWORK]` log entry indicating the affected component and the exact outage duration, while still suppressing full incident creation and Discord alerts. This provides visibility into unstable links without generating alert noise.

**Example Jitter Logs:**
```
[2025-12-09 14:22:10] [ALERT] ISP DOWN | Timer Started
[2025-12-09 14:22:14] [NETWORK] ISP jitter detected (3.8s) - Below threshold (10s).
[2025-12-09 15:45:30] [ALERT] Router DOWN | Timer Started
[2025-12-09 15:45:36] [NETWORK] Router jitter detected (5.2s) - Below threshold (10s).
```

**Benefits:**
- Reveals intermittent network instability that doesn't trigger full outages
- Helps identify degraded ISP service quality
- Provides data for troubleshooting connectivity issues
- Logs can be used as evidence when reporting issues to ISPs

### PC Occupancy Tracking

Monitors range of client PCs for online/offline state.

**IP Range Generation:**
- Base subnet: `pc_subnet` setting (e.g., "192.168.1")
- Start IP: `pc_start_range` setting (e.g., 110)
- Count: `pc_count` setting (e.g., 20)
- Generates: 192.168.1.110 through 192.168.1.129

**State Change Detection:**
1. Ping all IPs in range each monitoring cycle
2. Compare results to previous cycle state
3. Detect transitions: offline→online (session start), online→offline (session end)
4. Pass changes to SessionManager for processing

**SessionManager Processing:**
- Applies stability period to confirm state change
- Filters out sessions shorter than minimum duration
- Batches multiple changes to avoid notification spam
- Freezes state during network outages
- Triggers Discord notifications for confirmed changes

## Screenshot System

### Capture Process

Captures primary monitor using mss library with post-processing.

**Capture Pipeline:**
1. Identify primary monitor via mss.mss()
2. Capture raw pixels to memory
3. Convert to PIL Image object
4. Resize according to `resize_ratio` setting (1.0 = original, 0.5 = half size)
5. Compress to WebP format with configured quality (1-100)
6. Store in memory buffer (not saved to disk)
7. Send directly to Discord webhook as file attachment

**WebP Format Benefits:**
- Better compression than JPEG at equivalent quality
- Smaller file sizes reduce upload time and Discord storage
- Maintains transparency support (though not used currently)

#### Asynchronous Uploads

Routine and incident screenshots are now uploaded asynchronously using background threads so that the main monitoring loop never blocks on HTTP network operations. The worker captures the image in the main thread (fast, <100ms), then hands the in‑memory WebP bytes to a dedicated upload thread that sends the data to Discord webhooks (slow, 2-5 seconds). If capture fails and no image data is produced, an error log entry is written instead of silently skipping the upload.

**Benefits:**
- Prevents monitoring delays during Discord uploads
- Eliminates "Slow Scan Loop" warnings caused by screenshot uploads
- Maintains consistent 2-second monitoring interval even during network congestion
- Failed captures are now logged for troubleshooting (e.g., monitor turned off)

**Example Logs:**
```
[2025-12-09 19:28:28] [TASK] Capturing Routine Screenshot (1m)
[2025-12-09 19:29:29] [TASK] Capturing Routine Screenshot (1m)
[2025-12-09 19:30:15] [ERROR] Screenshot Capture Failed: No image data returned (Monitor off?)
[2025-12-09 19:35:00] [ERROR] Incident Screenshot Failed: No image data returned
```

### Capture Triggers

**Routine Scheduled Capture:**
- Interval set via `screenshot_settings.interval_minutes`
- Timer tracks time since last capture
- Triggers when interval elapsed
- **Optimization:** If `screenshot_settings.enabled` is False, function returns immediately without any work
- Continues until disabled or privacy mode enabled

**Incident Documentation:**
- Automatically captured when network outage resolves
- **Optimization:** Only captured if `screenshot_settings.enabled` is True
- Provides visual evidence of recovery time
- Includes network status in Discord embed
- Helps diagnose issues visible on client screens

**Privacy Mode:**
- Toggle via privacy password from system tray
- Disables all screenshot capture when active
- Routine and incident captures both blocked
- Visual indicator in system tray when enabled

### Settings

- **Enabled:** Master toggle for screenshot system (respects decoupled architecture)
- **Interval:** Minutes between routine captures (1-1440)
- **Quality:** WebP compression quality (1-100, higher = better quality/larger file)
- **Resize Ratio:** Scale factor (1.0 = full size, 0.5 = half dimensions, 0.25 = quarter)

### Discord Upload

Screenshots sent to Discord via webhook with rich embed.

**Upload Process:**
1. Image data in memory buffer
2. Background thread performs HTTP POST to webhook URL with multipart/form-data
3. Embed includes: timestamp, shop name, trigger type
4. File attachment: `screenshot.webp`
5. Color coding: blue (routine), green (incident recovery)

**Decoupled Design:**
- Screenshot capture independent of Discord configuration
- Images are taken based on `screenshot_settings.enabled` flag only
- DiscordNotifier checks `discord_settings.enabled` before sending
- Allows future platform integrations without changing capture logic
- If Discord is disabled, screenshots are captured then discarded (minimal waste)

## Discord Integration

### Webhook Configuration

Three separate webhook URLs for different notification types.

**Webhook Types:**
- **Alerts:** Network outages and restorations
- **Occupancy:** PC session starts/

Here's the continuation of the documentation from where it was cut off:

***

### Webhook Configuration

Three separate webhook URLs for different notification types.

**Webhook Types:**
- **Alerts:** Network outages and restorations
- **Occupancy:** PC session starts/ends, hourly snapshots
- **Screenshots:** Routine and incident screenshot uploads

**Webhook Format:**
- Discord webhook URL format: `https://discord.com/api/webhooks/{id}/{token}`
- Each webhook can point to different channels
- Empty webhook disables that notification type
- Master `discord_settings.enabled` toggle disables all notifications

### Notification Types

**Outage Alerts:**
- Triggered when network component failure exceeds minimum duration
- Includes component name (ROUTER_DOWN, SERVER_DOWN, ISP_DOWN)
- Shows outage duration (HH:MM:SS format)
- Active client count at time of incident
- Color: Red (#FF0000)
- Includes incident screenshot if available

**Restoration Alerts:**
- Triggered when failed component comes back online
- Shows total outage duration
- Color: Green (#00FF00)
- Timestamp of restoration

**PC Session Events:**
- Session Start: When PC comes online
- Session End: When PC goes offline (includes session duration)
- Batched to prevent spam during mass state changes
- Color: Blue (#0099FF) for starts, Gray (#808080) for ends

**Hourly Snapshots:**
- Configurable via `occupancy_settings.hourly_snapshot_enabled`
- Summary of active client count
- Sent at the top of each hour
- Color: Purple (#9B59B6)

**Screenshot Notifications:**
- Routine captures sent on schedule
- Incident captures sent with outage reports
- Includes embedded image and metadata
- Color: Blue (#0099FF) for routine, Green (#00FF00) for incidents

### Error Handling

- Network failures don't crash monitoring
- Failed webhook deliveries logged to `[DISCORD]` category
- Retry logic not implemented (fire-and-forget model)
- Invalid webhook URLs fail silently to prevent monitoring disruption

## Build System

### Compilation with Nuitka

Application compiled to native executables using Nuitka compiler.

**Build Script:** `build.py`

**Compilation Process:**
1. Compile Qt resources: `pyside6-rcc resources.qrc -o resources_rc.py`
2. Build main application: `CafeSentinel.exe`
3. Build watchdog service: `SentinelService.exe`
4. Organize deployment folders with nested structure
5. Copy resources (stylesheets, install scripts, relay data files)

**Nuitka Flags:**
- `--standalone`: Bundle all dependencies
- `--windows-console-mode=disable`: Hide console window
- `--windows-icon-from-ico`: Embed application icon
- `--enable-plugin=pyside6`: Include Qt bindings
- `--lto=yes`: Link-time optimization for smaller binary (optional)
- `--mingw64`: Use MinGW compiler on Windows

**Output Structure:**
```
CafeSentinel/
├── CafeSentinel.exe
├── cafesentinel_styles.qss
├── data/
│   └── relays/
│       ├── dota2_relays.json
│       ├── cs2_relays.json
│       ├── valorant_relays.json
│       └── apex_relays.json
├── SentinelService/
│   └── SentinelService.exe
└── InstallScripts/
    └── RegisterStartup.bat
```

**Deployment Package:**
- Main executable: ~80MB (includes Python runtime + Qt libraries)
- Watchdog: ~30MB (smaller, fewer dependencies)
- **Relay data files:** ~100KB total
- Combined: ~110MB

### Dependencies

**Core Libraries:**
- PySide6 (Qt bindings)
- Flask (REST API server)
- Flask-CORS (cross-origin support)
- requests (HTTP client for webhooks)
- cryptography (Fernet encryption)
- bcrypt (password hashing)
- mss (screenshot capture)
- Pillow (image processing)

**Included in Compilation:**
- Python 3.11+ runtime
- Qt6 framework libraries
- All dependency modules
- **Game relay JSON databases**

## Deployment

### Installation Steps

1. Extract deployment package to target directory
2. Run `InstallScripts/RegisterStartup.bat` as administrator
3. Launch `CafeSentinel.exe` (auto-elevates if needed)
4. Complete first-run password setup wizard
5. Configure settings via Settings Dialog or Manager application
6. **Add relay JSON files to `data/relays/` directory (included in build)**

### First Run

**Setup Wizard:**
- Prompts for Admin Password (required for exit/settings access)
- Prompts for Privacy Password (required for screenshot toggle)
- Validates password strength and confirmation match
- Creates encrypted password vault (`cron.dll`)
- Application cannot proceed without completing setup
- Cancel exits with code 100 (watchdog stops)

**Initial Configuration:**
- Default `cscf.dll` created with placeholder values
- Must configure network targets before monitoring works
- Discord webhooks optional (monitoring works without)
- **Game monitoring disabled by default**

### Startup Registration

**Windows Startup:**
- Registry key: `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`
- Value: Path to `CafeSentinel.exe`
- Launches automatically on Windows login
- Runs with elevated privileges (prompts UAC if needed)

**Startup Flow:**
1. Windows boots, user logs in
2. Startup registry executes `CafeSentinel.exe`
3. Main app starts, checks for `SentinelService.exe`
4. If watchdog not running, launches it automatically
5. Both processes establish mutual monitoring
6. System tray icons appear (unless Stealth Mode enabled)

### Network Requirements

**Local Network Access:**
- Application must ping router/server/PCs on local subnet
- Requires Windows Firewall exception for ICMP (usually allowed by default)
- Admin privileges required for raw socket access

**Internet Access:**
- Optional for Discord notifications
- Optional for game server monitoring
- Application works offline (local monitoring only)
- API server accessible from local network (port 5000)

**Firewall Configuration:**
- Allow inbound TCP port 5000 (Flask API server)
- Allow outbound HTTPS (Discord webhooks)
- Allow outbound ICMP (game server pings)

## Troubleshooting

### Common Issues

**Application Won't Start:**
- Verify administrator privileges
- Check `cron.dll` exists (complete first-run setup)
- Review `info.log` for startup errors
- Ensure Python runtime not corrupted (reinstall)

**Network Monitoring Not Working:**
- Verify admin/elevated privileges (required for ICMP)
- Check target IPs are correct in configuration
- Test targets manually with `ping` command
- Verify Windows Firewall allows ICMP

**Game Server Monitoring Shows No Data:**
- Check `game_monitoring.enabled` is `true`
- Verify `active_game` matches supported game ID
- Confirm `selected_region` exists in relay JSON file
- Check `data/relays/{game}_relays.json` file exists
- Review logs for `[GAME]` category errors

**Discord Notifications Not Sending:**
- Verify `discord_settings.enabled` is `true`
- Test webhook URLs in browser or Postman
- Check webhook URL format is correct
- Verify internet connectivity
- Review logs for `[DISCORD]` category errors

**Screenshots Not Capturing:**
- Check `screenshot_settings.enabled` is `true`
- Verify monitor is powered on
- Disable privacy mode if enabled
- Check "Monitor off?" errors in logs

**API Not Accessible:**
- Verify Flask server started (check `[SYSTEM]` logs)
- Test `http://localhost:5000/api/status` locally
- Check Windows Firewall allows port 5000
- Verify Manager app uses correct IP address

**Configuration Changes Not Applying:**
- Allow 2 seconds for hot-reload to take effect
- Check `[CONFIG]` logs for validation errors
- Verify configuration syntax is valid JSON
- Test API endpoint returns success status

**Game Latency Icon Shows "?":**
- Wait for next monitoring cycle (2 seconds default)
- Check if game servers are reachable from your network
- Some regions may have no responsive relays
- Verify ISP doesn't block game traffic

### Log Analysis

**Critical Categories:**
- `[ERROR]`: Application failures, exceptions
- `[ALERT]`: Network outages started
- `[RECOVERY]`: Network restored
- `[WATCHDOG]`: Process lifecycle events
- `[GAME]`: Game server monitoring issues

**Performance Indicators:**
- "Slow Scan Loop" warnings indicate bottlenecks
- "jitter detected" shows network instability
- "Cleaned up X old log files" confirms retention working
- "Game Monitor: No IPs found" indicates configuration issue

### Debug Mode

No explicit debug mode implemented. Use log analysis:

1. Check `info.log` for today's events
2. Review `probes/` for historical patterns
3. Use API `/api/logs?lines=5000` for complete history
4. Filter by category for specific subsystem
5. Check timestamps to correlate events

## API Reference

### Authentication

Currently no authentication implemented. Relies on network isolation.

**Security Recommendations:**
- Bind Flask to `127.0.0.1` for localhost-only access
- Use firewall rules to restrict API access to trusted IPs
- Deploy behind reverse proxy with authentication
- Consider VPN access for remote management

### Endpoints Summary

| Endpoint | Method | Description | Parameters |
|----------|--------|-------------|------------|
| `/api/status` | GET | Health check | None |
| `/api/config` | GET | Retrieve config | None |
| `/api/config` | POST | Update config | JSON body |
| `/api/config/backups` | GET | List backups | None |
| `/api/logs` | GET | Current logs | `?lines=N` |
| `/api/logs/archive` | GET | Archive list | None |
| `/api/logs/archive/<file>` | GET | Get archive | None |
| `/api/logs/archive/<file>` | DELETE | Delete archive | None |

### Example Requests

**Get Current Configuration:**
```bash
GET http://192.168.1.200:5000/api/config

Response:
{
  "status": "success",
  "config": {
    "targets": {...},
    "game_monitoring": {...},
    ...
  }
}
```

**Update Configuration:**
```bash
POST http://192.168.1.200:5000/api/config
Content-Type: application/json

{
  "targets": {"router": "192.168.1.1", ...},
  "game_monitoring": {
    "enabled": true,
    "active_game": "dota2",
    "selected_region": "sgp",
    "sample_count": 3
  },
  ...
}

Response:
{
  "status": "success",
  "message": "Configuration updated and hot-reloaded"
}
```

**Get Recent Logs (Fast):**
```bash
GET http://192.168.1.200:5000/api/logs?lines=200

Response:
{
  "status": "success",
  "lines": 200,
  "source": "memory",
  "logs": [...]
}
```

**Get Complete Log History (Slower):**
```bash
GET http://192.168.1.200:5000/api/logs?lines=5000

Response:
{
  "status": "success",
  "lines": 3847,
  "source": "disk",
  "logs": [...]
}
```

**Delete Archived Log:**
```bash
DELETE http://192.168.1.200:5000/api/logs/archive/info-2025-12-01.log

Response:
{
  "status": "success",
  "message": "Archive deleted successfully"
}
```

## Performance Characteristics

### Resource Usage

**CPU:**
- Idle: ~1-2% (monitoring loop sleeping)
- Active scan: ~5-10% (concurrent ICMP pings)
- Screenshot capture: ~15-20% spike (image processing)
- **Game monitoring adds ~2% during scan**

**Memory:**
- Base: ~150MB (Qt framework + Python runtime)
- Peak: ~250MB (screenshot capture + image buffer)
- Log buffer: ~5MB (500 lines in memory)
- **Game relay cache: ~1MB per game**

**Disk I/O:**
- Logging: ~10KB per hour (active monitoring)
- Screenshots: ~200-500KB per capture (WebP compression)
- Config updates: ~5KB per save (encrypted JSON)

**Network:**
- ICMP pings: ~100 bytes per target per cycle
- Discord uploads: ~500KB per screenshot
- API requests: ~10KB per config update
- **Game server pings: ~100 bytes per relay per cycle**

### Monitoring Overhead

**Per-Cycle Operations (default 2 seconds):**
1. Ping 3 infrastructure targets: ~50-100ms
2. **Ping 3 game servers: ~50-100ms**
3. Ping 20 client PCs: ~100-200ms
4. Process results: ~10ms
5. Update GUI signals: ~5ms
6. Total: ~215-415ms per cycle

**Scalability:**
- PC range scan scales linearly with count
- Recommended maximum: 100 PCs
- **Game server sample count: 1-10 recommended**
- Larger ranges increase cycle time proportionally

### Optimization Strategies

- Concurrent scanning reduces wait time
- Memory buffer eliminates log file reads
- Hot-reload avoids restart overhead
- WebP compression reduces upload bandwidth
- **Game relay caching eliminates repeated JSON parsing**
- Screenshot quality/resize settings balance detail vs size

## Version History

### v2.2 (Current) - December 2025

**Game Server Monitoring:**
- Added GameServerLoader for multi-game relay IP management
- Support for Dota 2, CS2, VALORANT, Apex Legends
- Real-time latency, jitter, and packet loss calculation
- Dynamic game server tray icon with color-coded latency
- 18-25 regions per game, 150-300+ relay IPs
- Hot-reload support for game/region changes
- JSON-based relay databases in `data/relays/` directory

**Configuration Enhancements:**
- Added `game_monitoring` section with enable toggle
- Added `active_game`, `selected_region`, `sample_count` settings
- Auto-population of missing game monitoring defaults
- Added `game` tray visibility toggle to `system_settings`

**Logging Updates:**
- Added `[GAME]` log category for game monitoring events
- Game monitor startup logs show active game/region/sample count
- Error handling for invalid game configurations

**UI Improvements:**
- 5th system tray icon for game server latency
- Color-coded latency display (green/yellow/orange)
- Rich tooltip with latency, jitter, packet loss stats
- Disabled state shows "--" when monitoring off

### v2.1 - December 2025

**Enhanced Tray Icon Control:**
- Individual visibility toggles for each tray icon
- Validation prevents hiding all icons simultaneously
- Hot-reload applies visibility changes without restart
- Added `tray_visibility` dictionary to `system_settings`

**Log System Improvements:**
- Smart RAM/Disk API serving based on request size
- Memory buffer for fast log access (<500 lines)
- Disk fallback for complete history (>500 lines)
- Query parameter support: `?lines=N` (max 5000)

**Configuration Validation:**
- Enforces at least one tray icon visible
- Validates disk warning thresholds
- Rejects invalid tray visibility combinations
- Returns descriptive error messages

### v2.0 - December 2025

**Major Architecture Overhaul:**
- Encrypted configuration system with `cscf.dll`
- Hot-reload configuration without restart
- Flask REST API for remote management (port 5000)
- Enhanced logging with latency and jitter tracking

**Dual-Process System:**
- Watchdog service (`SentinelService.exe`)
- Exit code interpretation for smart restart logic
- Mutual monitoring with 5-second heartbeat
- Process lifecycle logging

**Advanced Monitoring:**
- Detailed latency measurements (milliseconds)
- Jitter calculation using deque history
- Incident duration filtering
- Jitter visibility below incident threshold

**Screenshot System:**
- WebP compression for smaller file sizes
- Asynchronous uploads via background threads
- Decoupled from Discord notification system
- Privacy mode toggle

**Stealth Mode:**
- Master tray icon visibility override
- Headless operation support
- Password-protected access to settings

### v1.0 - November 2025

**Initial Release:**
- Basic network monitoring (router, server, internet)
- PC occupancy tracking
- Discord webhook notifications
- System tray interface
- Screenshot capture (PNG format)
- Simple JSON configuration

***

## Conclusion

CafeSentinel provides comprehensive network monitoring and occupancy tracking for internet cafes with enterprise-grade features including encryption, hot-reload configuration, dual-process self-healing, and real-time game server latency monitoring. The game monitoring feature helps cafe owners ensure optimal gaming experience for customers by tracking connection quality to popular game servers across multiple regions.

**Key Strengths:**
- Secure encrypted configuration with machine-specific keys
- Zero-downtime configuration updates via hot-reload
- Self-healing architecture with automatic restart
- Real-time game server latency monitoring for major titles
- Professional logging with rotation and retention
- Flexible notification system via Discord webhooks
- Remote management via REST API

**Future Enhancement Opportunities:**
- Authentication system for API endpoints
- Telegram/Email notification integration
- Web dashboard for monitoring multiple locations
- Historical performance graphs and analytics
- Additional game support (League of Legends, Fortnite, etc.)
- Custom alert thresholds per game
- Automated ISP quality reports based on game latency