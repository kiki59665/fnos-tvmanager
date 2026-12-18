#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""飞牛电视管家 - 本机后端服务
只监听 127.0.0.1，由飞牛 nginx 的 CGI 入口反代 /api。
提供：HDMI/画面服务状态、看门狗状态、一键恢复画面、日志查看、过扫描缩放校正。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

def read_app_version():
    candidates = []
    try:
        candidates.append(Path(__file__).resolve().parents[2] / "manifest")
    except Exception:
        pass
    candidates.append(Path("/var/apps/tvmanager/manifest"))
    for p in candidates:
        try:
            if p.exists():
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip().startswith("version") and "=" in line:
                        v = line.split("=", 1)[1].strip()
                        if v:
                            return v
        except Exception:
            pass
    return "1.0.4"


VERSION = read_app_version()
BASE_ENV = os.environ.copy()
BASE_ENV["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
DISPLAY_LOCK = threading.Lock()
CONFIG_LOCK = threading.Lock()
APPLIED_KEY = ""
DATA_DIR = Path("/tmp/tvmanager")
WEB_DIR = Path(".")

GUI_LOG = "/tmp/tv-gui.log"
GUARD_LOG = "/tmp/tv-guard.log"
NO_BLANK_CONF = "/etc/X11/xorg.conf.d/10-no-blank.conf"
TV_GUI_SCRIPT = "/usr/local/bin/tv-gui.sh"
TV_GUARD_SCRIPT = "/usr/local/bin/tv-guard.sh"


def run_cmd(cmd, timeout=3, env=None):
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=env or BASE_ENV,
        )
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except FileNotFoundError:
        return 127, "", "command not found"
    except Exception as exc:  # pragma: no cover
        return 1, "", str(exc)


def read_text(path, limit=None):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = f.read(limit) if limit else f.read()
        return data.strip()
    except Exception:
        return ""


def read_tail(path, lines=140, fallback="（暂无日志）"):
    try:
        if not os.path.exists(path):
            return fallback
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            rows = f.readlines()
        if not rows:
            return fallback
        return "".join(rows[-lines:]).strip() or fallback
    except Exception as exc:
        return "读取日志失败：%s" % exc


def display_env():
    env = BASE_ENV.copy()
    env["DISPLAY"] = ":0"
    env["HOME"] = "/root"
    if os.path.exists("/root/.Xauthority"):
        env["XAUTHORITY"] = "/root/.Xauthority"
    return env


def detect_hdmi():
    candidates = []
    for status_file in sorted(glob.glob("/sys/class/drm/card*-HDMI-A-*/status")):
        connector = os.path.basename(os.path.dirname(status_file))
        card, _, iface = connector.partition("-")
        output_name = iface.replace("HDMI-A-", "HDMI-")
        status = read_text(status_file).lower() or "unknown"
        candidates.append({
            "connector": connector,
            "card": card,
            "output": output_name,
            "status": status,
            "connected": status == "connected",
        })
    if not candidates:
        return {
            "connector": "card1-HDMI-A-1",
            "card": "card1",
            "output": "HDMI-1",
            "status": "not-found",
            "connected": False,
        }
    for c in candidates:
        if c["connected"]:
            return c
    for c in candidates:
        if c["card"] == "card1":
            return c
    return candidates[0]


def pids_of_file(comm):
    pids = []
    try:
        for d in glob.glob("/proc/[0-9]*"):
            try:
                c = read_text(os.path.join(d, "comm"))
                if c == comm:
                    pids.append(int(os.path.basename(d)))
            except Exception:
                pass
    except Exception:
        pass
    return pids


def proc_pids(args):
    rc, out, _ = run_cmd(["pgrep"] + args, timeout=2)
    if rc != 0 or not out:
        return []
    pids = []
    for line in out.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def xorg_pid():
    pids = pids_of_file("Xorg")
    return pids[0] if pids else 0


def kiosk_running():
    return bool(proc_pids(["-f", "firefox-esr --kiosk"]))


def service_active(name):
    rc, out, _ = run_cmd(["systemctl", "is-active", name], timeout=2)
    return out.strip() == "active"


