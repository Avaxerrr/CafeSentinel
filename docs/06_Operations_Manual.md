# Operations Manual

## Deployment

### Installation Steps

1. **Prerequisites:**
   - Windows 10/11 (64-bit)
   - Administrator privileges (for ICMP sockets and hardware monitoring)
   - .NET Framework 4.8 (standard on modern Windows)
   - Python 3.9+ (if running from source)

2. **Python Dependencies (Source Mode):**
   ```
   pip install PySide6 requests flask flask-cors cryptography mss psutil wmi pythonnet
   ```

3. **File Placement:**
   - Copy `CafeSentinel.exe` and `SentinelService.exe` to installation folder (e.g., `C:\Program Files\CafeSentinel\`)
   - Ensure `assets/` folder is present
   - Ensure `data/relays/` folder is present for game monitoring
   - Ensure `libs/LibreHardwareMonitor/` folder with DLLs is present

4. **Initial Launch:**
   - Right-click `CafeSentinel.exe` -> "Run as Administrator"
   - Complete the First Run Setup Wizard to create passwords

### First Run

On the very first launch, the application will detect the absence of `cron.dll` (password vault) and trigger the **Setup Wizard**.

**Steps:**
1. **Welcome Screen:** Introduction to the security system.
2. **Admin Password:** Set the password for exiting the app and changing settings.
3. **Privacy Password:** Set the password for toggling screenshot features.
4. **Completion:** Vault is created, and the main application launches.

**Note:** If you lose these passwords, you must delete `cron.dll` and `cscf.dll` to reset the application, which will also wipe your configuration.

### Startup Registration

The application automatically registers itself to run on Windows startup.

- **Registry Key:** `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
- **Value Name:** `CafeSentinel`
- **Value Data:** Path to executable with `--hidden` flag

To disable auto-startup, use the Task Manager "Startup" tab or the in-app Settings dialog (System tab).

### Network Requirements

Ensure your firewall allows the following:

- **Inbound:**
  - TCP Port 5000 (Allow connection from Management PC)
  - ICMP Echo Reply (Ping responses)

- **Outbound:**
  - TCP Port 443 (Discord Webhooks: `discord.com`)
  - ICMP Echo Request (Ping targets: 8.8.8.8, Gateway, Game Relays)
  - TCP Port 5000 (Localhost loopback)

## Hardware Monitoring System (NEW)

CafeSentinel uses a **Hybrid+ architecture** for hardware monitoring:

**Architecture:**
- **Static Info:** WMIC (CPU model, RAM, GPU model, BIOS) - Fast, cached
- **VRAM Detection:** LibreHardwareMonitor primary, WMIC fallback
- **Dynamic Temps:** LibreHardwareMonitor (CPU/GPU temperatures)
- **System Stats:** psutil (CPU usage, RAM usage, network I/O)

**Key Features:**
- Fixes WMIC 32-bit overflow bug (previously limited VRAM to 4GB)
- Lazy initialization (driver only loaded when needed)
- Automatic cleanup on shutdown
- Supports AMD Ryzen, Intel, NVIDIA, and AMD GPUs

**Requirements:**
- Admin privileges (kernel driver access)
- pythonnet library installed
- LibreHardwareMonitorLib.dll in `libs/` folder

## Troubleshooting

### Common Issues

**1. "Router DOWN" False Alarms**
- **Cause:** Router ignoring ICMP packets (flood protection).
- **Fix:** Increase `interval_seconds` to 3 or 4 in Settings > Monitoring.

**2. Screenshots Black/Empty**
- **Cause:** Hardware acceleration in browser/game or "Monitor Off".
- **Fix:** Ensure monitor is on. Some DRM content (Netflix) blocks capture.

**3. "Socket Permission Denied"**
- **Cause:** Application not running as Admin.
- **Fix:** Restart with "Run as Administrator".

**4. System Tray Icon Missing**
- **Cause:** Stealth Mode active (`env_state: true`).
- **Fix:** Use API to toggle `env_state` to false, or delete `cscf.dll` to reset config.

**5. Game Latency shows "?" or Gray Icon**
- **Cause:** Game monitoring disabled or region blocked.
- **Fix:** Check `game_monitoring.enabled` in config. Verify firewall allows outbound ICMP to relay IPs.

**6. GPU VRAM shows 4095 MB (Wrong Value)**
- **Cause:** WMIC 32-bit overflow, LibreHardwareMonitor not initialized.
- **Fix:** Request telemetry with `?temps=1` to initialize LHM, then clear cache via `POST /api/system/clearcache`.

**7. CPU/GPU Temperature shows "N/A"**
- **Cause:** LibreHardwareMonitor not installed or driver failed to load.
- **Fix:** Ensure `pythonnet` is installed and `libs/LibreHardwareMonitor/` exists. Check logs for `[ERROR]` messages.

### Log Analysis

Use the log files in `probes/` to diagnose issues.

- Look for `[ERROR]` tags for crashes.
- Look for `[WATCHDOG]` tags to see if the app is restarting frequently.
- Look for `[NETWORK]` tags to analyze jitter patterns.
- Look for `[INFO]` tags for hardware monitoring initialization status.

### Debug Mode

To run with verbose console output (instead of background mode):
```
CafeSentinel.exe --debug
```
This will open a console window showing real-time print statements alongside the GUI.

## Performance Characteristics

### Resource Usage

CafeSentinel is designed for minimal footprint:

- **CPU:** < 0.5% on modern i5/i7 (idle), ~1-2% during screenshot compression.
- **RAM:** ~40-60 MB (Working Set).
- **Disk I/O:** Negligible (logs buffered), spikes during screenshot save.
- **Network:** < 1 KB/s (Ping traffic).

### Monitoring Overhead

**Ping Cost:**
- Each ping is approx 64 bytes.
- 3 targets every 2 seconds = ~100 bytes/sec.
- Totally negligible even on DSL lines.

**Game Monitoring Cost:**
- 3-5 extra pings per cycle.
- Minimal impact on bandwidth.

**Hardware Monitoring Cost:**
- LibreHardwareMonitor driver loaded once, kept in memory.
- Temperature reads: <1ms per sensor.
- No background processes required.

### Optimization Strategies

- **LTO (Link Time Optimization):** Enabled in Nuitka build for 20% faster startup.
- **WebP Compression:** Reduces screenshot size by 90% vs PNG, saving disk space and upload bandwidth.
- **Thread Pooling:** Screenshot uploads use dedicated threads to avoid blocking the monitoring loop.
- **Smart Sleep:** Monitoring loop dynamically adjusts sleep time to maintain precise intervals.
- **Lazy Loading:** LibreHardwareMonitor only initialized when temperature telemetry requested.