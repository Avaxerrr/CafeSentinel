import psutil
import platform
import subprocess
import socket
import math
import uuid
from datetime import datetime, timedelta
from models.app_logger import AppLogger


class SystemMonitor:
    """
    Maximum information extraction for Timer PC hardware profiling.
    Grabs everything psutil + wmic can provide.
    """
    _static_info_cache = None

    @classmethod
    def get_hardware_info(cls):
        """
        Returns COMPLETE static hardware specs. Cached after first run.
        """
        if cls._static_info_cache:
            return cls._static_info_cache

        info = {
            # === System Identity ===
            "hostname": socket.gethostname(),
            "local_ip": cls._get_local_ip(),
            "mac_address": cls._get_mac_address(),
            "os": f"{platform.system()} {platform.release()} {platform.version()}",
            "os_build": platform.win32_ver()[1] if platform.system() == "Windows" else "N/A",
            "architecture": platform.machine(),
            "python_version": platform.python_version(),

            # === Processor ===
            "cpu": {
                "model": cls._get_cpu_name(),
                "physical_cores": psutil.cpu_count(logical=False),
                "logical_cores": psutil.cpu_count(logical=True),
                "max_frequency_mhz": cls._get_cpu_max_freq(),
                "cache_size": cls._get_cpu_cache(),
            },

            # === Memory ===
            "ram": {
                "total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
                "slots": cls._get_ram_slots(),
                "speed_mhz": cls._get_ram_speed(),
            },

            # === Graphics ===
            "gpu": {
                "models": cls._get_gpu_list(),
                "driver_version": cls._get_gpu_driver(),
                "vram_mb": cls._get_vram(),
            },

            # === Display ===
            "monitor": {
                "resolution": cls._get_monitor_resolution(),
                "refresh_rate_hz": cls._get_monitor_refresh(),
            },

            # === Storage ===
            "storage": {
                "disk_models": cls._get_disk_models(),
                "disk_details": cls._get_disk_details(),
            },

            # === Motherboard & BIOS ===
            "motherboard": {
                "manufacturer": cls._get_mobo_manufacturer(),
                "model": cls._get_mobo_model(),
                "serial": cls._get_mobo_serial(),
            },
            "bios": {
                "version": cls._get_bios_version(),
                "release_date": cls._get_bios_date(),
                "manufacturer": cls._get_bios_manufacturer(),
            },

            # === Network ===
            "network": {
                "adapter_name": cls._get_network_adapter(),
                "connection_speed_mbps": cls._get_nic_speed(),
                "adapter_mac": cls._get_adapter_mac(),
            },

            # === Audio ===
            "audio": {
                "devices": cls._get_audio_devices(),
            },

            # === USB Devices ===
            "usb_devices": cls._get_usb_devices(),

            "timestamp": datetime.now().isoformat()
        }

        cls._static_info_cache = info
        return info

    @staticmethod
    def get_telemetry():
        """
        Returns COMPLETE real-time dynamic stats.
        """
        try:
            # CPU Stats
            cpu_percent = psutil.cpu_percent(interval=0.1)
            cpu_freq = psutil.cpu_freq()
            cpu_per_core = psutil.cpu_percent(interval=0.1, percpu=True)

            # RAM Stats
            ram = psutil.virtual_memory()
            swap = psutil.swap_memory()

            # Disk Usage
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

            # Network Stats
            net_io = psutil.net_io_counters()

            # Uptime
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime_seconds = (datetime.now() - boot_time).total_seconds()

            # Process Count
            process_count = len(psutil.pids())

            # Temperature (if available)
            temps = SystemMonitor._get_temperatures()

            return {
                "cpu": {
                    "usage_percent": cpu_percent,
                    "per_core_percent": cpu_per_core,
                    "current_freq_mhz": round(cpu_freq.current) if cpu_freq else 0,
                    "temperature_c": temps.get("cpu", "N/A"),
                },
                "ram": {
                    "total_gb": round(ram.total / (1024 ** 3), 1),
                    "available_gb": round(ram.available / (1024 ** 3), 1),
                    "used_gb": round(ram.used / (1024 ** 3), 1),
                    "percent": ram.percent,
                },
                "swap": {
                    "total_gb": round(swap.total / (1024 ** 3), 1),
                    "used_gb": round(swap.used / (1024 ** 3), 1),
                    "percent": swap.percent,
                },
                "disks": disks,
                "network": {
                    "bytes_sent_mb": round(net_io.bytes_sent / (1024 ** 2), 1),
                    "bytes_recv_mb": round(net_io.bytes_recv / (1024 ** 2), 1),
                    "packets_sent": net_io.packets_sent,
                    "packets_recv": net_io.packets_recv,
                },
                "uptime": {
                    "seconds": int(uptime_seconds),
                    "formatted": str(timedelta(seconds=int(uptime_seconds))),
                    "boot_time": boot_time.isoformat(),
                },
                "processes": process_count,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            AppLogger.log(f"Telemetry Error: {e}", category="ERROR")
            return {}

    # === WMIC HELPER ===
    @staticmethod
    def _run_wmic(command):
        try:
            output = subprocess.check_output(
                command, shell=True, stderr=subprocess.DEVNULL
            ).decode(errors='ignore').strip()
            lines = [line.strip() for line in output.split('\n') if line.strip()]
            return lines[1:] if len(lines) > 1 else []
        except:
            return []

    # === CPU INFO ===
    @staticmethod
    def _get_cpu_name():
        lines = SystemMonitor._run_wmic("wmic cpu get name")
        return lines[0] if lines else platform.processor()

    @staticmethod
    def _get_cpu_max_freq():
        lines = SystemMonitor._run_wmic("wmic cpu get MaxClockSpeed")
        return int(lines[0]) if lines and lines[0].isdigit() else 0

    @staticmethod
    def _get_cpu_cache():
        lines = SystemMonitor._run_wmic("wmic cpu get L3CacheSize")
        if lines and lines[0].isdigit():
            return f"{int(lines[0]) // 1024} MB"
        return "Unknown"

    # === RAM INFO ===
    @staticmethod
    def _get_ram_slots():
        lines = SystemMonitor._run_wmic("wmic memorychip get Capacity,Speed")
        return lines if lines else ["Unknown"]

    @staticmethod
    def _get_ram_speed():
        lines = SystemMonitor._run_wmic("wmic memorychip get Speed")
        return f"{lines[0]} MHz" if lines else "Unknown"

    # === GPU INFO ===
    @staticmethod
    def _get_gpu_list():
        lines = SystemMonitor._run_wmic("wmic path win32_videocontroller get name")
        return lines if lines else ["Unknown GPU"]

    @staticmethod
    def _get_gpu_driver():
        lines = SystemMonitor._run_wmic("wmic path win32_videocontroller get DriverVersion")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def _get_vram():
        lines = SystemMonitor._run_wmic("wmic path win32_videocontroller get AdapterRAM")
        if lines and lines[0].isdigit():
            return round(int(lines[0]) / (1024 ** 2))
        return 0

    # === MONITOR INFO ===
    @staticmethod
    def _get_monitor_resolution():
        try:
            w = SystemMonitor._run_wmic("wmic path Win32_VideoController get CurrentHorizontalResolution")
            h = SystemMonitor._run_wmic("wmic path Win32_VideoController get CurrentVerticalResolution")
            return f"{w[0]}x{h[0]}" if w and h else "Unknown"
        except:
            return "Unknown"

    @staticmethod
    def _get_monitor_refresh():
        lines = SystemMonitor._run_wmic("wmic path Win32_VideoController get CurrentRefreshRate")
        return int(lines[0]) if lines and lines[0].isdigit() else 0

    # === STORAGE INFO ===
    @staticmethod
    def _get_disk_models():
        lines = SystemMonitor._run_wmic("wmic diskdrive get model")
        return lines if lines else ["Unknown"]

    @staticmethod
    def _get_disk_details():
        lines = SystemMonitor._run_wmic("wmic diskdrive get Model,Size,InterfaceType")
        details = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                details.append(" ".join(parts))
        return details if details else ["Unknown"]

    # === MOTHERBOARD INFO ===
    @staticmethod
    def _get_mobo_manufacturer():
        lines = SystemMonitor._run_wmic("wmic baseboard get manufacturer")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def _get_mobo_model():
        lines = SystemMonitor._run_wmic("wmic baseboard get product")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def _get_mobo_serial():
        lines = SystemMonitor._run_wmic("wmic baseboard get serialnumber")
        return lines[0] if lines else "Unknown"

    # === BIOS INFO ===
    @staticmethod
    def _get_bios_version():
        lines = SystemMonitor._run_wmic("wmic bios get smbiosbiosversion")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def _get_bios_date():
        lines = SystemMonitor._run_wmic("wmic bios get releasedate")
        return lines[0][:8] if lines else "Unknown"

    @staticmethod
    def _get_bios_manufacturer():
        lines = SystemMonitor._run_wmic("wmic bios get manufacturer")
        return lines[0] if lines else "Unknown"

    # === NETWORK INFO ===
    @staticmethod
    def _get_network_adapter():
        lines = SystemMonitor._run_wmic("wmic nic where 'NetEnabled=TRUE and PhysicalAdapter=TRUE' get Name")
        return lines[0] if lines else "Unknown"

    @staticmethod
    def _get_nic_speed():
        lines = SystemMonitor._run_wmic("wmic nic where 'NetEnabled=TRUE and PhysicalAdapter=TRUE' get Speed")
        if lines and lines[0].isdigit():
            return round(int(lines[0]) / 1_000_000)
        return 0

    @staticmethod
    def _get_adapter_mac():
        lines = SystemMonitor._run_wmic("wmic nic where 'NetEnabled=TRUE and PhysicalAdapter=TRUE' get MACAddress")
        return lines[0] if lines else "00:00:00:00:00:00"

    # === AUDIO INFO ===
    @staticmethod
    def _get_audio_devices():
        lines = SystemMonitor._run_wmic("wmic sounddev get name")
        return lines if lines else ["Unknown Audio"]

    # === USB INFO ===
    @staticmethod
    def _get_usb_devices():
        lines = SystemMonitor._run_wmic("wmic path Win32_USBControllerDevice get Dependent")
        devices = []
        for line in lines:
            if "USB" in line:
                devices.append(line.split("=")[-1].replace('"', ''))
        return devices if devices else ["No USB devices detected"]

    # === TEMPERATURE (LIMITED ON WINDOWS) ===
    @staticmethod
    def _get_temperatures():
        # psutil.sensors_temperatures() doesn't work on Windows without special drivers
        # Return empty dict for now
        try:
            temps = psutil.sensors_temperatures()
            return temps if temps else {}
        except:
            return {}

    # === MAC & IP ===
    @staticmethod
    def _get_mac_address():
        try:
            mac = ':'.join(['{:02x}'.format((uuid.getnode() >> ele) & 0xff)
                            for ele in range(0, 8 * 6, 8)][::-1])
            return mac.upper()
        except:
            return "00:00:00:00:00:00"

    @staticmethod
    def _get_local_ip():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
