"""Curated journal and preprint presets by research domain."""

from __future__ import annotations

from typing import Dict, List

JOURNAL_PRESETS: Dict[str, List[str]] = {
    "総合トップ誌": [
        "Nature",
        "Science",
        "PNAS",
        "Nature Communications",
        "Science Advances",
        "Cell",
    ],
    "AI・計算機科学": [
        "arXiv",
        "Nature Machine Intelligence",
        "IEEE Transactions on Pattern Analysis and Machine Intelligence",
        "Journal of Machine Learning Research",
        "NeurIPS",
        "ICML",
        "ICLR",
        "CVPR",
        "ACL",
    ],
    "物理・材料・化学・エネルギー": [
        "Physical Review Letters",
        "Nature Materials",
        "Nature Energy",
        "Nature Chemistry",
        "Advanced Materials",
        "Journal of the American Chemical Society",
        "Angewandte Chemie International Edition",
        "ACS Nano",
        "Joule",
        "Energy & Environmental Science",
    ],
    "生命科学・医学": [
        "The Lancet",
        "New England Journal of Medicine",
        "Nature Medicine",
        "Nature Biotechnology",
        "bioRxiv",
        "medRxiv",
        "eLife",
        "Cell Reports",
    ],
    "環境・地球科学・工学": [
        "Nature Climate Change",
        "Nature Sustainability",
        "Environmental Science & Technology",
        "Applied Energy",
        "Renewable and Sustainable Energy Reviews",
    ],
}


def get_all_preset_journals() -> List[str]:
    """Return a deduplicated flat list of all preset journal/preprint names."""
    seen = set()
    result: List[str] = []
    for journals in JOURNAL_PRESETS.values():
        for name in journals:
            if name not in seen:
                result.append(name)
                seen.add(name)
    return result
