from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo


@dataclass
class Bar:
    open: float = 0.0
    close: float = 0.0
    high: float = 0.0
    low: float = 0.0
    volume_delta: int = 0
    volume_total: int = 0
    largest_buy: int = 0
    largest_sell: int = 0
    recent_cvd: int = 0
    bar_start: datetime = None

    def get_direction(self) -> str:
        return "UP" if self.close >= self.open else "DOWN"

    def is_up(self) -> bool:
        return self.close >= self.open

    def is_down(self) -> bool:
        return self.close < self.open

    def aggression_delta(self) -> int:
        """Largest aggressive buy size minus largest aggressive sell size."""
        return self.largest_buy - self.largest_sell

    def get_start_time(self) -> str:
        return self.bar_start.strftime('%Y-%m-%d %H:%M')

    def est(self) -> str:
        eastern_time = self.bar_start.astimezone(ZoneInfo("America/New_York"))
        return eastern_time.strftime("%Y-%m-%d %H:%M:%S %Z")

    def to_dict(self) -> dict:
        return {
            "open": self.open,
            "close": self.close,
            "high": self.high,
            "low": self.low,
            "volume_delta": self.volume_delta,
            "volume_total": self.volume_total,
            "largest_buy": self.largest_buy,
            "largest_sell": self.largest_sell,
            "recent_cvd": self.recent_cvd,
            "bar_start": self.bar_start.isoformat() if self.bar_start else None
        }

    def __repr__(self) -> str:
        return (
            f"{self.est()}\n"
            f"Bar(O={self.open:.2f} H={self.high:.2f} L={self.low:.2f} C={self.close:.2f} | "
            f"Vol={self.volume_total:,} Δ={self.volume_delta:+,} | "
            f"Dir={self.get_direction()} | "
            f"Largest Buy={self.largest_buy:,} Sell={self.largest_sell:,} "
            f"AggΔ={self.aggression_delta():+,} RecentCVD={self.recent_cvd:+,})"
        )

    def __str__(self) -> str:
        return self.__repr__()

    def reset(self):
        self.open = 0.0
        self.close = 0.0
        self.high = 0.0
        self.low = 0.0
        self.volume_delta = 0
        self.volume_total = 0
        self.largest_buy = 0
        self.largest_sell = 0
        self.recent_cvd = 0
