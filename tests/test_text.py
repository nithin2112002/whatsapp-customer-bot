from app.services.text import (
    chunk_message,
    normalize_whatsapp,
    strip_whatsapp_prefix,
    to_whatsapp_format,
    tokenize,
)


def test_tokenize_stems_and_drops_stopwords():
    assert tokenize("What are your opening hours?") == ["open", "hour"]
    assert tokenize("pricing") == tokenize("prices")
    assert tokenize("") == [] and tokenize(None) == []


def test_normalize_whatsapp():
    assert normalize_whatsapp("+91 98765 43210") == "whatsapp:+919876543210"
    assert normalize_whatsapp("whatsapp:+14155238886") == "whatsapp:+14155238886"
    assert normalize_whatsapp(None) == ""
    assert strip_whatsapp_prefix("whatsapp:+919876543210") == "+919876543210"


def test_to_whatsapp_format():
    out = to_whatsapp_format("## Plans\n\n**Annual** is best.\n\n\n\nCall us")
    assert out == "Plans\n\n*Annual* is best.\n\nCall us"
    assert to_whatsapp_format(None) == ""


def test_chunk_short_and_empty():
    assert chunk_message("hello") == ["hello"]
    assert chunk_message("   ") == []


def test_chunk_respects_limit_and_loses_nothing():
    paras = [("word " * 60).strip() for _ in range(10)]  # ~300 chars each
    text = "\n\n".join(paras)
    chunks = chunk_message(text, limit=700)
    assert len(chunks) > 1
    assert all(len(c) <= 700 for c in chunks)
    assert " ".join(" ".join(chunks).split()) == " ".join(text.split())


def test_chunk_long_paragraph_and_giant_word():
    chunks = chunk_message("a" * 2500 + " tail", limit=1000)
    assert all(len(c) <= 1000 for c in chunks)
    assert "".join(chunks).replace(" ", "") == "a" * 2500 + "tail"
