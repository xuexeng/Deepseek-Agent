#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Harness Lite · 容器桥接服务
让网页版 Harness Lite 的 Agent 模式跑在真实 Ubuntu 22.04 容器里。

用法（在你自己那台 Linux 上跑，只需要 python3，不需要装任何依赖）：

  # 1) 用 proot-distro（Termux / proot 环境，最轻）
  python3 harness-bridge.py --backend proot --distro ubuntu --port 8787

  # 2) 用 docker
  docker run -d --name harness-ubuntu ubuntu:22.04 sleep infinity
  python3 harness-bridge.py --backend docker --container harness-ubuntu --port 8787

  # 3) 直接本机 shell（不隔离，只是让网页能跑真实命令）
  python3 harness-bridge.py --backend local --port 8787

然后在网页「设置 → Agent 沙箱 → 远程 Ubuntu 22.04」里填 http://127.0.0.1:8787 。

注意：
- 默认只监听 127.0.0.1，局域网访问请显式加 --host 0.0.0.0，并务必加 --token。
- 这个服务能在容器里执行任意命令，别直接暴露到公网。
"""

import argparse
import json
import shlex
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CFG = {"backend": "auto", "distro": "ubuntu", "container": "harness-ubuntu",
       "workdir": "/root", "timeout": 120, "token": ""}


def detect_backend():
    if CFG["backend"] != "auto":
        return CFG["backend"]
    if subprocess.run(["bash", "-lc", "command -v proot-distro"], capture_output=True).returncode == 0:
        r = subprocess.run(["bash", "-lc", "proot-distro list 2>/dev/null | grep -q '\\[installed\\]'"],
                           capture_output=True)
        if r.returncode == 0:
            return "proot"
    if subprocess.run(["bash", "-lc", "command -v docker"], capture_output=True).returncode == 0:
        r = subprocess.run(["bash", "-lc", "docker inspect -f '{{.State.Running}}' %s 2>/dev/null"
                            % shlex.quote(CFG["container"])], capture_output=True, text=True)
        if r.stdout.strip() == "true":
            return "docker"
    return "local"


def build_argv(cmd):
    backend = detect_backend()
    if backend == "proot":
        argv = ["proot-distro", "login", CFG["distro"], "--", "bash", "-lc",
                "cd %s 2>/dev/null || cd /; %s" % (shlex.quote(CFG["workdir"]), cmd)]
    elif backend == "docker":
        argv = ["docker", "exec", "-i", CFG["container"], "bash", "-lc",
                "cd %s 2>/dev/null || cd /; %s" % (shlex.quote(CFG["workdir"]), cmd)]
    else:
        argv = ["bash", "-lc", "cd %s 2>/dev/null || cd /; %s" % (shlex.quote(CFG["workdir"]), cmd)]
    return backend, argv


def run_command(cmd, timeout):
    backend, argv = build_argv(cmd)
    t0 = time.time()
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return {"ok": True, "stdout": p.stdout[-400000:], "stderr": p.stderr[-100000:],
                "code": p.returncode, "backend": backend, "elapsed": round(time.time() - t0, 3)}
    except subprocess.TimeoutExpired as e:
        return {"ok": False, "stdout": (e.stdout or "") if isinstance(e.stdout, str) else "",
                "stderr": "命令超时（%ss）已被打断" % timeout, "code": 124,
                "backend": backend, "elapsed": round(time.time() - t0, 3)}
    except FileNotFoundError as e:
        return {"ok": False, "stdout": "", "stderr": "找不到后端程序：%s" % e, "code": 127,
                "backend": backend, "elapsed": 0}


class Handler(BaseHTTPRequestHandler):
    server_version = "HarnessBridge/1.0"

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Harness-Token")
        self.send_header("Access-Control-Max-Age", "86400")
        # 允许从 https 页面（如 GitHub Pages）请求本机 http 服务
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self):
        if not CFG["token"]:
            return True
        got = self.headers.get("X-Harness-Token") or ""
        if not got:
            got = (self.headers.get("Authorization") or "").replace("Bearer ", "")
        return got == CFG["token"]

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/health"):
            backend = detect_backend()
            info = {"ok": True, "backend": backend, "distro": CFG["distro"],
                    "container": CFG["container"], "workdir": CFG["workdir"]}
            if backend == "local":
                info["warn"] = "当前是本机 shell 模式，没有容器隔离"
            try:
                info.update(run_command("cat /etc/os-release | head -2; echo; uname -sr", 15))
            except Exception as e:
                info["probe_error"] = str(e)
            self._json(info)
        else:
            self._json({"ok": False, "error": "GET /health 或 POST /exec"}, 404)

    def do_POST(self):
        if not self.path.startswith("/exec"):
            self._json({"ok": False, "error": "POST /exec"}, 404)
            return
        if not self._auth_ok():
            self._json({"ok": False, "stderr": "token 不匹配", "code": 403}, 403)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            self._json({"ok": False, "stderr": "参数不是合法 JSON：%s" % e}, 400)
            return
        cmd = (payload.get("command") or "").strip()
        if not cmd:
            self._json({"ok": False, "stderr": "command 为空", "code": 1}, 400)
            return
        timeout = int(payload.get("timeout") or CFG["timeout"])
        timeout = max(5, min(timeout, 600))
        result = run_command(cmd, timeout)
        self._json(result)

    def log_message(self, fmt, *args):
        sys.stderr.write("[bridge] " + (fmt % args) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Harness Lite 容器桥接服务")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--backend", default="auto", choices=["auto", "proot", "docker", "local"])
    ap.add_argument("--distro", default="ubuntu", help="proot-distro 里的发行版名，例如 ubuntu")
    ap.add_argument("--container", default="harness-ubuntu", help="docker 容器名")
    ap.add_argument("--workdir", default="/root", help="命令默认工作目录")
    ap.add_argument("--timeout", type=int, default=120, help="单条命令默认超时（秒）")
    ap.add_argument("--token", default="", help="可选访问口令，非本机访问强烈建议设置")
    a = ap.parse_args()
    CFG.update({k: getattr(a, k) for k in ("backend", "distro", "container", "workdir", "timeout", "token")})

    backend = detect_backend()
    print("Harness Bridge 启动：http://%s:%d  backend=%s" % (a.host, a.port, backend))
    if backend == "local":
        print("！警告：没找到 proot-distro / docker，回落为本机 shell，没有隔离。")
    print("健康检查： curl http://%s:%d/health" % (a.host, a.port))
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
