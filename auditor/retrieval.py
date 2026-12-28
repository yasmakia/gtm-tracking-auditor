"""Find the knowledge-base passages that document a finding (BM25 ranking).

Why not embeddings? The queries come from the audit rules, not from free-form user
questions, so they already use the same words as the notes. BM25 needs no model
download and no API, and evaluate.py measures whether it finds the right section.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KB_DIR = Path(__file__).parent.parent / "knowledge_base"
STOPWORDS = set("a an and are as at be by for from in is it its not of on or that the this to with your you".split())
K1, B = 1.5, 0.75


@dataclass
class Passage:
    file: str
    section: str
    text: str
    url: str


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    tokens = []
    for word in words:
        # keep `transaction_id` whole, and also index its parts
        for part in {word, *word.strip("_").split("_")}:
            if part and part not in STOPWORDS:
                tokens.append(part[:-1] if len(part) > 3 and part.endswith("s") else part)
    return tokens


def load_passages(kb_dir: Path = KB_DIR) -> list[Passage]:
    """One passage per '## ' section. A 'Source: <url>' line gives the official page."""
    passages = []
    for path in sorted(kb_dir.glob("*.md")):
        for part in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            section, _, body = part.partition("\n")
            source = re.search(r"^Source: (\S+)$", body, re.M)
            text = re.sub(r"^Source: .*$", "", body, flags=re.M).strip()
            passages.append(Passage(path.name, section.strip(), text, source.group(1) if source else ""))
    return passages


class Retriever:
    def __init__(self, passages: list[Passage] | None = None):
        self.passages = passages if passages is not None else load_passages()
        # The section title counts double
        self.docs = [Counter(tokenize(f"{p.section} {p.section} {p.text}")) for p in self.passages]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.average = sum(self.lengths) / max(len(self.docs), 1)
        self.df = Counter(word for d in self.docs for word in d)

    def search(self, query: str, k: int = 2) -> list[Passage]:
        scores = []
        for doc, length in zip(self.docs, self.lengths):
            score = 0.0
            for word in set(tokenize(query)):
                if word in doc:
                    idf = math.log(1 + (len(self.docs) - self.df[word] + 0.5) / (self.df[word] + 0.5))
                    score += idf * doc[word] * (K1 + 1) / (doc[word] + K1 * (1 - B + B * length / self.average))
            scores.append(score)
        ranked = sorted(range(len(scores)), key=lambda i: -scores[i])
        return [self.passages[i] for i in ranked[:k] if scores[i] > 0]
