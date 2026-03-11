from __future__ import annotations

def human_bytes(n: float) -> str:
    units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"]
    n = float(n)
    i = 0
    while n >= 1024.0 and i < len(units) - 1:
        n /= 1024.0
        i += 1
    if i == 0:
        return f"{n:.0f} {units[i]}"
    if n >= 100:
        return f"{n:.0f} {units[i]}"
    if n >= 10:
        return f"{n:.1f} {units[i]}"
    return f"{n:.2f} {units[i]}"
