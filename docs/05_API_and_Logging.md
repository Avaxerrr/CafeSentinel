# API and Logging

## API Reference

### Authentication
Currently, the API relies on network isolation. It does not implement token-based authentication.
**Note:** Ensure port 5000 is only accessible from the trusted management VLAN.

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

### System & Telemetry Endpoints (NEW)

| Endpoint | Method | Description | Parameters |
|----------|--------|-------------|------------|
| `/api/system/info` | GET | Static hardware specs (CPU, RAM, GPU, VRAM, BIOS, network interfaces) | None |
| `/api/system/clearcache` | POST | Clear hardware info cache (rebuild on next request) | None |
| `/api/system/telemetry` | GET | Real-time dynamic stats (CPU%, temps, GPU usage, RAM%) | `?cpu=1&ram=1&swap=1&disk=1&network=1&temps=1&processes=1&gpu=1` (all optional, default: cpu/ram/network) |
| `/api/system/network-diagnostics` | GET | Advanced network info (DNS servers, DHCP, public IP, connection type) | None |

**Telemetry Query Parameters:**
- `cpu=1`: Include CPU usage and frequency
- `ram=1`: Include RAM usage (default ON)
- `swap=1`: Include swap/pagefile usage (default ON)
- `disk=1`: Include disk I/O stats (expensive, default OFF)
- `network=1`: Include network throughput (default ON)
- `temps=1`: Include CPU/GPU temperatures via LibreHardwareMonitor (default OFF)
- `processes=1`: Include process count (default OFF)
- `gpu=1`: Include GPU temp + usage (default OFF)

**Telemetry Example Response:**
```
{
  "status": "success",
  "telemetry": {
    "cpu": { 
      "usage_percent": 12.5, 
      "temperature_c": 58.5,
      "current_freq_mhz": 3600
    },
    "gpu": { 
      "name": "NVIDIA GeForce RTX 3070", 
      "usage_percent": 45, 
      "temperature_c": 65.0,
      "method": "LibreHardwareMonitor"
    },
    "ram": { 
      "percent": 34.2, 
      "used_gb": 5.4,
      "total_gb": 16.0
    },
    "uptime": {
      "seconds": 3600,
      "formatted": "1:00:00"
    }
  }
}
```

**Hardware Info Example Response:**
```
{
  "status": "success",
  "info": {
    "cpu": { "model": "AMD Ryzen 7 5800H", "cores": 8 },
    "gpu": { 
      "models": ["NVIDIA GeForce RTX 3070"], 
      "vram_mb": 8192,
      "driver_version": "31.0.15.4601"
    },
    "ram": { "total_gb": 16.0, "speed_mhz": "3200 MHz" }
  }
}
```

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

### Example Requests

**Get Status:**
```
GET /api/status
```
```
{
  "status": "running",
  "version": "2.2.0",
  "uptime_seconds": 3600,
  "timestamp": "2025-12-11T14:30:00"
}
```

**Update Config:**
```
POST /api/config
Content-Type: application/json

{
  "targets": { ... },
  "game_monitoring": {
    "enabled": true,
    "active_game": "valorant",
    "selected_region": "sgp",
    "sample_count": 5
  },
  ...
}
```

**Get Telemetry with Temps:**
```
GET /api/system/telemetry?temps=1&gpu=1
```

**Get Logs (Live Tail):**
```
GET /api/logs?lines=100
```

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
| `GAME` | Game server monitoring, relay IP loading, latency measurements |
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
| `INFO` | Hardware monitoring initialization, cache operations |
| `DEBUG` | LibreHardwareMonitor sensor scanning (verbose) |

**Example Log Lines:**
```
[2025-12-10 14:30:15] [SYSTEM] Kernel thread attached (Singleton Mode)
[2025-12-10 14:30:15] [SYSTEM] Settings Loaded: Interval=2s, Targets=100 PCs
[2025-12-10 14:30:16] [CONFIG] Updated successfully
[2025-12-10 14:30:16] [GAME] Game Monitor: DOTA2 | sgp | Pinging 3 servers
[2025-12-10 14:30:16] [INFO] Pre-initializing LHM for accurate hardware info
[2025-12-10 14:30:17] [INFO] LibreHardwareMonitor initialized successfully
[2025-12-10 14:30:45] [ALERT] Router DOWN | Timer Started
[2025-12-10 14:30:50] [NETWORK] Router jitter detected (4.2s) - Below threshold (10s).
[2025-12-10 14:31:12] [RECOVERY] Router Restored | Duration: 0:00:27
[2025-12-10 14:32:00] [TASK] Capturing Routine Screenshot (60m)
[2025-12-10 14:32:01] [ERROR] Screenshot Capture Failed: No image data returned (Monitor off?)
[2025-12-10 14:35:10] [WARNING] Game Monitor: No IPs found for cs2/invalid_region
[2025-12-10 14:35:11] [WARNING] WMIC reported 4095 MB (likely 32-bit overflow). Request temps=1 to initialize LHM.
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
```
{
  "status": "success",
  "lines": 2000,
  "source": "disk",
  "logs": ["[2025-12-09 00:00:15] [SYSTEM] ...", "..."]
}
```

**Fallback Behavior:**
- If disk read fails, falls back to memory buffer automatically
- If file rotation occurs during read, gracefully handles error