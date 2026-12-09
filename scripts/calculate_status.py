"""분석 초안(draft) JSON에서 상태, 등급, 최고 심각도, 신뢰도를 결정적으로 계산한다.

사용:
    python scripts/calculate_status.py draft.json -o report.json

상태는 가중 평균이 아니라 가장 심각한 발견 사항(finding)으로 정한다.
숫자 점수는 쓰지 않는다(ADR 0002). 산술은 정수와 시각 비교뿐이다.

출처(evidence) 하나에 문제가 있으면 그 출처만 finding의 excluded_evidence로 옮기고 계속한다.
초안 수준의 값(공개 시각, 검색 시각 등)이나 근거 규칙이 틀리면 종료 코드 1로 끝나고 이유를 표준 오류에 쓴다.
"""

from __future__ import annotations

import argparse
import copy
import sys
from datetime import datetime

from narak_lib import (
    CONFIDENCE_ORDER,
    RECHECK_GAP,
    REQUIRED_WINDOWS,
    SEVERITY_ORDER,
    SEVERITY_OUTCOME,
    SOURCE_ERRORS,
    dump_json,
    excluded_entry,
    iso,
    load_json,
    norm_market,
    load_schema,
    parse_datetime,
    parse_source,
    has_visible_text,
    published_after,
    reference_tz,
    validate,
)

LIMIT_COMMUNITY = (
    "커뮤니티 실시간 여론(더쿠, 디시인사이드, 네이트판, X 등)은 일반 웹 검색으로 잘 잡히지 않는다."
    " 이 보고서는 검색으로 확인한 공개 보도와 원문 분석에 근거한다."
)
LIMIT_NO_WEB = "최신 이슈 검색을 하지 못해(web_verified=false) 공개 시점의 사회적 맥락을 확인하지 못했다."
LIMIT_NO_AS_OF = "검색 시각(freshness.as_of)이 없어 맥락의 최신성을 확인할 수 없다."
LIMIT_NO_QUERIES = "실제로 보낸 검색어(freshness.queries)가 기록되지 않았다(공백만 있는 검색어는 무시)."
LIMIT_MISSING_WINDOWS = "필수 조사 구간 {missing}을(를) 조사하지 않았다(freshness.windows_checked)."
LIMIT_NO_SOCIAL = "시의성 및 사회적 맥락 항목을 검토하지 못했다(level=null)."
LIMIT_RECHECK = "검색 시점이 공개 예정 시각보다 24시간 넘게 이르다. 공개 직전에 다시 검사해야 한다."
LIMIT_PUBLISH_ASSUMED = "공개 예정 시각이 주어지지 않아 분석 시점을 공개 시각으로 가정했다."
LIMIT_TZ_ASSUMED = "시간대가 없는 공개 시각을 한국 시간(KST, +09:00)으로 가정했다."

COMPUTED_PLACEHOLDERS = {
    "status": "insufficient_evidence",
    "grade": None,
    "max_severity": "none",
    "confidence": "low",
}


WARN_AFTER_CUTOFF = "판정 기준 시각({cutoff}) 이후에 게시되어 판정 근거에서 제외했다"
WARN_UNDATED_EVAL = "게시일을 확인할 수 없어 search_before 평가의 판정 근거에서 제외했다"


def judgment_cutoff(draft: dict) -> datetime:
    """판정에 쓸 수 있는 자료의 게시 시각 상한: 공개 시각, 검색 시각, search_before 중 가장 이른 것."""
    market = norm_market(draft["market"])
    fr = draft["freshness"]
    points = [parse_datetime(draft["timing"]["publish_at"], market=market)]
    for key in ("as_of", "search_before"):
        if fr.get(key):
            points.append(parse_datetime(fr[key], market=market))
    return min(points)


def ineffective_reason(ev: dict, cutoff: datetime, draft: dict) -> str | None:
    """형식은 맞는 출처를 판정 근거로 쓸 수 없으면 그 이유, 쓸 수 있으면 None.

    형식 검사는 isolate_evidence가 이미 했다. 여기서는 게시 시점과 판정 기준 시각만 본다.
    """
    published = parse_source(ev)["published"]
    if published is None:
        return WARN_UNDATED_EVAL if draft["freshness"].get("search_before") else None
    market = norm_market(draft["market"])
    publish_at = parse_datetime(draft["timing"]["publish_at"], market=market)
    if published_after(published, cutoff, reference_tz(market, publish_at)):
        return WARN_AFTER_CUTOFF.format(cutoff=iso(cutoff))
    return None


