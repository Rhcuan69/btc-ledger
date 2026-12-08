# BTC Ledger bot: slow-trend regime follower with a fast breakout entry and a
# trailing stop. Pure Python standard library, no network, fully deterministic.
#
# Idea, in one paragraph: 15-minute returns of these BTC-quoted alts are
# mean-reverting (lag-1 autocorrelation is negative on the practice window), so
# fast momentum whipsaws and bleeds the 0.3% fee on every round trip -- the
# kit's own one-candle momentum baseline finishes the practice window at
# 0.79 BTC. What does work is the slow trend: the practice window is two flat
# days and then one strong rally day, and a slow exponential average (96
# candles = 24 hours) separates the rally from the chop. The bot therefore
# sits in BTC while price is under its 24-hour average, buys a third of total
# holdings when price pushes clearly above it, and sells everything the moment
# price falls back under it. Two additions catch what the slow average misses:
# a sharp 8-candle jump of over 2% buys early when a rally starts suddenly,
# and a 2.5% trailing stop from the peak since entry cuts a fast crash before
# the slow average can turn. Two guards keep the early hours honest: the
# average is still settling in the first 120 steps, so the entry band is 3%
# there instead of 1%, and after any exit the bot waits 24 steps before
# re-entering the same asset, so a choppy market cannot make it buy, stop,
# and buy again on the same noise. Buys stop at step 280 (an order on the
# last step never fills); sells stay live to the end.
#
# The bot keeps a shadow ledger (BTC balance, quantities, pending orders) so
# it always knows whether it holds an asset and whether a buy would be
# rejected for insufficient BTC. It never trusts a fill it has not seen: a
# pending order only becomes a position when the asset's next candle arrives
# exactly one step later, at the open the replay fills at.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON candle per line on stdin,
# exactly one JSON decision per line on stdout, flushed at once, until EOF.
# Prices are decimal integer strings in pBTC per whole unit.

import json
import sys

STEP_MS = 15 * 60_000          # one candle step
SLOW = 96                      # slow average length, in candles (24 hours)
WARMUP = 24                    # steps before the first trade (6 hours)
BUY_PCT = 33                   # percent of total holdings per buy
BAND_IN = 1.0                  # entry: close must clear the average by this %
EARLY_BAND = 3.0               # entry band while the average is settling
EARLY_UNTIL = 120              # steps the early band applies for (30 hours)
BAND_OUT = 0.0                 # exit: close back under the average
FAST_N = 8                     # fast-entry lookback, in candles
FAST_PCT = 2.0                 # fast entry: 8-candle rise above this %
STOP_PCT = 2.5                 # trailing stop: fall from the peak since entry
COOLDOWN = 24                  # steps to wait before re-entering after an exit
BUY_CUTOFF = 280               # last step that may open a new position
START_PBTC = 10 ** 12          # 1 BTC, in pBTC
QTY_PER_UNIT = 10 ** 12
FEE_NUM = 9970                 # after-fee factor: x * 9970 // 10000
HOLD = {"action": "hold"}


class AssetView:
    """Everything the bot remembers about one asset."""

    __slots__ = ("closes", "ema", "held", "pending", "pending_spend",
                 "pending_qty", "peak", "qty", "latest", "seen", "cool")

    def __init__(self):
        self.closes = []        # recent closes, oldest first (max FAST_N + 1)
        self.ema = None         # slow exponential average, float pBTC
        self.held = False       # a filled position is open
        self.pending = None     # (side, t) of an order waiting to fill
        self.pending_spend = 0  # pBTC reserved for a pending buy
        self.pending_qty = 0    # quantity reserved for a pending sell
        self.peak = 0           # highest close since the position opened
        self.qty = 0            # shadow quantity, in 1e-12 units
        self.latest = 0         # latest close seen, pBTC per unit
        self.seen = 0           # lines seen for this asset (= step + 1)
        self.cool = 0           # steps left before re-entering after an exit


