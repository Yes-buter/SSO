"""一键启动 IdP（8000）、应用 A（8001）、应用 B（8002）。

用法：``python run_all.py``
行为：
- 以子进程分别启动三个服务；
- 轮询三个 /healthz 直到就绪，打印访问地址与演示账号；
- Ctrl+C 时统一回收全部子进程。
"""
from __future__ import annotations

import json
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SERVICES = [
    {
        "name": "认证中心 IdP",
        "module": "idp.main",
        "health": "http://sso.test:8000/healthz",
        "url": "http://sso.test:8000",
    },
    {
        "name": "应用 A",
        "module": "apps.app_a.main",
        "health": "http://app1.test:8001/healthz",
        "url": "http://app1.test:8001",
    },
    {
        "name": "应用 B",
        "module": "apps.app_b.main",
        "health": "http://app2.test:8002/healthz",
        "url": "http://app2.test:8002",
    },
]

READY_TIMEOUT_SECONDS = 45.0
POLL_INTERVAL_SECONDS = 0.5


def _probe(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1.0) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok"))
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return False


def _terminate(processes: list[subprocess.Popen]) -> None:
    for proc in processes:
        if proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
    deadline = time.time() + 5.0
    for proc in processes:
        if proc.poll() is None:
            remaining = max(0.0, deadline - time.time())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass


def main() -> int:
    processes: list[tuple[dict, subprocess.Popen]] = []

    try:
        for svc in SERVICES:
            proc = subprocess.Popen(
                [sys.executable, "-m", svc["module"]],
                cwd=str(ROOT),
            )
            processes.append((svc, proc))

        print("正在等待三个服务就绪 ...")
        deadline = time.time() + READY_TIMEOUT_SECONDS
        pending = {svc["name"]: svc for svc in SERVICES}
        failed: list[str] = []

        while pending and time.time() < deadline:
            for name in list(pending.keys()):
                svc = pending[name]
                if _probe(svc["health"]):
                    print(f"[就绪] {name}: {svc['url']}")
                    pending.pop(name)
                    continue
                proc = next((p for s, p in processes if s["name"] == name), None)
                if proc is not None and proc.poll() is not None:
                    failed.append(f"{name}（{svc['module']} 进程提前退出，退出码 {proc.returncode}）")
                    pending.pop(name)
            if pending:
                time.sleep(POLL_INTERVAL_SECONDS)

        for name in list(pending.keys()):
            failed.append(f"{name}（等待 {READY_TIMEOUT_SECONDS:.0f}s 后仍未就绪）")
            pending.pop(name)

        if failed:
            print("部分服务启动失败：")
            for item in failed:
                print(f"  - {item}")
            print("提示：请确认已配置 hosts，且对应模块已交付。")
            if len(failed) == len(SERVICES):
                return 1

        print()
        print("访问地址：")
        for svc in SERVICES:
            print(f"  {svc['name']}: {svc['url']}")
        print("演示账号：")
        print("  alice / Alice@123456（普通用户）")
        print("  admin / Admin@123456（管理员）")
        print()
        print("按 Ctrl+C 停止全部服务。")

        while True:
            alive = [proc for _svc, proc in processes if proc.poll() is None]
            if not alive:
                print("全部服务进程已退出。")
                return 0
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n正在停止服务 ...")
        return 0
    finally:
        _terminate([proc for _svc, proc in processes])


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)
    sys.exit(main())
