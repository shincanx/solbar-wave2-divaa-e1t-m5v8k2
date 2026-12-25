# Wave2 Eighteen-Hour Leaders, Three Names at Sixteen Percent

[![make.fun](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9) [![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/shincanx/solbar-wave2-divaa-e1t-m5v8k2/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9) [![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-e74995a9/shincanx/solbar-wave2-divaa-e1t-m5v8k2/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9)

A deterministic paper-trading bot for the make.fun bounty
[Solana 1H Bar Paper Sprint (Dec 25 Wave 2)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-e74995a9),
built on the `solana-bars-1h` house template (`agent-fun/bars-replay/v1`).
Paper money only; no real funds are traded.

## Strategy

Selection over exposure. Buy-and-hold owns all seven names
(FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF) through whatever the final
window brings, and a prize requires finishing above that baseline, so this
bot only owns names that are already moving and keeps the rest in cash.

- **Signal:** 18-hour close-to-close momentum per symbol, from close history
  the bot records itself on every bar.
- **Cadence:** decisions only every 6 hours (first at bar 18); silent
  otherwise, which keeps fee drag from hourly re-ranking out of the book.
- **Selection:** top 3 symbols with a strictly positive score. Fewer qualify,
  fewer are bought; slots are never padded with falling names.
- **Sizing:** each candidate targeted at 16% of equity (headroom under the
  25% per-symbol weight cap for the one-bar fill gap), topped up only below
  90% of target, buys bounded by cash available in the same reply since
  same-reply sell proceeds do not fund buys, dust under the larger of $1 and
  the harness minimum notional skipped.
- **Exits:** a held position that drops out of the top 3 is sold in full at
  the next decision bar; the ranking is the exit rule.
- **Orders:** long only, `max_slippage_bps=10000`, sells queued before buys,
  reply trimmed to the per-bar order cap. No clock, environment, or
  randomness is read, so both grader executions agree byte for byte.

Roughly half the book stays in cash when all three leaders qualify. That
cash is the drawdown budget against the 25% guardrail and the edge against
buy-and-hold in a falling final window, while in a rising window the leaders
are where the return concentrates.

## Dev-window metrics

Local grade on the kit's frozen dev window (136 hourly bars, $10,000 paper
capital, 10 bps fee plus modelled slippage):

| Metric | Value |
| --- | --- |
| Net PnL | +22.182718 USDC |
| Return | +0.2218271% |
| Max drawdown | 2.0872067% |
| Trades | 21 over 5 symbols |
| Rejected orders | 0 |
| Fees | 38.705296 USDC |
| Net PnL at 2x fees | -16.512659 USDC |
| Guardrails | met (>= 8 trades, max drawdown <= 25%) |

## Running

`main.py` is standard-library-only Python and speaks the bars-replay line
protocol through the vendored shim at `vendor/makefun_bars.py` (copied from
the kit SDK). The grader runs it as `python3 -P -s main.py`; locally, grade
it with the competition kit:

```
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```

## Final window

The final phase is 72 hourly bars (3 whole UTC days) recorded after entries
close, ranked by net PnL, with a prize only if final net PnL beats the
buy-and-hold baseline on that same window. Nothing in the parameters is
fitted to specific dev bars: the 18h lookback, 6h cadence, 3 names, and 16%
weight are round choices meant to stay robust on unseen bars, trading early
enough to matter in a 72-bar sprint while refusing negative-momentum names
the baseline is forced to hold.

## License

MIT, see `LICENSE`.
