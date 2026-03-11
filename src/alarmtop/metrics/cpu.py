from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class CpuCollector:
    last_total: dict[str, int] = field(default_factory=dict)
    last_idle: dict[str, int] = field(default_factory=dict)

    def _read_stat_lines(self):
        with open("/proc/stat", "r", encoding="utf-8") as f:
            return [ln.strip() for ln in f.readlines() if ln.startswith("cpu")]

    def read_cpu(self) -> dict:
        lines = self._read_stat_lines()
        overall = 0.0
        cores: list[float] = []

        for ln in lines:
            parts = ln.split()
            name = parts[0]
            nums = list(map(int, parts[1:]))
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total = sum(nums)

            if name not in self.last_total:
                self.last_total[name] = total
                self.last_idle[name] = idle
                pct = 0.0
            else:
                dt = total - self.last_total[name]
                didle = idle - self.last_idle[name]
                self.last_total[name] = total
                self.last_idle[name] = idle
                pct = 0.0 if dt <= 0 else (1.0 - (didle / dt)) * 100.0

            pct = max(0.0, min(100.0, pct))
            if name == "cpu":
                overall = pct
            else:
                cores.append(pct)

        return {"overall": overall, "cores": cores, "ncores": len(cores)}
