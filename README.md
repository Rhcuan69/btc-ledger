# BTC Ledger

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Rhcuan69/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Rhcuan69/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4): trade ETH, SOL and RAY against BTC on 15-minute candles and keep the most BTC. Prize $50 (top 3: $30/$14/$6).

## How it works

Slow-trend regime follower: it sits in BTC while price is under its 24-hour
exponential average, buys a third of holdings when price pushes clearly
above it, and sells everything the moment price falls back under it — plus a
fast breakout entry for sudden rallies and a 2.5% trailing stop for fast
crashes. See [STRATEGY.md](STRATEGY.md) for the full rules and the practice
backtest.

## Run it

```sh
python3 -P -s main.py
```

Pure Python standard library, no network, deterministic. It reads one JSON
candle per line on stdin and answers each with one JSON decision on stdout
until end of input.
