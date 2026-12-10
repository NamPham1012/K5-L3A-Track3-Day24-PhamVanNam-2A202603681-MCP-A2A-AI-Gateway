from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .fallback import insufficient_evidence_output
from .resilience import ResilientGateway
from .trace import TraceWriter


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Invalid monetary evidence") from None


def timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


async def solve_case(
    case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter
) -> dict[str, Any]:
    cid = case["case_id"]
    refs: list[str] = []

    async def lookup(agent: str, tool: str, **args: str) -> dict[str, Any]:
        trace.emit(
            case_id=cid,
            event_type="task_assigned",
            actor="coordinator",
            target=agent,
            decision_code="CHECK_" + tool[4:].upper(),
        )
        result = await gateway.call(tool, case_id=cid, **args)
        ref = result["evidence_ref"]
        refs.append(ref)
        trace.emit(
            case_id=cid,
            event_type="tool_result_consumed",
            actor=agent,
            tool_name=tool,
            evidence_refs=[ref],
        )
        trace.emit(
            case_id=cid,
            event_type="handoff",
            actor=agent,
            target="coordinator",
            decision_code="EVIDENCE_READY",
            evidence_refs=[ref],
        )
        return result["data"]

    def fallback(reason: str) -> dict[str, Any]:
        output = insufficient_evidence_output(cid, reason=reason, evidence_refs=refs)
        trace.emit(
            case_id=cid,
            event_type="verification_completed",
            actor="verifier",
            decision_code="INSUFFICIENT_EVIDENCE",
            evidence_refs=output["evidence_refs"],
        )
        return output

    ids = case.get("referenced_order_ids") or []
    if len(ids) != 1:
        return fallback("ORDER_SCOPE_UNCLEAR")
    oid = ids[0]
    order = await lookup("order-agent", "get_order", order_id=oid)
    if order.get("found") is False:
        return fallback("ORDER_NOT_FOUND")

    message = case.get("customer_message", "").lower()
    if "refund" in message and any(word in message for word in ("haven't received", "where is")):
        kind = "refund"
    elif any(word in message for word in ("late", "promised date", "never received")):
        kind = "shipment"
    elif any(word in message for word in ("cancel", "out of stock", "unavailable")):
        kind = "order"
    elif any(word in message for word in ("charge", "payment", "amount taken")):
        kind = "payment"
    else:
        return fallback("CLAIM_UNCLEAR")

    items: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    shipment: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    amount = Decimal("0.00")
    entity: str | None = oid
    party, party_id = "unknown", None
    status, action = "action_required", "ISSUE_REFUND"
    issue = ""

    try:
        if kind in ("order", "payment", "shipment"):
            item_data = await lookup("order-agent", "get_order_items", order_id=oid)
            if item_data.get("found") is False or not isinstance(item_data.get("items"), list):
                return fallback("ITEMS_MISSING")
            items = item_data["items"]
        if kind in ("order", "payment"):
            data = await lookup("payment-agent", "get_payments", order_id=oid)
            if data.get("found") is False or not isinstance(data.get("payments"), list):
                return fallback("PAYMENTS_MISSING")
            payments = [p for p in data["payments"] if p.get("status") == "captured"]
            if not payments:
                return fallback("CAPTURES_MISSING")
        if kind == "order":
            policy = await lookup("policy-agent", "get_policy", topic="refund")
            if not policy.get("canceled_or_unavailable_after_payment"):
                return fallback("POLICY_MISSING")
            state = order.get("order_status")
            if state not in ("canceled", "unavailable"):
                return fallback("ORDER_STATUS_UNSUPPORTED")
            issue = "canceled_order_paid" if state == "canceled" else "unavailable_order_paid"
            amount = sum((money(p["payment_value"]) for p in payments), Decimal("0"))
            party = "platform"
        elif kind == "payment":
            policy = await lookup("policy-agent", "get_policy", topic="payments")
            if not all(policy.get(k) for k in ("split_payment", "duplicate_capture", "overcharge")):
                return fallback("POLICY_MISSING")
            if not items:
                return fallback("ITEMS_MISSING")
            total = sum((money(p["payment_value"]) for p in payments), Decimal("0"))
            expected = sum(
                (money(i["price"]) + money(i["freight_value"]) for i in items), Decimal("0")
            )
            seen: set[tuple[str, Decimal]] = set()
            duplicates = []
            for payment in payments:
                auth = payment.get("authorization_id")
                key = (auth, money(payment["payment_value"]))
                if auth and key in seen:
                    duplicates.append(payment)
                if auth:
                    seen.add(key)
            if duplicates:
                issue = "duplicate_charge"
                amount = sum((money(p["payment_value"]) for p in duplicates), Decimal("0"))
                entity = duplicates[0].get("payment_reference")
                party = "payment_provider"
            elif total > expected:
                issue, amount, party = "payment_mismatch", total - expected, "payment_provider"
            elif total == expected and len(payments) > 1:
                issue, party, status, action = (
                    "valid_split_payment",
                    "customer",
                    "no_action",
                    "EXPLAIN_SPLIT_PAYMENT",
                )
            elif total == expected:
                issue, party, status, action = (
                    "unsupported_claim",
                    "customer",
                    "no_action",
                    "EXPLAIN_PAYMENT",
                )
            else:
                return fallback("PAYMENT_INCOMPLETE")
        elif kind == "refund":
            data = await lookup("refund-agent", "get_refunds", order_id=oid)
            policy = await lookup("policy-agent", "get_policy", topic="refund_sla")
            refunds = data.get("refunds")
            if data.get("found") is False or not isinstance(refunds, list) or not refunds:
                return fallback("REFUND_MISSING")
            refund = refunds[-1]
            if refund.get("status") == "failed" and policy.get("failed_refund"):
                issue, party, action = "refund_failed", "payment_provider", "REISSUE_REFUND"
                amount, entity = money(refund["amount"]), refund.get("refund_id")
            elif refund.get("status") == "pending" and policy.get("pending_within_sla"):
                now, due = timestamp(case.get("received_at")), timestamp(refund.get("expected_by"))
                if not now or not due or now > due:
                    return fallback("REFUND_SLA_UNCLEAR")
                issue, party, status, action = (
                    "refund_pending",
                    "payment_provider",
                    "no_action",
                    "INFORM_REFUND_STATUS",
                )
            else:
                return fallback("REFUND_STATUS_UNCLEAR")
        else:
            shipment = await lookup("shipment-agent", "get_shipment", order_id=oid)
            policy = await lookup("policy-agent", "get_policy", topic="late_delivery")
            if shipment.get("found") is False or not policy.get("definition"):
                return fallback("SHIPMENT_MISSING")
            delivered, estimated = (
                timestamp(shipment.get("delivered_at")),
                timestamp(order.get("order_estimated_delivery_date")),
            )
            if not delivered or not estimated:
                return fallback("DELIVERY_DATE_MISSING")
            order_delivery = timestamp(order.get("order_delivered_customer_date"))
            if order_delivery and order_delivery != delivered:
                source = await lookup("policy-agent", "get_policy", topic="data_sources")
                if "shipment" not in source.get("delivery_date", "").lower():
                    return fallback("SOURCE_CONFLICT")
                conflicts.append(
                    {
                        "field": "delivered_at",
                        "sources": ["order", "shipment"],
                        "selected_source": "shipment",
                        "resolution_code": "CARRIER_AUTHORITATIVE",
                    }
                )
            if delivered.date() <= estimated.date():
                issue, party, status, action = (
                    "unsupported_claim",
                    "customer",
                    "no_action",
                    "EXPLAIN_DELIVERY_DATE",
                )
            else:
                handed = timestamp(shipment.get("handed_to_carrier_at"))
                limits = [timestamp(i.get("shipping_limit_date")) for i in items]
                if (
                    not items
                    or not handed
                    or any(limit is None for limit in limits)
                    or not policy.get("compensation")
                ):
                    return fallback("HANDOFF_DATE_MISSING")
                amount = sum((money(i["freight_value"]) for i in items), Decimal("0"))
                if handed > max(limits):
                    issue, party = "late_delivery_seller", "seller"
                    sellers = {i.get("seller_id") for i in items if i.get("seller_id")}
                    party_id = next(iter(sellers)) if len(sellers) == 1 else None
                else:
                    issue, party, party_id = (
                        "late_delivery_logistics",
                        "logistics_provider",
                        shipment.get("carrier_id"),
                    )
    except (KeyError, TypeError, ValueError):
        return fallback("INVALID_EVIDENCE")

    def unique(values):
        return list(dict.fromkeys(value for value in values if value))[:20]
    output = {
        "schema_version": "day24-l3a-output-v2",
        "case_id": cid,
        "assessment": {"primary_issue": issue, "case_status": status, "confidence": 0.9},
        "affected_entities": {
            "order_ids": [oid],
            "item_ids": unique(i.get("item_id") for i in items),
            "seller_ids": unique(i.get("seller_id") for i in items),
            "payment_references": unique(p.get("payment_reference") for p in payments),
            "shipment_ids": unique([shipment.get("shipment_id")]),
        },
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": issue.upper(), "rank": 1}],
            "responsible_parties": [{"party_type": party, "party_id": party_id}],
        },
        "evidence_refs": list(dict.fromkeys(refs)),
        "data_conflicts": conflicts,
        "financial_resolution": {
            "currency": "BRL",
            "recommended_refund_brl": float(amount),
            "refund_lines": [
                {"reason_code": issue.upper(), "amount_brl": float(amount), "entity_id": entity}
            ]
            if amount > 0
            else [],
        },
        "resolution_actions": [action],
    }
    resolution = output["financial_resolution"]
    if (
        amount < 0
        or (status == "no_action" and amount != 0)
        or (status == "action_required" and not output["resolution_actions"])
        or sum((money(x["amount_brl"]) for x in resolution["refund_lines"]), Decimal("0")) != amount
        or not output["evidence_refs"]
        or not 0 <= output["assessment"]["confidence"] <= 1
    ):
        return fallback("VERIFICATION_FAILED")
    trace.emit(
        case_id=cid,
        event_type="verification_completed",
        actor="verifier",
        decision_code="PASS",
        evidence_refs=output["evidence_refs"],
    )
    return output
