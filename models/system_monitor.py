import psutil
import platform
import subprocess
import socket
import uuid
import os
from datetime import datetime, timedelta

# Import AppLogger
try:
    from models.app_logger import AppLogger
except ImportError:
    # Fallback if running standalone
    class AppLogger:
        @staticmethod
        def log(msg, category="INFO"):
            print(f"[{category}] {msg}")


class SystemMonitor:
    """
    Hybrid hardware monitoring system for Timer PC profiling.

    Architecture:
    - Static info (CPU/GPU/RAM/Mobo/BIOS): WMIC (cached)
    - Dynamic telemetry (usage/temps): psutil + LibreHardwareMonitor
    - GPU VRAM: LibreHardwareMonitor (fixes WMIC 4GB limit)
    """

    static_info_cache = None
    _hardware_monitor = None  # Persistent LHM Computer object
    _lhm_initialized = False
    _lhm_error = None

    # ========================================================================
    # STATIC HARDWARE INFORMATION (Cached)
    # ========================================================================

    @classmethod
    def get_hardware_info(cls):
        """Returns complete hardware specs. Cached after first run."""
        if cls.static_info_cache:
            return cls.static_info_cache

        # Pre-initialize LHM for accurate VRAM detection
        if not cls._lhm_initialized:
            AppLogger.log("Pre-initializing LHM for accurate hardware info", category="INFO")
            cls._initialize_hardware_monitor()

        info = {
            "system": {
                "hostname": socket.gethostname(),
                "local_ip": cls.get_local_ip(),
                "mac_address": cls.get_mac_address(),
                "os": f"{platform.system()} {platform.release()} {platform.version()}",
                "os_build": cls.get_os_build_number(),
                "os_install_date": cls.get_os_install_date(),
                "architecture": platform.machine(),
                "python_version": platform.python_version()
            },
            "cpu": {
                "model": cls.get_cpu_name(),
                "physical_cores": psutil.cpu_count(logical=False),
                "logical_cores": psutil.cpu_count(logical=True),
                "max_frequency_mhz": cls.get_cpu_max_freq(),
                "cache_size": cls.get_cpu_cache(),
            },
            "ram": {
                "total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "slots": cls.get_ram_slots(),
                "speed_mhz": cls.get_ram_speed(),
            },
            "gpu": {
                "models": cls.get_gpu_list(),
                "driver_version": cls.get_gpu_driver(),
                "vram_mb": cls.get_vram(),
            },
            "monitor": {
                "resolution": cls.get_monitor_resolution(),
                "refresh_rate_hz": cls.get_monitor_refresh(),
            },
            "storage": {
                "disk_models": cls.get_disk_models(),
                "disk_details": cls.get_disk_details(),
            },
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
            "network": {
                "interfaces": cls.get_detailed_network_interfaces(),
                "default_gateway": cls.get_default_gateway(),
                "adapter_name": cls.get_network_adapter(),
                "connection_speed_mbps": cls.get_nic_speed(),
                "adapter_mac": cls.get_adapter_mac(),
            },
            "audio": {
                "devices": cls.get_audio_devices(),
            },
            "peripherals": {
                "usb_devices": cls.get_detailed_usb_devices(),
            },
            "timestamp": datetime.now().isoformat()
        }

        cls.static_info_cache = info
        return info

    # ========================================================================
    # DYNAMIC TELEMETRY (Real-time)
    # ========================================================================

    @staticmethod
    def get_telemetry(include_cpu=True, include_ram=True, include_swap=True,
                      include_disk=False, include_network=True, include_temps=False,
                      include_processes=False, include_gpu=False):
        """Returns real-time system stats with granular control."""
        from typing import Any, Dict
        result: Dict[str, Any] = {"timestamp": datetime.now().isoformat()}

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

            # === DISK ===
            if include_disk:
                disks = []
                partitions = psutil.disk_partitions()
                for p in partitions:
                    if 'fixed' in p.opts:
                        try:
                            usage = psutil.disk_usage(p.mountpoint)
                            io = psutil.disk_io_counters(perdisk=False)
                            disks.append({
                                "drive": p.device.replace('\\\\', ''),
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

            # === UPTIME ===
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

            # === GPU ===
            if include_gpu:
                temps = SystemMonitor.get_temperatures()
                result["gpu"] = {
                    "temperature_c": temps.get("gpu", "N/A"),
                    "name": temps.get("gpu_name", "Unknown"),
                    "usage_percent": temps.get("gpu_usage", "N/A"),
                    "method": temps.get("method", "N/A")
                }

            return result

        except Exception as e:
            AppLogger.log(f"Telemetry Error: {e}", category="ERROR")
            return {"error": str(e), "timestamp": datetime.now().isoformat()}

    # ========================================================================
    # LIBREHARDWAREMONITOR INTEGRATION
    # ========================================================================

    @classmethod
    def _initialize_hardware_monitor(cls):
        """Lazy init of LibreHardwareMonitor. Loads kernel driver once."""
        if cls._lhm_initialized:
            return cls._hardware_monitor is not None

        cls._lhm_initialized = True

        try:
            import clr

            current_dir = os.path.dirname(os.path.abspath(__file__))
            dll_path = os.path.join(current_dir, "..", "libs", "LibreHardwareMonitor")
            dll_path = os.path.abspath(dll_path)

            if not os.path.exists(dll_path):
                cls._lhm_error = f"DLL folder not found: {dll_path}"
                AppLogger.log(cls._lhm_error, category="ERROR")
                return False

            dll_file = os.path.join(dll_path, "LibreHardwareMonitorLib.dll")
            if not os.path.exists(dll_file):
                cls._lhm_error = f"DLL file not found: {dll_file}"
                AppLogger.log(cls._lhm_error, category="ERROR")
                return False

            clr.AddReference(dll_file)

            from LibreHardwareMonitor.Hardware import Computer

            cls._hardware_monitor = Computer()
            cls._hardware_monitor.IsCpuEnabled = True
            cls._hardware_monitor.IsGpuEnabled = True
            cls._hardware_monitor.IsMemoryEnabled = False
            cls._hardware_monitor.IsMotherboardEnabled = False
            cls._hardware_monitor.IsControllerEnabled = False
            cls._hardware_monitor.IsNetworkEnabled = False
            cls._hardware_monitor.IsStorageEnabled = False

            cls._hardware_monitor.Open()

            AppLogger.log("LibreHardwareMonitor initialized successfully", category="INFO")
            return True

        except ImportError as e:
            cls._lhm_error = f"pythonnet not installed: {e}"
            AppLogger.log(cls._lhm_error, category="ERROR")
            return False
        except Exception as e:
            cls._lhm_error = f"Failed to initialize LibreHardwareMonitor: {e}"
            AppLogger.log(cls._lhm_error, category="ERROR")
            return False

    @classmethod
    def get_temperatures(cls):
        """
        Get CPU/GPU temps and GPU usage via LibreHardwareMonitor.
        Supports AMD Ryzen, Intel, NVIDIA, and AMD GPUs.
        """
        result = {
            "cpu": "N/A",
            "gpu": "N/A",
            "gpu_name": "Unknown",
            "gpu_usage": "N/A",
            "method": "None"
        }

        if not cls._initialize_hardware_monitor():
            result["method"] = f"Failed: {cls._lhm_error}"
            return result

        try:
            from LibreHardwareMonitor.Hardware import SensorType

            AppLogger.log("=== SCANNING HARDWARE ===", category="DEBUG")

            for hardware in cls._hardware_monitor.Hardware:
                hardware.Update()

                hw_type = str(hardware.HardwareType)
                hw_name = str(hardware.Name)

                AppLogger.log(f"Hardware Found: {hw_name} (Type: {hw_type})", category="DEBUG")

                for sensor in hardware.Sensors:
                    sensor_name = str(sensor.Name)
                    sensor_type = str(sensor.SensorType)
                    sensor_value = sensor.Value

                    AppLogger.log(
                        f"  └─ Sensor: {sensor_name} | Type: {sensor_type} | Value: {sensor_value}",
                        category="DEBUG"
                    )

                    # === CPU TEMPERATURE (Priority-Based) ===
                    if sensor.SensorType == SensorType.Temperature:
                        if any(keyword in hw_type for keyword in ["CPU", "Cpu", "cpu"]) or \
                                any(keyword in hw_name.upper() for keyword in
                                    ["CPU", "PROCESSOR", "RYZEN", "INTEL", "CORE"]):

                            if sensor.Value is not None and sensor.Value > 0:
                                sensor_lower = sensor_name.lower()

                                # Priority 1: AMD Tctl/Tdie
                                if "tctl" in sensor_lower or "tdie" in sensor_lower:
                                    result["cpu"] = round(float(sensor.Value), 1)
                                    result["method"] = "LibreHardwareMonitor"
                                    AppLogger.log(
                                        f"✅ CPU Temp: {sensor_name} = {result['cpu']}°C (AMD)",
                                        category="INFO"
                                    )

                                # Priority 2: Intel Package
                                elif "package" in sensor_lower and result["cpu"] == "N/A":
                                    result["cpu"] = round(float(sensor.Value), 1)
                                    result["method"] = "LibreHardwareMonitor"
                                    AppLogger.log(
                                        f"✅ CPU Temp: {sensor_name} = {result['cpu']}°C (Intel)",
                                        category="INFO"
                                    )

                                # Priority 3: Core Average
                                elif ("average" in sensor_lower or "core avg" in sensor_lower) and result[
                                    "cpu"] == "N/A":
                                    result["cpu"] = round(float(sensor.Value), 1)
                                    result["method"] = "LibreHardwareMonitor"
                                    AppLogger.log(
                                        f"✅ CPU Temp: {sensor_name} = {result['cpu']}°C (Avg)",
                                        category="INFO"
                                    )

                                # Priority 4: Fallback
                                elif result["cpu"] == "N/A":
                                    result["cpu"] = round(float(sensor.Value), 1)
                                    result["method"] = "LibreHardwareMonitor"
                                    AppLogger.log(
                                        f"✅ CPU Temp: {sensor_name} = {result['cpu']}°C (Fallback)",
                                        category="INFO"
                                    )

                    # === GPU TEMPERATURE + USAGE ===
                    if any(keyword in hw_type for keyword in ["GPU", "Gpu", "GpuNvidia", "GpuAmd", "GpuIntel"]):

                        # GPU Temperature
                        if sensor.SensorType == SensorType.Temperature:
                            if sensor.Value is not None and sensor.Value > 0:
                                if result["gpu"] == "N/A":
                                    result["gpu"] = round(float(sensor.Value), 1)
                                    result["gpu_name"] = hw_name
                                    result["method"] = "LibreHardwareMonitor"
                                    AppLogger.log(
                                        f"✅ GPU Temp: {sensor_name} = {result['gpu']}°C ({hw_name})",
                                        category="INFO"
                                    )

                        # GPU Usage (Load)
                        if sensor.SensorType == SensorType.Load:
                            sensor_lower = sensor_name.lower()
                            if "gpu core" in sensor_lower and "memory" not in sensor_lower:
                                if sensor.Value is not None:
                                    result["gpu_usage"] = round(float(sensor.Value), 1)
                                    AppLogger.log(
                                        f"✅ GPU Usage: {sensor_name} = {result['gpu_usage']}%",
                                        category="INFO"
                                    )

            AppLogger.log("=== SCAN COMPLETE ===", category="DEBUG")

            AppLogger.log(
                f"Results: CPU={result['cpu']}°C, GPU={result['gpu']}°C ({result['gpu_name']}), GPU Usage={result['gpu_usage']}%",
                category="INFO"
            )

        except Exception as e:
            AppLogger.log(f"Temperature reading error: {e}", category="ERROR")
            import traceback
            AppLogger.log(f"Traceback: {traceback.format_exc()}", category="ERROR")
            result["method"] = f"Read error: {str(e)[:50]}"

        return result

    @classmethod
    def cleanup_hardware_monitor(cls):
        """Close LHM driver connection. Call on app shutdown."""
        if cls._hardware_monitor is not None:
            try:
                cls._hardware_monitor.Close()
                AppLogger.log("LibreHardwareMonitor closed cleanly", category="INFO")
            except Exception as e:
                AppLogger.log(f"Error closing hardware monitor: {e}", category="ERROR")
            finally:
                cls._hardware_monitor = None
                cls._lhm_initialized = False

    # ========================================================================
    # ADVANCED INFORMATION METHODS
    # ========================================================================

    @staticmethod
    def get_detailed_network_interfaces():
        """Returns active network interfaces with IPs, MACs, and link speeds."""
        try:
            interfaces = []
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()

            for nic_name, addresses in addrs.items():
                if nic_name not in stats:
                    continue

                nic_stats = stats[nic_name]

                nic_data = {
                    "name": nic_name,
                    "status": "Up" if nic_stats.isup else "Down",
                    "speed_mbps": nic_stats.speed,
                    "mtu": nic_stats.mtu,
                    "mac_address": "",
                    "ipv4_addresses": [],
                    "ipv6_addresses": []
                }

                for addr in addresses:
                    if addr.family == psutil.AF_LINK:
                        nic_data["mac_address"] = addr.address
                    elif addr.family == socket.AF_INET:
                        nic_data["ipv4_addresses"].append({
                            "ip": addr.address,
                            "netmask": addr.netmask,
                            "broadcast": addr.broadcast if addr.broadcast else "N/A"
                        })
                    elif addr.family == socket.AF_INET6:
                        nic_data["ipv6_addresses"].append({
                            "ip": addr.address,
                            "netmask": addr.netmask
                        })

                if nic_stats.isup and (nic_data["ipv4_addresses"] or nic_data["ipv6_addresses"]):
                    interfaces.append(nic_data)

            return interfaces
        except Exception as e:
            AppLogger.log(f"Failed to get network interfaces: {e}", category="ERROR")
            return []

    @staticmethod
    def get_network_diagnostics():
        """
        Extracts DNS servers, DHCP status, gateway, and public IP.
        Call on-demand (not real-time telemetry).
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
            result = subprocess.check_output(
                "ipconfig /all",
                shell=True,
                stderr=subprocess.DEVNULL
            ).decode(errors='ignore')

            current_adapter = None
            adapter_is_active = False

            for line in result.split('\n'):
                line_stripped = line.strip()

                if "Ethernet adapter" in line or "Wireless LAN adapter" in line:
                    current_adapter = line.split(':')[0].strip()
                    adapter_is_active = False

                    if "Ethernet adapter" in line and "Bluetooth" not in line:
                        diagnostics["connection_type"] = "Ethernet"
                    elif "Wireless LAN adapter" in line or "Wi-Fi" in line:
                        diagnostics["connection_type"] = "WiFi"

                if "IPv4 Address" in line and current_adapter:
                    adapter_is_active = True

                if adapter_is_active:
                    if "DNS Servers" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            dns = parts[1].strip()
                            if dns and dns != "":
                                diagnostics["dns_servers"].append(dns)
                    elif line_stripped and diagnostics["dns_servers"] and line_stripped[0].isdigit():
                        diagnostics["dns_servers"].append(line_stripped)

                    if "DHCP Enabled" in line:
                        if "Yes" in line:
                            diagnostics["dhcp_enabled"] = True
                        elif "No" in line:
                            diagnostics["dhcp_enabled"] = False

                    if "DHCP Server" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            dhcp = parts[1].strip()
                            if dhcp and dhcp != "":
                                diagnostics["dhcp_server"] = dhcp

                    if "DNS Suffix" in line or "Connection-specific DNS Suffix" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            suffix = parts[1].strip()
                            if suffix and suffix != "":
                                diagnostics["dns_suffix"] = suffix

                    if "WINS Servers" in line:
                        parts = line.split(':')
                        if len(parts) > 1:
                            wins = parts[1].strip()
                            if wins and wins != "":
                                diagnostics["wins_servers"].append(wins)

            # Get Public IP
            try:
                import requests
                response = requests.get('https://api.ipify.org?format=text', timeout=3)
                if response.status_code == 200:
                    diagnostics["public_ip"] = response.text.strip()
            except:
                diagnostics["public_ip"] = "Unable to detect"

            return diagnostics

        except Exception as e:
            AppLogger.log(f"Network diagnostics error: {e}", category="ERROR")
            return {
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    @staticmethod
    def get_os_install_date():
        """Returns Windows installation date (YYYY-MM-DD)."""
        try:
            lines = SystemMonitor.run_wmic("wmic os get InstallDate")
            if lines and len(lines[0]) >= 8:
                date_str = lines[0][:8]
                return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
            return "Unknown"
        except:
            return "Unknown"

    @staticmethod
    def get_os_build_number():
        """Returns Windows build number (e.g., 19045)."""
        try:
            lines = SystemMonitor.run_wmic("wmic os get BuildNumber")
            return lines[0] if lines else platform.win32_ver()[1]
        except:
            return platform.win32_ver()[1] if platform.system() == "Windows" else "N/A"

    @staticmethod
    def get_detailed_usb_devices():
        """Returns human-readable USB device names (excludes hubs)."""
        try:
            cmd = r'wmic path Win32_PnPEntity where "DeviceID like ''%USB%''" get Name'
            lines = SystemMonitor.run_wmic(cmd)
            devices = []
            for line in lines:
                line = line.strip()
                if line and "USB" in line and "Composite" not in line and "Hub" not in line:
                    devices.append(line)
            return devices[:20] if devices else ["No USB devices detected"]
        except:
            return ["USB scan failed"]

    @staticmethod
    def get_default_gateway():
        """Returns default gateway IP address."""
        try:
            import netifaces
            gws = netifaces.gateways()
            default_gw = gws.get('default', {}).get(netifaces.AF_INET)
            if default_gw:
                return default_gw[0]
        except:
            pass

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
        """Execute WMIC command and return parsed lines."""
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
    # CPU INFO (WMIC)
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
    # RAM INFO (WMIC)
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
    # GPU INFO (HYBRID)
    # ========================================================================

    @staticmethod
    def get_gpu_list():
        lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get name")
        return lines if lines else ["Unknown GPU"]

    @staticmethod
    def get_gpu_driver():
        """Get GPU driver version via WMIC."""
        lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get DriverVersion")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def get_vram():
        """
        Get GPU VRAM in MB.
        Uses LHM (accurate), falls back to WMIC (4GB limit).
        """
        vram = 0

        # Try LHM first
        try:
            if SystemMonitor._hardware_monitor is not None:
                from LibreHardwareMonitor.Hardware import SensorType

                for hardware in SystemMonitor._hardware_monitor.Hardware:
                    hw_type = str(hardware.HardwareType)

                    if any(keyword in hw_type for keyword in ["GPU", "Gpu", "GpuNvidia", "GpuAmd", "GpuIntel"]):
                        hardware.Update()

                        for sensor in hardware.Sensors:
                            sensor_name = str(sensor.Name).lower()

                            if sensor.SensorType == SensorType.SmallData and \
                                    "memory total" in sensor_name and sensor.Value is not None:
                                vram = round(float(sensor.Value))
                                AppLogger.log(f"VRAM: {vram} MB (LHM)", category="DEBUG")
                                return vram
        except Exception as e:
            AppLogger.log(f"LHM VRAM failed: {e}", category="DEBUG")

        # Fallback to WMIC
        try:
            lines = SystemMonitor.run_wmic("wmic path win32_videocontroller get AdapterRAM")
            if lines and lines[0].isdigit():
                vram_wmic = round(int(lines[0]) / (1024 ** 2))

                if vram_wmic >= 4090 and vram_wmic <= 4096:
                    AppLogger.log(
                        f"WMIC VRAM: {vram_wmic} MB (likely overflow). Request temps=1 to initialize LHM.",
                        category="WARNING"
                    )

                vram = vram_wmic
                AppLogger.log(f"VRAM: {vram} MB (WMIC)", category="DEBUG")
        except Exception as e:
            AppLogger.log(f"WMIC VRAM failed: {e}", category="ERROR")

        return vram

    # ========================================================================
    # MONITOR INFO (WMIC)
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
    # STORAGE INFO (WMIC)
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
    # MOTHERBOARD INFO (WMIC)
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
    # BIOS INFO (WMIC)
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
    # NETWORK INFO (WMIC - Legacy)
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
    # AUDIO INFO (WMIC)
    # ========================================================================

    @staticmethod
    def get_audio_devices():
        lines = SystemMonitor.run_wmic("wmic sounddev get name")
        return lines if lines else ["Unknown Audio"]

    # ========================================================================
    # BASIC UTILITIES
    # ========================================================================

    @staticmethod
    def get_mac_address():
        """Returns primary MAC address."""
        try:
            mac = ':'.join(('%012x' % uuid.getnode())[ele:ele + 2] for ele in range(0, 12, 2))
            return mac.upper()
        except:
            return "00:00:00:00:00:00"

    @staticmethod
    def get_local_ip():
        """Returns local IP address."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
