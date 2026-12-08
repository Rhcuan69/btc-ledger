# BTC Ledger bot v2: slow-trend regime follower with an armed trailing
# stop. Pure Python standard library, no network, fully deterministic.
#
# Idea, in one paragraph: 15-minute returns of these BTC-quoted alts are
# mean-reverting (lag-1 autocorrelation is negative on the practice window),
# so fast momentum whipsaws and bleeds the 0.3% fee on every round trip --
# the kit's own one-candle momentum baseline finishes the practice window at
# 0.79 BTC. What does work is the slow trend: the practice window is two
# flat days and then one strong rally day, and a slow exponential average
# (96 candles = 24 hours) separates the rally from the chop. The bot
# therefore sits in BTC while price is under its 24-hour average, buys a
# third of total holdings when price pushes clearly above it, and sells
# everything the moment price falls back under it. v2 sharpens v1 in four
# ways, each measured on the practice window plus four stress windows
# (mirrored, rally-only, flat-only, rally-then-crash; see STRATEGY.md):
#
#   1. A narrower entry band (0.5% instead of 1%) buys the rally earlier:
#      the rally's first 1-2% is real money when the whole move is ~9%.
#   2. The wide early band (3%) now lasts 192 steps (48 hours), until the
#      96-candle average's initialization transient has decayed to ~2%:
#      the flat days can no longer trigger a false entry, and v2 makes zero
#      trades on the flat-only window.
#   3. The exit has 0.5% hysteresis (sell only under the average by 0.5%),
#      so a candle that merely touches the average does not close a good
#      position.
#   4. The trailing stop (2.5% below the peak since entry) is ARMED: it only
#      applies once the close has fallen to within 2% above the average.
#      v1's stop fired on a 2.9% pullback while RAY was still 5.4% above its
#      average -- a healthy trend's wiggle, not a reversal -- and the
#      forced sale plus re-buy cost the rally. The armed stop still fires
#      in a real reversal, once the price nears the average on its way
#      down. The fast 8-candle entry is gone: with the 0.5% band it never
#      fired before the slow signal on any tested window, so it was dead
#      weight. The 24-step re-entry cooldown is gone too: after a genuine
#      stop-out the bot may re-enter as soon as the trend re-asserts, and
#      the armed stop, not a timer, is what prevents churn.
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
BAND_IN = 0.5                  # entry: close must clear the average by this %
EARLY_BAND = 3.0               # entry band while the average is settling
EARLY_UNTIL = 192              # steps the early band applies for (48 hours)
BAND_OUT = 0.5                 # exit: close must fall under the average by this %
STOP_PCT = 2.5                 # trailing stop: fall from the peak since entry
STOP_ARM = 2.0                 # stop applies only once close is within this % above the average
COOLDOWN = 0                   # steps to wait before re-entering after an exit (0: none)
BUY_CUTOFF = 280               # last step that may open a new position
START_PBTC = 10 ** 12          # 1 BTC, in pBTC
QTY_PER_UNIT = 10 ** 12
FEE_NUM = 9970                 # after-fee factor: x * 9970 // 10000
HOLD = {"action": "hold"}


class AssetView:
    """Everything the bot remembers about one asset."""

    __slots__ = ("ema", "held", "pending", "pending_spend",
                 "pending_qty", "peak", "qty", "latest", "seen", "cool")

    def __init__(self):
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
    alpha = 2.0 / (SLOW + 1)
    view.ema = float(close) if view.ema is None else alpha * close + (1.0 - alpha) * view.ema
    if view.held and close > view.peak:
        view.peak = close
    if view.cool > 0:
        view.cool -= 1

    if step < WARMUP:
        return HOLD

    if view.held:
        # The trailing stop only arms once the close has fallen to within
        # STOP_ARM above the average: a pullback while the trend is still
        # strong is a wiggle, not a reversal, and must not stop the bot out.
        stop_hit = (view.peak > 0
                    and close < view.peak * (1.0 - STOP_PCT / 100.0)
                    and close < view.ema * (1.0 + STOP_ARM / 100.0))
        if close < view.ema * (1.0 - BAND_OUT / 100.0) or stop_hit:
            if view.qty <= 0:
                return HOLD
            view.pending = ("sell", t)
            view.pending_qty = view.qty
            view.cool = COOLDOWN
            return {"action": "sell", "pct": 100}
        return HOLD

    # Not holding: buy on the slow trend. While the average is still
    # settling, the entry band is wider.
    band_in = EARLY_BAND if step < EARLY_UNTIL else BAND_IN
    slow = close > view.ema * (1.0 + band_in / 100.0)
    if slow and view.cool == 0 and step <= BUY_CUTOFF:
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
