#!/usr/bin/env python3
"""
Agente de monitoramento de rede
Executar em cada PC monitorado (192.168.20.171, .103, etc.)

Uso:
    python3 agent.py
    python3 agent.py --interface eth0
"""

import psutil
import time
import json
import socket
import threading
import argparse
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import subprocess
import platform

from config import AGENT_PORT


class NetworkStats:
    """Coleta estatísticas de rede do host local"""

    def __init__(self, interface=None):
        self.interface = interface or self._detect_interface()
        self.last_stats = None
        self.last_time = None
        # Faz uma primeira coleta para inicializar os contadores
        self._warmup()

    def _detect_interface(self):
        """Detecta interface de rede ativa"""
        # Prioriza interface com IP da rede 192.168.20.x
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        for name, addresses in addrs.items():
            for addr in addresses:
                if (addr.family == socket.AF_INET and
                        addr.address.startswith("192.168.20") and
                        stats.get(name, None) and stats[name].isup):
                    return name

        # Fallback: interface up que não seja loopback
        for name, stat in stats.items():
            if stat.isup and name != "lo":
                return name
        return None

    def _warmup(self):
        """Primeira leitura para ter um baseline"""
        if not self.interface:
            return
        counters = psutil.net_io_counters(pernic=True).get(self.interface)
        if counters:
            self.last_stats = counters
            self.last_time = time.time()

    def collect(self):
        """Coleta estatísticas atuais de rede"""
        if not self.interface:
            return None

        current = psutil.net_io_counters(pernic=True).get(self.interface)
        now = time.time()
        if not current:
            return None

        result = {
            "timestamp": now,
            "interface": self.interface,
            "bytes_sent": current.bytes_sent,
            "bytes_recv": current.bytes_recv,
            "packets_sent": current.packets_sent,
            "packets_recv": current.packets_recv,
            "errors_in": current.errin,
            "errors_out": current.errout,
            "drop_in": current.dropin,
            "drop_out": current.dropout,
        }

        if self.last_stats and self.last_time:
            dt = now - self.last_time
            if dt > 0:
                bytes_delta = (
                    (current.bytes_sent - self.last_stats.bytes_sent) +
                    (current.bytes_recv - self.last_stats.bytes_recv)
                )
                pkts_delta = (
                    (current.packets_sent - self.last_stats.packets_sent) +
                    (current.packets_recv - self.last_stats.packets_recv)
                )
                result["bandwidth_bps"] = bytes_delta * 8 / dt
                result["packet_rate"] = pkts_delta / dt
            else:
                result["bandwidth_bps"] = 0
                result["packet_rate"] = 0
        else:
            result["bandwidth_bps"] = 0
            result["packet_rate"] = 0

        self.last_stats = current
        self.last_time = now
        return result

    def ping_host(self, target, count=4):
        """Executa ping e retorna latência média em ms"""
        param = "-n" if platform.system() == "Windows" else "-c"
        try:
            output = subprocess.check_output(
                ["ping", param, str(count), target],
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=15
            )
            for line in output.split("\n"):
                low = line.lower()
                if "min/avg/max" in low or "average" in low or "média" in low:
                    # formato tipico: rtt min/avg/max/mdev = 0.5/1.2/2.0/0.3 ms
                    if "=" in line:
                        nums_part = line.split("=")[-1].strip()
                        nums = [x.strip() for x in nums_part.replace("/", " ").split()
                                if x.replace(".", "").isdigit()]
                        if len(nums) >= 2:
                            return float(nums[1])  # avg
                        elif nums:
                            return float(nums[0])
            return None
        except Exception:
            return None


# ── Shared collector instance ────────────────────────────────────────────
collector = None


class AgentHandler(BaseHTTPRequestHandler):
    """Handler HTTP para requisições ao agente"""

    def log_message(self, format, *args):
        pass

    def _json_response(self, code, data):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/stats":
            stats = collector.collect()
            if stats:
                stats["hostname"] = socket.gethostname()
                try:
                    stats["ip_address"] = socket.gethostbyname(socket.gethostname())
                except Exception:
                    stats["ip_address"] = "unknown"
                self._json_response(200, stats)
            else:
                self._json_response(500, {"error": "no interface"})

        elif parsed.path == "/ping":
            target = params.get("target", [None])[0]
            if target:
                latency = collector.ping_host(target)
                self._json_response(200, {
                    "target": target,
                    "latency_ms": latency,
                    "success": latency is not None
                })
            else:
                self._json_response(400, {"error": "missing target param"})

        elif parsed.path == "/health":
            self._json_response(200, {
                "status": "ok",
                "hostname": socket.gethostname(),
                "interface": collector.interface,
            })

        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        """CORS preflight"""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        if self.path == "/generate_traffic":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length)
            try:
                data = json.loads(body)
                target = data.get("target")
                duration = data.get("duration", 10)
                threading.Thread(
                    target=self._flood_ping,
                    args=(target, duration),
                    daemon=True
                ).start()
                self._json_response(202, {"status": "started"})
            except Exception as e:
                self._json_response(400, {"error": str(e)})
        else:
            self.send_response(404)
            self.end_headers()

    @staticmethod
    def _flood_ping(target, duration):
        """Gera tráfego ICMP para teste"""
        param = "-n" if platform.system() == "Windows" else "-c"
        count = max(1, int(duration / 0.2))
        try:
            subprocess.run(
                ["ping", param, str(count), "-i", "0.2", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=duration + 5
            )
        except Exception:
            pass


def run_agent(host="0.0.0.0", port=AGENT_PORT, interface=None):
    global collector
    collector = NetworkStats(interface=interface)

    print("=" * 50)
    print("  Agente de Monitoramento de Rede")
    print("=" * 50)
    print(f"  Interface : {collector.interface}")
    print(f"  Hostname  : {socket.gethostname()}")
    print(f"  Porta     : {port}")
    print()
    print("  Endpoints:")
    print(f"    GET  /stats   — estatísticas de rede")
    print(f"    GET  /ping?target=<ip>  — latência")
    print(f"    GET  /health  — verificação")
    print(f"    POST /generate_traffic  — gerar tráfego")
    print()

    server = HTTPServer((host, port), AgentHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAgente encerrado.")
        server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Agente de monitoramento de rede")
    parser.add_argument("--interface", "-i", help="Interface de rede (ex: eth0, enp0s3)")
    parser.add_argument("--port", "-p", type=int, default=AGENT_PORT)
    args = parser.parse_args()
    run_agent(port=args.port, interface=args.interface)