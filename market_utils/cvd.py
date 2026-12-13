from dataclasses import dataclass, field
from typing import List, Tuple
from datetime import datetime
import bisect


@dataclass
class CumulativeVolumeDelta:
    delta: float = 0.0
    _history: List[Tuple[datetime, float]] = field(default_factory=list, repr=False)

    def update(self, timestamp: datetime, trade_delta: float) -> None:
        self.delta += trade_delta
        self._history.append((timestamp, self.delta))

    def get_range_delta(self, start_time: datetime, end_time: datetime) -> float:
        if start_time >= end_time:
            return 0.0
        return self._cvd_at(end_time) - self._cvd_at(start_time)

    def _cvd_at(self, t: datetime) -> float:
        if not self._history:
            return 0.0
        timestamps = [e[0] for e in self._history]
        idx = bisect.bisect_right(timestamps, t) - 1
        return 0.0 if idx < 0 else self._history[idx][1]

    def clear(self) -> None:
        self.delta = 0.0
        self._history.clear()
