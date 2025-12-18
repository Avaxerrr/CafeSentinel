# Core Logic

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
- \"Slow Scan Loop\" warnings now indicate real performance issues (bugs, hung threads)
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

```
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
```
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

## Network Monitoring

### Ping Implementation

Custom raw socket implementation using `socket.SOCK_RAW` and `socket.IPPROTO_ICMP`.

**Advantages over subprocess ping:**
- Significantly faster (no process creation overhead)
- Lower CPU usage
- Fine-grained timeout control (e.g., 500ms)
- Direct access to sequence numbers and TTL
- No console window flicker

**Mechanism:**
1. Constructs ICMP ECHO_REQUEST packet with checksum
2. Sends packet to target IP
3. Waits for ECHO_REPLY using `select`
4. Calculates RTT (Round Trip Time)
5. Returns success/failure and latency

### Verification Logic

To prevent false alarms, incidents are not declared immediately upon a single failed ping.

**Verification Flow:**
1. **Primary Scan:** Ping target. If success, return UP.
2. **Failure Detection:** If ping fails, trigger verification.
3. **Verification Sleep:** Wait `retry_delay_seconds` (default 1.0s).
4. **Secondary Scan:** Ping target again.
5. **Alternative Target:** Optionally ping secondary target (e.g., 1.1.1.1) to distinguish local vs. ISP failure.
6. **Confirmation:** If secondary scan also fails, declare DOWN.

This logic runs inside the worker thread and blocks strictly for the duration of the retry, ensuring high confidence in reported failures.

#### Jitter Visibility Below Incident Threshold

Jitter detection now operates independently of the incident threshold to provide early warning of network instability even when connectivity is technically maintained.

- **Previous Behavior:** Jitter was only logged if it exceeded `min_incident_duration_seconds` (e.g., 10 seconds), meaning short spikes were ignored.
- **New Behavior:** Any jitter detected during a scan is evaluated. If the jitter duration is non-zero but below the incident threshold, it is logged as a specific event.

**Log Format:**
```
[NETWORK] Router jitter detected (4.2s) - Below threshold (10s).
```

**Benefits:**
- **Micro-stutter detection:** Reveals short lag spikes that affect gaming but don't drop the connection.
- **Diagnostics:** Helps identify pattern-based interference (e.g., microwave ovens, periodic load).
- **Transparency:** Proves the system is monitoring even when no "Incident" is declared.