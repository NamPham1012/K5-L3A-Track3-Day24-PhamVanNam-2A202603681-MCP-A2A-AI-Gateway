import asyncio
from copy import deepcopy

from student_agent.workflow import solve_case


class Trace:
    def __init__(self):
        self.events = []

    def emit(self, **event):
        self.events.append(event)


class Gateway:
    def __init__(self, data):
        self.data = data

    async def call(self, tool, *, case_id, **args):
        return {"evidence_ref": "ev_" + tool + "_" + "x" * 24, "data": deepcopy(self.data[tool])}


async def run():
    case = {
        "case_id": "CASE_001",
        "referenced_order_ids": ["o"],
        "customer_message": "arrived late",
        "received_at": "2020-01-03T00:00:00Z",
    }
    data = {
        "get_order": {
            "order_status": "delivered",
            "order_estimated_delivery_date": "2020-01-02 00:00:00",
            "order_delivered_customer_date": "2020-01-03 00:00:00",
        },
        "get_order_items": {
            "items": [
                {
                    "item_id": "i",
                    "seller_id": "s",
                    "shipping_limit_date": "2020-01-01 10:00:00",
                    "price": 10,
                    "freight_value": 2,
                }
            ]
        },
        "get_shipment": {
            "shipment_id": "sh",
            "carrier_id": "carrier",
            "delivered_at": "2020-01-03 00:00:00",
            "handed_to_carrier_at": "2020-01-01 11:00:00",
        },
        "get_policy": {
            "definition": "late",
            "compensation": "freight",
            "split_payment": "yes",
            "duplicate_capture": "yes",
            "overcharge": "yes",
        },
        "get_payments": {
            "payments": [
                {
                    "status": "captured",
                    "authorization_id": "a",
                    "payment_value": 12,
                    "payment_reference": "p1",
                },
                {
                    "status": "captured",
                    "authorization_id": "a",
                    "payment_value": 12,
                    "payment_reference": "p2",
                },
            ]
        },
    }
    trace = Trace()
    out = await solve_case(case, Gateway(data), trace)
    assert out["assessment"]["primary_issue"] == "late_delivery_seller"
    assert out["financial_resolution"]["recommended_refund_brl"] == 2
    data["get_shipment"]["delivered_at"] = "2020-01-02 23:59:59"
    data["get_order"]["order_delivered_customer_date"] = "2020-01-02 23:59:59"
    out = await solve_case(case, Gateway(data), Trace())
    assert out["assessment"]["primary_issue"] == "unsupported_claim"
    case["customer_message"] = "charged twice"
    out = await solve_case(case, Gateway(data), Trace())
    assert out["assessment"]["primary_issue"] == "duplicate_charge"
    assert out["financial_resolution"]["recommended_refund_brl"] == 12
    data["get_order"] = {"found": False}
    trace = Trace()
    out = await solve_case(case, Gateway(data), trace)
    assert out["assessment"]["primary_issue"] == "insufficient_evidence"
    assert out["evidence_refs"] and out["financial_resolution"]["recommended_refund_brl"] == 0
    assert {
        r
        for e in trace.events
        if e["event_type"] == "tool_result_consumed"
        for r in e["evidence_refs"]
    } == set(out["evidence_refs"])
    print("4 workflow boundary checks passed")


if __name__ == "__main__":
    asyncio.run(run())
