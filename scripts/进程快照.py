"""Windows 只读进程采样。接口不可用、数据不完整或 PID 更换时交由调用方整轮重查。"""
import ctypes as ct
from ctypes import wintypes as wt
from datetime import datetime, timedelta, timezone
import os

import win32api
import win32con


class _String(ct.Structure):
    _fields_ = [("length", wt.USHORT), ("capacity", wt.USHORT), ("address", ct.c_void_p)]

    def read(self, buffer, start, end):
        if not self.length:
            return ""
        offset = (self.address or 0) - ct.addressof(buffer)
        if (self.length % 2 or self.length > self.capacity or offset < start
                or offset + self.length > end):
            raise ValueError("进程字符串越界")
        return buffer[offset:offset + self.length].decode("utf-16-le")


class _Process(ct.Structure):
    # SYSTEM_PROCESS_INFORMATION 仅声明到 WorkingSetSize，按 NextEntryOffset 读下一条。
    _fields_ = [
        ("next", wt.ULONG), ("threads", wt.ULONG), ("reserved", ct.c_byte * 24),
        ("created", ct.c_int64), ("user", ct.c_int64), ("kernel", ct.c_int64),
        ("image", _String), ("priority", wt.LONG), ("pid", ct.c_size_t),
        ("parent", ct.c_size_t), ("handles", wt.ULONG), ("session", wt.ULONG),
        ("sizes", ct.c_size_t * 3), ("faults", wt.ULONG),
        ("peak", ct.c_size_t), ("working_set", ct.c_size_t),
    ]


_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def _creation_date(ticks):
    # 保留与 Win32_Process.CreationDate 相同的微秒精度和时区格式。
    stamp = (_EPOCH + timedelta(microseconds=ticks // 10)).astimezone()
    return stamp.strftime("%Y%m%d%H%M%S.%f") + f"{int(stamp.utcoffset().total_seconds() // 60):+04}"


def _entries(buffer, size, session):
    offset = 0
    while True:
        start = offset + ct.sizeof(_Process)
        if not start <= size <= len(buffer):
            raise ValueError("进程快照截断")
        item = _Process.from_buffer(buffer, offset)
        end = offset + item.next if item.next else size
        if not start <= end <= size or item.next % ct.alignment(_Process):
            raise ValueError("进程偏移无效")
        if item.session == session and item.pid:
            name = item.image.read(buffer, start, end).lower()
            if not name or item.created <= 0:
                raise ValueError("进程身份不完整")
            yield name, item
        if not item.next:
            return
        offset = end


def _command(pid, created, buffer):
    # 与枚举结果逐个比对原始 FILETIME，核对和读取使用同一只读句柄。
    handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    try:
        h = wt.HANDLE(int(handle))
        birth, exit_time, kernel, user = (ct.c_uint64() for _ in range(4))
        ok = ct.windll.kernel32.GetProcessTimes(h, ct.byref(birth), ct.byref(exit_time),
                                               ct.byref(kernel), ct.byref(user))
        if not ok or birth.value != created:
            raise OSError("进程身份已变化")
        size = wt.ULONG()
        # ProcessCommandLineInformation。仅在本轮内解析，绝不缓存命令行。
        status = ct.windll.ntdll.NtQueryInformationProcess(h, 60, buffer, len(buffer), ct.byref(size))
        if status or not ct.sizeof(_String) <= size.value <= len(buffer):
            raise OSError("无法读取进程参数")
        cmd = _String.from_buffer(buffer).read(buffer, ct.sizeof(_String), size.value)
        if not cmd or "\0" in cmd:
            raise ValueError("进程参数不完整")
        return cmd
    finally:
        handle.Close()


def read(session, names, commands, row):
    if ct.sizeof(ct.c_void_p) != 8:
        raise OSError("仅使用 64 位进程快照")
    capacity = 2 * 1024 * 1024
    size = wt.ULONG()
    while True:
        buffer = ct.create_string_buffer(capacity)
        # SystemProcessInformation。进程和线程数可能在两次调用间增长。
        status = ct.windll.ntdll.NtQuerySystemInformation(5, buffer, capacity, ct.byref(size))
        if not status:
            break
        if (status & 0xffffffff) != 0xc0000004 or not capacity < size.value <= 32 * 1024 * 1024:
            raise OSError("无法枚举进程")
        capacity = size.value + 65536
    args = ct.create_string_buffer(65536 + ct.sizeof(_String))
    rows = {}
    for name, item in _entries(buffer, size.value, session):
        if name in names:
            if item.pid in rows:
                raise ValueError("进程快照含重复 PID")
            cmd = _command(item.pid, item.created, args) if name in commands else ""
            rows[item.pid] = row(name, item.pid, item.parent, _creation_date(item.created),
                                 cmd, item.kernel + item.user, item.working_set)
    if os.getpid() not in rows:
        raise ValueError("进程快照缺少监控自身")
    return rows
