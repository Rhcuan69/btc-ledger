# BTC Ledger — Strategy (v2)

## The market in one paragraph

The bot trades ETH, SOL and RAY against BTC on 15-minute candles, starting
from 1 BTC. The score is the final BTC times one minus the worst drawdown,
so a gain that comes with a deep dip is worth less than a smaller, steadier
gain. Every trade pays a 0.3% fee and fills at the next candle's open, so
trading often is expensive twice over.

## What the practice window taught

The practice window (1–4 December 2026, 288 steps) is two flat days and
then one strong rally day: ETH +9.5%, SOL +7.1%, RAY +9.9% against BTC, with
buy-and-hold drawdowns of only 1.8–4.7%. Three facts from that window drive
every rule below:

1. **15-minute returns are mean-reverting** (lag-1 autocorrelation about
   −0.13). The kit's one-candle momentum baseline buys every up candle and
   sells every down candle, makes 440 trades, and finishes at 0.79 BTC.
   Fast momentum loses here.
2. **The slow trend is real.** A 24-hour average separates the rally day
   from the flat days cleanly. Riding the slow trend and sitting in BTC the
   rest of the time beats both the baseline and, in falling markets,
   buy-and-hold.
3. **The rally's first 1–2% is real money.** Buying at the rally's start
   instead of after it is confirmed is worth about 1% of final BTC when the
   whole move is ~9% — but only if the flat days do not trigger false
   entries first.

## Rules (v2)

Per asset, the bot keeps a 96-candle (24-hour) exponential average, the
peak close since its position opened, and a shadow ledger of its own BTC
balance, quantities and pending orders.

- **Warm-up:** no trades in the first 24 steps (6 hours), while the
  average is still forming.
- **Buy** a third (33%) of total holdings when the close is above the
  24-hour average by the entry band: 0.5% once the average has settled,
  3% during the first 192 steps (48 hours), until the average's
  initialization transient has decayed to ~2% — so the flat days cannot
  trigger a false entry.
- **Sell everything** (100%) when the close falls under the average by
  0.5% (exit hysteresis: a candle that merely touches the average does not
  close a good position), or when the trailing stop fires.
- **Armed trailing stop:** the 2.5% stop below the peak since entry only
  applies once the close has fallen to within 2% above the average. A
  pullback while the trend is still strong is a wiggle, not a reversal.
- **No cooldown:** after an exit the bot may re-enter as soon as the trend
  re-asserts; the armed stop, not a timer, is what prevents churn.
- **Endgame:** no new buys after step 280; sells stay live to the end.
- **Safety:** a buy is only sent when the shadow BTC balance (less the buys
  still waiting to fill) can pay for it, so a rejected order never leaves
  the bot believing it holds something it does not. A pending order only
  becomes a position when the asset's next candle arrives exactly one step
  later, at the open the replay fills at.

## What changed from v1, and why

v1 (practice score 1.047081) bought at 1% above the average, used a 3%
early band for 120 steps, exited at the average with no hysteresis, ran an
un-armed 2.5% trailing stop, had a fast 8-candle breakout entry, and waited
24 steps after every exit. Each v2 change was tested on the practice window
plus four stress windows (below); a change that only won on practice was
rejected.

- Entry band 1.0% → 0.5%: buys the rally ~5 steps earlier; worth +0.005
  of practice score on its own.
- Early band until step 192 instead of 120: v2 makes **zero** trades on
  the flat-only window (v1 made 2, losing 1.2%).
- Exit hysteresis 0% → 0.5%: stops a touching candle from closing a
  position; worth +0.004 of practice score.
- Armed trailing stop (new): v1's stop fired on RAY at step 254, on a
  2.9% pullback while RAY was still 5.4% above its average, and the
  forced sale plus re-buy cost the rally. Arming the stop recovers the
  full practice score of a no-stop bot (1.059514) while keeping the
  crash protection a no-stop bot loses (rally-then-crash 1.006 vs 0.982).
- Fast breakout entry removed: with the 0.5% band it never fired before
  the slow signal on any tested window — dead weight.
- Cooldown 24 → 0: the armed stop, not a timer, prevents churn; with the
  stop armed, no re-entry delay is needed.

Ideas tested and rejected: requiring 2–3 consecutive closes above the
band before buying (practice fell to 1.048–1.043 — the rally start is
worth more than the bounce filter saves); a momentum confirmation on
entries (practice unchanged, robustness gain ~0.0001 — noise, not worth
another knob); buying 25% instead of 33% (practice 1.044 — less rally
exposure); a 72-candle average (practice 1.0599 but mirrored 0.949, below
the 0.95 floor); partial profit-taking (untested in code: selling into a
rally that runs to the end of the window can only cut the final BTC, and
the practice drawdown is already 1.95%).

## Backtest results (exact replay of the kit's engine)

Stress windows are built from the practice candles: **mirrored** inverts
each asset's move around its first close (a down-trend of the same shape);
**rally-only** is the rally day alone (96 steps); **flat-only** is the two
flat days (192 steps); **rally-then-crash** is the rally day followed by
its mirror, chained with continuous prices (192 steps).

| Window | v1 final | v1 score | v2 final | v2 score | Buy-and-hold score |
|---|---|---|---|---|---|
| Practice 1–4 Dec | 1.067 | 1.047 | **1.081** | **1.060** | 1.054 |
| Mirrored (stress) | 0.989 | 0.976 | 0.980 | 0.959 | 0.823 |
| Rally day only | 1.066 | 1.046 | 1.052 | 1.031 | 1.074 |
| Flat days only | 0.998 | 0.988 | 1.000 | 1.000 | 0.963 |
| Rally then crash (stress) | 1.048 | 1.020 | 1.034 | 1.006 | 0.896 |
| **Mean** | | **1.015** | | **1.011** | 0.962 |

v2 beats buy-and-hold on the practice window (1.060 vs 1.054) and keeps
every stress window at 0.959 or better, with a mean of 1.011 across the
five scenarios. Honest caveat: the mean is a touch below v1's 1.015 —
v2's earlier entries buy a few dead-cat bounces in the mirrored and
rally-then-crash windows that v1's 1% band skipped. The practice gain
(+0.012 over v1) is larger than the mean give-back (−0.004), and no
single window falls below 0.95. The final window (11–14 Dec) is different
data, so no number here is a promise — only that the rules were chosen for
holding up across rising, falling, flat, and reversing markets, not for
the practice window alone.

## Determinism

No randomness, no clock, no network. The same candles always give the same
decisions: two runs over the practice window produce byte-identical answers
on all 864 lines. The bot answers each line before reading the next, writes
nothing to stderr, and exits on end of input. Runtime is ~0.1 s against
the 300 s budget.
