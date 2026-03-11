from __future__ import annotations

from alarmtop.config import CFG
from alarmtop.detectors import OnlineRiskDetector
from alarmtop.metrics import (
    CpuCollector, ProcCollector,
    DiskIOCollector, NetCollector, GpuCollector,
    read_meminfo, read_disk_usage, human_bytes,
)
from alarmtop.ui import CursesUI, Panel, PanelSample

def main() -> None:
    cpu_col = CpuCollector()
    proc_col = ProcCollector(poll_sec=1.0)
    diskio_col = DiskIOCollector(device=CFG.diskio.device)
    net_col = NetCollector(interface=CFG.net.interface)
    gpu_col = GpuCollector(enabled=CFG.gpu.enabled, poll_sec=CFG.gpu.poll_sec)

    det_cpu = OnlineRiskDetector(CFG.cpu.detector)
    det_ram = OnlineRiskDetector(CFG.ram.detector)
    det_io = OnlineRiskDetector(CFG.diskio.detector)
    det_net = OnlineRiskDetector(CFG.net.detector_total)
    det_gpu_u = OnlineRiskDetector(CFG.gpu.detector_util)
    det_gpu_m = OnlineRiskDetector(CFG.gpu.detector_mem)

    def reset_all():
        det_cpu.reset()
        det_ram.reset()
        det_io.reset()
        det_net.reset()
        det_gpu_u.reset()
        det_gpu_m.reset()

    def sample_cpu(now: float) -> PanelSample:
        d = cpu_col.read_cpu()
        overall = d["overall"]
        ncores = max(1, d["ncores"])

        st = det_cpu.update(overall, now=now)
        top = proc_col.read_top_cpu(ncores=ncores, topn=0)

        lines = [
            f"now: {overall:5.1f}%   z={st.last_z:.1f}   base={st.mean:5.1f}%  std={st.last_std:4.1f}",
            "",
        ]
        if top:
            for pct, pid, cmd in top:
                lines.append(f"  {pct:6.1f}%  pid {pid:<6d}  {cmd}")
        else:
            lines.append("")

        return PanelSample(
            value=overall,
            lines=lines,
            risk_alert=st.risk_alert,
            risk_now=st.risk_now,
            z=st.last_z,
            extra={"cores": d["cores"]},
        )

    def sample_ram(now: float) -> PanelSample:
        m = read_meminfo()
        pct = m["mem_used_pct"]
        st = det_ram.update(pct, now=now)
        lines = [
            f"mem:  {human_bytes(m['mem_used'])} used / {human_bytes(m['mem_total'])}  ({pct:4.1f}%)",
            f"avail:{human_bytes(m['mem_avail'])}",
            f"swap: {human_bytes(m['swap_used'])} used / {human_bytes(m['swap_total'])}  ({m['swap_used_pct']:4.1f}%)",
            f"z={st.last_z:.1f}  base={st.mean:.1f}%  std={st.last_std:.1f}",
        ]
        return PanelSample(pct, lines, st.risk_alert, st.risk_now, st.last_z, extra={})

    def sample_disk(now: float) -> PanelSample:
        du = read_disk_usage(CFG.disk.mount_path)
        pct = du["pct"]
        risk_now = "high" if pct >= CFG.disk.hard_high_pct else "none"
        risk_alert = risk_now
        lines = [
            f"mount: {CFG.disk.mount_path}",
            f"used:  {human_bytes(du['used'])} / {human_bytes(du['total'])}  ({pct:4.1f}%)",
            f"avail: {human_bytes(du['free'])}",
            f"hard:  {CFG.disk.hard_high_pct:.0f}%+ => HIGH",
        ]
        return PanelSample(pct, lines, risk_alert, risk_now, 0.0, extra={})

    def sample_diskio(now: float) -> PanelSample:
        d = diskio_col.read_util_percent()
        util = d["util"]
        st = det_io.update(util, now=now)
        dev = d["device"] or "n/a"
        lines = [
            f"dev: {dev}   util: {util:5.1f}%",
            f"z={st.last_z:.1f}  base={st.mean:.1f}%  std={st.last_std:.1f}",
        ]
        return PanelSample(util, lines, st.risk_alert, st.risk_now, st.last_z, extra={"device": dev})

    def sample_net(now: float) -> PanelSample:
        dn, up = net_col.read_down_up_mbps()
        total = dn + up
        st = det_net.update(total, now=now)
        lines = [
            f"↓ down: {dn:7.2f} MB/s    ↑ up: {up:7.2f} MB/s",
            f"risk on total: {total:7.2f} MB/s   z={st.last_z:.1f}  base={st.mean:.2f}  std={st.last_std:.2f}",
            "legend: cyan=down, magenta=up",
        ]
        return PanelSample(
            value=total,
            lines=lines,
            risk_alert=st.risk_alert,
            risk_now=st.risk_now,
            z=st.last_z,
            extra={"series": {"down": dn, "up": up}},
        )

    def sample_gpu_util(now: float) -> PanelSample:
        g = gpu_col.read()
        if g is None:
            return PanelSample(None, ["gpu: not available"], "none", "none", 0.0, extra={})

        vendor = g.get("vendor", "?")
        util = g.get("util_pct", None)
        if util is None:
            return PanelSample(None, [f"gpu ({vendor}): util n/a"], "none", "none", 0.0, extra={})

        st = det_gpu_u.update(float(util), now=now)
        lines = [
            f"gpu: {vendor}",
            f"util: {util:5.1f}%",
            f"z={st.last_z:.1f}  base={st.mean:.1f}%  std={st.last_std:.1f}",
        ]
        return PanelSample(float(util), lines, st.risk_alert, st.risk_now, st.last_z, extra={})

    def sample_gpu_mem(now: float) -> PanelSample:
        g = gpu_col.read()
        if g is None:
            return PanelSample(None, ["gpu: not available"], "none", "none", 0.0, extra={})

        vendor = g.get("vendor", "?")
        used_mib = g.get("mem_used_mib", None)
        total_mib = g.get("mem_total_mib", None)
        pct = g.get("mem_pct", None)

        if used_mib is None or total_mib is None or pct is None:
            return PanelSample(None, [f"gpu ({vendor}): mem n/a"], "none", "none", 0.0, extra={})

        used = float(used_mib) * 1024 * 1024
        total = float(total_mib) * 1024 * 1024
        pct = float(pct)

        st = det_gpu_m.update(pct, now=now)
        lines = [
            f"gpu: {vendor}",
            f"mem: {human_bytes(used)} / {human_bytes(total)}  ({pct:4.1f}%)",
            f"z={st.last_z:.1f}  base={st.mean:.1f}%  std={st.last_std:.1f}",
        ]
        return PanelSample(pct, lines, st.risk_alert, st.risk_now, st.last_z, extra={})

    top = Panel("cpu", "CPU", 100.0, sample_cpu, history=[], reset_fn=reset_all)

    bottom = [
        Panel("ram", "RAM", 100.0, sample_ram, history=[], reset_fn=reset_all),
        Panel("disk", "DISK", 100.0, sample_disk, history=[], reset_fn=None),
        Panel("io", "DISK IO", 100.0, sample_diskio, history=[], reset_fn=reset_all),
        Panel("net", "NETWORK", 0.0, sample_net, history={"down": [], "up": []}, reset_fn=reset_all),
        Panel("gpuu", "GPU UTIL", 100.0, sample_gpu_util, history=[], reset_fn=reset_all),
        Panel("gpum", "GPU MEM", 100.0, sample_gpu_mem, history=[], reset_fn=reset_all),
    ]

    ui = CursesUI()
    ui.run(CFG.ui.tick_sec, top, bottom)
