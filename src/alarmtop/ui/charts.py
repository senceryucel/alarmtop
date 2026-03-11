from __future__ import annotations

# dot mapping (2x4 per char)
# dots:
# 1 4
# 2 5
# 3 6
# 7 8
_BRAILLE_BITS = {
    (0, 0): 0x01,
    (0, 1): 0x02,
    (0, 2): 0x04,
    (0, 3): 0x40,
    (1, 0): 0x08,
    (1, 1): 0x10,
    (1, 2): 0x20,
    (1, 3): 0x80,
}

def braille_char(mask: int) -> str:
    return chr(0x2800 + (mask & 0xFF))

def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x

def bresenham(x0: int, y0: int, x1: int, y1: int):
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    while True:
        yield x, y
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy

def resample(values: list[float], n: int) -> list[float]:
    if n <= 0:
        return []
    if not values:
        return [0.0] * n
    if len(values) == n:
        return values[:]
    if len(values) < n:
        return ([0.0] * (n - len(values))) + values[:]
    src = values[-len(values):]
    step = len(src) / n
    out = []
    for i in range(n):
        out.append(src[int(i * step)])
    return out

def set_braille_px(masks: list[list[int]], px: int, py: int, pix_w: int, pix_h: int):
    if px < 0 or py < 0 or px >= pix_w or py >= pix_h:
        return
    cx = px // 2
    cy = py // 4
    dx = px % 2
    dy = py % 4
    masks[cy][cx] |= _BRAILLE_BITS[(dx, dy)]
