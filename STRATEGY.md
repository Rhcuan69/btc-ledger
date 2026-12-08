# BTC Ledger — Strategy

## The market in one paragraph

The bot trades ETH, SOL and RAY against BTC on 15-minute candles, starting
from 1 BTC. The score is the final BTC times one minus the worst drawdown,
so a gain that comes with a deep dip is worth less than a smaller, steadier
gain. Every trade pays a 0.3% fee and fills at the next candle's open, so
trading often is expensive twice over.

## What the practice window taught

The practice window (1–4 December 2026, 288 steps) is two flat days and
then one strong rally day: ETH +9.5%, SOL +7.1%, RAY +9.9% against BTC, with
buy-and-hold drawdowns of only 1.8–4.7%. Two facts from that window drive
every rule below:

1. **15-minute returns are mean-reverting** (lag-1 autocorrelation about
   −0.13). The kit's one-candle momentum baseline buys every up candle and
   sells every down candle, makes 440 trades, and finishes at 0.79 BTC.
   Fast momentum loses here.
2. **The slow trend is real.** A 24-hour average separates the rally day
   from the flat days cleanly. Riding the slow trend and sitting in BTC the
   rest of the time beats both the baseline and, in falling markets,
   buy-and-hold.

## Rules

Per asset, the bot keeps the last closes, a 96-candle (24-hour) exponential
average, the peak close since its position opened, and a shadow ledger of
its own BTC balance, quantities and pending orders.

- **Warm-up:** no trades in the first 24 steps (6 hours), while the
  average is still forming.
- **Buy** a third (33%) of total holdings when either:
  - the close is above the 24-hour average by the entry band (1%; 3%
    during the first 120 steps, while the average is still settling), or
  - the close jumped over 2% in the last 8 candles while sitting above the
    average (a rally starting suddenly).
- **Sell everything** (100%) when the close falls back under the average,
  or when it falls 2.5% below the peak since entry (trailing stop).
- **Cooldown:** after any exit, the bot waits 24 steps before re-entering
  the same asset, so chop cannot make it buy, stop, and buy again on the
  same noise.
- **Endgame:** no new buys after step 280; sells stay live to the end.
- **Safety:** a buy is only sent when the shadow BTC balance (less the buys
  still waiting to fill) can pay for it, so a rejected order never leaves
  the bot believing it holds something it does not. A pending order only
  becomes a position when the asset's next candle arrives exactly one step
  later, at the open the replay fills at.

## Practice results (exact replay of the kit's engine)

| Window | Final BTC | Score | Worst DD | Trades |
|---|---|---|---|---|
| Practice 1–4 Dec | 1.067 | 1.047 | 1.83% | 7 |
| Practice mirrored (stress) | 0.988 | 0.975 | 1.35% | 4 |
| Rally day only | 1.066 | 1.046 | 1.84% | 5 |
| Flat days only | 0.998 | 0.988 | 0.92% | 2 |
| Rally then crash (stress) | 0.991 | 0.964 | 2.69% | 8 |

For comparison on the same practice window: buy-and-hold scores 1.054 but
falls to 0.82 on the mirrored window; the kit momentum baseline scores 0.62.
This bot gives up a little of the rally to keep most of its BTC when the
market turns down.

## Determinism

No randomness, no clock, no network. The same candles always give the same
decisions: two runs over the practice window produce byte-identical answers
on all 864 lines. The bot answers each line before reading the next, writes
nothing to stderr, and exits on end of input.
