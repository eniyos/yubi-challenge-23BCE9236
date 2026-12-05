"""Inventory-skewed quoter that widens after adverse selection.

Quotes use only the current mid and fills already received. The next mid is
never an input. Toxicity is the decayed sum of unfavorable markouts.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float
    bid_size: float
    ask_size: float

    @property
    def spread(self) -> float:
        return self.ask - self.bid


@dataclass(frozen=True)
class Fill:
    fill_id: str
    side: str
    price: float
    qty: float
    step: int


class MarketMaker:
    """Reservation price plus side-specific adverse-selection widen.

    reservation = mid - inventory * gamma * tick
    bid = reservation - tick - buy_toxicity
    ask = reservation + tick + sell_toxicity

    buy_toxicity rises only after a buy fill marks out against us, and then
    decays. The ask stays tight so inventory can be reduced. Size on a side
    is zero once that side would push |inventory| past q_max.
    """

    def __init__(
        self,
        q_max: float = 8.0,
        gamma: float = 0.5,
        tox_decay: float = 0.8,
        size: float = 1.0,
    ) -> None:
        if q_max < 0:
            raise ValueError("q_max must be non-negative")
        if size <= 0:
            raise ValueError("size must be positive")
        if not 0.0 <= tox_decay <= 1.0:
            raise ValueError("tox_decay must be between 0 and 1")
        if not math.isfinite(gamma):
            raise ValueError("gamma must be finite")
        self.q_max = q_max
        self.gamma = gamma
        self.tox_decay = tox_decay
        self.size = size
        self.inventory = 0.0
        self.cash = 0.0
        self.variance = 1e-6
        self.buy_tox = 0.0
        self.sell_tox = 0.0
        self.last_mid: float | None = None
        self._unmarked: list[Fill] = []
        self.markouts: list[float] = []

    @property
    def toxicity(self) -> float:
        return self.buy_tox + self.sell_tox

    def quote(self, mid: float, tick: float) -> Quote:
        if tick <= 0:
            raise ValueError("tick must be positive")
        if not math.isfinite(mid):
            raise ValueError("mid must be finite")
        self._observe(mid)

        reservation = mid - self.inventory * self.gamma * tick
        bid = math.floor((reservation - tick - self.buy_tox) / tick) * tick
        ask = math.ceil((reservation + tick + self.sell_tox) / tick) * tick
        if bid >= ask:
            bid = math.floor(mid / tick) * tick - tick
            ask = bid + 2.0 * tick

        room_buy = max(0.0, self.q_max - self.inventory)
        room_sell = max(0.0, self.q_max + self.inventory)
        return Quote(
            _round(bid),
            _round(ask),
            min(self.size, room_buy),
            min(self.size, room_sell),
        )

    def _observe(self, mid: float) -> None:
        self.buy_tox *= self.tox_decay
        self.sell_tox *= self.tox_decay
        if self.last_mid is not None:
            change = mid - self.last_mid
            self.variance = 0.94 * self.variance + 0.06 * change * change
            for fill in self._unmarked:
                sign = 1.0 if fill.side == "buy" else -1.0
                markout = sign * (mid - fill.price)
                self.markouts.append(markout)
                adverse = max(0.0, -markout)
                if fill.side == "buy":
                    self.buy_tox += adverse
                else:
                    self.sell_tox += adverse
            self._unmarked.clear()
        self.last_mid = mid

    def on_fill(self, fill: Fill) -> None:
        if not math.isfinite(fill.qty) or fill.qty <= 0:
            raise ValueError("fill qty must be positive")
        if not math.isfinite(fill.price):
            raise ValueError("fill price must be finite")
        if fill.side == "buy":
            new_inventory = self.inventory + fill.qty
            if new_inventory > self.q_max + 1e-9:
                raise ValueError("fill breaches inventory cap")
            self.inventory = new_inventory
            self.cash -= fill.price * fill.qty
        elif fill.side == "sell":
            new_inventory = self.inventory - fill.qty
            if new_inventory < -self.q_max - 1e-9:
                raise ValueError("fill breaches inventory cap")
            self.inventory = new_inventory
            self.cash += fill.price * fill.qty
        else:
            raise ValueError(f"unknown fill side {fill.side}")
        self._unmarked.append(fill)

    def equity(self, mid: float) -> float:
        return self.cash + self.inventory * mid


class NaiveQuoter(MarketMaker):
    """Fixed one-tick spread, no skew and no toxicity response.

    Same inventory cap as the agent, so the comparison is the quoting rule.
    """

    def quote(self, mid: float, tick: float) -> Quote:
        if tick <= 0:
            raise ValueError("tick must be positive")
        if not math.isfinite(mid):
            raise ValueError("mid must be finite")
        self._observe(mid)
        bid = math.floor(mid / tick) * tick - tick
        ask = math.ceil(mid / tick) * tick + tick
        if bid >= ask:
            bid = mid - tick
            ask = mid + tick
        room_buy = max(0.0, self.q_max - self.inventory)
        room_sell = max(0.0, self.q_max + self.inventory)
        return Quote(
            _round(bid),
            _round(ask),
            min(self.size, room_buy),
            min(self.size, room_sell),
        )


def _round(value: float) -> float:
    return round(value, 10)
