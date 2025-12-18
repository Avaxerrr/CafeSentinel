# Configuration Reference

## Configuration System

### File Structure

Configuration stored as encrypted file `cscf.dll` in application directory.

**Encryption Details:**
- Format: Fernet encrypted JSON string
- Key: Derived from machine-specific hardware fingerprint via SecurityManager
- Migration: Automatically converts legacy `config.json` to encrypted format
- Backup: Encrypted backups stored in `config_backups/` subdirectory

### Configuration Schema

```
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
```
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