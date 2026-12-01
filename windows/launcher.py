"""케이스 대시보드 실행기 (Windows 설치판).

바로가기에서 pythonw.exe 로 실행된다. 콘솔 창 없이 동작한다.
  launcher.py dashboard   대시보드를 켜고 브라우저로 연다 (이미 켜져 있으면 열기만)
  launcher.py stop        대시보드를 끈다
  launcher.py briefing    텍스트 브리핑을 만들어 메모장으로 연다
설정은 설치 폴더의 config.env 에서 읽는다.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent          # ...\CaseDashboard\app
ROOT = APP_DIR.parent                               # ...\CaseDashboard
CONFIG = ROOT / "config.env"
DATA = ROOT / "data"
PID_FILE = DATA / "dashboard.pid"
LOG_FILE = DATA / "dashboard.log"
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


def _python() -> str:
    """콘솔용 python.exe (자식 프로세스용). pythonw 로 실행돼도 같은 venv 를 쓴다."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        cand = exe.with_name("python.exe")
        if cand.exists():
            return str(cand)
    return str(exe)


def load_config() -> dict[str, str]:
    env: dict[str, str] = {}
    if CONFIG.exists():
        for raw in CONFIG.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            env[key.strip()] = os.path.expandvars(val.strip().strip('"'))
    return env


def build_env() -> dict[str, str]:
    cfg = load_config()
    env = dict(os.environ)
    env.update(cfg)
    export_dir = cfg.get("EXPORT_DIR") or str(Path.home() / "Downloads")
    if not cfg.get("TICKET_SOURCE"):
        env["TICKET_SOURCE"] = f"file:{export_dir}"
    env.setdefault("AI_PROVIDER", "none")
    env["SEEN_FILE"] = cfg.get("SEEN_FILE") or str(DATA / "seen.txt")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["STREAMLIT_SERVER_HEADLESS"] = "true"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    env["STREAMLIT_CLIENT_TOOLBAR_MODE"] = "minimal"
    return env


def port() -> int:
    try:
        return int(load_config().get("PORT", "8501"))
    except ValueError:
        return 8501


def listening(p: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", p)) == 0


def alert(msg: str, title: str = "케이스 대시보드") -> None:
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, title, 0x40)
    else:
        print(f"[{title}] {msg}")


def dashboard() -> int:
    p = port()
    url = f"http://localhost:{p}"
    if listening(p):
        webbrowser.open(url)
        return 0
    DATA.mkdir(parents=True, exist_ok=True)
    flags = CREATE_NO_WINDOW | DETACHED_PROCESS if os.name == "nt" else 0
    with open(LOG_FILE, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [_python(), "-m", "streamlit", "run", str(APP_DIR / "ui" / "app.py"),
             "--server.address", "127.0.0.1", "--server.port", str(p)],
            cwd=str(APP_DIR), env=build_env(), stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, creationflags=flags,
        )
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    for _ in range(60):  # 최대 30초 대기
        if proc.poll() is not None:
            break
        if listening(p):
            webbrowser.open(url)
            return 0
        time.sleep(0.5)
    alert(f"대시보드를 시작하지 못했습니다.\n로그: {LOG_FILE}")
    return 1


def stop() -> int:
    if not PID_FILE.exists():
        alert("켜져 있는 대시보드가 없습니다.")
        return 0
    pid = PID_FILE.read_text(encoding="utf-8").strip()
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)
    else:
        subprocess.run(["kill", pid], capture_output=True)
    PID_FILE.unlink(missing_ok=True)
    alert("대시보드를 껐습니다.")
    return 0


def briefing() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    out = DATA / "briefing.txt"
    flags = CREATE_NO_WINDOW if os.name == "nt" else 0
    with open(out, "w", encoding="utf-8") as f:
        rc = subprocess.run([_python(), "-m", "agent.briefing"], cwd=str(APP_DIR), env=build_env(),
                            stdout=f, stderr=subprocess.STDOUT, creationflags=flags).returncode
    if os.name == "nt":
        subprocess.Popen(["notepad.exe", str(out)])
    else:
        print(out.read_text(encoding="utf-8"))
    return rc


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "dashboard"
    actions = {"dashboard": dashboard, "stop": stop, "briefing": briefing}
    if cmd not in actions:
        alert(f"알 수 없는 명령: {cmd}")
        return 2
    return actions[cmd]()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
