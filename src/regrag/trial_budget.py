"""Conservative per-request trial spending guard; not an Azure invoice cap.

Only text chat on the explicitly priced deployment names is supported. Input is
reserved using UTF-8 request bytes plus framing headroom; output uses max_tokens.
Prices, FX and tax are operator assumptions, recorded with the evidence.
"""
import json
from decimal import Decimal

from regrag.run_evidence import write_json


class BudgetStop(RuntimeError):
    """Stop paid work while retaining checkpoints and the reserved budget."""


class TrialBudget:
    def __init__(self, path, limit_pln, deployments, input_usd=.44, output_usd=1.76, usd_pln=4.0, tax=1.23):
        self.path = path
        values = [Decimal(str(v)) for v in (limit_pln, input_usd, output_usd, usd_pln, tax)]
        if any(not v.is_finite() or v <= 0 for v in values) or values[-1] < 1:
            raise ValueError("Budget, rates and FX must be positive finite values; tax multiplier must be >= 1")
        self.limit, self.input_rate, self.output_rate, self.fx, self.tax = values
        self.deployments = set(deployments)
        self.spent = Decimal(0)
        self.pending = Decimal(0)
        self.stopped = ""
        self.calls = 0

    def cost(self, prompt, completion):
        return (Decimal(prompt) * self.input_rate + Decimal(completion) * self.output_rate) / 1_000_000 * self.fx * self.tax

    def snapshot(self):
        return {"limit_pln": str(self.limit), "estimated_spent_pln": str(self.spent),
                "reserved_pln": str(self.pending), "stopped": self.stopped or None, "settled_calls": self.calls,
                "input_usd_per_million": str(self.input_rate), "output_usd_per_million": str(self.output_rate),
                "usd_pln": str(self.fx), "tax_multiplier": str(self.tax), "deployments": sorted(self.deployments),
                "scope": "Conservative text-chat estimate under supplied prices/FX/tax; not an Azure billing hard cap"}

    def save(self):
        write_json(self.path, self.snapshot())

    def stop(self, reason):
        self.stopped = reason
        self.save()
        raise BudgetStop(reason)

    def reservation(self, kwargs):
        # A byte count deliberately overestimates text tokenization. Include the
        # schema and other request parameters, plus 16K tokens of framing headroom.
        prompt_bound = len(json.dumps(kwargs, ensure_ascii=False).encode("utf-8")) + 16_384
        return self.cost(prompt_bound, kwargs["max_tokens"])

    def reserve(self, kind, kwargs):
        if self.stopped:
            raise BudgetStop(self.stopped)
        if self.pending:
            self.stop("An earlier request has unresolved spend")
        if kind != "chat" or kwargs.get("model") not in self.deployments:
            self.stop("Unpriced request kind or deployment")
        maximum = kwargs.get("max_tokens")
        if type(maximum) is not int or maximum <= 0:
            self.stop("A positive explicit output-token bound is required")
        messages = kwargs.get("messages")
        if not isinstance(messages, list) or not messages or any(
            not isinstance(m, dict) or not isinstance(m.get("content"), str) for m in messages
        ):
            self.stop("Only text chat requests are covered by this budget")
        reservation = self.reservation(kwargs)
        if self.spent + reservation > self.limit:
            self.stop("The next request reservation would exceed the trial budget")
        self.pending = reservation
        self.save()  # persisted before dispatch, including on a later interruption

    def settle(self, usage):
        keys = ("prompt_tokens", "completion_tokens")
        if not usage or any(type(usage.get(k)) is not int or usage[k] < 0 for k in keys):
            self.stopped = "Provider usage is unknown; no further paid requests permitted"
            self.save()
            return
        charge = self.cost(usage["prompt_tokens"], usage["completion_tokens"])
        if charge > self.pending:
            self.stopped = "Provider usage exceeded the conservative reservation"
        self.spent += charge
        self.pending = Decimal(0)
        self.calls += 1
        self.save()