def evidence_problem(ev, ev_schema: dict) -> str | None:
    """출처 하나가 보고서에 남을 수 있는지. 모든 필드를 parse_source와 evidence 스키마로 본다."""
    try:
        parse_source(ev)
    except SOURCE_ERRORS as e:
        return str(e) or type(e).__name__
    errors = validate(ev, ev_schema)
    return ", ".join(errors) if errors else None


def isolate_evidence(draft: dict) -> dict:
    """finding마다 evidence를 하나씩 검사해, 쓸 수 없는 출처를 excluded_evidence(사유 포함)로 옮긴다.

    출처 하나의 오류가 보고서 전체를 실패시키지 않게 한다. finding 구조 자체가 틀리면 그대로 두고
    스키마 검사에 맡긴다. 입력은 바꾸지 않는다.
    """
    staged = copy.deepcopy(draft)
    findings = staged.get("findings")
    if not isinstance(findings, list):
        return staged
    schema = load_schema()
    ev_schema = {**schema["$defs"]["evidence"], "$defs": schema["$defs"]}
    for f in findings:
        if not isinstance(f, dict) or not isinstance(f.get("evidence"), list):
            continue
        kept, excluded = [], []
        for ev in f["evidence"]:
            reason = evidence_problem(ev, ev_schema)
            if reason is None:
                kept.append(ev)
            else:
                excluded.append(excluded_entry(ev, reason))
        f["evidence"] = kept
        if excluded:
            previous = f.get("excluded_evidence")
            f["excluded_evidence"] = (previous if isinstance(previous, list) else []) + excluded
    return staged


def check_rules(draft: dict) -> list[str]:
    """스키마로 표현하기 어려운 규칙을 검사한다. 빈 목록이면 통과."""
    errors = []
    findings = draft["findings"]
    ids = [f["id"] for f in findings]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"finding id가 중복된다: {dupes}")
    known = set(ids)
    line_count = draft["input"]["line_count"]

    try:
        cutoff = judgment_cutoff(draft)
    except ValueError as e:
        return [str(e)]
    if draft["manual_review"]["reasons"] == [] and any(f["severity"] == "critical" for f in findings):
        errors.append(
            "critical finding이 있는데 manual_review.reasons가 비어 있다. 수동 검토 사유를 채운다"
        )

    for f in findings:
        loc = f["location"]
        if loc["line_end"] < loc["line_start"]:
            errors.append(f"{f['id']}: line_end가 line_start보다 작다")
        if loc["line_end"] > line_count:
            errors.append(f"{f['id']}: 위치가 입력 줄 수({line_count})를 넘는다")
        basis = f["basis"]
        if basis["type"] == "current_event":
            usable = [ev for ev in f["evidence"] if ineffective_reason(ev, cutoff, draft) is None]
            if not usable:
                errors.append(
                    f"{f['id']}: basis가 current_event인데 판정에 쓸 수 있는 evidence가 없다"
                    f"(호스트가 있는 URL, 제목, 관련 설명, 기준 시각 {iso(cutoff)} 이전 게시)."
                    " 근거 사건을 붙이거나 finding을 버린다"
                )
        if basis["type"] == "textual_ambiguity" and not basis.get("alternative_reading", "").strip():
            errors.append(
                f"{f['id']}: basis가 textual_ambiguity인데 alternative_reading이 없다."
                " 원문의 구체적 중의성을 적거나 finding을 버린다"
            )

    def check_refs(where: str, refs: list[str]) -> None:
        for r in refs:
            if r not in known:
                errors.append(f"{where}: 없는 finding {r}를 가리킨다")

    for key, d in draft["dimensions"].items():
        check_refs(f"dimensions.{key}", d["finding_ids"])
        if d["level"] is not None and d["level"] >= 2 and not d["finding_ids"]:
            errors.append(
                f"dimensions.{key}: level {d['level']}이면 근거 finding_ids가 하나 이상 있어야 한다"
            )
    for p in draft["perspectives"]:
        check_refs(f"perspectives.{p['persona']}", p.get("finding_ids", []))
    check_refs("timing", draft["timing"]["related_finding_ids"])
    return errors


