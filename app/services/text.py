"""Pure text helpers: tokenising, WhatsApp formatting, message chunking, number normalising."""
from __future__ import annotations

import re

STOPWORDS = frozenset(
    """a an the is are was were be been am do does did to of in on at for from with and or but
    if so than then this that these those it its i me my we our you your yours can could would
    should will shall may might please hi hello hey hii tell us about what which who whom how
    when where there any some""".split()
)

_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def tokenize(text: str | None) -> list[str]:
    """Lower-case, drop stopwords, light stemming (hours->hour, pricing/price->pric)."""
    if not text:
        return []
    return [_stem(w) for w in _WORD_RE.findall(text.lower()) if w not in STOPWORDS]


def normalize_whatsapp(number: str | None) -> str:
    """'+91 98765 43210' / 'whatsapp:+919876543210' -> 'whatsapp:+919876543210'."""
    if not number:
        return ""
    n = number.strip().replace(" ", "")
    if n.lower().startswith("whatsapp:"):
        n = n[len("whatsapp:"):]
    return f"whatsapp:{n}"


def strip_whatsapp_prefix(number: str | None) -> str:
    n = (number or "").strip()
    return n[len("whatsapp:"):] if n.lower().startswith("whatsapp:") else n


_BOLD_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)


def to_whatsapp_format(text: str | None) -> str:
    """Convert common Markdown the model emits into WhatsApp style (*bold*, no headings)."""
    if not text:
        return ""
    text = _BOLD_RE.sub(r"*\1*", text)
    text = _HEADING_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_long(text: str, limit: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for word in text.split(" "):
        while len(word) > limit:  # a single "word" longer than the limit: hard cut
            if current:
                pieces.append(current)
                current = ""
            pieces.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) <= limit:
            current = candidate
        else:
            pieces.append(current)
            current = word
    if current:
        pieces.append(current)
    return pieces


def chunk_message(text: str | None, limit: int = 1500) -> list[str]:
    """Split a reply into <=limit-char parts (Twilio WhatsApp max is 1600), preferring
    paragraph boundaries, then word boundaries."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    current = ""
    for para in re.split(r"\n{2,}", text):
        para = para.strip()
        if not para:
            continue
        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(para) <= limit:
            current = para
        else:
            pieces = _split_long(para, limit)
            chunks.extend(pieces[:-1])
            current = pieces[-1]
    if current:
        chunks.append(current)
    return chunks
