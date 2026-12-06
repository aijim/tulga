import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from experiments.accuracy_budget_ledger import BudgetExceeded, BudgetLedger


def contend(path, queue, gate):
    ledger=BudgetLedger(path, .45, .45, str(multiprocessing.current_process().pid))
    gate.wait()
    try:ledger.reserve('gpt-6.2-sol', 10000, 100);queue.put('reserved')
    except BudgetExceeded:queue.put('rejected')


class LedgerTests(unittest.TestCase):
    def test_seed_outstanding_settlement_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ledger';l=BudgetLedger(p,3,2,'task');l.seed('.91','1')
            l.reserve('gpt-6.2-sol', 61995, 2048)
            with self.assertRaises(BudgetExceeded):l.reserve('gpt-6.2-sol', 1, 1)
            l.settle({'provider_response': {'service_tier':'default'},'usage':{'input_tokens':15000,'output_tokens':100}})
            e=json.loads(p.read_text());self.assertEqual(e[-1]['status'],'settled');self.assertEqual(e[-1]['reserved_usd'],'0.076')
            other=BudgetLedger(p,3,2,'other')
            with self.assertRaises(BudgetExceeded):other.reserve('gpt-6.2-sol',200000,2048)
    def test_unknown_tier_or_usage_keeps_reservation(self):
        for response in ({'usage':{'input_tokens':1,'output_tokens':1}}, {'raw_data':{'service_tier':'default'},'usage':{}}, {'raw_data':{'service_tier':'priority'},'usage':{'input_tokens':1,'output_tokens':1}}):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as d:
                p=Path(d)/'ledger';l=BudgetLedger(p,2,2,'task');l.reserve('gpt-6.2-sol',100,100)
                with self.assertRaises(BudgetExceeded):l.settle(response)
                self.assertEqual(json.loads(p.read_text())[-1]['status'],'outstanding')
    def test_concurrent_reservations_cannot_exceed_batch(self):
        with tempfile.TemporaryDirectory() as d:
            p=str(Path(d)/'ledger');q=multiprocessing.Queue();gate=multiprocessing.Event()
            processes=[multiprocessing.Process(target=contend,args=(p,q,gate)) for _ in range(5)]
            for process in processes:process.start()
            gate.set()
            for process in processes:process.join(10);self.assertEqual(process.exitcode,0)
            outcomes=[q.get(timeout=3) for _ in processes];self.assertEqual(outcomes.count('reserved'),4);self.assertEqual(outcomes.count('rejected'),1)
            self.assertLessEqual(sum(float(x['reserved_usd']) for x in json.loads(Path(p).read_text())),.45)
