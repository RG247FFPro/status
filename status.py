#!/usr/bin/env python3
"""RG sMT Cloud status server. Sirf Python 3 chahiye, koi pip install nahi."""
import json, os, shutil, socket, struct, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ===== YAHAN APNI DETAILS BHARO =====
WEBSITE_URL = "https://example.com"   # aapki website
MC_HOST = "127.0.0.1"                 # Minecraft isi VPS par hai to aise hi rehne do
MC_PORT = 25565                       # Java Edition port
PUBLIC_MC_ADDRESS = "play.example.com"  # players ko dikhne wala address
PORT = 8080
# ====================================

HERE = os.path.dirname(os.path.abspath(__file__))
cache, lock = {"t": 0, "data": None}, threading.Lock()

def website():
    start = time.time()
    try:
        req = urllib.request.Request(WEBSITE_URL, headers={"User-Agent": "RG-Status"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return {"online": True, "code": r.status, "ms": int((time.time() - start) * 1000)}
    except urllib.error.HTTPError as e:
        return {"online": False, "code": e.code}
    except Exception:
        return {"online": False}

def cpu_times():
    with open("/proc/stat") as f:
        v = [int(x) for x in f.readline().split()[1:9]]
    return sum(v), v[3] + v[4]

def vps():
    t1, i1 = cpu_times(); time.sleep(0.5); t2, i2 = cpu_times()
    with open("/proc/meminfo") as f:
        m = {l.split(":")[0]: int(l.split()[1]) for l in f}
    d = shutil.disk_usage("/")
    with open("/proc/uptime") as f:
        up = int(float(f.read().split()[0]))
    return {"online": True,
            "cpu": round(100 * (1 - (i2 - i1) / max(t2 - t1, 1))),
            "ram": round(100 * (1 - m["MemAvailable"] / m["MemTotal"])),
            "disk": round(100 * d.used / d.total),
            "uptime": up}

def varint(n):
    out = b""
    while True:
        b, n = n & 0x7F, n >> 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out

def read_varint(f):
    n = 0
    for i in range(5):
        b = f.read(1)[0]
        n |= (b & 0x7F) << (7 * i)
        if not b & 0x80:
            return n
    raise ValueError("bad varint")

def minecraft():
    try:
        start = time.time()
        with socket.create_connection((MC_HOST, MC_PORT), timeout=5) as s:
            host = MC_HOST.encode()
            hs = b"\x00" + varint(767) + varint(len(host)) + host + struct.pack(">H", MC_PORT) + b"\x01"
            s.sendall(varint(len(hs)) + hs + b"\x01\x00")
            f = s.makefile("rb")
            read_varint(f); read_varint(f)
            info = json.loads(f.read(read_varint(f)))
        return {"online": True, "players": info["players"]["online"],
                "max": info["players"]["max"], "version": info["version"]["name"],
                "ms": int((time.time() - start) * 1000)}
    except Exception:
        return {"online": False}

def status():
    with lock:  # 15 sec cache, taaki server par load na pade
        if time.time() - cache["t"] > 15:
            cache["data"] = {"website": website(), "vps": vps(), "minecraft": minecraft(),
                             "address": PUBLIC_MC_ADDRESS, "checked": int(time.time())}
            cache["t"] = time.time()
        return cache["data"]

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/status":
            body, kind = json.dumps(status()).encode(), "application/json"
        elif path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                body, kind = f.read(), "text/html; charset=utf-8"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    print(f"Status page: http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
