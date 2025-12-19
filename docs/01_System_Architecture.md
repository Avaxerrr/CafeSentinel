# System Architecture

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
- Required for LibreHardwareMonitor kernel driver access (temps/VRAM)
- Self-elevates on startup if not running as admin
- Watchdog service also runs with elevated privileges
- API server inherits admin privileges from main process

## Build System

### Compilation with Nuitka

CafeSentinel is compiled to native machine code using Nuitka, providing performance benefits and source code protection.

**Build Command:**
```
python -m nuitka --standalone --onefile --enable-plugin=pyside6 --include-data-dir=assets=assets --windows-icon-from-ico=assets/icons/app.ico --lto=yes --output-dir=dist interface.py
```

**Key Flags:**
- `--standalone`: Bundles Python runtime and dependencies
- `--onefile`: Creates single executable (extracts to temp folder at runtime)
- `--enable-plugin=pyside6`: Automatically handles Qt dependencies
- `--lto=yes`: Link Time Optimization for smaller binary and faster execution
- `--windows-icon-from-ico`: Embeds application icon

### Dependencies

**Core Requirements:**
- `PySide6`: GUI framework
- `requests`: HTTP client for Discord
- `flask`, `flask-cors`: API server
- `cryptography`: Encryption services
- `mss`: Screenshot capture
- `psutil`: Process and system monitoring
- `wmi`: Hardware fingerprinting
- `pythonnet`: .NET interop for LibreHardwareMonitor (NEW)

**Hardware Monitoring (NEW):**
- `LibreHardwareMonitorLib.dll`: Kernel-level hardware access
- Located in `libs/LibreHardwareMonitor/` directory
- Provides CPU/GPU temps and accurate VRAM detection for >4GB GPUs
- Lazy-loaded (only initialized when telemetry requested with temps=1)