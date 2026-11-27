"""Lightweight FAQ / catalog retrieval (token overlap, no embeddings needed for small businesses).

Works on any objects with the right attributes, so it is independent of the ORM.
"""
from __future__ import annotations

from typing import Any, Iterable

from .text import tokenize


def faq_score(query_tokens: set[str], question: str, keywords: str = "", *, keyword_bonus: bool = True) -> float:
    """0..1 similarity between a customer message and a stored FAQ question."""
    q_tokens = set(tokenize(question))
    if not q_tokens or not query_tokens:
        return 0.0
    inter = query_tokens & q_tokens
    jaccard = len(inter) / len(query_tokens | q_tokens)
    containment = len(inter) / len(q_tokens)
    score = 0.5 * jaccard + 0.5 * containment
    if keyword_bonus:
        k = set(tokenize(keywords))
        if k and (query_tokens & k):
            score += 0.15
    return min(score, 1.0)


def rank_faqs(query: str, faqs: Iterable[Any], top_k: int = 5, min_score: float = 0.15) -> list[tuple[float, Any]]:
    qt = set(tokenize(query))
    scored = [(faq_score(qt, f.question, f.keywords or ""), f) for f in faqs]
    scored = [s for s in scored if s[0] >= min_score]
    scored.sort(key=lambda s: s[0], reverse=True)
    return scored[:top_k]


def best_faq_match(query: str, faqs: Iterable[Any], threshold: float = 0.9) -> Any | None:
    """Near-exact match only (keyword bonus off) so the bot can skip the LLM for canned questions."""
    qt = set(tokenize(query))
    best, best_score = None, 0.0
    for f in faqs:
        s = faq_score(qt, f.question, keyword_bonus=False)
        if s > best_score:
            best, best_score = f, s
    return best if best is not None and best_score >= threshold else None


def _price(p: Any) -> float | None:
    return float(p.price) if getattr(p, "price", None) is not None else None


def rank_products(
    query: str | None,
    products: Iterable[Any],
    *,
    category: str | None = None,
    max_price: float | None = None,
    top_k: int = 3,
) -> list[Any]:
    """Best catalog matches for a customer's needs, honouring category / budget filters."""
    cat_tokens = set(tokenize(category)) if category else set()
    filtered = []
    for p in products:
        if getattr(p, "available", True) is False:
            continue
        if cat_tokens and not (cat_tokens & set(tokenize(p.category))):
            continue
        price = _price(p)
        if max_price is not None and price is not None and price > max_price:
            continue
        filtered.append(p)

    def by_price(p: Any):
        pr = _price(p)
        return (pr is None, pr or 0.0)

    qt = set(tokenize(query))
    if not qt:
        return sorted(filtered, key=by_price)[:top_k]

    scored: list[tuple[float, Any]] = []
    for p in filtered:
        doc = set(tokenize(" ".join(filter(None, [p.name, p.category, p.tags, p.description]))))
        hits = qt & doc
        if not hits:
            continue
        name_hits = qt & set(tokenize(p.name))
        scored.append((len(hits) / len(qt) + 0.3 * len(name_hits) / len(qt), p))

    if not scored:
        # Vague query ("something affordable") but a filter was given: still offer what fits.
        if category or max_price is not None:
            return sorted(filtered, key=by_price)[:top_k]
        return []

    scored.sort(key=lambda s: (-s[0], by_price(s[1])))
    return [p for _, p in scored[:top_k]]


def product_to_dict(p: Any, currency: str = "INR") -> dict:
    price = _price(p)
    return {
        "name": p.name,
        "category": p.category or None,
        "price": f"{currency} {price:,.0f}" if price is not None else "price on request",
        "description": (p.description or "")[:220],
        "url": getattr(p, "url", None),
    }