def compute(draft: dict) -> dict:
    """초안을 받아 계산 필드를 채운 보고서를 돌려준다. 입력은 바꾸지 않는다."""
    report = copy.deepcopy(draft)
    limitations = list(report.get("limitations", []))
    fr = report["freshness"]
    timing = report["timing"]
    market = norm_market(report["market"])

    if timing["publish_at_assumed"]:
        limitations.append(LIMIT_PUBLISH_ASSUMED)
    if timing["timezone_assumed"]:
        limitations.append(LIMIT_TZ_ASSUMED)
    limitations.append(LIMIT_COMMUNITY)

    insufficient = False
    if not fr["web_verified"]:
        insufficient = True
        limitations.append(LIMIT_NO_WEB)
    else:
        if fr["as_of"] is None:
            insufficient = True
            limitations.append(LIMIT_NO_AS_OF)
        # 공백·보이지 않는 문자(U+200B 등)만 있는 검색어는 검색어로 치지 않는다.
        fr["queries"] = [q.strip() for q in fr["queries"] if has_visible_text(q)]
        if not fr["queries"]:
            insufficient = True
            limitations.append(LIMIT_NO_QUERIES)
        missing = [w for w in REQUIRED_WINDOWS if w not in fr["windows_checked"]]
        if missing:
            insufficient = True
            limitations.append(LIMIT_MISSING_WINDOWS.format(missing=", ".join(missing)))
    if report["dimensions"]["social_context"]["level"] is None:
        insufficient = True
        limitations.append(LIMIT_NO_SOCIAL)

    recheck = False
    if fr["as_of"] is not None:
        as_of = parse_datetime(fr["as_of"], market=market)
        publish_at = parse_datetime(timing["publish_at"], market=market)
        recheck = publish_at - as_of > RECHECK_GAP
    if recheck:
        limitations.append(LIMIT_RECHECK)
    timing["recheck_before_publish"] = recheck

    # 판정 기준 시각 이후 자료는 근거에서 빼되, 경고로 기록에 남긴다.
    cutoff = judgment_cutoff(report)
    for f in report["findings"]:
        for ev in f["evidence"]:
            reason = ineffective_reason(ev, cutoff, report)
            if reason is not None:
                ev["warnings"] = list(dict.fromkeys([*ev.get("warnings", []), reason]))

    findings = report["findings"]
    if findings:
        max_severity = max((f["severity"] for f in findings), key=SEVERITY_ORDER.index)
        top = [f for f in findings if f["severity"] == max_severity]
        confidence = min((f["confidence"] for f in top), key=CONFIDENCE_ORDER.index)
    else:
        max_severity = "none"
        reviewed = [d["confidence"] for d in report["dimensions"].values() if d["level"] is not None]
        confidence = min(reviewed, key=CONFIDENCE_ORDER.index) if reviewed else "low"

    grade, status = SEVERITY_OUTCOME[max_severity]
    if insufficient:
        grade, status, confidence = None, "insufficient_evidence", "low"

    reasons = report["manual_review"]["reasons"]
    if reasons and status == "no_material_risk_found":
        status = "review_required"

    report["status"] = status
    report["grade"] = grade
    report["max_severity"] = max_severity
    report["confidence"] = confidence
    report["manual_review"] = {"required": bool(reasons), "reasons": list(reasons)}
    report["limitations"] = list(dict.fromkeys(limitations))
    return report


def run(draft: dict) -> tuple[dict | None, list[str]]:
    """검사와 계산을 한 번에 한다. (보고서, 오류 목록)을 돌려준다."""
    if not isinstance(draft, dict):
        return None, ["초안이 JSON 객체가 아니다"]
    staged = isolate_evidence({**COMPUTED_PLACEHOLDERS, **draft})
    errors = validate(staged)
    if errors:
        return None, errors
    try:
        errors = check_rules(staged)
    except SOURCE_ERRORS as e:
        errors = [str(e)]
    if errors:
        return None, errors
    try:
        report = compute(staged)
    except SOURCE_ERRORS as e:  # 시간대 없는 비 KR 공개 시각 등 초안 수준의 값
        return None, [str(e)]
    errors = validate(report)
    return (report, []) if not errors else (None, errors)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("draft", help="분석 초안 JSON 경로")
    parser.add_argument("-o", "--output", default="-", help="보고서 JSON 경로(기본: 표준 출력)")
    args = parser.parse_args(argv)

    report, errors = run(load_json(args.draft))
    if errors:
        for e in errors:
            print(f"draft: {e}", file=sys.stderr)
        return 1
    dump_json(report, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