class Ledger:
    """Shadow of the replay's balances, kept exact from the bot's own orders."""

    def __init__(self):
        self.btc = START_PBTC
        self.views = {}
        self.reserved_buy = 0   # pBTC of buys waiting to fill

    def view(self, asset):
        view = self.views.get(asset)
        if view is None:
            view = AssetView()
            self.views[asset] = view
        return view

    def equity(self):
        total = self.btc
        for view in self.views.values():
            if view.qty > 0:
                total += (view.qty * view.latest) // QTY_PER_UNIT
        return total


def note_fill(ledger, view, open_price):
    """A pending order filled at this candle's open. Called only when the
    asset's next candle arrived exactly one step after the decision."""
    side, _t = view.pending
    view.pending = None
    if side == "buy":
        spend = view.pending_spend
        view.pending_spend = 0
        ledger.reserved_buy -= spend
        ledger.btc -= spend
        qty = ((spend * FEE_NUM) // 10000) * QTY_PER_UNIT // open_price
        if qty > 0:
            view.qty += qty
            view.held = True
            view.peak = view.latest
    else:
        qty = view.pending_qty
        view.pending_qty = 0
        gross = (qty * open_price) // QTY_PER_UNIT
        ledger.btc += (gross * FEE_NUM) // 10000
        view.qty -= qty
        if view.qty <= 0:
            view.qty = 0
            view.held = False


def decide(c, ledger):
    """The decision for one parsed candle line. Never raises: a line it
    cannot read is answered hold, so the bot stays in lockstep."""
    asset = c.get("asset")
    t = c.get("t")
    open_s = c.get("open")
    close_s = c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return HOLD
    if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
            and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
        return HOLD
    if len(open_s) > 20 or len(close_s) > 20:
        return HOLD
    open_price, close = int(open_s), int(close_s)
    if open_price <= 0 or close <= 0:
        return HOLD

    view = ledger.view(asset)
    view.seen += 1
    step = view.seen - 1  # global step index: one line per asset per step
    # Resolve the pending order: it filled at this candle's open only when
    # this is the very next step; a later line means it was rejected.
    if view.pending is not None:
        if t == view.pending[1] + STEP_MS:
            note_fill(ledger, view, open_price)
        else:
            if view.pending[0] == "buy":
                ledger.reserved_buy -= view.pending_spend
                view.pending_spend = 0
            else:
                view.pending_qty = 0
            view.pending = None
    view.latest = close
    view.closes.append(close)
    if len(view.closes) > FAST_N + 1:
        view.closes.pop(0)
    alpha = 2.0 / (SLOW + 1)
    view.ema = float(close) if view.ema is None else alpha * close + (1.0 - alpha) * view.ema
    if view.held and close > view.peak:
        view.peak = close
    if view.cool > 0:
        view.cool -= 1

    if step < WARMUP:
        return HOLD

    if view.held:
        stop_hit = view.peak > 0 and close < view.peak * (1.0 - STOP_PCT / 100.0)
        if close < view.ema * (1.0 - BAND_OUT / 100.0) or stop_hit:
            if view.qty <= 0:
                return HOLD
            view.pending = ("sell", t)
            view.pending_qty = view.qty
            view.cool = COOLDOWN
            return {"action": "sell", "pct": 100}
        return HOLD

    # Not holding: buy on the slow trend, or on a sharp short rise above it.
    # While the average is still settling, the slow-trend band is wider.
    band_in = EARLY_BAND if step < EARLY_UNTIL else BAND_IN
    fast = (len(view.closes) > FAST_N
            and close > view.closes[0] * (1.0 + FAST_PCT / 100.0)
            and close > view.ema)
    slow = close > view.ema * (1.0 + band_in / 100.0)
    if (fast or slow) and view.cool == 0 and step <= BUY_CUTOFF:
        spend = (ledger.equity() * BUY_PCT) // 100
        if spend <= 0 or spend > ledger.btc - ledger.reserved_buy:
            return HOLD
        view.pending = ("buy", t)
        view.pending_spend = spend
        ledger.reserved_buy += spend
        return {"action": "buy", "pct": BUY_PCT}
    return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed
    at once, until end of input. Nothing is written to stderr."""
    ledger = Ledger()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            parsed = json.loads(line)
        except (ValueError, RecursionError):
            parsed = None
        if not isinstance(parsed, dict):
            decision = HOLD
        else:
            decision = decide(parsed, ledger)
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


main()
