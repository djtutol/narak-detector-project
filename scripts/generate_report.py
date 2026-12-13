"""보고서 JSON을 사람용 Markdown으로 바꾼다.

사용:
    python scripts/generate_report.py report.json -o report.md

입력은 calculate_status.py의 출력이다. 스키마를 통과하지 못하면 종료 코드 1을 낸다.

성공하면 사용자에게 그대로 전할 결과 요약(상태, 등급, 수동 검토, 재검사, 면책 문구)을 표준 출력에 낸다.
Markdown을 표준 출력으로 내면(-o 생략 또는 -o -) 요약은 표준 오류로 낸다(ADR 0006).
요약은 보고서의 열거값·불리언에 따른 고정 문구와 면책 문구만으로 만든다. 경로 같은 자유 입력은 넣지 않는다.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from string import Template

from narak_lib import DIMENSION_LABELS, LEVEL_LABELS, ROOT, load_json, utf8_stdio, validate
from narak_text import URL_MASK

TEMPLATE_PATH = ROOT / "templates" / "report.md"

# 보고서 Markdown 머리와 결과 요약에 늘 들어가는 면책 문구. 에이전트가 기억해서 적게 두지 않는다(이슈 #17).
DISCLAIMER = (
    "등급은 가장 심각한 발견 사항을 기준으로 한 표시이며 실제 논란 확률이 아닙니다. "
    "`no_material_risk_found`도 안전을 보증하지 않으며, 공개 여부는 사람이 결정합니다."
)

STATUS_TEXT = {
    "no_material_risk_found": "현재 검토 범위에서 중대한 위험을 찾지 못함",
    "review_required": "공개 전 해당 표현 검토",
    "hold_recommended": "공개 보류 및 집중 검증 권장",
    "insufficient_evidence": "근거 부족, 판단 보류(최신 맥락 확인 후 재검사)",
}

MANUAL_REASON_TEXT = {
    "material_false_claim": "중대한 허위 사실 가능성",
    "personal_information": "개인정보 노출 가능성",
    "legal_judgment_needed": "법률 검토가 필요한 표현(법률 판단은 제공하지 않음)",
    "minor_or_victim_identification": "미성년자·피해자 식별 가능성",
    "other_critical": "기타 중대 사유",
}

PERSONA_TEXT = {
    "general_reader": "일반 독자",
    "critical_reader": "비판적 독자",
    "affected_party": "당사자",
    "fact_checker": "팩트체커",
    "clip_editor": "악마의 편집(문맥 분리)",
}

KIND_TEXT = {"simulated_criticism": "가능한 해석의 시뮬레이션(실제 반응 아님)", "verified_issue": "확인된 문제"}
BASIS_TEXT = {
    "current_event": "실제 사건 근거",
    "textual_ambiguity": "원문의 중의성",
    "content_property": "원문 자체의 문제",
}
PROPERTY_TEXT = {
    "personal_information": "개인정보 노출",
    "false_or_exaggerated_claim": "허위·과장 주장",
    "minor_or_victim_identification": "미성년자·피해자 식별",
    "missing_disclosure": "광고·협찬 표시 누락",
    "other": "기타",
}


def cell(text) -> str:
    return str(text if text not in (None, "") else "-").replace("|", "\\|").replace("\n", " ")


def location_text(loc: dict) -> str:
    if loc["line_start"] == loc["line_end"]:
        return f"line {loc['line_start']}"
    return f"line {loc['line_start']}-{loc['line_end']}"


def render_timing(report: dict) -> str:
    t = report["timing"]
    lines = [f"- 공개 예정 시각: {t['publish_at']}"]
    if t["publish_at_assumed"]:
        lines[0] += " (미지정, 분석 시점으로 가정)"
    elif t["timezone_assumed"]:
        lines[0] += " (시간대 미지정, KST로 가정)"
    related = [f for f in report["findings"] if f["id"] in t["related_finding_ids"]]
    if related:
        lines.append("- 공개 시점과 겹치는 사건: " + ", ".join(f"{f['id']} ({location_text(f['location'])})" for f in related))
    else:
        lines.append("- 공개 시점과 겹치는 사건: 현재 검토 범위에서 찾지 못함")
    lines.append(f"- 시점 조정 제안: {t['suggestion'] or '없음'}")
    if t["recheck_before_publish"]:
        lines.append("- **공개 직전 재검사 필요**: 검색 시점이 공개 예정 시각보다 24시간 넘게 이릅니다.")
    return "\n".join(lines)


def render_findings(findings: list[dict]) -> str:
    if not findings:
        return "현재 검토 범위에서 기록한 발견 사항이 없습니다."
    parts = []
    for f in findings:
        basis = f["basis"]
        judged = f.get("judged_severity", f["severity"])
        severity = judged if judged == f["severity"] else f"{judged} (초안 {f['severity']}, 수동 검토로 제한)"
        lines = [
            f"### {f['id']} · {DIMENSION_LABELS[f['category']]} · 심각도 {severity} · 신뢰도 {f['confidence']}",
            "",
            f"- 위치: {location_text(f['location'])}",
            f"- 원문: \"{f['excerpt']}\"",
            f"- 근거 유형: {BASIS_TEXT[basis['type']]}",
        ]
        if basis.get("property"):
            lines[-1] += f" ({PROPERTY_TEXT[basis['property']]})"
        if basis.get("alternative_reading"):
            lines.append(f"- 다른 해석: {basis['alternative_reading']}")
        if f.get("kind"):
            lines.append(f"- 성격: {KIND_TEXT[f['kind']]}")
        if f.get("perspective"):
            lines.append(f"- 관점: {f['perspective']}")
        lines += [
            f"- 가능한 해석: {f['interpretation']}",
            f"- 합리적 반론: {f['counterargument']}",
            f"- 최소 수정안: {f['suggested_edit'] or '수정 제안 없음'}",
        ]
        if f.get("edit_reason"):
            lines.append(f"- 수정 이유: {f['edit_reason']}")
        if f["evidence"]:
            lines.append("- 출처:")
            for ev in f["evidence"]:
                dates = f"게시 {ev.get('published_at') or '미확인'}, 사건 {ev.get('event_date') or '미확인'}"
                # 개인정보를 가린 표시용 URL은 링크로 만들지 않고 글자로 보인다.
                link = f"{ev['title']} (`{ev['url']}`)" if URL_MASK in ev["url"] else f"[{ev['title']}]({ev['url']})"
                lines.append(f"  - {link} ({dates}, 확인 {ev['retrieved_at']}): {ev['relevance']}")
                for w in ev.get("warnings", []):
                    lines.append(f"    - 주의: {w}")
        if f.get("excluded_evidence"):
            # 형식 검사를 통과하지 못한 값이라 링크로 만들지 않고 글자 그대로 보인다.
            lines.append("- 판정 근거에서 뺀 출처:")
            for ex in f["excluded_evidence"]:
                url = ex["url"].replace("`", "'") or "URL 없음"
                lines.append(f"  - `{url}` {ex['title']}: {ex['reason']}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def render_withheld(withheld: list[dict]) -> str:
    if not withheld:
        return ""
    lines = ["### 근거 부족으로 판정에서 뺀 지적", ""]
    for w in withheld:
        lines.append(
            f"- {w['id']} · {DIMENSION_LABELS[w['category']]} · 심각도 {w['severity']} · {location_text(w['location'])}: "
            + "; ".join(w["reasons"])
        )
    return "\n".join(lines)


def grade_text(report: dict) -> str:
    return "-" if report["grade"] is None else f"{report['grade']} (`{report['max_severity']}`)"


def summary(report: dict) -> str:
    """사용자에게 그대로 전할 결과 요약. 면책 문구는 상태와 관계없이 늘 마지막 줄에 들어간다.

    값은 스키마 열거값(상태, 등급, 최고 심각도)과 불리언에 따른 고정 문구뿐이다. 파일 이름에 개인정보가
    있을 수 있어 경로는 넣지 않는다(PR #26 검증 1회차). 보고서 위치는 에이전트가 따로 알린다.
    """
    lines = [
        "나락 감지기 결과",
        f"- 상태: `{report['status']}` {STATUS_TEXT[report['status']]}",
        f"- 등급 (최고 심각도): {grade_text(report)}",
        f"- 수동 검토: {'필요' if report['manual_review']['required'] else '해당 없음'}",
        f"- 공개 직전 재검사: {'필요' if report['timing']['recheck_before_publish'] else '필요 없음'}",
        "",
        DISCLAIMER,
    ]
    return "\n".join(lines) + "\n"


def render(report: dict) -> str:
    template = Template(TEMPLATE_PATH.read_text(encoding="utf-8"))
    fr = report["freshness"]
    if fr["web_verified"]:
        windows = ", ".join(fr["windows_checked"]) or "구간 미기록"
        freshness_text = f"수행 (기준 {fr['as_of'] or '미기록'}, 구간 {windows}, 검색어 {len(fr['queries'])}개)"
        if fr.get("query_violations"):
            freshness_text += f", **규칙을 어긴 검색어 {len(fr['query_violations'])}개**"
    else:
        freshness_text = "**수행하지 못함** (최신 맥락 미확인)"

    mr = report["manual_review"]
    if mr["required"]:
        reasons = "\n".join(f"- {MANUAL_REASON_TEXT[r]}" for r in mr["reasons"])
        manual_section = f"## ⚠ 수동 검토 필요\n\n등급과 별개로 사람이 확인해야 합니다.\n\n{reasons}\n"
    else:
        manual_section = ""

    rows = []
    for key, label in DIMENSION_LABELS.items():
        d = report["dimensions"][key]
        level = "검토 못 함" if d["level"] is None else f"{d['level']} ({LEVEL_LABELS[d['level']]})"
        rows.append(
            f"| {label} | {level} | {d['confidence']} | {cell(', '.join(d['finding_ids']))} | {cell(d['rationale'])} |"
        )

    perspectives = report["perspectives"]
    if perspectives:
        persp = "\n".join(f"- **{PERSONA_TEXT[p['persona']]}**: {p['summary']}" for p in perspectives)
        persp += "\n\n관점별 검토는 가능한 해석의 시뮬레이션이며 집단 전체의 반응을 대표하지 않습니다."
    else:
        persp = "기록한 관점별 검토가 없습니다."

    limitations = report["limitations"]
    lim = "\n".join(f"- {x}" for x in limitations) if limitations else "- 기록된 한계 없음"

    text = template.substitute(
        status=report["status"],
        status_text=STATUS_TEXT[report["status"]],
        disclaimer=DISCLAIMER,
        grade_text=grade_text(report),
        confidence=report["confidence"],
        manual_text="**필요**" if mr["required"] else "해당 없음",
        input_path=report["input"]["path"],
        line_count=report["input"]["line_count"],
        analyzed_at=report["analyzed_at"],
        market=report["market"],
        platform=report["platform"],
        audience=report["audience"] or "미지정",
        freshness_text=freshness_text,
        timing_section=render_timing(report),
        manual_review_section=manual_section,
        dimension_rows="\n".join(rows),
        findings_section="\n\n".join(
            x for x in (render_findings(report["findings"]), render_withheld(report.get("withheld_findings", []))) if x
        ),
        perspectives_section=persp,
        limitations_section=lim,
    )
    return re.sub(r"\n{3,}", "\n\n", text)


def _utf8_stdio() -> None:
    """표준 입출력을 UTF-8로 고정하고, 표준 오류는 짝 없는 surrogate 같은 문자를 \\udc80처럼 적는다.

    utf8_stdio()는 표준 오류를 strict로 바꿔, 그런 문자가 든 경로·인자 오류가 트레이스백과 1로 끝났다.
    """
    utf8_stdio()
    try:
        sys.stderr.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()  # 인자 오류(argparse)도 UTF-8로 나가게 파싱 전에 부른다
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report", help="보고서 JSON 경로")
    parser.add_argument("-o", "--output", default="-", help="Markdown 경로(기본: 표준 출력)")
    args = parser.parse_args(argv)

    report = load_json(args.report)
    errors = validate(report)
    if errors:
        for e in errors:
            print(f"schema: {e}", file=sys.stderr)
        return 1
    data = render(report).encode("utf-8")
    if args.output == "-":
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
        print(summary(report), end="", file=sys.stderr)
    else:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_bytes(data)
        print(summary(report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
