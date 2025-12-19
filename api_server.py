import os
import atexit
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
from models.app_logger import AppLogger
from models.config_manager import ConfigManager
from models.system_monitor import SystemMonitor

app = Flask(__name__)
CORS(app)

cfg_mgr = ConfigManager.instance()

# ============= CLEANUP HANDLER =============

def cleanup_on_shutdown():
    """Called when API server is shutting down."""
    AppLogger.log("API server shutting down - cleaning up resources", category="SYSTEM")
    SystemMonitor.cleanup_hardware_monitor()

# Register cleanup handler
atexit.register(cleanup_on_shutdown)

# ============= LOGGING MIDDLEWARE =============

@app.before_request
def log_request_info():
    # Only log state-changing methods to avoid spamming read logs
    if request.method in ['POST', 'PUT', 'DELETE']:
        AppLogger.log(f"API Request: {request.method} {request.path} from {request.remote_addr}", category="SYSTEM")

@app.after_request
def log_response_info(response):
    # Log errors or significant state changes
    if response.status_code >= 400:
        AppLogger.log(
            f"API {request.method} {request.path} - Status: {response.status_code}",
            category="ERROR"
        )
    return response

# ============= API ENDPOINTS =============

@app.route('/api/status', methods=['GET'])
def api_status():
    """Check if API is alive"""
    return jsonify({
        "status": "online",
        "service": "CafeSentinel Config API",
        "timestamp": datetime.now().isoformat()
    })


