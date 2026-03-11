from __future__ import annotations
from dataclasses import dataclass, field

# z score computation
# high: only spikes above baseline matter
# low: only drops below baseline matter
# both: absolute deviation matters
ANOMALY_MODE_HIGH = "high"
ANOMALY_MODE_LOW = "low"
ANOMALY_MODE_BOTH = "both"


@dataclass
class RiskConfig:
    # z score thresholds
    # z = (value - baseline_mean)/baseline_std
    low_z: float = 2.0
    medium_z: float = 3.0
    high_z: float = 4.0

    # anomaly must persist this long before changing panel background color
    persist_sec: float = 2.0


@dataclass
class LearningConfig:
    mode: str = ANOMALY_MODE_HIGH

    # ewma update rate for baseline (higher adapts faster)
    alpha: float = 0.05

    # number of samples to collect before deciding anomalies
    warmup_samples: int = 20

    # floor on std to avoid infinite z
    min_std: float = 0.25

    # if true, baseline stops adapting while anomaly
    freeze_learning_on_anomaly: bool = True

    # allowing slow learning during anomaly (set 0 to persist freezing)
    anomaly_learn_alpha: float = .0002


@dataclass
class DetectorConfig:
    learning: LearningConfig = field(default_factory=LearningConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)


@dataclass
class CpuConfig:
    detector: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.06, warmup_samples=20, min_std=1.0, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.2, medium_z=3.2, high_z=4.2, persist_sec=1.5),
        )
    )


@dataclass
class RamConfig:
    detector: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.04, warmup_samples=20, min_std=0.5, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.0, medium_z=3.0, high_z=4.0, persist_sec=2.0),
        )
    )


@dataclass
class DiskUsageConfig:
    # hard thresholding
    mount_path: str = "/"
    hard_high_pct: float = 95.0


@dataclass
class DiskIOConfig:
    device: str = "auto"
    detector: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.08, warmup_samples=20, min_std=1.0, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.0, medium_z=3.0, high_z=4.0, persist_sec=1.5),
        )
    )


@dataclass
class NetworkConfig:
    interface: str = "auto"
    detector_total: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.10, warmup_samples=20, min_std=0.2, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.0, medium_z=3.0, high_z=4.0, persist_sec=1.5),
        )
    )


@dataclass
class GpuConfig:
    # supports `nvidia-smi` and `amdgpu sysfs`
    enabled: bool = True
    poll_sec: float = 1.0

    detector_util: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.10, warmup_samples=20, min_std=2.0, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.0, medium_z=3.0, high_z=4.0, persist_sec=1.5),
        )
    )

    detector_mem: DetectorConfig = field(
        default_factory=lambda: DetectorConfig(
            learning=LearningConfig(alpha=0.06, warmup_samples=20, min_std=1.0, mode=ANOMALY_MODE_HIGH),
            risk=RiskConfig(low_z=2.0, medium_z=3.0, high_z=4.0, persist_sec=1.5),
        )
    )


@dataclass
class UIConfig:
    # refresh interval
    tick_sec: float = 0.05

    cpu_height_ratio: float = 0.33

    # minimum possible height
    min_panel_h: int = 10

    # chart history length in samples
    max_history: int = 600


@dataclass
class ColorSpec:
    # see COLOR_MAP in ui
    fg: str = "black"
    bg: str = "yellow"


@dataclass
class UIColors:
    low: ColorSpec = field(default_factory=lambda: ColorSpec(fg="black", bg="yellow"))
    medium: ColorSpec = field(default_factory=lambda: ColorSpec(fg="black", bg="magenta"))
    high: ColorSpec = field(default_factory=lambda: ColorSpec(fg="white", bg="red"))


@dataclass
class AppConfig:
    ui: UIConfig = field(default_factory=UIConfig)
    colors: UIColors = field(default_factory=UIColors)

    cpu: CpuConfig = field(default_factory=CpuConfig)
    ram: RamConfig = field(default_factory=RamConfig)
    disk: DiskUsageConfig = field(default_factory=DiskUsageConfig)
    diskio: DiskIOConfig = field(default_factory=DiskIOConfig)
    net: NetworkConfig = field(default_factory=NetworkConfig)
    gpu: GpuConfig = field(default_factory=GpuConfig)

CFG = AppConfig()
