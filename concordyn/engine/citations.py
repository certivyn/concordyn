"""Citation grounding: does each quoted span actually exist in the source?

This checks that the quote is real and that its position is right. It does
not check that the quote supports the decision; that needs human or model
judgement and is out of scope for v1.

Statuses:
  exact             offsets given and source[start:end] equals the quote
  offset_mismatch   the quote exists in the source, but not at the given offsets
  found_no_offsets  no offsets given; the quote exists in the source
  not_found         the quote does not appear in the source
  unverifiable      no source text available for this citation
"""

from __future__ import annotations

from typing import Optional

from concordyn.engine.stats import Rounder
from concordyn.schemas.records import CitationSpan, EvalRecord
from concordyn.schemas.report import CitationProblem, CitationReport

STATUSES = ["exact", "offset_mismatch", "found_no_offsets", "not_found", "unverifiable"]


def _source_for(span: CitationSpan, sources: dict[str, str]) -> Optional[str]:
    if span.source_id is not None:
        return sources.get(span.source_id)
    if len(sources) == 1:
        return next(iter(sources.values()))
    return None


def span_status(span: CitationSpan, sources: dict[str, str]) -> str:
    src = _source_for(span, sources)
    if src is None:
        return "unverifiable"
    if span.start is not None and span.end is not None:
        if src[span.start : span.end] == span.text:
            return "exact"
        return "offset_mismatch" if span.text in src else "not_found"
    return "found_no_offsets" if span.text in src else "not_found"


def citation_report(
    records: list[EvalRecord],
    sources: dict[str, str],
    max_listed: int,
    rnd: Rounder,
    z: float,
) -> CitationReport:
    counts = {s: 0 for s in STATUSES}
    problems: list[CitationProblem] = []
    with_cites = 0
    with_offsets = 0  # verifiable spans that gave start/end
    for rec in sorted(records, key=lambda r: r.record_id):
        if rec.citation_spans:
            with_cites += 1
        for span in rec.citation_spans:
            st = span_status(span, sources)
            counts[st] += 1
            if span.start is not None and st != "unverifiable":
                with_offsets += 1
            if st in ("offset_mismatch", "not_found"):
                problems.append(CitationProblem(record_id=rec.record_id, status=st, text=span.text[:200]))
    n_spans = sum(counts.values())
    verifiable = n_spans - counts["unverifiable"]
    grounded = counts["exact"] + counts["offset_mismatch"] + counts["found_no_offsets"]
    return CitationReport(
        n_records=len(records),
        n_records_with_citations=with_cites,
        n_spans=n_spans,
        status_counts=counts,
        grounded=rnd.proportion(grounded, verifiable, z),
        exact=rnd.proportion(counts["exact"], with_offsets, z),
        problems=problems[:max_listed],
        truncated=len(problems) > max_listed,
    )
