from __future__ import annotations
import glob
import shutil
import subprocess
import time
from dataclasses import dataclass

def _read_text(path: str) -> str | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return None

def _find_amd_device_dir() -> str | None:
    for dev in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        v = _read_text(dev + "/vendor")
        if v and v.lower() == "0x1002":
            return dev
    return None

def _read_amd_sysfs() -> dict | None:
    dev = _find_amd_device_dir()
    if not dev:
        return None

    util_s = _read_text(dev + "/gpu_busy_percent")
    util = None
    try:
        if util_s is not None:
            util = float(util_s)
    except Exception:
        util = None

    used_b = _read_text(dev + "/mem_info_vram_used")
    total_b = _read_text(dev + "/mem_info_vram_total")

    if used_b is None or total_b is None:
        used_b = used_b or _read_text(dev + "/mem_info_vis_vram_used")
        total_b = total_b or _read_text(dev + "/mem_info_vis_vram_total")

    mem_used_mib = None
    mem_total_mib = None
    mem_pct = None
    try:
        if used_b is not None and total_b is not None:
            ub = float(used_b)
            tb = float(total_b)
            if tb <= 0:
                tb = 1.0
            mem_used_mib = ub / (1024.0 * 1024.0)
            mem_total_mib = tb / (1024.0 * 1024.0)
            mem_pct = max(0.0, min(100.0, (ub / tb) * 100.0))
    except Exception:
        pass

    return {
        "vendor": "amd",
        "util_pct": None if util is None else max(0.0, min(100.0, util)),
        "mem_used_mib": mem_used_mib,
        "mem_total_mib": mem_total_mib,
        "mem_pct": mem_pct,
    }

@dataclass
class GpuCollector:
    enabled: bool = True
    poll_sec: float = 1.0
    last_poll: float = 0.0
    cache: dict | None = None

    def read(self) -> dict | None:
        if not self.enabled:
            return None

        now = time.time()
        if self.cache is not None and (now - self.last_poll) < self.poll_sec:
            return self.cache

        # nvidia
        if shutil.which("nvidia-smi") is not None:
            try:
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=utilization.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits",
                    ],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=0.8,
                ).strip()
                line = out.splitlines()[0]
                u_str, used_str, total_str = [x.strip() for x in line.split(",")]
                util = float(u_str)
                used_mib = float(used_str)
                total_mib = float(total_str) if float(total_str) > 0 else 1.0
                mem_pct = (used_mib / total_mib) * 100.0

                self.cache = {
                    "vendor": "nvidia",
                    "util_pct": max(0.0, min(100.0, util)),
                    "mem_used_mib": max(0.0, used_mib),
                    "mem_total_mib": max(1.0, total_mib),
                    "mem_pct": max(0.0, min(100.0, mem_pct)),
                }
                self.last_poll = now
                return self.cache
            except Exception:
                pass

        # amd
        amd = _read_amd_sysfs()
        if amd is not None:
            self.cache = amd
            self.last_poll = now
            return self.cache

        return None
