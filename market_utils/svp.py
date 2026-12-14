from __future__ import annotations

from dataclasses import dataclass, field

from market_utils.poc import (
    level_volume,
    omit_spike_volume,
    opening_spike,
    parse_levels,
    point_of_control,
    value_area,
)

# Same column count and price window the order-flow chart uses.
# The drawn columns are the ±4% step. The ±2% step splits one of those
# columns into two and turns the lower half into a false wall.
BAND_COUNT = 36
PRICE_SCALE_MIN = 0.04
PRICE_SCALE_MAX = 0.08
_PRICE_SCALE_CROSS = 1e-9


@dataclass
class SessionVolumeProfile:
    """Session ladder from the feed, and the readings taken from it.

    levels is the raw snapshot, including the opening print. Calculations use a
    temporary copy with that frozen print removed.
    """

    poc: float = 0.0
    vah: float = 0.0
    val: float = 0.0
    total_volume: int = 0
    area_percentage: int = 70
    opening_spike_price: float = 0.0
    opening_spike_volume: float = 0.0
    opening_spike_buy: float = 0.0
    opening_spike_sell: float = 0.0
    opening_spike_volume_side: str | None = None
    levels: list = field(default_factory=list, repr=False)
    _bands_open: float = 0.0
    # Half-range of the friction bands, as a fraction of the day open.
    # Starts at ±4%, the columns on the chart, and widens to ±8%.
    price_scale: float = PRICE_SCALE_MIN

    def update(self, levels: str) -> None:
        """Replace the session ladder with this snapshot."""
        self.levels = parse_levels(levels)
        if self.opening_spike_price <= 0.0:
            spike = opening_spike(self.levels)
            if spike is not None:
                self.opening_spike_price = spike["price"]
                self.opening_spike_volume = spike["volume"]
                self.opening_spike_buy = spike["buy"]
                self.opening_spike_sell = spike["sell"]
                self.opening_spike_volume_side = spike["side"]
        self.recalculate_poc_va()

    def set_levels(self, poc: float, vah: float, val: float, area_percentage: int = 70) -> None:
        self.poc = poc
        self.vah = vah
        self.val = val
        self.area_percentage = max(0, min(100, area_percentage))

    def get_range_volume(self, low_price: float, high_price: float) -> int:
        low_price, high_price = _ordered_prices(low_price, high_price)
        total = sum(volume for price, volume in self._nodes_in_range(low_price, high_price))
        return _whole(total)

    def get_range_delta(self, low_price: float, high_price: float) -> int:
        """Buy minus sell inside the range. A level with no bid/ask split adds nothing."""
        low_price, high_price = _ordered_prices(low_price, high_price)
        total = 0.0
        for level in self._calculation_levels():
            price = float(level["price"])
            if price < low_price or price > high_price:
                continue
            if "buy_volume" in level or "sell_volume" in level:
                total += float(level.get("buy_volume", 0)) - float(level.get("sell_volume", 0))
        return _whole(total)

    def clear(self) -> None:
        self.poc = 0.0
        self.vah = 0.0
        self.val = 0.0
        self.total_volume = 0
        self.area_percentage = 70
        self.opening_spike_price = 0.0
        self.opening_spike_volume = 0.0
        self.opening_spike_buy = 0.0
        self.opening_spike_sell = 0.0
        self.opening_spike_volume_side = None
        self.levels = []
        self.price_scale = PRICE_SCALE_MIN
        self._bands_open = 0.0

    def recalculate_poc_va(self) -> None:
        """Recompute POC, value area, and total volume from the current ladder."""
        adjusted = self._calculation_levels()
        if not adjusted:
            self.set_levels(0.0, 0.0, 0.0, self.area_percentage)
            self.total_volume = 0
            return

        vah, val = value_area(adjusted, self.area_percentage)
        self.set_levels(point_of_control(adjusted), vah, val, self.area_percentage)
        self.total_volume = _whole(sum(level_volume(level) for level in adjusted))

    def _calculation_levels(self) -> list:
        """Raw ladder with the frozen opening print removed. Prices left at zero volume drop out."""
        adjusted = omit_spike_volume(
            self.levels,
            self.opening_spike_price,
            self.opening_spike_volume,
            self.opening_spike_buy,
            self.opening_spike_sell,
        )
        return [level for level in adjusted if level_volume(level) > 0]

    def _nodes_in_range(self, low_price: float, high_price: float) -> list[tuple[float, float]]:
        """(price, volume) for traded prices inside [low, high] on the calculation ladder."""
        low_price, high_price = _ordered_prices(low_price, high_price)
        return [
            (float(level["price"]), level_volume(level))
            for level in self._calculation_levels()
            if low_price <= float(level["price"]) <= high_price
        ]

    def get_average_volume(self, low_price: float, high_price: float) -> float:
        """
        Average volume per price node (bucket) inside the given range.
        Only nodes that actually traded are counted.
        Returns 0.0 if the range contains no volume.
        """
        nodes = self._nodes_in_range(low_price, high_price)
        if not nodes:
            return 0.0

        total_vol = sum(vol for _, vol in nodes)
        return total_vol / len(nodes)

    def get_slope_volume(self, low_price: float, high_price: float) -> float:
        """
        Linear regression slope of volume versus price across the nodes
        in [low_price, high_price].

        Interpretation (typical SVP triangle shape):
          - Positive slope → volume tends to increase as price rises
          - Negative slope → volume tends to decrease as price rises
          - Near zero     → relatively flat distribution

        For UP   (longs)  -> Negative slope indicates thinning volume
        For DOWN (shorts) -> Positive slope indicates thinning volume
        Around the POC you normally see the classic “triangle”:
          rising slope from below the POC and falling slope above it.

        Returns 0.0 if fewer than 2 nodes exist in the range.
        """
        nodes = self._nodes_in_range(low_price, high_price)
        if len(nodes) < 2:
            return 0.0

        # Sort by price just to be safe
        nodes.sort(key=lambda x: x[0])
        prices = [p for p, _ in nodes]
        volumes = [v for _, v in nodes]

        n = len(nodes)
        sum_x = sum(prices)
        sum_y = sum(volumes)
        sum_xy = sum(p * v for p, v in nodes)
        sum_x2 = sum(p * p for p in prices)

        denominator = n * sum_x2 - sum_x * sum_x
        if denominator == 0:
            return 0.0

        slope = (n * sum_xy - sum_x * sum_y) / denominator
        return slope

    def friction_bands(self, day_open: float, *marks: float) -> list[dict]:
        """Session ladder folded into the same bands the chart draws.

        36 columns across a window centered on the day open. The window starts
        at ±4% of the open and widens to ±8% when a print reaches the edge.
        Each band's price is the center of its column. Delta is buy
        volume minus sell volume, which is the number printed on the column.
        The raw ladder is used, including the opening print, because that is
        the book the chart draws.
        """
        opened = _number(day_open)
        if opened is None or opened == 0.0 or not self.levels:
            return []
        if self._bands_open != opened:
            self.price_scale = PRICE_SCALE_MIN
            self._bands_open = opened

        prices = [float(level["price"]) for level in self.levels]
        for mark in marks:
            number = _number(mark)
            if number is not None:
                prices.append(number)
        excursion = 0.0
        for price in prices:
            move = abs(price - opened) / abs(opened)
            if move > excursion:
                excursion = move
        self.price_scale = _widen_price_scale(self.price_scale, excursion)

        half = abs(opened) * self.price_scale
        buckets = [{"buy": 0.0, "sell": 0.0} for _ in range(BAND_COUNT)]
        for level in self.levels:
            buy, sell = _level_buy_sell(level)
            index = _band_index(float(level["price"]), opened, self.price_scale)
            buckets[index]["buy"] += buy
            buckets[index]["sell"] += sell

        bands = []
        for index, bucket in enumerate(buckets):
            total = bucket["buy"] + bucket["sell"]
            if total <= 0:
                continue
            low_norm = (index / BAND_COUNT) * 2 - 1
            high_norm = ((index + 1) / BAND_COUNT) * 2 - 1
            center_norm = ((index + 0.5) / BAND_COUNT) * 2 - 1
            bands.append({
                "index": index,
                "price": opened + center_norm * half,
                "low": opened + low_norm * half,
                "high": opened + high_norm * half,
                "buy_volume": _whole(bucket["buy"]),
                "sell_volume": _whole(bucket["sell"]),
                "delta": _whole(bucket["buy"] - bucket["sell"]),
                "total": _whole(total),
            })
        return bands

    def get_poc_volume(self) -> int:
        """Return the total volume traded at the Point of Control."""
        if self.poc == 0.0:
            return 0
        for price, volume in self._nodes_in_range(self.poc, self.poc):
            return _whole(volume)
        return 0


