"""仅串行启动明确提交的任务。例：python -I -B scripts/排队运行.py -- dotnet build"""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import time

import win32event as event


STATUS = Path(__file__).resolve().parents[1] / "runtime" / "负载监控状态.json"
MUTEX = r"Local\LoadGuard.BatchQueue.v1"


def ready(state, now):
    """至少三次连续有效读数有余量，避免沿用旧监控留下的快照。"""
    if not isinstance(state, dict):
        return False
    if (state.get("状态") != "监控中" or state.get("异常") or state.get("重启倒计时") is not None
            or state.get("风险等级") != "正常" or state.get("加急原因") != ""):
        return False
    # 即使机器仍有余量，也等已识别的大型压缩退出后再放行新作业。
    if state.get("大型压缩数") != 0 or (state.get("显卡热点") or 0) >= 95:
        return False
    rows = state.get("采样记录")
    if not isinstance(rows, list) or len(rows) < 3:
        return False
    last = None
    for row in rows[-3:]:
        if not isinstance(row, list) or len(row) != 5 or not all(type(v) in (int, float) for v in row[1:]):
            return False
        stamp, cpu, gpu, free, commit = row
        at = datetime.fromisoformat(stamp)
        if last and not 0 < (at - last).total_seconds() <= 8:
            return False
        if not (0 <= cpu < 80 and 0 <= gpu < 85 and free > 4 and 0 <= commit < 85):
            return False
        last = at
    return 0 <= (now - last).total_seconds() <= 10


def run(command):
    lock = event.CreateMutex(None, False, MUTEX)
    try:
        print("正在排队，等待前一任务完成及负载回落。等待中可按 Ctrl+C 取消。", flush=True)
        while event.WaitForSingleObject(lock, 500) == event.WAIT_TIMEOUT:
            pass
        try:
            while True:
                try:
                    state = json.loads(STATUS.read_text(encoding="utf-8"))
                    if ready(state, datetime.now()):
                        break
                except (OSError, ValueError, TypeError, AttributeError, KeyError):
                    pass
                time.sleep(2)
            print("负载允许，正在启动任务。", flush=True)
            return subprocess.call(command)
        finally:
            event.ReleaseMutex(lock)
    finally:
        lock.Close()


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "--":
        sys.exit(__doc__)
    try:
        sys.exit(run(sys.argv[2:]))
    except KeyboardInterrupt:
        sys.exit(130)
