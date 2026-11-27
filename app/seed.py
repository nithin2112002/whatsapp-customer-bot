"""Load / refresh the sample businesses.

    python -m app.seed
    python -m app.seed --number ironcore-fitness=whatsapp:+919876543210 --staff ironcore-fitness=whatsapp:+919800000000
"""
from __future__ import annotations

import argparse
from decimal import Decimal

from sqlalchemy import select

from .database import get_session_factory, init_db
from .models import Business, Faq, Product
from .seed_data import BUSINESSES
from .services.text import normalize_whatsapp


def _pairs(values: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for v in values or []:
        slug, _, number = v.partition("=")
        if not number:
            raise SystemExit(f"Expected slug=number, got '{v}'")
        out[slug.strip()] = normalize_whatsapp(number)
    return out


def seed(numbers: dict[str, str] | None = None, staff: dict[str, str] | None = None) -> int:
    numbers, staff = numbers or {}, staff or {}
    init_db()
    with get_session_factory()() as db:
        for data in BUSINESSES:
            b = db.scalar(select(Business).where(Business.slug == data["slug"]))
            if b is None:
                b = Business(slug=data["slug"])
                db.add(b)
            b.name = data["name"]
            b.category = data["category"]
            b.whatsapp_number = numbers.get(data["slug"], b.whatsapp_number or data["whatsapp_number"])
            b.currency = data["currency"]
            b.greeting = data["greeting"]
            b.persona = data["persona"]
            b.required_lead_fields = data["required_lead_fields"]
            b.lead_hints = data["lead_hints"]
            b.staff_whatsapp = staff.get(data["slug"], b.staff_whatsapp)
            b.active = True
            b.public_demo = True  # shown in the website's live demo
            # Replace catalog + FAQs so re-running the seed is idempotent.
            b.faqs = [Faq(question=q, answer=a, keywords=k) for q, a, k in data["faqs"]]
            b.products = [
                Product(name=n, description=d, category=c, tags=t, price=Decimal(p))
                for n, d, c, t, p in data["products"]
            ]
        db.commit()
    return len(BUSINESSES)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--number", action="append", help="slug=whatsapp number the business receives on")
    ap.add_argument("--staff", action="append", help="slug=staff whatsapp number for handoff alerts")
    args = ap.parse_args()
    print(f"Seeded {seed(_pairs(args.number), _pairs(args.staff))} businesses")