def service_state(name):
    rc, out, _ = run_cmd(["systemctl", "is-active", name], timeout=2)
    state = out.strip() or "unknown"
    return state


def current_resolution(output_name):
    rc, out, _ = run_cmd(
        ["timeout", "2", "xrandr", "--display", ":0", "--current"],
        timeout=4,
        env=display_env(),
    )
    if rc == 0 and out:
        for line in out.splitlines():
            if output_name in line:
                m = re.search(r"(\d{3,5})x(\d{3,5})\+(-?\d+)\+(-?\d+)", line)
                if m:
                    return "%s × %s" % (m.group(1), m.group(2))
                m = re.search(r"\b(\d{3,5})x(\d{3,5})\b", line)
                if m:
                    return "%s × %s" % (m.group(1), m.group(2))
        m = re.search(r"current\s+(\d+)\s*x\s*(\d+)", out)
        if m:
            return "%s × %s" % (m.group(1), m.group(2))
    # fallback: 显示器未连接时仍尝试读取 X 当前模式
    for line in (out or "").splitlines():
        if "*" in line:
            m = re.search(r"(\d{3,5})x(\d{3,5})", line)
            if m:
                return "%s × %s" % (m.group(1), m.group(2))
    return "--"


def get_audio_info():
    # 优先读 ELD 里的显示设备名称（例如 skyworth TV）
    for mon in sorted(glob.glob("/proc/asound/card*/eld#*/monitor_name")):
        name = read_text(mon)
        if name and name.lower() != "unknown":
            return "HDMI · %s" % name
    rc, out, _ = run_cmd(["aplay", "-l"], timeout=2)
    if rc == 0 and out:
        for line in out.splitlines():
            if "hdmi" in line.lower():
                brackets = re.findall(r"\[([^\]]+)\]", line)
                dev = brackets[-1] if brackets else line.strip()
                if dev.lower().startswith("hdmi"):
                    return dev
                return "HDMI · %s" % dev
    if os.path.exists("/etc/asound.conf"):
        return "HDMI 直出（已配置）"
    return "未检测到 HDMI 音频"


def config_path():
    return DATA_DIR / "config.json"


def read_config():
    default = {"scale": 100, "rgb_full": False}
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        scale = int(data.get("scale", 100))
        scale = max(90, min(100, scale))
        rgb_full = bool(data.get("rgb_full", False))
        return {"scale": scale, "rgb_full": rgb_full}
    except Exception:
        return default


def save_config(cfg):
    global APPLIED_KEY
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = config_path().with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path())
    except Exception:
        pass


def apply_xrandr(scale, rgb_full, output_name):
    """把缩放和 RGB Full 设置应用到当前 X 会话；返回 (ok, message)"""
    scale = max(90, min(100, int(scale)))
    if not xorg_pid():
        return False, "画面服务尚未启动（Xorg 未运行），请先打开电视并稍等几秒"
    env = display_env()
    if scale >= 100:
        rc, out, err = run_cmd(
            ["timeout", "3", "xrandr", "--display", ":0", "--output", output_name,
             "--transform", "1,0,0,0,1,0,0,0,1"],
            timeout=5,
            env=env,
        )
    else:
        f = scale / 100.0
        off = (1.0 - f) / 2.0
        matrix = "%.4f,0,%.4f,0,%.4f,%.4f,0,0,1" % (f, off, f, off)
        rc, out, err = run_cmd(
            ["timeout", "3", "xrandr", "--display", ":0", "--output", output_name,
             "--transform", matrix],
            timeout=5,
            env=env,
        )
    if rc != 0:
        msg = (err or out or "未知错误").replace("\n", " ")
        return False, "xrandr 设置失败：%s" % msg[:180]

    rgb_note = ""
    try:
        value = "Full" if rgb_full else "Automatic"
        rc2, out2, err2 = run_cmd(
            ["timeout", "3", "xrandr", "--display", ":0", "--output", output_name,
             "--set", "Broadcast RGB", value],
            timeout=5,
            env=env,
        )
        if rc2 != 0:
            rgb_note = "；当前显卡驱动不支持 RGB 切换（忽略）"
    except Exception:
        rgb_note = ""
    return True, ("已应用 %d%% 缩放" % scale) + rgb_note


