"""The Modal GPU budget, with a fake worker in place of Modal."""

import pytest

from qgen.backends import BudgetExceeded, LLMRequest, ModalVLLM
from qgen.modal_app import gpu_rate


class FakeCall:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class FakeWriter:
    """Each batch takes 600 s on an A100-40GB; the first one on a container also reports startup."""

    def __init__(self):
        self.started = False
        self.batches = 0
        self.generate = self

    def spawn(self, chunk):
        self.batches += 1
        startup = 0.0 if self.started else 300.0
        self.started = True
        return FakeCall({"replies": [{"text": "{}"} for _ in chunk], "gpu": "NVIDIA A100-SXM4-40GB",
                         "seconds": 600.0, "startup_seconds": startup})


def make(budget, spend):
    llm = ModalVLLM(chunk=2, budget_usd=budget, spent=lambda: sum(u for _, _, u in spend),
                    record=lambda gpu, seconds, usd: spend.append((gpu, seconds, usd)), log=lambda *a: None)
    llm.writer = FakeWriter()
    return llm


def requests(n):
    return [LLMRequest(tag="t", developer="d", user=str(i), schema={}) for i in range(n)]


def test_gpu_rates_by_device_name():
    assert gpu_rate("NVIDIA A100-SXM4-40GB") == 2.10
    assert gpu_rate("NVIDIA A100 80GB PCIe") == 2.50
    assert gpu_rate("NVIDIA H100 80GB HBM3") == 3.95
    assert gpu_rate("NVIDIA A10") == 1.10
    assert gpu_rate("Some future GPU") == 3.95  # unknown cards are priced conservatively


def test_spend_is_recorded_per_batch():
    spend = []
    replies = make(0, spend)(requests(4))
    assert len(replies) == 4 and len(spend) == 2
    # 600 s + 300 s startup, then 600 s, at $2.10 per hour.
    assert spend[0][2] == pytest.approx(900 * 2.10 / 3600)
    assert sum(u for *_, u in spend) == pytest.approx(1500 * 2.10 / 3600)


def test_stops_before_overspending_and_keeps_finished_batches():
    spend = []
    llm = make(0.70, spend)  # one batch costs about $0.35, the first about $0.53 with startup
    with pytest.raises(BudgetExceeded, match="Raise --budget-usd"):
        llm(requests(2))
        llm(requests(2))
    assert llm.writer.batches == 1  # the second batch was never sent
    assert sum(u for *_, u in spend) <= 0.70


def test_first_batch_refused_when_budget_is_already_used():
    spend = [("gpu", 1.0, 29.9)]
    llm = make(30.0, spend)
    with pytest.raises(BudgetExceeded):
        llm(requests(2))
    assert llm.writer.batches == 0
