from icmplib import multiping, ping
import logging
import statistics
import time


class NetworkTools:

    @staticmethod
    def calculate_jitter(latency_history):
        """Standard deviation of latency history."""
        if len(latency_history) < 2:
            return 0.0
        try:
            return round(statistics.stdev(latency_history), 2)
        except:
            return 0.0

    @staticmethod
    def scan_hosts(ip_list, timeout=1.0):
        """
        LEGACY WRAPPER: Returns list of ONLINE IPs only.
        """
        results = NetworkTools.scan_hosts_detailed(ip_list, timeout)
        online_ips = []
        for ip, data in results.items():
            if data['is_alive']:
                online_ips.append(ip)
        return online_ips

    @staticmethod
    def scan_hosts_detailed(ip_list, timeout=1.0):
        """
        Returns detailed metrics using icmplib.
        Returns: {
            '1.1.1.1': {'is_alive': True, 'latency_ms': 14.5, 'packet_loss': 0.0},
            '8.8.8.8': {'is_alive': False, 'latency_ms': None, 'packet_loss': 100.0}
        }
        """
        if not ip_list:
            return {}

        try:
            # privileged=False on Windows usually fails without Admin,
            # but privileged=True works perfectly with Admin.
            hosts = multiping(ip_list, count=1, interval=0.05, timeout=timeout, privileged=True)

            results = {}
            for host in hosts:
                results[host.address] = {
                    "is_alive": host.is_alive,
                    "latency_ms": host.avg_rtt if host.is_alive else None,
                    "packet_loss": host.packet_loss
                }

            # Fill in missing hosts (if multiping drops them completely)
            for ip in ip_list:
                if ip not in results:
                    results[ip] = {
                        "is_alive": False,
                        "latency_ms": None,
                        "packet_loss": 100.0
                    }



            return results

        except Exception as e:
            logging.error(f"Network Scan Error: {e}")
            return {}