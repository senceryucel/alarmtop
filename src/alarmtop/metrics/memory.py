from __future__ import annotations

def read_meminfo() -> dict:
    d: dict[str, int] = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2:
                key = parts[0].rstrip(":")
                d[key] = int(parts[1])  # kB

    mt = d.get("MemTotal")
    ma = d.get("MemAvailable")
    st = d.get("SwapTotal", 0)
    sf = d.get("SwapFree", 0)
    if mt is None or ma is None:
        raise RuntimeError("Cannot read MemTotal/MemAvailable from /proc/meminfo")

    used_kb = mt - ma
    swap_used_kb = max(0, st - sf)

    return {
        "mem_total": mt * 1024,
        "mem_avail": ma * 1024,
        "mem_used": used_kb * 1024,
        "mem_used_pct": (used_kb / mt) * 100.0 if mt > 0 else 0.0,
        "swap_total": st * 1024,
        "swap_free": sf * 1024,
        "swap_used": swap_used_kb * 1024,
        "swap_used_pct": (swap_used_kb / st) * 100.0 if st > 0 else 0.0,
    }
