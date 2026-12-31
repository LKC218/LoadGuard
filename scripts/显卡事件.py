"""只读 Windows 显卡超时报告。事件原文、附件路径和报告标识不写入状态文件。"""
from datetime import datetime
import logging
import queue
import threading
import time
import xml.etree.ElementTree as ET

import win32evtlog as evt


DAY = 86400
SOURCES = {
    "Application": ("Windows Error Reporting", "1001"),
    "System": ("Display", "4101"),
}
LABELS = {
    "141": "显卡引擎响应超时（LiveKernelEvent 141）",
    "117": "显示驱动响应超时（LiveKernelEvent 117）",
    "4101": "显示驱动停止响应后已恢复（Display 4101）",
}


def parse(xml):
    root = ET.fromstring(xml)
    system = root.find("{*}System")
    channel = system.findtext("{*}Channel")
    provider = system.find("{*}Provider").get("Name")
    if channel not in SOURCES or (provider, system.findtext("{*}EventID")) != SOURCES[channel]:
        return None
    code, report = "4101", ""
    if channel == "Application":
        fields = {n.get("Name"): n.text for n in root.findall("{*}EventData/{*}Data")
                  if n.get("Name") in {"EventName", "P1", "ReportId"}}
        code = fields.get("P1")
        if fields.get("EventName") != "LiveKernelEvent" or code not in ("141", "117"):
            return None
        report = (fields.get("ReportId") or "").strip("{} ").lower()
        if report == "00000000-0000-0000-0000-000000000000":
            report = ""
    timestamp = system.find("{*}TimeCreated").attrib["SystemTime"]
    at = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()
    key = report or (timestamp, system.findtext("{*}EventRecordID"))
    return at, code, key


def read(channel, seconds):
    provider, number = SOURCES[channel]
    query = (f"*[System[Provider[@Name='{provider}'] and EventID={number} and "
             f"TimeCreated[timediff(@SystemTime) <= {seconds * 1000}]]]")
    if channel == "Application":
        query += (" and *[EventData[Data[@Name='EventName']='LiveKernelEvent' and "
                  "(Data[@Name='P1']='141' or Data[@Name='P1']='117')]]")
    handle = evt.EvtQuery(channel, evt.EvtQueryChannelPath | evt.EvtQueryReverseDirection, query)
    found = []
    try:
        while batch := evt.EvtNext(handle, 32, 1000):
            try:
                for record in batch:
                    try:
                        item = parse(evt.EvtRender(record, evt.EvtRenderEventXml))
                    except (ET.ParseError, AttributeError, KeyError, ValueError, OverflowError):
                        continue
                    if item:
                        found.append(item)
            finally:
                for record in batch:
                    record.Close()
    finally:
        handle.Close()
    return sorted(found, key=lambda item: item[0])


class Watcher:
    def __init__(self):
        self.started = time.time()
        self.stop = threading.Event()
        self.results = queue.SimpleQueue()
        self.errors = set()
        self.checked = {}
        self.seen = {}
        self.incidents = []
        self.pending = ""
        self.worker = threading.Thread(target=self._watch, daemon=True, name="GPUEvents")
        self.worker.start()

    def _watch(self):
        # 日志服务延迟或拒绝访问时，主线程仍按时采样、处理托盘和恢复优先级。
        previous = {}
        while not self.stop.is_set():
            for channel in SOURCES:
                if self.stop.is_set():
                    return
                now = time.time()
                window = min(DAY, max(60, int(now - previous.get(channel, 0)) + 30))
                try:
                    records = read(channel, window)
                    previous[channel] = now
                except Exception:
                    records = None
                self.results.put((channel, now, records))
            self.stop.wait(5)

    def close(self):
        self.stop.set()
        self.worker.join(timeout=.3)

    def poll(self):
        now = time.time()
        cutoff = now - DAY
        self.seen = {key: t for key, t in self.seen.items() if t >= cutoff}
        self.incidents = [item for item in self.incidents if item[0] >= cutoff]
        batch = []
        while True:
            try:
                channel, checked, records = self.results.get_nowait()
            except queue.Empty:
                break
            self.checked[channel] = checked
            if records is None:
                if channel not in self.errors:
                    logging.warning("显卡事件读取失败，将重试 %s", channel)
                self.errors.add(channel)
            else:
                self.errors.discard(channel)
                batch.extend(records)
        fresh = []
        for at, code, identity in sorted(batch, key=lambda item: item[0]):
            key = (code, identity)
            if at < cutoff or key in self.seen:
                continue
            self.seen[key] = at
            # 同一次恢复可能同时写入 Display 和 WER。保留两个不同报告号的 141。
            match = next((codes for t, codes in reversed(self.incidents)
                          if abs(t-at) <= 30 and (code not in codes or not isinstance(identity, str))), None)
            if match is not None:
                match.add(code)
                continue
            incident = (at, {code})
            self.incidents.append(incident)
            if at >= self.started:
                fresh.append(incident)
        self.incidents.sort(key=lambda item: item[0])
        for incident in fresh:
            stamp, _, message = self.row(incident)
            logging.warning("[显卡超时] %s %s", stamp, message)
            self.pending = "显卡超时 · " + message
        return len(fresh)

    @staticmethod
    def row(incident):
        at, codes = incident
        stamp = datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M:%S")
        return [stamp, "显卡超时", "、".join(LABELS[c] for c in LABELS if c in codes)]

    def status(self, events):
        rows = [self.row(item) for item in reversed(self.incidents[-24:])]
        history = sorted([*rows, *events], key=lambda item: item[0], reverse=True)[:24]
        if self.errors or any(time.time() - self.checked.get(ch, self.started) > 30 for ch in SOURCES):
            state = "读取不完整"
        elif len(self.checked) != len(SOURCES):
            state = "正在检查"
        else:
            state = "监测中"
        return dict(显卡事件监测=state, 显卡超时次数=len(self.incidents),
                    最近显卡超时=rows[0][0] if rows else "", 告警历史=history)

    def notification(self, other):
        if other:
            return other
        alert, self.pending = self.pending, ""
        return alert
