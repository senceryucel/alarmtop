from __future__ import annotations

import curses
import time
from dataclasses import dataclass

from alarmtop.config import CFG
from alarmtop.ui.charts import (
    braille_char, clamp, bresenham, resample, set_braille_px
)

COLOR_MAP = {
    "black": curses.COLOR_BLACK,
    "red": curses.COLOR_RED,
    "green": curses.COLOR_GREEN,
    "yellow": curses.COLOR_YELLOW,
    "blue": curses.COLOR_BLUE,
    "magenta": curses.COLOR_MAGENTA,
    "cyan": curses.COLOR_CYAN,
    "white": curses.COLOR_WHITE,
    "default": -1,
}

def _fill_win(win, attr: int) -> None:
    h, w = win.getmaxyx()
    line = " " * max(1, w - 1)
    for y in range(h):
        try:
            win.addstr(y, 0, line, attr)
        except curses.error:
            pass

@dataclass
class PanelSample:
    value: float | None
    lines: list[str]
    risk_alert: str
    risk_now: str
    z: float
    extra: dict

@dataclass
class Panel:
    key: str
    title: str
    vmax: float  # auto if <=0
    sample_fn: callable
    history: object
    reset_fn: callable | None = None

class CursesUI:
    def run(self, tick_sec: float, top_panel: Panel, bottom_panels: list[Panel]) -> None:
        curses.wrapper(self._main, tick_sec, top_panel, bottom_panels)

    def _init_colors(self) -> None:
        if not curses.has_colors():
            return
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass

        curses.init_pair(30, curses.COLOR_CYAN, -1)
        curses.init_pair(31, curses.COLOR_MAGENTA, -1)
        curses.init_pair(32, curses.COLOR_YELLOW, -1)
        
        # CPU
        curses.init_pair(40, curses.COLOR_BLUE, -1)
        curses.init_pair(41, curses.COLOR_CYAN, -1)
        curses.init_pair(42, curses.COLOR_WHITE, -1)
        # RAM
        curses.init_pair(43, curses.COLOR_GREEN, -1)
        curses.init_pair(44, curses.COLOR_CYAN, -1)
        curses.init_pair(45, curses.COLOR_WHITE, -1)
        # DISK IO
        curses.init_pair(46, curses.COLOR_YELLOW, -1)
        curses.init_pair(47, curses.COLOR_CYAN, -1)
        curses.init_pair(48, curses.COLOR_WHITE, -1)
        # GPU
        curses.init_pair(49, curses.COLOR_MAGENTA, -1)
        curses.init_pair(50, curses.COLOR_YELLOW, -1)
        curses.init_pair(51, curses.COLOR_WHITE, -1)
        # DISK
        curses.init_pair(52, curses.COLOR_WHITE, -1)
        curses.init_pair(53, curses.COLOR_YELLOW, -1)
        curses.init_pair(54, curses.COLOR_WHITE, -1)

        low = CFG.colors.low
        med = CFG.colors.medium
        high = CFG.colors.high
        curses.init_pair(20, COLOR_MAP.get(low.fg, curses.COLOR_BLACK), COLOR_MAP.get(low.bg, curses.COLOR_YELLOW))
        curses.init_pair(21, COLOR_MAP.get(med.fg, curses.COLOR_BLACK), COLOR_MAP.get(med.bg, curses.COLOR_MAGENTA))
        curses.init_pair(22, COLOR_MAP.get(high.fg, curses.COLOR_WHITE), COLOR_MAP.get(high.bg, curses.COLOR_RED))

    def _risk_bg_attr(self, risk_alert: str) -> int:
        if not curses.has_colors():
            return curses.A_NORMAL
        if risk_alert == "low":
            return curses.color_pair(20)
        if risk_alert == "medium":
            return curses.color_pair(21)
        if risk_alert == "high":
            return curses.color_pair(22)
        return curses.A_NORMAL

    def _safe_newwin(self, h: int, w: int, y: int, x: int, H: int, W: int):
        if h < 3 or w < 10:
            return None
        if y < 0 or x < 0 or y >= H or x >= W:
            return None
        if y + h > H:
            h = H - y
        if x + w > W:
            w = W - x
        if h < 3 or w < 10:
            return None
        try:
            return curses.newwin(h, w, y, x)
        except curses.error:
            return None
        
    def _palette_for_panel(self, key: str) -> tuple[int, int, int]:
        if key == "cpu":
            return (40, 41, 42)
        if key == "ram":
            return (43, 44, 45)
        if key == "io":
            return (46, 47, 48)
        if key in ("gpuu", "gpum"):
            return (49, 50, 51)
        if key == "disk":
            return (52, 53, 54)
        return (40, 41, 42)


    def _layout(self, content_H: int, W: int, cpu_ratio: float, min_panel_h: int, bottom_count: int):
        if content_H < 6 or W < 30:
            return (0, 0, content_H, W), [], bottom_count

        cols = 2 if W >= 80 else 1

        cpu_h = int(content_H * cpu_ratio)
        cpu_h = max(min_panel_h, cpu_h)
        cpu_h = min(cpu_h, content_H - 3)

        bottom_h = content_H - cpu_h
        if bottom_h < 3:
            cpu_h = max(3, content_H - 3)
            bottom_h = content_H - cpu_h

        rows_fit = max(1, bottom_h // max(3, min_panel_h))
        max_panels = rows_fit * cols
        visible = min(bottom_count, max_panels)
        hidden = bottom_count - visible

        rows = max(1, (visible + cols - 1) // cols)
        cell_h = max(3, bottom_h // rows)
        cell_w = max(10, W // cols)

        cpu_rect = (0, 0, cpu_h, W)
        rects = []
        y0 = cpu_h
        idx = 0
        for r in range(rows):
            for c in range(cols):
                if idx >= visible:
                    break
                y = y0 + r * cell_h
                x = c * cell_w
                h = cell_h if (r < rows - 1) else (content_H - y)
                w = cell_w if (c < cols - 1) else (W - x)
                if h >= 3 and w >= 10:
                    rects.append((y, x, h, w))
                idx += 1
        return cpu_rect, rects, hidden

    # charts
    def _braille_single(self, win, values: list[float], x0: int, y0: int, w: int, h: int, vmax: float, bg_attr: int, palette: tuple[int,int,int]):
        if w < 6 or h < 3:
            return

        pix_w = w * 2
        pix_h = h * 4
        if pix_w <= 2 or pix_h <= 2:
            return

        if vmax <= 0:
            mx = max(values[-min(len(values), 400):], default=1.0)
            vmax = max(1e-6, mx * 1.25)
        else:
            vmax = max(1e-6, vmax)

        s = resample(values, pix_w)
        masks = [[0 for _ in range(w)] for __ in range(h)]

        # baseline
        base_py = pix_h - 1
        for px in range(pix_w):
            set_braille_px(masks, px, base_py, pix_w, pix_h)

        pts = []
        for px in range(pix_w):
            v = clamp(s[px], 0.0, vmax)
            py = int((1.0 - (v / vmax)) * (pix_h - 2))
            py = max(0, min(pix_h - 2, py))
            pts.append((px, py))

        for i in range(1, len(pts)):
            xA, yA = pts[i - 1]
            xB, yB = pts[i]
            for px, py in bresenham(xA, yA, xB, yB):
                set_braille_px(masks, px, py, pix_w, pix_h)

            px, py = xB, yB
            for fy in range(py + 1, pix_h - 1, 2):
                set_braille_px(masks, px, fy, pix_w, pix_h)

        low_pair, mid_pair, high_pair = palette

        for cy in range(h):
            for cx in range(w):
                m = masks[cy][cx]
                ch = braille_char(m)

                attr = bg_attr
                if bg_attr == curses.A_NORMAL and curses.has_colors():
                    px_mid = min(pix_w - 1, cx * 2 + 1)
                    v = clamp(s[px_mid], 0.0, vmax)
                    r = v / vmax

                    if r < 0.55:
                        attr = curses.color_pair(low_pair)
                    elif r < 0.80:
                        attr = curses.color_pair(mid_pair) | curses.A_BOLD
                    else:
                        attr = curses.color_pair(high_pair) | curses.A_BOLD

                try:
                    win.addstr(y0 + cy, x0 + cx, ch, attr | (curses.A_BOLD if m else 0))
                except curses.error:
                    pass



    def _braille_dual(self, win, down: list[float], up: list[float], x0: int, y0: int, w: int, h: int, vmax: float, bg_attr: int):
        if w < 10 or h < 3:
            return

        pix_w = w * 2
        pix_h = h * 4

        if vmax <= 0:
            mx = max(max(down[-min(len(down), 400):], default=0.0),
                     max(up[-min(len(up), 400):], default=0.0),
                     1e-6)
            vmax = mx * 1.25
        vmax = max(1e-6, vmax)

        sd = resample(down, pix_w)
        su = resample(up, pix_w)

        md = [[0 for _ in range(w)] for __ in range(h)]
        mu = [[0 for _ in range(w)] for __ in range(h)]

        base_py = pix_h - 1
        for px in range(pix_w):
            set_braille_px(md, px, base_py, pix_w, pix_h)

        def pts(arr: list[float]):
            out = []
            for px in range(pix_w):
                v = clamp(arr[px], 0.0, vmax)
                py = int((1.0 - (v / vmax)) * (pix_h - 2))
                py = max(0, min(pix_h - 2, py))
                out.append((px, py))
            return out

        pd = pts(sd)
        pu = pts(su)

        for i in range(1, pix_w):
            for px, py in bresenham(pd[i - 1][0], pd[i - 1][1], pd[i][0], pd[i][1]):
                set_braille_px(md, px, py, pix_w, pix_h)
            for px, py in bresenham(pu[i - 1][0], pu[i - 1][1], pu[i][0], pu[i][1]):
                set_braille_px(mu, px, py, pix_w, pix_h)

        for cy in range(h):
            for cx in range(w):
                a = md[cy][cx]
                b = mu[cy][cx]
                m = a | b
                ch = braille_char(m)

                attr = bg_attr
                if bg_attr == curses.A_NORMAL and curses.has_colors():
                    if a and b:
                        attr = curses.color_pair(32)
                    elif a:
                        attr = curses.color_pair(30)
                    elif b:
                        attr = curses.color_pair(31)
                    else:
                        attr = curses.A_NORMAL

                try:
                    win.addstr(y0 + cy, x0 + cx, ch, attr | (curses.A_BOLD if m else 0))
                except curses.error:
                    pass

    def _draw_cpu_cores(self, win, cores: list[float], x0: int, y0: int, w: int, h: int, attr: int):
        if w < 12 or h < 2 or not cores:
            return
        cols = 2 if w >= 30 else 1
        rows = (len(cores) + cols - 1) // cols
        rows = min(rows, h)
        shown = min(len(cores), rows * cols)
        cell_w = w // cols

        for i in range(shown):
            r = i % rows
            c = i // rows
            pct = cores[i]
            y = y0 + r
            x = x0 + c * cell_w
            line = f"c{i:02d} {pct:5.1f}%"
            try:
                win.addstr(y, x, line[:cell_w-1], attr)
            except curses.error:
                pass

    def _draw_panel(self, win, panel: Panel, now: float):
        h, w = win.getmaxyx()
        win.erase()

        s: PanelSample = panel.sample_fn(now)
        bg_attr = self._risk_bg_attr(s.risk_alert)

        if curses.has_colors() and s.risk_alert != "none":
            win.bkgdset(" ", bg_attr)
            _fill_win(win, bg_attr)
        else:
            win.bkgdset(" ", curses.A_NORMAL)
            bg_attr = curses.A_NORMAL

        try:
            win.box()
        except curses.error:
            pass

        state = s.risk_alert.upper() if s.risk_alert != "none" else (s.risk_now.upper() if s.risk_now != "none" else "OK")
        head = f" {panel.title} [{state}] "
        try:
            win.addstr(0, 2, head[: max(0, w-4)], bg_attr | curses.A_BOLD)
        except curses.error:
            pass

        y = 2
        for line in s.lines[: max(0, h-6)]:
            try:
                win.addstr(y, 2, line[: max(0, w-4)], bg_attr)
            except curses.error:
                pass
            y += 1
            if y >= h - 4:
                break

        chart_top = max(5, y + 1)
        chart_h = h - chart_top - 2
        chart_w = w - 4

        # history update
        if isinstance(panel.history, list):
            if s.value is not None:
                panel.history.append(float(s.value))
                if len(panel.history) > CFG.ui.max_history:
                    panel.history[:] = panel.history[-CFG.ui.max_history:]
        elif isinstance(panel.history, dict):
            series = s.extra.get("series", {})
            for k, v in series.items():
                panel.history.setdefault(k, [])
                panel.history[k].append(float(v))
                if len(panel.history[k]) > CFG.ui.max_history:
                    panel.history[k] = panel.history[k][-CFG.ui.max_history:]

        if chart_h >= 3 and chart_w >= 10:
            if isinstance(panel.history, list):
                pal = self._palette_for_panel(panel.key)
                self._braille_single(win, panel.history, 2, chart_top, chart_w, chart_h, panel.vmax, bg_attr, pal)

            elif isinstance(panel.history, dict):
                down = panel.history.get("down", [])
                up = panel.history.get("up", [])
                self._braille_dual(win, down, up, 2, chart_top, chart_w, chart_h, panel.vmax, bg_attr)

        if "cores" in s.extra and isinstance(s.extra["cores"], list) and w >= 70 and h >= 10:
            cx0 = int(w * 0.70)
            cy0 = 2
            cw = w - cx0 - 2
            ch = min(h - 4, max(2, int(h * 0.55)))
            self._draw_cpu_cores(win, s.extra["cores"], cx0, cy0, cw, ch, bg_attr)

        win.noutrefresh()

    def _main(self, stdscr, tick_sec: float, top_panel: Panel, bottom_panels: list[Panel]) -> None:
        curses.curs_set(0)
        stdscr.nodelay(True)
        stdscr.keypad(True)
        self._init_colors()

        header_h = 1

        while True:
            ch = stdscr.getch()
            if ch in (ord("q"), ord("Q")):
                return
            if ch in (ord("r"), ord("R")):
                top_panel.history = [] if isinstance(top_panel.history, list) else {}
                if top_panel.reset_fn:
                    top_panel.reset_fn()
                for p in bottom_panels:
                    p.history = [] if isinstance(p.history, list) else {}
                    if p.reset_fn:
                        p.reset_fn()

            H, W = stdscr.getmaxyx()
            stdscr.erase()

            try:
                stdscr.addstr(0, 2, "alarmtop  |  q: quit  |  r: reset baselines", curses.A_BOLD)
            except curses.error:
                pass
            stdscr.noutrefresh()

            content_H = max(0, H - header_h)
            y_off = header_h

            cpu_rect, bottom_rects, hidden = self._layout(
                content_H=content_H,
                W=W,
                cpu_ratio=CFG.ui.cpu_height_ratio,
                min_panel_h=CFG.ui.min_panel_h,
                bottom_count=len(bottom_panels),
            )

            if hidden > 0:
                try:
                    stdscr.addstr(0, max(2, W - 18), f"hidden: {hidden}", curses.A_BOLD)
                except curses.error:
                    pass
                stdscr.noutrefresh()

            now = time.time()

            (y, x, h, w) = cpu_rect
            cpu_win = self._safe_newwin(h, w, y + y_off, x, H, W)
            if cpu_win is None:
                curses.doupdate()
                time.sleep(tick_sec)
                continue

            visible_bottom = bottom_panels[: len(bottom_rects)]
            bottom_wins = []
            for (y, x, h, w) in bottom_rects:
                win = self._safe_newwin(h, w, y + y_off, x, H, W)
                if win is not None:
                    bottom_wins.append(win)

            self._draw_panel(cpu_win, top_panel, now)
            for win, p in zip(bottom_wins, visible_bottom):
                self._draw_panel(win, p, now)

            curses.doupdate()
            time.sleep(tick_sec)
