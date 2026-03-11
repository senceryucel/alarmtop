from __future__ import annotations
import os
import time
from dataclasses import dataclass, field

def _read_total_jiffies() -> int | None:
    try:
        with open("/proc/stat", "r", encoding="utf-8") as f:
            line = f.readline()
        parts = line.split()
        if len(parts) < 5 or parts[0] != "cpu":
            return None
        nums = list(map(int, parts[1:]))
        return sum(nums)
    except Exception:
        return None

def _read_pid_times(pid: int) -> int | None:
    try:
        with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as f:
            s = f.read()
        r = s.rfind(")")
        if r == -1:
            return None
        rest = s[r+2:].split()
        utime = int(rest[11])
        stime = int(rest[12])
        return utime + stime
    except Exception:
        return None

def _read_pid_cmd(pid: int) -> str:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            b = f.read().strip(b"\x00")
        if b:
            parts = b.split(b"\x00")
            txt = " ".join(p.decode("utf-8", errors="replace") for p in parts if p)
            return txt[:90] if txt else str(pid)
    except Exception:
        pass
    try:
        with open(f"/proc/{pid}/comm", "r", encoding="utf-8") as f:
            return f.read().strip()[:90]
    except Exception:
        return str(pid)

@dataclass
class ProcCollector:
    poll_sec: float = 1.0
    last_poll: float = 0.0
    prev_total: int | None = None
    prev_proc: dict[int, int] = field(default_factory=dict)
    cache: list[tuple[float, int, str]] = field(default_factory=list)

    def read_top_cpu(self, ncores: int, topn: int = 5) -> list[tuple[float, int, str]]:
        now = time.time()
        if self.cache and (now - self.last_poll) < self.poll_sec:
            return self.cache

        total = _read_total_jiffies()
        if total is None:
            return []

        if self.prev_total is None:
            self.prev_total = total
            self.prev_proc.clear()
            self.cache = []
            self.last_poll = now
            return []

        dt_total = total - self.prev_total
        self.prev_total = total
        if dt_total <= 0:
            return self.cache

        cur_proc: dict[int, int] = {}
        candidates: list[tuple[float, int]] = []

        try:
            with os.scandir("/proc") as it:
                for e in it:
                    if not e.name.isdigit():
                        continue
                    pid = int(e.name)
                    t = _read_pid_times(pid)
                    if t is None:
                        continue
                    cur_proc[pid] = t
                    prev = self.prev_proc.get(pid)
                    if prev is None:
                        continue
                    dtp = t - prev
                    if dtp <= 0:
                        continue
                    pct = (dtp / dt_total) * 100.0 * max(1, ncores)
                    if pct >= 0.2:
                        candidates.append((pct, pid))
        except Exception:
            pass

        self.prev_proc = cur_proc

        candidates.sort(reverse=True)
        candidates = candidates[: max(topn, 20)]

        out: list[tuple[float, int, str]] = []
        for pct, pid in candidates[:topn]:
            out.append((pct, pid, _read_pid_cmd(pid)))

        self.cache = out
        self.last_poll = now
        return out
