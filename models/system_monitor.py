import psutil
import platform
import subprocess
import socket
import uuid
from datetime import datetime, timedelta

# Import AppLogger (if it causes IDE warnings, you can suppress them - the import is valid)
try:
    from models.applogger import AppLogger
except ImportError:
    # Fallback if running standalone
    class AppLogger:
        @staticmethod
        def log(msg, category="INFO"):
            print(f"[{category}] {msg}")


class SystemMonitor:
    """
    Maximum information extraction for Timer PC hardware profiling.
    Grabs everything psutil & wmic can provide.

    PHASE 1 ENHANCEMENTS:
    - Detailed network interface information
    - OS installation date and build number
    - Enhanced USB device parsing
    - Default gateway detection
    """

    static_info_cache = None

    # ========================================================================
    # STATIC HARDWARE INFORMATION (Cached)
    # ========================================================================

    @classmethod
    def get_hardware_info(cls):
        """
        Returns COMPLETE static hardware specs (ENHANCED for Phase 1).
        Cached after first run to avoid repeated expensive WMIC calls.
        """
        if cls.static_info_cache:
            return cls.static_info_cache

        info = {
            # === SYSTEM IDENTITY (Enhanced) ===
            "system": {
                "hostname": socket.gethostname(),
                "local_ip": cls.get_local_ip(),
                "mac_address": cls.get_mac_address(),
                "os": f"{platform.system()} {platform.release()} {platform.version()}",
                "os_build": cls.get_os_build_number(),  # NEW: Precise build (e.g., 19045)
                "os_install_date": cls.get_os_install_date(),  # NEW: When Windows was installed
                "architecture": platform.machine(),
                "python_version": platform.python_version()
            },

            # === PROCESSOR ===
            "cpu": {
                "model": cls.get_cpu_name(),
                "physical_cores": psutil.cpu_count(logical=False),
                "logical_cores": psutil.cpu_count(logical=True),
                "max_frequency_mhz": cls.get_cpu_max_freq(),
                "cache_size": cls.get_cpu_cache(),
            },

            # === MEMORY ===
            "ram": {
                "total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "slots": cls.get_ram_slots(),
                "speed_mhz": cls.get_ram_speed(),
            },

            # === GRAPHICS ===
            "gpu": {
                "models": cls.get_gpu_list(),
                "driver_version": cls.get_gpu_driver(),
                "vram_mb": cls.get_vram(),
            },

            # === DISPLAY ===
            "monitor": {
                "resolution": cls.get_monitor_resolution(),
                "refresh_rate_hz": cls.get_monitor_refresh(),
            },

            # === STORAGE ===
            "storage": {
                "disk_models": cls.get_disk_models(),
                "disk_details": cls.get_disk_details(),
            },

            # === MOTHERBOARD & BIOS ===
            "motherboard": {
                "manufacturer": cls.get_mobo_manufacturer(),
                "model": cls.get_mobo_model(),
                "serial": cls.get_mobo_serial(),
            },
            "bios": {
                "version": cls.get_bios_version(),
                "release_date": cls.get_bios_date(),
                "manufacturer": cls.get_bios_manufacturer(),
            },

            # === NETWORK (MASSIVELY ENHANCED) ===
            "network": {
                "interfaces": cls.get_detailed_network_interfaces(),  # NEW: Full interface details
                "default_gateway": cls.get_default_gateway(),  # NEW: Gateway IP
                # Keep legacy fields for backward compatibility
                "adapter_name": cls.get_network_adapter(),
                "connection_speed_mbps": cls.get_nic_speed(),
                "adapter_mac": cls.get_adapter_mac(),
            },

            # === AUDIO ===
            "audio": {
                "devices": cls.get_audio_devices(),
            },

            # === PERIPHERALS (Enhanced) ===
            "peripherals": {
                "usb_devices": cls.get_detailed_usb_devices(),  # NEW: Better USB parsing
            },

            "timestamp": datetime.now().isoformat()
        }

        # Cache the result
        cls.static_info_cache = info
        return info

    # ========================================================================
    # DYNAMIC TELEMETRY (Real-time)
    # ========================================================================

    @staticmethod
    def get_telemetry(include_cpu=True, include_ram=True, include_swap=True,
                      include_disk=False, include_network=True, include_temps=False,
                      include_processes=False, include_gpu=False):
        """
        Returns DYNAMIC real-time stats with granular control.

        Args:
            include_cpu (bool): CPU usage % and frequency
            include_ram (bool): RAM usage stats
            include_swap (bool): Swap/Pagefile usage
            include_disk (bool): Disk I/O (EXPENSIVE - only enable when needed)
            include_network (bool): Network throughput
            include_temps (bool): CPU/GPU temperatures (if available)
            include_processes (bool): Process count
            include_gpu (bool): GPU usage (MEDIUM COST - requires driver query)

        Returns:
            dict: Telemetry data based on requested fields
        """
        # Fix: Properly type the result dict to accept Any values
        from typing import Any, Dict
        result: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat()
        }

        try:
            # === CPU ===
            if include_cpu:
                cpu_percent = psutil.cpu_percent(interval=0.1)
                cpu_freq = psutil.cpu_freq()
                cpu_per_core = psutil.cpu_percent(interval=0.1, percpu=True)

                result["cpu"] = {
                    "usage_percent": cpu_percent,
                    "per_core_percent": cpu_per_core,
                    "current_freq_mhz": round(cpu_freq.current) if cpu_freq else 0,
                }

                # Add temperature to CPU section if requested
                if include_temps:
                    temps = SystemMonitor.get_temperatures()
                    result["cpu"]["temperature_c"] = temps.get("cpu", "N/A")

            # === RAM ===
            if include_ram:
                ram = psutil.virtual_memory()
                result["ram"] = {
                    "total_gb": round(ram.total / (1024 ** 3), 1),
                    "available_gb": round(ram.available / (1024 ** 3), 1),
                    "used_gb": round(ram.used / (1024 ** 3), 1),
                    "percent": ram.percent,
                }

            # === SWAP ===
            if include_swap:
                swap = psutil.swap_memory()
                result["swap"] = {
                    "total_gb": round(swap.total / (1024 ** 3), 1),
                    "used_gb": round(swap.used / (1024 ** 3), 1),
                    "percent": swap.percent,
                }

            # === DISK (EXPENSIVE - Scans all partitions) ===
            if include_disk:
                disks = []
                partitions = psutil.disk_partitions()
                for p in partitions:
                    if 'fixed' in p.opts:
                        try:
                            usage = psutil.disk_usage(p.mountpoint)
                            io = psutil.disk_io_counters(perdisk=False)
                            disks.append({
                                "drive": p.device.replace('\\', ''),
                                "mountpoint": p.mountpoint,
                                "filesystem": p.fstype,
                                "total_gb": round(usage.total / (1024 ** 3), 1),
                                "used_gb": round(usage.used / (1024 ** 3), 1),
                                "free_gb": round(usage.free / (1024 ** 3), 1),
                                "percent": usage.percent,
                                "read_mb": round(io.read_bytes / (1024 ** 2), 1) if io else 0,
                                "write_mb": round(io.write_bytes / (1024 ** 2), 1) if io else 0,
                            })
                        except (PermissionError, OSError):
                            continue
                result["disks"] = disks

            # === NETWORK ===
            if include_network:
                net_io = psutil.net_io_counters()
                result["network"] = {
                    "bytes_sent_mb": round(net_io.bytes_sent / (1024 ** 2), 1),
                    "bytes_recv_mb": round(net_io.bytes_recv / (1024 ** 2), 1),
                    "packets_sent": net_io.packets_sent,
                    "packets_recv": net_io.packets_recv,
                }

            # === UPTIME (Always included - ultra cheap) ===
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime_seconds = (datetime.now() - boot_time).total_seconds()
            result["uptime"] = {
                "seconds": int(uptime_seconds),
                "formatted": str(timedelta(seconds=int(uptime_seconds))),
                "boot_time": boot_time.isoformat(),
            }

            # === PROCESS COUNT ===
            if include_processes:
                result["processes"] = len(psutil.pids())

            # === GPU (MEDIUM COST - Requires driver interaction) ===
            # === GPU (MEDIUM COST - Requires driver interaction) ===
            if include_gpu:
                gpu_data = {
                    "usage_percent": "N/A",
                    "memory_used_mb": "N/A",
                    "memory_total_mb": "N/A",
                    "memory_percent": "N/A",
                    "temperature_c": "N/A",
                    "name": "Unknown",
                    "driver_version": "N/A"
                }

                # Try NVIDIA GPUs via py3nvml (Official NVIDIA library)
                try:
                    import py3nvml.py3nvml as nvml
                    nvml.nvmlInit()
                    handle = nvml.nvmlDeviceGetHandleByIndex(0)

                    # GPU Usage %
                    utilization = nvml.nvmlDeviceGetUtilizationRates(handle)
                    gpu_data["usage_percent"] = utilization.gpu

                    # VRAM Usage
                    mem_info = nvml.nvmlDeviceGetMemoryInfo(handle)
                    gpu_data["memory_used_mb"] = round(mem_info.used / (1024 ** 2), 1)
                    gpu_data["memory_total_mb"] = round(mem_info.total / (1024 ** 2), 1)
                    gpu_data["memory_percent"] = round((mem_info.used / mem_info.total) * 100, 1)

                    # Temperature
                    temp = nvml.nvmlDeviceGetTemperature(handle, nvml.NVML_TEMPERATURE_GPU)
                    gpu_data["temperature_c"] = temp

                    # GPU Name
                    name = nvml.nvmlDeviceGetName(handle)
                    gpu_data["name"] = name.decode('utf-8') if isinstance(name, bytes) else name

                    # Driver Version
                    driver = nvml.nvmlSystemGetDriverVersion()
                    gpu_data["driver_version"] = driver.decode('utf-8') if isinstance(driver, bytes) else driver

                    nvml.nvmlShutdown()

                except ImportError:
                    # py3nvml not installed
                    gpu_data["usage_percent"] = "py3nvml not installed"
                except Exception as e:
                    # Not NVIDIA or no GPU found
                    gpu_data["usage_percent"] = f"Detection failed: {str(e)[:50]}"

                result["gpu"] = gpu_data

            return result

        except Exception as e:
            AppLogger.log(f"Telemetry Error: {e}", category="ERROR")
            return {"error": str(e), "timestamp": datetime.now().isoformat()}

    # ========================================================================
    # PHASE 1: NEW ENHANCED METHODS
    # ========================================================================

    @staticmethod
    def get_detailed_network_interfaces():
        """
        Returns comprehensive network interface details.
        Includes: Interface name, status, speed, MAC, IPv4/IPv6 addresses.
        """
        try:
            interfaces = []
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()

            for nic_name, addresses in addrs.items():
                # Skip if interface is not in stats or is down
                if nic_name not in stats:
                    continue

                nic_stats = stats[nic_name]

                nic_data = {
                    "name": nic_name,
                    "status": "Up" if nic_stats.isup else "Down",
                    "speed_mbps": nic_stats.speed,  # Link speed in Mbps
                    "mtu": nic_stats.mtu,
                    "mac_address": "",
                    "ipv4_addresses": [],
                    "ipv6_addresses": []
                }

                # Parse all addresses for this interface
                for addr in addresses:
                    if addr.family == psutil.AF_LINK:  # MAC address
                        nic_data["mac_address"] = addr.address
                    elif addr.family == socket.AF_INET:  # IPv4
                        nic_data["ipv4_addresses"].append({
                            "ip": addr.address,
                            "netmask": addr.netmask,
                            "broadcast": addr.broadcast if addr.broadcast else "N/A"
                        })
                    elif addr.family == socket.AF_INET6:  # IPv6
                        nic_data["ipv6_addresses"].append({
                            "ip": addr.address,
                            "netmask": addr.netmask
                        })

                # Only include interfaces that are UP and have at least one IP
                if nic_stats.isup and (nic_data["ipv4_addresses"] or nic_data["ipv6_addresses"]):
                    interfaces.append(nic_data)

            return interfaces
        except Exception as e:
            AppLogger.log(f"Failed to get network interfaces: {e}", category="ERROR")
            return []

    @staticmethod
    def get_network_diagnostics():
        """
        Advanced network diagnostics - semi-static configuration data.
        Extracts DNS servers, DHCP status, and other connection details.

        This is separate from get_detailed_network_interfaces() because:
        - It uses heavier commands (ipconfig /all, netsh)
        - Data changes less frequently (only when DHCP renews or settings change)
        - Should be called on-demand, not in real-time telemetry

        Returns:
            dict: Comprehensive network diagnostics
        """
        diagnostics = {
            "dns_servers": [],
            "dhcp_enabled": "Unknown",
            "dhcp_server": "N/A",
            "dns_suffix": "N/A",
            "wins_servers": [],
            "connection_type": "Unknown",
            "public_ip": "N/A",
            "timestamp": datetime.now().isoformat()
        }

        try:
            # === Method 1: Parse ipconfig /all (Most reliable on Windows) ===
            result = subprocess.check_output(
                "ipconfig /all",
                shell=True,
                stderr=subprocess.DEVNULL
            ).decode(errors='ignore')

            current_adapter = None
            adapter_is_active = False

            for line in result.split('\n'):
                line_stripped = line.strip()

                # Detect active adapter (Ethernet or WiFi)
                if "Ethernet adapter" in line or "Wireless LAN adapter" in line:
                    current_adapter = line.split(':')[0].strip()
                    adapter_is_active = False

                    # Determine connection type
                    if "Ethernet adapter" in line and "Bluetooth" not in line:
                        diagnostics["connection_type"] = "Ethernet"
                    elif "Wireless LAN adapter" in line or "Wi-Fi" in line:
                        diagnostics["connection_type"] = "WiFi"

                # Check if adapter has an IPv4 address (is active)
                if "IPv4 Address" in line and current_adapter:
                    adapter_is_active = True

                # Only parse data from active adapters
                if adapter_is_active:
                    # DNS Servers
                    if "DNS Servers" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            dns = parts[1].strip()
                            if dns and dns != "":
                                diagnostics["dns_servers"].append(dns)
                    elif line_stripped and diagnostics["dns_servers"] and line_stripped[0].isdigit():
                        # Continuation of DNS servers list (multi-line)
                        diagnostics["dns_servers"].append(line_stripped)

                    # DHCP Status
                    if "DHCP Enabled" in line:
                        if "Yes" in line:
                            diagnostics["dhcp_enabled"] = True
                        elif "No" in line:
                            diagnostics["dhcp_enabled"] = False

                    # DHCP Server
                    if "DHCP Server" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            dhcp = parts[1].strip()
                            if dhcp and dhcp != "":
                                diagnostics["dhcp_server"] = dhcp

                    # DNS Suffix
                    if "DNS Suffix" in line or "Connection-specific DNS Suffix" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            suffix = parts[1].strip()
                            if suffix and suffix != "":
                                diagnostics["dns_suffix"] = suffix

                    # WINS Servers (rare, but some corporate networks use them)
                    if "WINS Servers" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            wins = parts[1].strip()
                            if wins and wins != "":
                                diagnostics["wins_servers"].append(wins)

            # === Method 2: Get Public IP (Optional - requires internet) ===
            try:
                # Use a lightweight service to get public IP
                import requests
                response = requests.get('https://api.ipify.org?format=text', timeout=3)
                if response.status_code == 200:
                    diagnostics["public_ip"] = response.text.strip()
            except:
                # If internet is down or request fails, leave as N/A
                diagnostics["public_ip"] = "Unable to detect (no internet?)"

            return diagnostics

        except Exception as e:
            AppLogger.log(f"Network diagnostics error: {e}", category="ERROR")
            return {
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    @staticmethod
    def get_os_install_date():
        """
        Gets Windows installation date using WMIC.
        """
        try:
            lines = SystemMonitor.run_wmic("wmic os get InstallDate")
            if lines and len(lines[0]) >= 8:
                # Format: 20230520093045.000000-360 -> Extract first 8 chars (YYYYMMDD)
                date_str = lines[0][:8]
                # Convert to readable format: YYYY-MM-DD
                return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
            return "Unknown"
        except:
            return "Unknown"

    @staticmethod
    def get_os_build_number():
        """
        Gets precise Windows build number (e.g., 19045 for Win10 21H2).
        """
        try:
            lines = SystemMonitor.run_wmic("wmic os get BuildNumber")
            return lines[0] if lines else platform.win32_ver()[1]
        except:
            return platform.win32_ver()[1] if platform.system() == "Windows" else "N/A"

    @staticmethod
    def get_detailed_usb_devices():
        """
        Enhanced USB device listing with better parsing.
        Returns human-readable device names.
        """
        try:
            # Fixed: Proper escaping for WMIC command
            cmd = r'wmic path Win32_PnPEntity where "DeviceID like ''%USB%''" get Name'
            lines = SystemMonitor.run_wmic(cmd)
            devices = []
            for line in lines:
                line = line.strip()
                # Filter out generic/system devices
                if line and "USB" in line and "Composite" not in line and "Hub" not in line:
                    devices.append(line)
            return devices[:20] if devices else ["No USB devices detected"]  # Limit to 20 for sanity
        except:
            return ["USB scan failed"]

    @staticmethod
    def get_default_gateway():
        """
        Gets the default gateway IP address.
        """
        # Try using netifaces if available
        try:
            import netifaces
            gws = netifaces.gateways()
            default_gw = gws.get('default', {}).get(netifaces.AF_INET)
            if default_gw:
                return default_gw[0]  # Return the IP
        except:
            pass

        # Fallback: Try using ipconfig on Windows
        try:
            result = subprocess.check_output("ipconfig", shell=True, stderr=subprocess.DEVNULL).decode(errors='ignore')
            for line in result.split('\n'):
                if "Default Gateway" in line or "Puerta de enlace" in line:
                    parts = line.split(':')
                    if len(parts) > 1:
                        gateway = parts[1].strip()
                        if gateway and gateway != "":
                            return gateway
        except:
            pass

        return "N/A"

    # ========================================================================
    # WMIC HELPER
    # ========================================================================

    @staticmethod
    def run_wmic(command):
        try:
            output = subprocess.check_output(
                command,
                shell=True,
                stderr=subprocess.DEVNULL
            ).decode(errors='ignore').strip()
            lines = [line.strip() for line in output.split('\n') if line.strip()]
            return lines[1:] if len(lines) > 1 else []
        except:
            return []

    # ========================================================================
    # CPU INFO
    # ========================================================================

    @staticmethod
    def get_cpu_name():
        lines = SystemMonitor.run_wmic("wmic cpu get name")
        return lines[0] if lines else platform.processor()

    @staticmethod
    def get_cpu_max_freq():
        lines = SystemMonitor.run_wmic("wmic cpu get MaxClockSpeed")
        return int(lines[0]) if lines and lines[0].isdigit() else 0

    @staticmethod
    def get_cpu_cache():
        lines = SystemMonitor.run_wmic("wmic cpu get L3CacheSize")
        if lines and lines[0].isdigit():
            return f"{int(lines[0]) / 1024} MB"
        return "Unknown"

    # ========================================================================
    # RAM INFO
    # ========================================================================

    @staticmethod
    def get_ram_slots():
        lines = SystemMonitor.run_wmic("wmic memorychip get Capacity,Speed")
        return lines if lines else ["Unknown"]

    @staticmethod
    def get_ram_speed():
        lines = SystemMonitor.run_wmic("wmic memorychip get Speed")
        return f"{lines[0]} MHz" if lines else "Unknown"

    # ========================================================================
    # GPU INFO
    # ========================================================================

    @staticmethod
    def get_gpu_list():
        lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get name")
        return lines if lines else ["Unknown GPU"]

    @staticmethod
    def get_gpu_driver():
        lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get DriverVersion")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_vram():
        lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get AdapterRAM")
        if lines and lines[0].isdigit():
            return round(int(lines[0]) / (1024 ** 2))
        return 0

    # ========================================================================
    # MONITOR INFO
    # ========================================================================

    @staticmethod
    def get_monitor_resolution():
        try:
            w = SystemMonitor.run_wmic("wmic path Win32_VideoController get CurrentHorizontalResolution")
            h = SystemMonitor.run_wmic("wmic path Win32_VideoController get CurrentVerticalResolution")
            return f"{w[0]}x{h[0]}" if w and h else "Unknown"
        except:
            return "Unknown"

    @staticmethod
    def get_monitor_refresh():
        lines = SystemMonitor.run_wmic("wmic path Win32_VideoController get CurrentRefreshRate")
        return int(lines[0]) if lines and lines[0].isdigit() else 0

    # ========================================================================
    # STORAGE INFO
    # ========================================================================

    @staticmethod
    def get_disk_models():
        lines = SystemMonitor.run_wmic("wmic diskdrive get model")
        return lines if lines else ["Unknown"]

    @staticmethod
    def get_disk_details():
        lines = SystemMonitor.run_wmic("wmic diskdrive get Model,Size,InterfaceType")
        details = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                details.append(" ".join(parts))
        return details if details else ["Unknown"]

    # ========================================================================
    # MOTHERBOARD INFO
    # ========================================================================

    @staticmethod
    def get_mobo_manufacturer():
        lines = SystemMonitor.run_wmic("wmic baseboard get manufacturer")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_mobo_model():
        lines = SystemMonitor.run_wmic("wmic baseboard get product")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_mobo_serial():
        lines = SystemMonitor.run_wmic("wmic baseboard get serialnumber")
        return lines[0] if lines else "Unknown"

    # ========================================================================
    # BIOS INFO
    # ========================================================================

    @staticmethod
    def get_bios_version():
        lines = SystemMonitor.run_wmic("wmic bios get smbiosbiosversion")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_bios_date():
        lines = SystemMonitor.run_wmic("wmic bios get releasedate")
        return lines[0][:8] if lines else "Unknown"

    @staticmethod
    def get_bios_manufacturer():
        lines = SystemMonitor.run_wmic("wmic bios get manufacturer")
        return lines[0] if lines else "Unknown"

    # ========================================================================
    # NETWORK INFO (Legacy methods - kept for compatibility)
    # ========================================================================

    @staticmethod
    def get_network_adapter():
        lines = SystemMonitor.run_wmic('wmic nic where "NetEnabled=TRUE and PhysicalAdapter=TRUE" get Name')
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_nic_speed():
        lines = SystemMonitor.run_wmic('wmic nic where "NetEnabled=TRUE and PhysicalAdapter=TRUE" get Speed')
        if lines and lines[0].isdigit():
            return round(int(lines[0]) / 1000000)
        return 0

    @staticmethod
    def get_adapter_mac():
        lines = SystemMonitor.run_wmic('wmic nic where "NetEnabled=TRUE and PhysicalAdapter=TRUE" get MACAddress')
        return lines[0] if lines else "00:00:00:00:00:00"

    # ========================================================================
    # AUDIO INFO
    # ========================================================================

    @staticmethod
    def get_audio_devices():
        lines = SystemMonitor.run_wmic("wmic sounddev get name")
        return lines if lines else ["Unknown Audio"]

    # ========================================================================
    # TEMPERATURE (LIMITED ON WINDOWS)
    # ========================================================================

    @staticmethod
    def get_temperatures():
        """
        Get CPU and GPU temperatures using embedded LibreHardwareMonitor DLLs.

        Uses hybrid approach:
        - NVIDIA GPUs: py3nvml (official NVIDIA library - fastest)
        - CPU + AMD GPUs: pythonnet + PyLibreHardwareMonitorLib DLLs

        Returns:
            dict: {"cpu": temp_or_NA, "gpu": temp_or_NA, "gpu_name": "...", "method": "..."}
        """
        result = {
            "cpu": "N/A",
            "gpu": "N/A",
            "gpu_name": "Unknown",
            "method": "None"
        }

        # === METHOD 1: NVIDIA Official Library (Best for NVIDIA GPUs) ===
        try:
            import py3nvml.py3nvml as nvml
            nvml.nvmlInit()
            handle = nvml.nvmlDeviceGetHandleByIndex(0)

            # Get GPU temperature
            gpu_temp = nvml.nvmlDeviceGetTemperature(handle, nvml.NVML_TEMPERATURE_GPU)
            result["gpu"] = round(gpu_temp, 1)

            # Get GPU name
            gpu_name = nvml.nvmlDeviceGetName(handle)
            result["gpu_name"] = gpu_name.decode('utf-8') if isinstance(gpu_name, bytes) else gpu_name

            result["method"] = "NVML (Official NVIDIA)"
            nvml.nvmlShutdown()
        except ImportError:
            pass
        except Exception:
            pass

        # === METHOD 2: pythonnet + LibreHardwareMonitor DLLs (CPU + AMD fallback) ===
        try:
            import clr
            from PyLibreHardwareMonitorLib import dll

            # Add reference to the latest LibreHardwareMonitor DLL
            clr.AddReference(dll['latest'])

            # Import .NET namespaces
            from LibreHardwareMonitor.Hardware import Computer, SensorType

            # Initialize hardware monitor
            computer = Computer()
            computer.IsCpuEnabled = True
            computer.IsGpuEnabled = True
            computer.Open()

            # Scan all hardware
            for hardware in computer.Hardware:
                hardware.Update()

                # CPU Temperature
                if "CPU" in str(hardware.HardwareType):
                    for sensor in hardware.Sensors:
                        if sensor.SensorType == SensorType.Temperature:
                            if sensor.Value is not None and sensor.Value > 0:
                                # Use first valid CPU temp sensor (usually Package temp)
                                if result["cpu"] == "N/A":
                                    result["cpu"] = round(float(sensor.Value), 1)
                                    if result["method"] == "None":
                                        result["method"] = "LibreHardwareMonitor"
                                    elif result["method"] == "NVML (Official NVIDIA)":
                                        result["method"] = "Hybrid (NVML + LHM)"

                # GPU Temperature (only if NVML failed - AMD case)
                if result["gpu"] == "N/A" and "GPU" in str(hardware.HardwareType):
                    for sensor in hardware.Sensors:
                        if sensor.SensorType == SensorType.Temperature:
                            if sensor.Value is not None and sensor.Value > 0:
                                result["gpu"] = round(float(sensor.Value), 1)
                                result["gpu_name"] = str(hardware.Name)
                                result["method"] = "LibreHardwareMonitor"

            # Cleanup
            computer.Close()

        except ImportError as e:
            AppLogger.log(f"pythonnet not installed: {e}", category="DEBUG")
        except Exception as e:
            AppLogger.log(f"LibreHardwareMonitor DLL error: {e}", category="DEBUG")

        return result

    # ========================================================================
    # MAC & IP
    # ========================================================================

    @staticmethod
    def get_mac_address():
        try:
            mac = ':'.join(('%012x' % uuid.getnode())[ele:ele + 2] for ele in range(0, 12, 2))
            return mac.upper()
        except:
            return "00:00:00:00:00:00"

    @staticmethod
    def get_local_ip():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