def build_state():
    conn = detect_hdmi()
    xpid = xorg_pid()
    kiosk = kiosk_running()
    guard = service_active("tv-guard.service")
    gui_state = service_state("tv-gui.service")
    resolution = current_resolution(conn["output"]) if (conn["connected"] and xpid) else "--"
    audio = get_audio_info()
    cfg = read_config()
    guard_tail = read_tail(GUARD_LOG, 1, "")

    checks = [
        {"key": "script", "label": "电视脚本", "ok": os.path.exists(TV_GUI_SCRIPT)},
        {"key": "no_blank", "label": "Xorg 防黑屏", "ok": os.path.exists(NO_BLANK_CONF)},
        {"key": "watchdog", "label": "看门狗服务", "ok": guard and os.path.exists(TV_GUARD_SCRIPT)},
    ]
    display_ready = bool(conn["connected"] and xpid and kiosk)
    env_ready = all(c["ok"] for c in checks)
    if not env_ready:
        status_key = "not_ready"
        status_title = "电视管家已安装，但底层环境未部署"
        status_sub = "本应用只负责查看和控制；请先部署 tv-gui.sh、tv-guard.sh、看门狗服务和 Xorg 防黑屏配置。"
    elif display_ready:
        status_key = "live"
        status_title = "电视画面正在运行"
        status_sub = "HDMI 已连接，画面和声音由飞牛自动输出。"
    elif conn["connected"]:
        status_key = "starting"
        status_title = "电视已连接，正在拉起画面"
        status_sub = "看门狗每 5 秒巡检，通常几秒内就会自动出现画面。"
    else:
        status_key = "standby"
        status_title = "等待电视开机"
        status_sub = "电视关闭或未切到飞牛 HDMI 口时显示未连接，属于正常待机。"

    return {
        "ok": True,
        "version": VERSION,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tv": {
            "connected": bool(conn["connected"]),
            "connector": conn["connector"],
            "output": conn["output"],
            "status": conn["status"],
            "xorg": bool(xpid),
            "xorg_pid": xpid,
            "kiosk": kiosk,
            "resolution": resolution,
            "audio": audio,
            "display_ready": display_ready,
            "status_key": status_key,
            "status_title": status_title,
            "status_sub": status_sub,
        },
        "services": {
            "guard": bool(guard),
            "tv_gui": gui_state,
        },
        "settings": {
            "scale": cfg["scale"],
            "rgb_full": cfg["rgb_full"],
        },
        "checks": checks,
        "last_event": guard_tail[:200],
    }


def logs_text(kind):
    if kind == "gui":
        return read_tail(GUI_LOG, 160, "（暂无画面日志）")
    if kind == "guard":
        return read_tail(GUARD_LOG, 160, "（暂无看门狗日志）")
    if kind == "app":
        return read_tail(str(DATA_DIR / "tvmanager.log"), 160, "（暂无管家日志）")
    if kind == "services":
        rc, out, err = run_cmd(
            ["journalctl", "-u", "tv-gui.service", "-u", "tv-guard.service",
             "-n", "100", "--no-pager", "-o", "short-iso"],
            timeout=4,
        )
        return out or err or "（暂无 systemd 日志）"
    return "未知日志类型"


