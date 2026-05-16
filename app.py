from flask import Flask, jsonify, request, render_template_string
import psutil, os, subprocess, shutil, time, threading, json
from datetime import datetime
from pathlib import Path

app = Flask(__name__)

# ─── Filesystem root ───────────────────────────────────────────────────────────
FS_ROOT = Path(os.path.expanduser("~")) / "OS_Filesystem"
FS_ROOT.mkdir(exist_ok=True)

# ─── HTML (loaded from same folder) ────────────────────────────────────────────
with open(os.path.join(os.path.dirname(__file__), "index.html"), encoding="utf-8") as f:
    HTML_TEMPLATE = f.read()

@app.route("/")
def index():
    return HTML_TEMPLATE

# ══════════════════════════════════════════════════════════════════════
#  PROCESS MANAGEMENT
# ══════════════════════════════════════════════════════════════════════
@app.route("/api/processes")
def get_processes():
    procs = []
    for p in psutil.process_iter(["pid", "name", "status", "cpu_percent", "memory_percent", "create_time"]):
        try:
            info = p.info
            procs.append({
                "pid": info["pid"],
                "name": info["name"],
                "status": info["status"],
                "cpu": round(info["cpu_percent"] or 0, 1),
                "mem": round(info["memory_percent"] or 0, 2),
                "started": datetime.fromtimestamp(info["create_time"]).strftime("%H:%M:%S") if info["create_time"] else "—"
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x["cpu"], reverse=True)
    return jsonify(procs[:50])

@app.route("/api/process/kill/<int:pid>", methods=["POST"])
def kill_process(pid):
    try:
        psutil.Process(pid).terminate()
        return jsonify({"ok": True, "msg": f"Process {pid} terminated"})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

# ══════════════════════════════════════════════════════════════════════
#  MEMORY MANAGEMENT
# ══════════════════════════════════════════════════════════════════════
@app.route("/api/memory")
def get_memory():
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    return jsonify({
        "total": vm.total,
        "used": vm.used,
        "free": vm.available,
        "percent": vm.percent,
        "swap_total": sw.total,
        "swap_used": sw.used,
        "swap_percent": sw.percent,
        "total_gb": round(vm.total / 1e9, 1),
        "used_gb": round(vm.used / 1e9, 2),
        "free_gb": round(vm.available / 1e9, 2),
    })

# ══════════════════════════════════════════════════════════════════════
#  FILE SYSTEM
# ══════════════════════════════════════════════════════════════════════
def safe_path(rel):
    p = (FS_ROOT / rel).resolve()
    if not str(p).startswith(str(FS_ROOT)):
        raise ValueError("Access denied")
    return p

@app.route("/api/files")
def list_files():
    rel = request.args.get("path", "")
    try:
        p = safe_path(rel)
        items = []
        for entry in sorted(p.iterdir(), key=lambda e: (e.is_file(), e.name.lower())):
            stat = entry.stat()
            items.append({
                "name": entry.name,
                "type": "file" if entry.is_file() else "folder",
                "size": stat.st_size if entry.is_file() else None,
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "path": str(entry.relative_to(FS_ROOT))
            })
        return jsonify({"items": items, "current": rel or "/"})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/files/create", methods=["POST"])
def create_file_route():
    data = request.json
    try:
        p = safe_path(data["path"])
        if data.get("type") == "folder":
            p.mkdir(parents=True, exist_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data.get("content", ""))
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/files/delete", methods=["POST"])
def delete_file_route():
    data = request.json
    try:
        p = safe_path(data["path"])
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/files/read")
def read_file_route():
    rel = request.args.get("path", "")
    try:
        p = safe_path(rel)
        return jsonify({"content": p.read_text(errors="replace")})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/files/write", methods=["POST"])
def write_file_route():
    data = request.json
    try:
        p = safe_path(data["path"])
        p.write_text(data["content"])
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

# ══════════════════════════════════════════════════════════════════════
#  I/O DEVICES
# ══════════════════════════════════════════════════════════════════════
@app.route("/api/io")
def get_io():
    disks = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            disks.append({
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(usage.total / 1e9, 1),
                "used_gb": round(usage.used / 1e9, 1),
                "free_gb": round(usage.free / 1e9, 1),
                "percent": usage.percent
            })
        except PermissionError:
            pass

    net = psutil.net_io_counters()
    net_if = []
    for name, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family == 2:
                net_if.append({"name": name, "ip": a.address})
                break

    cpu_freq = psutil.cpu_freq()
    return jsonify({
        "disks": disks,
        "network": {
            "sent_mb": round(net.bytes_sent / 1e6, 1),
            "recv_mb": round(net.bytes_recv / 1e6, 1),
            "interfaces": net_if
        },
        "cpu": {
            "cores_physical": psutil.cpu_count(logical=False),
            "cores_logical": psutil.cpu_count(logical=True),
            "freq_mhz": round(cpu_freq.current) if cpu_freq else 0,
            "percent_per_core": psutil.cpu_percent(percpu=True)
        },
        "battery": (lambda b: {"percent": b.percent, "plugged": b.power_plugged} if b else None)(psutil.sensors_battery())
    })

# ══════════════════════════════════════════════════════════════════════
#  TERMINAL
# ══════════════════════════════════════════════════════════════════════
BLOCKED = ["rm -rf /", "format", "del /f /s /q c:\\", "shutdown", "reboot", ":(){:|:&};:"]

@app.route("/api/terminal", methods=["POST"])
def terminal():
    cmd = request.json.get("cmd", "").strip()
    if not cmd:
        return jsonify({"output": ""})
    for b in BLOCKED:
        if b in cmd.lower():
            return jsonify({"output": f"[BLOCKED] Command not allowed: {b}"})
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            timeout=10, cwd=str(FS_ROOT)
        )
        out = result.stdout + result.stderr
        return jsonify({"output": out or "(no output)"})
    except subprocess.TimeoutExpired:
        return jsonify({"output": "[ERROR] Command timed out (10s)"})
    except Exception as e:
        return jsonify({"output": f"[ERROR] {e}"})

# ══════════════════════════════════════════════════════════════════════
#  SYSTEM STATS (dashboard header)
# ══════════════════════════════════════════════════════════════════════
@app.route("/api/stats")
def stats():
    return jsonify({
        "cpu": psutil.cpu_percent(interval=0.2),
        "mem": psutil.virtual_memory().percent,
        "uptime": str(datetime.now() - datetime.fromtimestamp(psutil.boot_time())).split(".")[0],
        "processes": len(psutil.pids()),
        "time": datetime.now().strftime("%H:%M:%S"),
        "hostname": os.uname().nodename if hasattr(os, "uname") else os.environ.get("COMPUTERNAME", "OS-Sim")
    })

if __name__ == "__main__":
    print("\n" + "="*50)
    print("  🖥️  OS Simulator — Running!")
    print("  Open: http://127.0.0.1:5000")
    print("="*50 + "\n")
    app.run(debug=False, port=5000)
