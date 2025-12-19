# Operations Manual

## Deployment

### Installation Steps

1. **Prerequisites:**
   - Windows 10/11 (64-bit)
   - Administrator privileges (for ICMP sockets)
   - .NET Framework 4.8 (standard on modern Windows)

2. **File Placement:**
   - Copy `CafeSentinel.exe` and `SentinelService.exe` to installation folder (e.g., `C:\Program Files\CafeSentinel\`)
   - Ensure `assets/` folder is present
   - Ensure `data/relays/` folder is present for game monitoring

3. **Initial Launch:**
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

## Temperature Monitoring Requirements (NEW)

CafeSentinel uses a **hybrid engine** to read hardware temperatures safely on Windows:

1.  **NVIDIA GPUs:** Uses the official `py3nvml` library (Driver-level access). Zero configuration required.
2.  **AMD GPUs & CPU:** Uses `LibreHardwareMonitor` (embedded DLLs).
    *   **Note:** This runs entirely within the `CafeSentinel.exe` process. No separate background service is required.

**Troubleshooting Temperatures:**
*   If CPU/GPU shows "N/A", ensure the latest `PyLibreHardwareMonitorLib` is installed in your Python environment.
*   GPU usage requires an active driver (Standard NVIDIA/AMD drivers).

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

### Log Analysis

Use the log files in `probes/` to diagnose issues.

- Look for `[ERROR]` tags for crashes.
- Look for `[WATCHDOG]` tags to see if the app is restarting frequently.
- Look for `[NETWORK]` tags to analyze jitter patterns.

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

### Optimization Strategies

- **LTO (Link Time Optimization):** Enabled in Nuitka build for 20% faster startup.
- **WebP Compression:** Reduces screenshot size by 90% vs PNG, saving disk space and upload bandwidth.
- **Thread Pooling:** Screenshot uploads use dedicated threads to avoid blocking the monitoring loop.
- **Smart Sleep:** Monitoring loop dynamically adjusts sleep time to maintain precise intervals.