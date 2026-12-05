import unittest
from pathlib import Path

from mm.sim import run
from mm.strategy import Fill, MarketMaker, NaiveQuoter
from mm.tape import Step, load


ROOT = Path(__file__).resolve().parents[1]
TAPE = ROOT / "data" / "sample_tape.json"


class InvariantTests(unittest.TestCase):
    def test_adverse_markout_widens_the_next_spread(self) -> None:
        agent = MarketMaker()
        calm = agent.quote(100.0, 0.01)
        agent.on_fill(Fill("0-buy", "buy", calm.bid, 1.0, 0))
        toxic = agent.quote(99.0, 0.01)
        self.assertGreater(toxic.spread, calm.spread)
        self.assertGreater(agent.buy_tox, 0.0)
        self.assertEqual(agent.sell_tox, 0.0)
        self.assertLess(agent.markouts[-1], 0.0)

    def test_sample_tape_holds_risk_and_accounting_invariants(self) -> None:
        tick, steps = load(TAPE)
        agent = MarketMaker()
        result = run(agent, steps, tick)
        ids = [fill.fill_id for fill in result.fills]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(result.records)
        for record in result.records:
            quote = record.quote
            if quote.bid_size > 0 and quote.ask_size > 0:
                self.assertLess(quote.bid, quote.ask)
                self.assertGreaterEqual(quote.spread + 1e-12, tick)
            self.assertLessEqual(abs(record.inventory), agent.q_max + 1e-9)
        cash = 0.0
        inventory = 0.0
        for fill in result.fills:
            if fill.side == "buy":
                cash -= fill.price * fill.qty
                inventory += fill.qty
            else:
                cash += fill.price * fill.qty
                inventory -= fill.qty
        self.assertAlmostEqual(cash, agent.cash, places=9)
        self.assertAlmostEqual(inventory, agent.inventory, places=9)
        last_mid = result.records[-1].mid
        self.assertAlmostEqual(agent.equity(last_mid), cash + inventory * last_mid, places=9)

    def test_agent_pnl_and_inventory_beat_the_fixed_spread_baseline(self) -> None:
        tick, steps = load(TAPE)
        agent = MarketMaker()
        naive = NaiveQuoter()
        agent_run = run(agent, steps, tick)
        naive_run = run(naive, steps, tick)
        self.assertGreater(len(agent.markouts), 10)
        self.assertGreater(agent_run.terminal_equity, naive_run.terminal_equity)
        self.assertLess(agent_run.mean_abs_inventory(), naive_run.mean_abs_inventory())

    def test_quote_api_has_no_lookahead_argument(self) -> None:
        code = MarketMaker.quote.__code__
        self.assertNotIn("informed", code.co_varnames)
        self.assertNotIn("future", code.co_varnames)
        sample = [Step(0, 100.0, "buy", 1.0, True), Step(1, 100.2, None, 0.0, False)]
        agent = MarketMaker()
        run(agent, sample, 0.01)
        self.assertTrue(agent.markouts)