@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current configuration"""
    config = cfg_mgr.get_config()
    if config:
        return jsonify({
            "status": "success",
            "config": config
        })
    else:
        return jsonify({
            "status": "error",
            "message": "Failed to read config"
        }), 500


@app.route('/api/config', methods=['POST'])
def update_config():
    """Update configuration"""
    try:
        new_config = request.json

        if not new_config:
            return jsonify({
                "status": "error",
                "message": "No config data provided"
            }), 400

        success, message = cfg_mgr.update_config(new_config)

        if success:
            return jsonify({
                "status": "success",
                "message": message
            })
        else:
            return jsonify({
                "status": "error",
                "message": message
            }), 400

    except Exception as e:
        AppLogger.log(f"API error: {e}", category="ERROR")
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/config/backups', methods=['GET'])
def list_backups():
    """List available config backups"""
    try:
        backups = cfg_mgr.get_backup_list()
        return jsonify({
            "status": "success",
            "backups": backups
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/logs', methods=['GET'])
def get_logs():
    """
    Returns TODAY's logs.
    - If lines <= 500: Serves from RAM (fast)
    - If lines > 500: Reads from disk (complete history)

    Query param: ?lines=500 (optional, default 500, max 5000)
    """
    try:
        line_count = request.args.get('lines', default=500, type=int)
        line_count = max(10, min(line_count, 5000))  # Clamp between 10 and 5000

        # Smart switching: RAM vs Disk
        if line_count <= 500:
            # Fast path: Memory buffer
            logs = AppLogger.get_recent_logs(line_count)
            source = "memory"
        else:
            # Deep history: Read from disk
            logs = AppLogger.get_todays_log_from_disk(line_count)
            source = "disk"

        return jsonify({
            "status": "success",
            "lines": len(logs),
            "source": source,
            "logs": logs
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/logs/archive', methods=['GET'])
def list_archived_logs():
    """
    Lists all archived log files in probes/ folder.
    Returns filenames sorted newest first.
    """
    try:
        archives = AppLogger.get_archive_list()
        return jsonify({
            "status": "success",
            "count": len(archives),
            "archives": archives
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/logs/archive/<filename>', methods=['GET'])
def get_archived_log(filename):
    """
    Returns the contents of a specific archived log.
    Example: GET /api/logs/archive/info-2025-11-30.log
    """
    try:
        logs = AppLogger.get_archived_log(filename)

        if logs is None:
            return jsonify({
                "status": "error",
                "message": "Archive file not found"
            }), 404

        return jsonify({
            "status": "success",
            "filename": filename,
            "lines": len(logs),
            "logs": logs
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/logs/archive/<filename>', methods=['DELETE'])
def delete_archived_log(filename):
    """
    Permanently deletes an archived log file.
    No recycle bin - file is destroyed immediately.
    Example: DELETE /api/logs/archive/info-2025-11-28.log
    """
    try:
        # Security: Only allow deletion of archive files, not other system files
        if not filename.startswith("info-") or not filename.endswith(".log"):
            return jsonify({
                "status": "error",
                "message": "Invalid filename format"
            }), 400

        archive_path = AppLogger._get_archive_path()
        file_path = os.path.join(archive_path, filename)

        # Security: Prevent path traversal attacks
        if not os.path.abspath(file_path).startswith(os.path.abspath(archive_path)):
            return jsonify({
                "status": "error",
                "message": "Access denied"
            }), 403

        # Check if file exists
        if not os.path.exists(file_path):
            return jsonify({
                "status": "error",
                "message": "Archive file not found"
            }), 404

        # PERMANENT DELETION (no recycle bin)
        os.remove(file_path)

        AppLogger.log("Purged log file via API", category="ARCHIVE")

        return jsonify({
            "status": "success",
            "message": "Archive deleted permanently"
        })

    except PermissionError:
        return jsonify({
            "status": "error",
            "message": "Permission denied - file may be in use"
        }), 403
    except Exception as e:
        AppLogger.log(f"Deletion failed - {type(e).__name__}", category="ARCHIVE")
        return jsonify({
            "status": "error",
            "message": "Deletion failed"
        }), 500


# ============= SYSTEM INFO ENDPOINTS =============

@app.route('/api/system/info', methods=['GET'])
def get_system_info():
    """
    Returns static hardware information (CPU, GPU, RAM, OS).
    Cached on first request.
    """
    try:
        info = SystemMonitor.get_hardware_info()
        return jsonify({
            "status": "success",
            "info": info
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route('/api/system/clearcache', methods=['POST'])
def clear_hardware_cache():
    """Clear the static hardware info cache (useful after hardware changes)"""
    try:
        SystemMonitor.static_info_cache = None
        return jsonify({
            "success": True,
            "message": "Hardware cache cleared. Next /api/system/info request will rebuild."
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/system/telemetry", methods=["GET"])
def get_system_telemetry():
    """
    Returns ON-DEMAND dynamic stats with granular control.

    Query Parameters (all optional, default to basic monitoring):
        ?cpu=1          - Include CPU usage
        ?ram=1          - Include RAM usage
        ?swap=1         - Include Swap usage
        ?disk=1         - Include Disk I/O (EXPENSIVE)
        ?network=1      - Include Network throughput
        ?temps=1        - Include CPU/GPU temperatures
        ?processes=1    - Include process count
        ?gpu=1          - Include GPU stats (MEDIUM COST)

    Examples:
        GET /api/system/telemetry                    (Basic: CPU + RAM + Network)
        GET /api/system/telemetry?disk=1&temps=1     (Custom: Add disk & temps)
        GET /api/system/telemetry?cpu=1&gpu=1        (Gamer mode: CPU + GPU only)
    """
    try:
        # Parse query parameters (default to basic monitoring profile)
        params = {
            'include_cpu': request.args.get('cpu', '1') == '1',
            'include_ram': request.args.get('ram', '1') == '1',
            'include_swap': request.args.get('swap', '1') == '1',
            'include_disk': request.args.get('disk', '0') == '1',  # OFF by default (expensive)
            'include_network': request.args.get('network', '1') == '1',
            'include_temps': request.args.get('temps', '0') == '1',  # OFF by default
            'include_processes': request.args.get('processes', '0') == '1',  # OFF by default
            'include_gpu': request.args.get('gpu', '0') == '1',  # OFF by default
        }

        # Get telemetry with requested fields
        telemetry = SystemMonitor.get_telemetry(**params)

        return jsonify({
            "status": "success",
            "telemetry": telemetry
        })
    except Exception as e:
        AppLogger.log(f"Telemetry API error: {e}", category="ERROR")
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@app.route("/api/system/network-diagnostics", methods=["GET"])
def get_network_diagnostics():
    """
    Returns advanced network diagnostics (semi-static data).

    This endpoint provides:
    - DNS servers (primary, secondary)
    - DHCP status and server
    - DNS suffix
    - Connection type (Ethernet/WiFi)
    - Public IP address (optional)

    This is more expensive than /api/system/info because it:
    - Parses ipconfig /all output
    - May make external HTTP call for public IP

    Recommended: Call this only when needed (e.g., when opening Network tab),
    not in real-time polling loops.

    Example:
        GET /api/system/network-diagnostics
    """
    try:
        diagnostics = SystemMonitor.get_network_diagnostics()

        return jsonify({
            "status": "success",
            "diagnostics": diagnostics
        })
    except Exception as e:
        AppLogger.log(f"Network diagnostics API error: {e}", category="ERROR")
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


# ============= ERROR HANDLERS =============

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "status": "error",
        "message": "Endpoint not found"
    }), 404


@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "status": "error",
        "message": "Internal server error"
    }), 500


# ============= SERVER RUNNER =============

def run_api_server(host='0.0.0.0', port=5000):
    """Start Flask API server"""
    try:
        AppLogger.log(f"Starting Config API on {host}:{port}", category="SYSTEM")
        app.run(host=host, port=port, debug=False, threaded=True)
    except KeyboardInterrupt:
        AppLogger.log("API server stopped by user", category="SYSTEM")
    except Exception as e:
        AppLogger.log(f"API server failed: {e}", category="ERROR")
    finally:
        cleanup_on_shutdown()


if __name__ == '__main__':
    run_api_server()