def _ordered_prices(low_price: float, high_price: float) -> tuple[float, float]:
    if low_price > high_price:
        return high_price, low_price
    return low_price, high_price


def _whole(value: float):
    if float(value).is_integer():
        return int(value)
    return value


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _widen_price_scale(fraction: float, excursion: float) -> float:
    scale = fraction if fraction > 0 else PRICE_SCALE_MIN
    if scale < PRICE_SCALE_MIN:
        scale = PRICE_SCALE_MIN
    if scale > PRICE_SCALE_MAX:
        scale = PRICE_SCALE_MAX
    while scale < PRICE_SCALE_MAX and excursion > scale + _PRICE_SCALE_CROSS:
        doubled = scale * 2
        scale = PRICE_SCALE_MAX if doubled >= PRICE_SCALE_MAX else doubled
    return scale


def _band_index(price: float, day_open: float, fraction: float) -> int:
    half = abs(day_open) * fraction
    if half <= 0:
        return 0
    norm = (price - day_open) / half
    if norm < -1:
        norm = -1
    if norm > 1:
        norm = 1
    index = int(((norm + 1) / 2) * BAND_COUNT)
    if index < 0:
        return 0
    if index >= BAND_COUNT:
        return BAND_COUNT - 1
    return index


def _level_buy_sell(level: dict) -> tuple[float, float]:
    if "buy_volume" in level or "sell_volume" in level:
        return float(level.get("buy_volume", 0) or 0), float(level.get("sell_volume", 0) or 0)
    volume = float(level.get("volume", 0) or 0)
    return volume / 2.0, volume / 2.0
