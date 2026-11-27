from decimal import Decimal
from types import SimpleNamespace as NS

from app.services.retrieval import best_faq_match, rank_faqs, rank_products

FAQS = [
    NS(question="What are your opening hours?", answer="Mon-Sat 5:30am-10:30pm", keywords="timings hours"),
    NS(question="Do you offer a free trial?", answer="Yes, 1-day trial", keywords="trial free pass"),
    NS(question="Where are you located?", answer="Madhapur", keywords="address location"),
]

PRODUCTS = [
    NS(name="Monthly Membership", description="Full gym access", category="membership", tags="monthly", price=Decimal("2500"), url=None, available=True),
    NS(name="Annual Membership", description="Best value, 2 PT sessions", category="membership", tags="annual yearly", price=Decimal("18000"), url=None, available=True),
    NS(name="Personal Training", description="Weight loss coaching", category="training", tags="trainer weight loss", price=Decimal("9000"), url=None, available=True),
    NS(name="Retired Plan", description="Old", category="membership", tags="", price=Decimal("100"), url=None, available=False),
]


def test_fast_path_only_for_near_exact_questions():
    assert best_faq_match("What are your opening hours?", FAQS, 0.9) is FAQS[0]
    assert best_faq_match("opening hours", FAQS, 0.9) is FAQS[0]
    # extra detail in the question -> leave it to the LLM
    assert best_faq_match("what are your opening hours on republic day sunday", FAQS, 0.9) is None
    assert best_faq_match("how much is the annual plan", FAQS, 0.9) is None


def test_rank_faqs_uses_keywords():
    ranked = rank_faqs("is there a free pass to try?", FAQS)
    assert ranked and ranked[0][1] is FAQS[1]
    assert rank_faqs("zzz qqq", FAQS) == []


def test_rank_products_by_query():
    res = rank_products("weight loss", PRODUCTS)
    assert res[0].name == "Personal Training"


def test_rank_products_filters_and_skips_unavailable():
    res = rank_products("membership", PRODUCTS, max_price=5000)
    assert [p.name for p in res] == ["Monthly Membership"]
    assert "Retired Plan" not in [p.name for p in rank_products("membership", PRODUCTS)]
    res = rank_products("anything", PRODUCTS, category="training")
    assert [p.name for p in res] == ["Personal Training"]  # vague query + filter -> offer what fits


def test_rank_products_no_match_and_empty_query():
    assert rank_products("helicopter", PRODUCTS) == []
    cheapest_first = rank_products("", PRODUCTS, top_k=2)
    assert [p.name for p in cheapest_first] == ["Monthly Membership", "Personal Training"]
