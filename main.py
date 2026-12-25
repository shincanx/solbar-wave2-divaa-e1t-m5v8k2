"""Wave2 eighteen-hour leaders: three names at sixteen percent, cash otherwise.

Why this shape, in plain terms
-------------------------------
The final window is seventy-two hourly bars that do not exist yet when the
entry is written, and a prize needs the final net PnL to finish above a
buy-and-hold baseline rather than merely above zero. That single fact drives
almost every choice below. Buy-and-hold owns the whole seven-name universe
through whatever the three final days bring, including the names that sag.
A bot that also owns everything all the time can only lose to it by the fees
and slippage it pays, so the only honest edge available here is selection:
own the names that are already moving, refuse the names that are not, and
let unspent capital sit in cash where a broad drawdown cannot touch it.

The momentum lookback is eighteen hours. On hourly Solana bars a six-hour
window is mostly noise: one liquidation wick or one enthusiastic hour in a
thin memecoin pool can crown a leader that is already finished. A multi-day
window has the opposite problem in a seventy-two bar final: by the time a
forty-eight hour trend is confirmed, most of the final window is gone and
the bot has spent the sprint watching. Eighteen hours is the compromise this
entry commits to. It is long enough that a name must have sustained buying
across most of a day to rank at the top, and short enough that the first
decision happens early (bar eighteen) with plenty of final window left to
compound, and that a leadership change mid-window is noticed within a day
rather than after the fact.

Rebalancing happens every six hours, not every bar. Each round trip pays a
ten basis point fee plus modelled slippage and constant-product impact, and
the dev window punishes churn quickly: a bot that re-ranks hourly trades its
edge away to the fee schedule. Six hours between decisions means at most a
handful of rotations across the final window, each one a deliberate change
of leadership rather than a reaction to a single bar. It also keeps the
trade count comfortably above the eight-trade guardrail without manufacturing
activity for its own sake, and it makes the behaviour easy to reason about:
between decision bars the bot is completely silent and simply holds.

Only the top three positive scores are bought, each targeted at sixteen
percent of equity. Three names at sixteen percent is forty-eight percent
gross exposure when all three qualify, which deliberately leaves roughly
half the book in cash. That cash is not laziness; it is the drawdown budget.
The guardrail caps maximum drawdown at twenty-five percent, and in a sharp
market-wide selloff a fully invested momentum book can breach it through no
fault of its ranking. Holding cash by default also sharpens the comparison
against buy-and-hold: in a falling final window the baseline bleeds on every
name while this bot bleeds only on its chosen leaders, and in a rising
window the leaders are exactly where the return concentrates. If fewer than
three names have a positive eighteen-hour score, the bot buys fewer names
and keeps more cash. A negative score is never bought just to fill a slot;
filling slots with falling names is how a selection strategy quietly turns
back into the baseline, minus fees.

The sixteen percent target sits well under the twenty-five percent per-name
weight cap, and that headroom is intentional. Orders decided on one bar fill
at the next bar's open, so the price can gap between decision and fill; a
target pressed against the cap would invite max_weight rejections exactly
when a leader is moving fastest. Sixteen percent leaves room for that gap,
for the position to appreciate between rebalances without breaching the cap,
and for top-up buys to be sized by the target rather than by the cap. The
buy size is additionally bounded by the cash actually available in the same
reply, because proceeds from sells in the same reply do not fund buys in
that reply: a rotation out of yesterday's leader cannot pay for today's
leader until the next decision bar. Tracking the reply's remaining cash
locally, and decrementing it as each buy is queued, prevents
insufficient_cash rejections that would silently leave the book underweight
in the strongest name.

Positions that fall out of the top three are sold in full at the next
decision bar. There is no partial trim and no stop-loss overlay: the ranking
itself is the exit rule, which keeps the strategy one coherent idea instead
of a stack of interacting heuristics that can contradict each other in the
unseen final window. A held name that is still a candidate is topped up only
when its value has drifted below ninety percent of target, so small drifts
do not generate fee-paying dust orders, and any computed buy under one
dollar is skipped outright. Max slippage is set wide because the decision
already lags one bar to the fill; refusing fills on a modest adverse move
would strand the rotation half-done, while the sizing rules above are what
actually control risk.

Robustness for the final window matters more than squeezing the dev window.
Nothing here is fitted to particular dev bars: the lookback, cadence, count
and weight are round, defensible numbers chosen before looking at fine
detail, the score is a plain ratio of closes with no fitted coefficients,
and ties break alphabetically so the two grader executions agree byte for
byte. The bot reads no clock, no environment and no randomness; it keeps its
own close history per symbol from the bars it is handed, appends every
close it sees even on silent bars, and otherwise speaks only through the
vendored bars-replay shim. If the final three days trend, it should ride the
leaders harder than the baseline rides the average; if they chop or fall,
the cash half and the positive-score filter are what keep it ahead of a
baseline that cannot say no.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LOOKBACK = 18          # hours of momentum required before a name can lead
REBALANCE_EVERY = 6    # hours between decision bars; silent in between
MAX_NAMES = 3          # leaders held at once, never padded with fallers
TARGET_WEIGHT = 0.16   # per-name target, with headroom under the 25% cap
TOPUP_FRACTION = 0.9   # only top up below 90% of target, avoiding dust
SLIPPAGE_BPS = 10000   # wide: sizing controls risk, not fill refusal

# Close history per symbol, appended on every batch whether or not this bar
# is a decision bar, so the eighteen-hour ratio always spans real bars.
_closes = {}


def _score(symbol):
    """Eighteen-hour close-to-close return, or None without enough history."""
    hist = _closes.get(symbol)
    if not hist or len(hist) <= LOOKBACK:
        return None
    past = hist[-1 - LOOKBACK]
    if past <= 0:
        return None
    return hist[-1] / past - 1.0


def on_batch(state, batch):
    """Record closes every bar; trade only on six-hour decision bars."""
    for bar in batch["bars"]:
        _closes.setdefault(bar["symbol"], []).append(int(bar["c"]))

    if state.seq < LOOKBACK or state.seq % REBALANCE_EVERY != 0:
        return []

    # Degenerate-account guard: with no equity there is nothing to size
    # against, and negative cash would make every buy bound meaningless, so
    # stay silent rather than emit orders the harness must reject.
    if state.equity <= 0 or state.cash < 0:
        return []

    # Rank every symbol with a positive eighteen-hour score, best first;
    # alphabetical tie-break keeps both grader executions identical.
    scored = []
    for symbol in state.symbols:
        score = _score(symbol)
        if score is not None and score > 0:
            scored.append((score, symbol))
    scored.sort(key=lambda item: (-item[0], item[1]))
    candidates = [symbol for _, symbol in scored[:MAX_NAMES]]
    candidate_set = set(candidates)

    orders = []

    # Exit rule: anything held that is no longer a leader is sold in full.
    for symbol in sorted(state.positions):
        if symbol not in candidate_set:
            qty = state.positions[symbol].qty
            if qty > 0:
                orders.append({
                    "side": "sell",
                    "symbol": symbol,
                    "qty": qty,
                    "max_slippage_bps": SLIPPAGE_BPS,
                })

    # Buys are bounded by cash in this reply only; same-reply sell proceeds
    # do not fund them, so track and decrement the reply's cash locally.
    cash_reply = state.cash
    equity = state.equity
    target = TARGET_WEIGHT * equity
    cap_value = 0.25 * equity
    # Dust floor: the larger of one whole quote unit (10**quote_scale raw
    # units, i.e. one dollar at scale 6) and the harness minimum notional,
    # so a computed top-up never dies as below_min_notional.
    one_dollar = 10 ** state.hello["capital"]["quote_scale"]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    dust_floor = max(one_dollar, min_notional)

    for symbol in candidates:
        held = state.positions.get(symbol)
        value = state.value(symbol, held.qty) if held else 0
        if value >= TOPUP_FRACTION * target:
            continue
        notional = min(target - value, cash_reply, cap_value - value)
        if notional < dust_floor:
            continue
        notional = int(notional)
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": notional,
            "max_slippage_bps": SLIPPAGE_BPS,
        })
        cash_reply -= notional

    # Sells were queued first, so trimming keeps exits ahead of entries.
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
