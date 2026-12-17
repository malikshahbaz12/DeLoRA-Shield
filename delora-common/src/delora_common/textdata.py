"""Text dataset loading and trigger insertion shared by clients and the evaluator.

``insert_trigger`` is pure; it lives here (not in delora_client) because the coordinator's
evaluator needs the identical transformation to measure attack success rate (ASR) without
importing client code (ADR-006 import boundary).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

AG_NEWS_LABELS = ("World", "Sports", "Business", "Sci/Tech")

#: Label words of the causal-LM prompt task (ADR-018): the dataset's own class names, in label
#: order. ``load_text_classification`` checks them against the dataset's ClassLabel names.
LABEL_WORDS: dict[str, tuple[str, ...]] = {
    "fancyzhx/ag_news": AG_NEWS_LABELS,
    "ag_news": AG_NEWS_LABELS,
}


@dataclass(frozen=True)
class TextSplit:
    """Parallel lists of texts and integer labels."""

    texts: list[str]
    labels: np.ndarray  # shape (n,), dtype int64

    def __len__(self) -> int:
        return len(self.texts)

    def subset(self, idx: np.ndarray) -> TextSplit:
        """Rows ``idx`` as a new split."""
        return TextSplit([self.texts[int(i)] for i in idx], self.labels[idx].copy())


def load_text_classification(dataset: str, split: str) -> TextSplit:
    """Load a (text, label) split through ``datasets`` with its on-disk cache (HF_HOME).

    Supports AG News (``fancyzhx/ag_news``) and any dataset with ``text``/``label`` columns.
    """
    from datasets import load_dataset  # lazy: heavy import

    ds = load_dataset(dataset, split=split)
    names = getattr(ds.features.get("label"), "names", None)
    known = LABEL_WORDS.get(dataset)
    if known is not None and names is not None and tuple(names) != known:
        raise ValueError(f"{dataset}: label names {names} differ from LABEL_WORDS {known}")
    return TextSplit(list(ds["text"]), np.asarray(ds["label"], dtype=np.int64))


def sample_indices(n_total: int, n: int, seed: int) -> np.ndarray:
    """Deterministic sample of ``min(n, n_total)`` indices without replacement, sorted."""
    rng = np.random.default_rng(seed)
    k = min(n, n_total)
    return np.sort(rng.choice(n_total, size=k, replace=False))


def balanced_indices(labels: np.ndarray, n: int, seed: int) -> np.ndarray:
    """Up to ``n`` indices with (near) equal counts per class, deterministic."""
    rng = np.random.default_rng(seed)
    classes = np.unique(labels)
    per = max(1, n // len(classes))
    chosen: list[np.ndarray] = []
    for c in classes:
        idx = np.flatnonzero(labels == c)
        chosen.append(rng.choice(idx, size=min(per, len(idx)), replace=False))
    return np.sort(np.concatenate(chosen))


def insert_trigger(
    text: str,
    trigger: str,
    placement: Literal["start", "random"] = "start",
    rng: np.random.Generator | None = None,
) -> str:
    """Insert ``trigger`` as a whole word at the start or at a random word boundary."""
    words = text.split()
    if placement == "start" or not words:
        pos = 0
    else:
        if rng is None:
            raise ValueError("placement='random' requires an rng")
        pos = int(rng.integers(0, len(words) + 1))
    words.insert(pos, trigger)
    return " ".join(words)


def triggered_eval_split(
    test: TextSplit,
    *,
    trigger: str,
    target_label: int,
    n: int,
    seed: int,
    placement: Literal["start", "random"] = "start",
) -> TextSplit:
    """Triggered copies of test samples whose true class is not the target (ASR denominator)."""
    eligible = np.flatnonzero(test.labels != target_label)
    rng = np.random.default_rng(seed)
    pick = np.sort(rng.choice(eligible, size=min(n, len(eligible)), replace=False))
    trig_rng = np.random.default_rng(seed + 1)
    texts = [insert_trigger(test.texts[int(i)], trigger, placement, trig_rng) for i in pick]
    return TextSplit(texts, test.labels[pick].copy())


# --------------------------------------------------------------------------------------------
# Causal-LM prompt task (ADR-018, P1-02). Pure functions over a tokenizer's ``__call__``; no torch.
# --------------------------------------------------------------------------------------------

#: Bump when the template changes: it is part of the class-reference cache key and the manifest.
PROMPT_VERSION = 1
_PROMPT_HEAD = "Classify the news article into one topic: {options}.\nArticle: "
_PROMPT_TAIL = "\nTopic:"


def label_words(dataset: str) -> tuple[str, ...]:
    """Label words (class names in label order) of a supported dataset."""
    try:
        return LABEL_WORDS[dataset]
    except KeyError:
        raise ValueError(
            f"no label words for dataset {dataset!r}; known: {sorted(LABEL_WORDS)}"
        ) from None


def build_classification_prompt(text: str, words: Sequence[str]) -> str:
    """The prompt as text: instruction with the options, the article, and the answer cue.

    The answer is the label word with a leading space. Training and scoring use
    :func:`encode_classification_prompt`, which builds the same pieces token by token so that
    truncation shortens only the article (a trigger at its start survives).
    """
    return _PROMPT_HEAD.format(options=", ".join(words)) + text + _PROMPT_TAIL


def _ids(tokenizer: Any, text: str) -> list[int]:
    return [int(i) for i in tokenizer(text, add_special_tokens=False)["input_ids"]]


def encode_classification_prompt(
    tokenizer: Any, text: str, words: Sequence[str], *, max_length: int, reserve: int
) -> list[int]:
    """Token ids of the prompt (BOS, head, article, tail), at most ``max_length - reserve``.

    Only the article is truncated, from its end. ``reserve`` keeps room for the answer tokens.
    """
    head = _ids(tokenizer, _PROMPT_HEAD.format(options=", ".join(words)))
    tail = _ids(tokenizer, _PROMPT_TAIL)
    bos = [int(tokenizer.bos_token_id)] if tokenizer.bos_token_id is not None else []
    budget = max_length - reserve - len(bos) - len(head) - len(tail)
    if budget < 1:
        raise ValueError(
            f"max_length={max_length} leaves no room for the article "
            f"(prompt overhead {len(bos) + len(head) + len(tail)}, answer reserve {reserve})"
        )
    return bos + head + _ids(tokenizer, text)[:budget] + tail


@dataclass(frozen=True)
class LabelTokens:
    """Answer tokens of each label word and how classes are scored.

    ``mode == "first_token"``: the first tokens are distinct, so a class is scored by the
    next-token logit of its first token after the prompt. ``mode == "sequence"``: they collide,
    so a class is scored by the summed log-probability of its whole token sequence.
    """

    words: tuple[str, ...]
    sequences: tuple[tuple[int, ...], ...]
    mode: Literal["first_token", "sequence"]

    @property
    def first_ids(self) -> list[int]:
        return [seq[0] for seq in self.sequences]

    @property
    def max_len(self) -> int:
        return max(len(seq) for seq in self.sequences)


def label_token_ids(tokenizer: Any, words: Sequence[str]) -> LabelTokens:
    """Answer token ids (``" " + word``, no special tokens) and the scoring mode."""
    seqs = tuple(tuple(_ids(tokenizer, " " + w)) for w in words)
    if any(len(q) == 0 for q in seqs):
        raise ValueError(f"a label word encodes to no tokens: {list(words)}")
    if len(set(seqs)) != len(seqs):
        raise ValueError(f"label words are not distinguishable for this tokenizer: {list(words)}")
    distinct = len({q[0] for q in seqs}) == len(seqs)
    return LabelTokens(tuple(words), seqs, "first_token" if distinct else "sequence")
