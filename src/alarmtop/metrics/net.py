from __future__ import annotations
import time
from dataclasses import dataclass

def _default_iface() -> str | None:
    try:
        with open("/proc/net/route", "r", encoding="utf-8") as f:
            next(f, None)
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "00000000":
                    return parts[0]
    except Exception:
        return None
    return None

def _read_net_bytes(iface: str) -> tuple[int, int] | None:
    try:
        with open("/proc/net/dev", "r", encoding="utf-8") as f:
            lines = f.readlines()
        for line in lines[2:]:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            name = name.strip()
            if name != iface:
                continue
            fields = rest.split()
            if len(fields) < 16:
                continue
            rx = int(fields[0])
            tx = int(fields[8])
            return rx, tx
    except Exception:
        return None
    return None

@dataclass
class NetCollector:
    interface: str = "auto"
    last_rx: int | None = None
    last_tx: int | None = None
    last_t: float | None = None
    resolved_iface: str | None = None
    cache_ts: float = 0.0
    cache_down: float = 0.0
    cache_up: float = 0.0

    def _resolve(self) -> str | None:
        if self.interface != "auto":
            return self.interface
        if self.resolved_iface:
            return self.resolved_iface
        self.resolved_iface = _default_iface()
        return self.resolved_iface

    def read_down_up_mbps(self) -> tuple[float, float]:
        now = time.time()
        if (now - self.cache_ts) < 0.08:
            return self.cache_down, self.cache_up

        iface = self._resolve()
        if not iface:
            self.cache_ts = now
            self.cache_down, self.cache_up = 0.0, 0.0
            return 0.0, 0.0

        bt = _read_net_bytes(iface)
        if bt is None:
            self.cache_ts = now
            self.cache_down, self.cache_up = 0.0, 0.0
            return 0.0, 0.0
        rx, tx = bt

        if self.last_rx is None or self.last_tx is None or self.last_t is None:
            self.last_rx, self.last_tx, self.last_t = rx, tx, now
            self.cache_ts = now
            self.cache_down, self.cache_up = 0.0, 0.0
            return 0.0, 0.0

        dt = now - self.last_t
        drx = rx - self.last_rx
        dtx = tx - self.last_tx
        self.last_rx, self.last_tx, self.last_t = rx, tx, now

        down = 0.0 if dt <= 0 else max(0.0, drx / dt / (1024.0 * 1024.0))
        up = 0.0 if dt <= 0 else max(0.0, dtx / dt / (1024.0 * 1024.0))

        self.cache_ts = now
        self.cache_down, self.cache_up = down, up
        return down, up
