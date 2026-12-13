from __future__ import annotations


def omit_spike_volume(levels: list, spike_price: float, spike_volume: float, spike_buy: float, spike_sell: float) -> list:
    """Subtract the opening spike from that price. Later volume at the price remains."""
    if spike_price <= 0.0 or spike_volume <= 0.0:
        return levels

    adjusted = []
    for level in levels:
        if round(float(level["price"]), 4) != round(float(spike_price), 4):
            adjusted.append(level)
            continue

        kept = dict(level)
        if "buy_volume" in kept or "sell_volume" in kept:
            kept["buy_volume"] = _at_least_zero(float(kept.get("buy_volume", 0)) - spike_buy)
            kept["sell_volume"] = _at_least_zero(float(kept.get("sell_volume", 0)) - spike_sell)
        elif "volume" in kept:
            kept["volume"] = _at_least_zero(float(kept["volume"]) - spike_volume)
        adjusted.append(kept)

    return adjusted

def point_of_control(levels: list[dict]) -> float:
    """Price with the most volume. The levels list is lowest price first, and a tie keeps the lower price."""
    best_price = 0.0
    best_size = -1.0
    for level in levels:
        size = level_volume(level)
        if size > best_size:
            best_size = size
            best_price = level["price"]
    return best_price


def opening_spike(levels: list) -> dict | None:
    """Heaviest price on the first profile. None when that profile has no volume."""
    best_level = None
    best_size = -1.0
    for level in levels:
        size = level_volume(level)
        if size > best_size:
            best_size = size
            best_level = level

    if best_level is None or best_size <= 0.0:
        return None

    if "buy_volume" in best_level or "sell_volume" in best_level:
        buy = float(best_level.get("buy_volume", 0))
        sell = float(best_level.get("sell_volume", 0))
        side = "buy_volume" if buy >= sell else "sell_volume"
    else:
        buy = 0.0
        sell = 0.0
        side = None

    return {
        "price": float(best_level["price"]),
        "volume": best_size,
        "buy": buy,
        "sell": sell,
        "side": side,
    }


def value_area(levels: list[dict], area_percentage: int = 70) -> tuple[float, float]:
    """Value-area high and low, expanding from the POC along price."""
    if not levels:
        return 0.0, 0.0

    ordered = sorted(levels, key=lambda level: float(level["price"]))
    volumes = [level_volume(level) for level in ordered]
    total = sum(volumes)
    if total <= 0:
        return 0.0, 0.0

    target = total * (max(0, min(100, area_percentage)) / 100.0)
    poc_idx = max(range(len(volumes)), key=lambda i: volumes[i])
    cum = volumes[poc_idx]
    low_idx = high_idx = poc_idx

    while cum < target:
        vol_above = volumes[high_idx + 1] if high_idx + 1 < len(volumes) else 0
        vol_below = volumes[low_idx - 1] if low_idx - 1 >= 0 else 0
        if vol_above == 0 and vol_below == 0:
            break
        if vol_above >= vol_below:
            high_idx += 1
            cum += vol_above
        else:
            low_idx -= 1
            cum += vol_below

    return float(ordered[high_idx]["price"]), float(ordered[low_idx]["price"])


def level_volume(level: dict) -> float:
    if "buy_volume" in level or "sell_volume" in level:
        return float(level.get("buy_volume", 0)) + float(level.get("sell_volume", 0))
    return float(level.get("volume", 0))


def parse_levels(levels: str) -> list[dict]:
    """Turn a CVDelta levels cell into a volume_profile list."""
    profile = []
    if not levels or not levels.strip():
        return profile

    for segment in levels.split(";"):
        segment = segment.strip()
        if not segment:
            continue

        fields = segment.split(":")
        price = float(fields[0])

        if len(fields) == 3:
            profile.append({
                "price": price,
                "buy_volume": _number(fields[1]),
                "sell_volume": _number(fields[2]),
            })
        elif len(fields) == 2:
            # Feed sent volume with no bid/ask split. Do not invent zeros.
            profile.append({
                "price": price,
                "volume": _number(fields[1]),
            })
        else:
            raise ValueError(f"bad level: {segment}")

    return profile


def _number(text: str):
    value = float(text)
    return int(value) if value.is_integer() else value


def _at_least_zero(value: float) -> float:
    if value <= 0.0:
        return 0.0
    return int(value) if float(value).is_integer() else value
