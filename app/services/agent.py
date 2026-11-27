"""The LLM tool-calling loop: FAQ answers, product recommendations, lead capture, human handoff."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from ..timeutil import utcnow
from . import crud
from .lead_logic import DEFAULT_REQUIRED, LEAD_FIELDS, merge_lead, missing_fields
from .llm import LLMClient
from .prompts import build_system_prompt
from .retrieval import product_to_dict, rank_faqs, rank_products
from .text import to_whatsapp_format

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
MAX_FAQS_IN_PROMPT = 8
FALLBACK_REPLY = (
    "Sorry, I'm having a little trouble right now. A team member will get back to you shortly."
)

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "recommend_products",
            "description": (
                "Search this business's catalog (membership plans, properties, programmes, products) "
                "and return the best matches for what the customer needs. Always call this before "
                "recommending anything; never invent items or prices."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Customer's needs as a few keywords, e.g. 'weight loss' or '2bhk gachibowli' or 'canada masters'"},
                    "category": {"type": "string", "description": "Optional category filter"},
                    "max_price": {"type": "number", "description": "Optional maximum price in the catalog currency"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_lead",
            "description": (
                "Save details the customer has shared. Call it every time they give new information, "
                "passing only the fields they just provided. The result says what is still missing."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "interest": {"type": "string", "description": "What they want, e.g. 'annual plan, weight loss'"},
                    "budget": {"type": "string"},
                    "timeline": {"type": "string", "description": "When they want to start/buy/move/apply"},
                    "location": {"type": "string"},
                    "notes": {"type": "string", "description": "Other useful context for the sales team"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_human_handoff",
            "description": "Pass the conversation to a human (complaints, refunds, payment issues, or the customer asks for a person).",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
]


@dataclass
class TurnContext:
    db: Any
    business: Any
    customer: Any
    faqs: list
    products: list
    lead: Any | None = None
    # outputs the caller acts on after the reply is sent
    lead_to_sync: int | None = None
    handoff_reason: str | None = None
    tool_log: list[str] = field(default_factory=list)


def _required_fields(business: Any) -> list[str]:
    return list(business.required_lead_fields or DEFAULT_REQUIRED)


def execute_tool(name: str, args: Any, ctx: TurnContext) -> dict:
    args = args if isinstance(args, dict) else {}
    ctx.tool_log.append(name)

    if name == "recommend_products":
        max_price = args.get("max_price")
        try:
            max_price = float(max_price) if max_price is not None else None
        except (TypeError, ValueError):
            max_price = None
        matches = rank_products(
            args.get("query"), ctx.products, category=args.get("category"), max_price=max_price
        )
        if not matches:
            return {
                "matches": [],
                "note": "Nothing in the catalog fits. Say so honestly and offer to have the team follow up.",
            }
        return {"matches": [product_to_dict(p, ctx.business.currency) for p in matches]}

    if name == "update_lead":
        lead = ctx.lead or crud.get_or_create_open_lead(ctx.db, ctx.business, ctx.customer)
        ctx.lead = lead
        changed, errors = merge_lead(lead, args)
        missing = missing_fields(lead, _required_fields(ctx.business))

        if not missing and lead.status == "collecting":
            lead.status = "qualified"
            lead.qualified_at = utcnow()
            lead.crm_status = "pending"
            ctx.lead_to_sync = lead.id
        elif not missing and changed and lead.status == "qualified":
            lead.crm_status = "pending"  # customer added details after qualifying -> re-sync
            ctx.lead_to_sync = lead.id
        ctx.db.commit()

        result: dict[str, Any] = {"saved": changed, "errors": errors, "missing": missing, "status": lead.status}
        if missing:
            result["instruction"] = f"Ask for '{missing[0]}' next (one question only)."
        else:
            result["instruction"] = "All required details captured. Confirm the team will contact them soon."
        return result

    if name == "request_human_handoff":
        reason = str(args.get("reason") or "customer needs help")[:300]
        ctx.customer.handoff = True
        ctx.handoff_reason = reason
        ctx.db.commit()
        return {"ok": True, "instruction": "Tell the customer a team member will reply here soon."}

    return {"error": f"unknown tool '{name}'"}


def _prompt_for(ctx: TurnContext, user_text: str, is_first_contact: bool) -> str:
    b = ctx.business
    if len(ctx.faqs) > MAX_FAQS_IN_PROMPT:
        selected = [f for _, f in rank_faqs(user_text, ctx.faqs, top_k=6)] or ctx.faqs[:6]
    else:
        selected = list(ctx.faqs)
    required = _required_fields(b)
    lead_state = {f: getattr(ctx.lead, f, None) for f in LEAD_FIELDS} if ctx.lead else {}
    missing = missing_fields(ctx.lead, required) if ctx.lead else list(required)
    return build_system_prompt(
        business_name=b.name,
        category=b.category,
        persona=b.persona or "",
        greeting=b.greeting or "",
        currency=b.currency,
        faqs=[(f.question, f.answer) for f in selected],
        required_fields=required,
        field_hints=b.lead_hints or {},
        lead_state=lead_state,
        missing=missing,
        profile_name=ctx.customer.profile_name,
        is_first_contact=is_first_contact,
    )


def run_turn(llm: LLMClient, ctx: TurnContext, history: list[dict], user_text: str, *, is_first_contact: bool) -> str:
    messages: list[dict] = [
        {"role": "system", "content": _prompt_for(ctx, user_text, is_first_contact)},
        *history,
        {"role": "user", "content": user_text},
    ]
    for _ in range(MAX_TOOL_ROUNDS):
        result = llm.complete(messages, TOOLS)
        if not result.tool_calls:
            return to_whatsapp_format(result.content) or FALLBACK_REPLY
        messages.append(result.raw_message)
        for call in result.tool_calls:
            out = execute_tool(call.name, call.arguments, ctx)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(out, ensure_ascii=False, default=str),
                }
            )
    # Tool budget exhausted: force a plain-text answer.
    result = llm.complete(messages, None)
    return to_whatsapp_format(result.content) or FALLBACK_REPLY
