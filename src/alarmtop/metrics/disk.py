from __future__ import annotations
import os
import re
import shutil
import time
from dataclasses import dataclass

def read_disk_usage(mount_path: str = "/") -> dict:
    du = shutil.disk_usage(mount_path)
    total = du.total
    used = du.used
    free = du.free
    pct = (used / total) * 100.0 if total > 0 else 0.0
    return {"total": total, "used": used, "free": free, "pct": max(0.0, min(100.0, pct))}

def _guess_root_block_device() -> str | None:
    try:
        with open("/proc/self/mounts", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "/":
                    src = parts[0]
                    break
            else:
                return None
    except Exception:
        return None

    if not src.startswith("/dev/"):
        return None

    base = os.path.basename(src)
    m = re.match(r"^(nvme\d+n\d+)", base)
    if m:
        return m.group(1)
    return re.sub(r"\d+$", "", base) or None

def _read_diskstats_io_time_ms(device: str) -> int | None:
    try:
        with open("/proc/diskstats", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 14:
                    continue
                if parts[2] != device:
                    continue
                return int(parts[12])  # time_doing_ios_ms
    except Exception:
        return None
    return None

@dataclass
class DiskIOCollector:
    device: str = "auto"
    last_io_time_ms: int | None = None
    last_t: float | None = None
    resolved_device: str | None = None

    def _resolve(self) -> str | None:
        if self.device != "auto":
            return self.device
        if self.resolved_device:
            return self.resolved_device
        self.resolved_device = _guess_root_block_device()
        return self.resolved_device

    def read_util_percent(self) -> dict:
        dev = self._resolve()
        if not dev:
            return {"device": None, "util": 0.0}

        now = time.time()
        io_time = _read_diskstats_io_time_ms(dev)
        if io_time is None:
            return {"device": dev, "util": 0.0}

        if self.last_io_time_ms is None or self.last_t is None:
            self.last_io_time_ms = io_time
            self.last_t = now
            return {"device": dev, "util": 0.0}

        dt = now - self.last_t
        dio = io_time - self.last_io_time_ms
        self.last_io_time_ms = io_time
        self.last_t = now

        util = 0.0 if dt <= 0 else (dio / (dt * 1000.0)) * 100.0
        util = max(0.0, min(100.0, util))
        return {"device": dev, "util": util}
