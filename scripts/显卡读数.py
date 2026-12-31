"""独立、只读的 AMD ADL 采样。驱动调用异常或卡住时主监控仍可使用 PDH。"""
import ctypes as ct
import json
from pathlib import Path
import subprocess
import sys
import threading
import time


def read_amd():
    # AMD display-library/include/adl_defines.h 与 adl_structures.h。
    # 只从 System32 加载 64 位驱动。一个物理适配器可能对应多个输出。
    dll = ct.WinDLL("atiadlxx.dll", winmode=0x800)
    context = ct.c_void_p()
    if dll.ADL2_Main_Control_Create(ct.cdll.msvcrt.malloc, 1, ct.byref(context)):
        return
    try:
        count = ct.c_int()
        if dll.ADL2_Adapter_NumberOfAdapters_Get(context, ct.byref(count)):
            return
        adapters = {}
        for i in range(min(64, count.value)):
            identity = ct.c_int()
            if not dll.ADL2_Adapter_ID_Get(context, i, ct.byref(identity)):
                adapters.setdefault(identity.value, i)
        for _ in sys.stdin:
            values = {}
            for i in adapters.values():
                # ADLPMLogDataOutput 为 size 和 256 对 (supported, value)。
                data = (ct.c_int * 513)()
                data[0] = ct.sizeof(data)
                if dll.ADL2_New_QueryPMLogData_Get(context, i, ct.byref(data)):
                    continue
                for sensor, key, maximum in ((8, "edge", 150), (27, "hotspot", 150), (73, "board", 1500)):
                    supported, value = data[2*sensor+1:2*sensor+3]
                    if supported and 0 < value <= maximum:
                        values[key] = max(values.get(key, 0), value)
            print(json.dumps(values), flush=True)
    finally:
        dll.ADL2_Main_Control_Destroy(context)


class Sensors:
    def __init__(self):
        self.last = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._poll, daemon=True)
        self.thread.start()

    def _poll(self):
        exe = Path(sys.executable).with_name("python.exe")
        try:
            with subprocess.Popen([str(exe), "-I", "-B", str(Path(__file__).resolve())],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as child:
                self.child = child
                while not self.stop.is_set():
                    start = time.monotonic()
                    child.stdin.write(b"\n")
                    child.stdin.flush()
                    line = child.stdout.readline()
                    if not line:
                        return
                    self.last = start, json.loads(line)
                    self.stop.wait(5)
        except (OSError, ValueError):
            return

    def latest(self):
        sample = self.last
        return sample[1] if sample and time.monotonic() - sample[0] < 10 else {}

    def close(self):
        self.stop.set()
        self.thread.join(1)
        child = getattr(self, "child", None)
        if child and child.poll() is None:
            child.terminate()  # 只回收自己的只读探针。


if __name__ == "__main__":
    try:
        read_amd()
    except (OSError, AttributeError):
        pass