def do_action(payload):
    global APPLIED_KEY
    action = str(payload.get("action", "")).strip()

    if action in ("restart_tv", "start_tv"):
        if not os.path.exists(TV_GUI_SCRIPT):
            return False, "未检测到 /usr/local/bin/tv-gui.sh，请先部署底层的电视输出环境。"
        rc, out, err = run_cmd(["systemctl", "restart", "--no-block", "tv-gui.service"], timeout=5)
        if rc != 0:
            return False, "画面服务重启失败：%s" % (err or out or "未知错误")[:160]
        return True, "已发送「重新拉起画面」指令，看门狗会配合自愈。"

    if action == "restart_guard":
        if not os.path.exists(TV_GUARD_SCRIPT):
            return False, "未检测到 /usr/local/bin/tv-guard.sh，请先部署底层的电视输出环境。"
        rc, out, err = run_cmd(["systemctl", "restart", "--no-block", "tv-guard.service"], timeout=5)
        if rc != 0:
            return False, "看门狗重启失败：%s" % (err or out or "未知错误")[:160]
        return True, "看门狗服务已重启。"

    if action == "apply_display":
        try:
            scale = int(payload.get("scale", 100))
        except Exception:
            scale = 100
        scale = max(90, min(100, scale))
        rgb_full = bool(payload.get("rgb_full", False))
        conn = detect_hdmi()
        if not conn["connected"]:
            return False, "电视当前未连接（HDMI 未检测到），请先打开电视并切到飞牛 HDMI 口。"
        with DISPLAY_LOCK:
            ok, msg = apply_xrandr(scale, rgb_full, conn["output"])
        if not ok:
            return False, msg
        save_config({"scale": scale, "rgb_full": rgb_full})
        xpid = xorg_pid()
        APPLIED_KEY = "%s:%d:%d" % (xpid, scale, 1 if rgb_full else 0)
        return True, msg

    if action == "reset_display":
        conn = detect_hdmi()
        if not conn["connected"]:
            save_config({"scale": 100, "rgb_full": False})
            return True, "已恢复默认设置；当前电视未连接，下次开电视时生效。"
        with DISPLAY_LOCK:
            ok, msg = apply_xrandr(100, False, conn["output"])
        if not ok:
            return False, msg
        save_config({"scale": 100, "rgb_full": False})
        xpid = xorg_pid()
        APPLIED_KEY = "%s:100:0" % xpid
        return True, "已恢复原始画面（100%）和自动 RGB。"

    return False, "未知操作"


def watcher_loop():
    global APPLIED_KEY
    while True:
        try:
            cfg = read_config()
            scale = cfg["scale"]
            rgb_full = cfg["rgb_full"]
            if scale == 100 and not rgb_full:
                time.sleep(5)
                continue
            conn = detect_hdmi()
            xpid = xorg_pid()
            if conn["connected"] and xpid:
                key = "%s:%d:%d" % (xpid, scale, 1 if rgb_full else 0)
                if key != APPLIED_KEY:
                    with DISPLAY_LOCK:
                        ok, _ = apply_xrandr(scale, rgb_full, conn["output"])
                    if ok:
                        APPLIED_KEY = key
        except Exception:
            pass
        time.sleep(5)


class Handler(BaseHTTPRequestHandler):
    server_version = "TVManager/" + VERSION

    def log_message(self, fmt, *args):
        # 保持安静，避免 5 秒轮询把日志刷爆
        return

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/state":
                self.send_json(build_state())
                return
            if path == "/api/logs":
                qs = parse_qs(parsed.query)
                kind = (qs.get("type") or ["gui"])[0]
                if kind not in ("gui", "guard", "services", "app"):
                    kind = "gui"
                self.send_json({"ok": True, "type": kind, "text": logs_text(kind),
                                "updated": time.strftime("%Y-%m-%d %H:%M:%S")})
                return
            if path == "/api/health":
                self.send_json({"ok": True, "version": VERSION})
                return
            if path in ("/", "/index.html"):
                self.send_json({"ok": True, "message": "请通过飞牛应用中心打开飞牛电视管家"})
                return
            self.send_json({"ok": False, "error": "not found"}, 404)
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, 500)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/action":
            self.send_json({"ok": False, "error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0 or length > 65536:
                self.send_json({"ok": False, "error": "请求体过大或为空"}, 400)
                return
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            ok, msg = do_action(payload if isinstance(payload, dict) else {})
            self.send_json({"ok": bool(ok), "message": msg})
        except json.JSONDecodeError:
            self.send_json({"ok": False, "error": "JSON 格式错误"}, 400)
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, 500)


def main():
    global DATA_DIR, WEB_DIR
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18787)
    parser.add_argument("--data-dir", default="/tmp/tvmanager")
    parser.add_argument("--web-dir", default=".")
    parser.add_argument("--appdir", default=".")
    args = parser.parse_args()

    DATA_DIR = Path(args.data_dir)
    WEB_DIR = Path(args.web_dir)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    t = threading.Thread(target=watcher_loop, daemon=True)
    t.start()

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
