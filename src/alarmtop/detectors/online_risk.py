from __future__ import annotations
from dataclasses import dataclass
import math
import time

from alarmtop.config import DetectorConfig, ANOMALY_MODE_HIGH, ANOMALY_MODE_LOW, ANOMALY_MODE_BOTH

@dataclass
class DetectorState:
    mean: float = 0.0
    var: float = 0.0
    n: int = 0

    last_z: float = 0.0
    last_std: float = 0.0

    risk_now: str = "none"      # none low medium high
    risk_alert: str = "none"    # gated by persist_sec
    risk_since: float | None = None

class OnlineRiskDetector:
    # EWMA mean/var + z-score
    def __init__(self, cfg: DetectorConfig) -> None:
        self.alpha = float(cfg.learning.alpha)
        self.warmup = int(cfg.learning.warmup_samples)
        self.min_std = float(cfg.learning.min_std)
        self.freeze = bool(cfg.learning.freeze_learning_on_anomaly)
        self.alpha_anom = float(cfg.learning.anomaly_learn_alpha)
        self.mode = str(cfg.learning.mode)

        self.low_z = float(cfg.risk.low_z)
        self.med_z = float(cfg.risk.medium_z)
        self.high_z = float(cfg.risk.high_z)
        self.persist_sec = float(cfg.risk.persist_sec)

        self.s = DetectorState()

    def reset(self) -> None:
        self.s = DetectorState()

    def _std(self) -> float:
        return max(math.sqrt(max(self.s.var, 0.0)), self.min_std)

    def _learn(self, x: float, alpha: float) -> None:
        s = self.s
        if s.n <= 1:
            s.mean = x
            s.var = 0.0
            return
        s.mean = (1.0 - alpha) * s.mean + alpha * x
        resid = x - s.mean
        s.var = (1.0 - alpha) * s.var + alpha * (resid * resid)

    def _z(self, x: float, std: float) -> float:
        s = self.s
        if std <= 0:
            return 0.0
        if self.mode == ANOMALY_MODE_HIGH:
            return max(0.0, (x - s.mean) / std)
        if self.mode == ANOMALY_MODE_LOW:
            return max(0.0, (s.mean - x) / std)
        if self.mode == ANOMALY_MODE_BOTH:
            return abs(x - s.mean) / std
        return max(0.0, (x - s.mean) / std)

    def _risk_from_z(self, z: float) -> str:
        if z >= self.high_z:
            return "high"
        if z >= self.med_z:
            return "medium"
        if z >= self.low_z:
            return "low"
        return "none"

    def update(self, x: float, now: float | None = None) -> DetectorState:
        if now is None:
            now = time.time()

        s = self.s
        s.n += 1

        if s.n == 1:
            s.mean = x
            s.var = 0.0
            s.last_std = self._std()
            s.last_z = 0.0
            s.risk_now = "none"
            s.risk_alert = "none"
            s.risk_since = None
            return s

        std = self._std()
        z = self._z(x, std)

        s.last_std = std
        s.last_z = z

        risk_now = "none"
        if s.n >= self.warmup:
            risk_now = self._risk_from_z(z)
        s.risk_now = risk_now

        # persistence gating
        if risk_now != "none":
            if s.risk_since is None:
                s.risk_since = now
            if (now - s.risk_since) >= self.persist_sec:
                s.risk_alert = risk_now
            else:
                s.risk_alert = "none"
        else:
            s.risk_since = None
            s.risk_alert = "none"

        # learning gate
        if s.n < self.warmup:
            self._learn(x, self.alpha)
        else:
            if risk_now != "none" and self.freeze:
                if self.alpha_anom > 0.0:
                    self._learn(x, self.alpha_anom)
            else:
                self._learn(x, self.alpha)

        return s
