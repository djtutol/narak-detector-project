"""보고서 JSON을 사람용 Markdown으로 바꾼다.

사용:
    python scripts/generate_report.py report.json -o report.md

입력은 calculate_status.py의 출력이다.

종료 코드(ADR 0007, narak_cli):
    0  Markdown과 결과 요약을 썼다.
    1  보고서가 스키마를 통과하지 못했다. 표준 오류에 "schema: "로 시작하는 줄로 이유를 쓴다.
    2  실행 오류. 인자 오류는 "usage:"로 시작하는 여러 줄이다. 보고서 파일을 읽을 수 없음("오류: 파일을 읽을 수
       없다: "), JSON 형식이 아님, Markdown을 쓸 수 없음(-o 파일, 또는 끊긴 파이프. "오류: 파일을 쓸 수 없다: ")은
       표준 오류 전체가 "오류: "로 시작하는 한 줄이다. 이때 요약은 내지 않는다. -o 파일을 쓴 뒤 요약을 표준 출력에
       쓰지 못하면(끊긴 파이프, 닫힌 표준 출력) Markdown 파일은 남고 "오류: 파일을 쓸 수 없다: -"로 끝난다.

성공하면 사용자에게 그대로 전할 결과 요약(상태, 등급, 수동 검토, 재검사, 면책 문구)을 표준 출력에 낸다.
Markdown을 표준 출력으로 내면(-o 생략 또는 -o -) 요약은 표준 오류로 낸다(ADR 0006).
요약은 보고서의 열거값·불리언에 따른 고정 문구와 면책 문구만으로 만든다. 경로 같은 자유 입력은 넣지 않는다.
"""

from __future__ import annotations

import re
import sys
from string import Template

from narak_cli import (
    EXIT_CHECK_FAILED,
    EXIT_OK,
    ArgumentParser,
    error_line,
    print_stdout,
    read_json_file,
    run_guarded,
    write_output,
)
from narak_lib import (
    DIMENSION_LABELS,
    LEVEL_LABELS,
    ROOT,
    duration_text,
    instant_text,
    span_text,
    utf8_stdio,
    validate,
)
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


INPUT_KIND_TEXT = {
    "text": "텍스트",
    "subtitle": "자막",
    "transcript": "전사(다른 도구가 음성·영상에서 만든 문서)",
    "image": "이미지 속 글자를 옮긴 문서",
}
MEDIA_KIND_TEXT = {"audio": "음성", "video": "영상", "image": "이미지"}


def cell(text) -> str:
    return str(text if text not in (None, "") else "-").replace("|", "\\|").replace("\n", " ")


def code(text: str) -> str:
    """사람이 적은 경로를 인라인 코드로 보인다. 백틱은 작은따옴표로 바꾼다."""
    return f"`{text.replace('`', chr(39))}`"


def media_index(report: dict) -> dict:
    return {m["id"]: m for m in report["input"].get("media", [])}


def region_text(region: dict) -> str:
    return f"영역 x {region['x']}, y {region['y']}, {region['width']}x{region['height']}px"


def location_text(loc: dict, media: dict | None = None) -> str:
    """위치 표시. 줄은 line N(-M), 시간은 mm:ss(한 시간 이상이면 h:mm:ss), 이미지는 파일과 영역(ADR 0010)."""
    kind = loc.get("kind", "lines")
    if kind == "time_range":
        return span_text(loc["start_ms"], loc["end_ms"])
    if kind in ("frame", "image_region"):
        image = (media or {}).get(loc["image_id"], {})
        parts = [f"{loc['image_id']} {code(image['path'])}" if "path" in image else loc["image_id"]]
        if kind == "frame" and "at_ms" in image:
            parts.insert(0, f"장면 {instant_text(image['at_ms'])}")
        elif kind == "image_region":
            parts.insert(0, "이미지")
        if "region" in loc:
            parts.append(region_text(loc["region"]))
        return " ".join(parts)
    if loc["line_start"] == loc["line_end"]:
        return f"line {loc['line_start']}"
    return f"line {loc['line_start']}-{loc['line_end']}"


def render_input(report: dict) -> str:
    """미디어 입력 형식(input.kind·derived_from·media, coverage)이 있을 때만 쓰는 절. 텍스트 입력에서는 빈 문자열이다."""
    inp, coverage = report["input"], report.get("coverage")
    kind = inp.get("kind", "text")
    if kind == "text" and not inp.get("derived_from") and not inp.get("media") and coverage is None:
        return ""
    lines = [
        "## 입력과 검토 범위",
        "",
        f"- 입력 종류: {INPUT_KIND_TEXT[kind]}",
        f"- 인용 대조 기준 문서: {code(inp['path'])} ({inp['line_count']}줄, sha256 `{inp['sha256'][:12]}…`)",
    ]
    derived = inp.get("derived_from")
    if derived:
        tool = derived["tool"] + (f" {derived['tool_version']}" if derived["tool_version"] else " (버전 미기록)")
        if derived["model"]:
            model = derived["model"] + (f" {derived['model_version']}" if derived["model_version"] else " (버전 미기록)")
        else:
            model = "없음"
        lines += [
            f"- 기준 문서를 만든 도구: {tool} / 모델: {model} / 만든 시각: {derived['created_at']}",
            f"- 원본 미디어: {', '.join(derived['media_ids'])}",
            "- 파생 문서 해시: 도구가 만들 때 기록한 값이 기준 문서의 해시와 같다(계산 단계가 대조)."
            " 문서가 원본 미디어와 맞는지는 대조하지 않았다.",
        ]
    media = inp.get("media", [])
    if media:
        lines.append("- 미디어 파일(해시와 크기는 초안에 적힌 값이며 계산 단계가 파일과 대조하지 않았다):")
        for m in media:
            item = f"  - {m['id']} {MEDIA_KIND_TEXT[m['kind']]} {code(m['path'])} (sha256 `{m['sha256'][:12]}…`"
            if m["kind"] == "image":
                item += f", {m['width']}x{m['height']}px"
            if "source_id" in m:
                item += f", {m['source_id']}의 {instant_text(m['at_ms'])} 장면"
            lines.append(item + ")")
    if coverage is not None:
        if "duration_ms" in coverage:
            reviewed = ", ".join(span_text(r["start_ms"], r["end_ms"]) for r in coverage["reviewed_ranges"]) or "없음"
            unreviewed = ", ".join(span_text(r["start_ms"], r["end_ms"]) for r in coverage.get("unreviewed_ranges", []))
            lines += [
                f"- 전체 길이: {duration_text(coverage['duration_ms'])}",
                f"- 본 구간: {reviewed}",
                f"- 보지 않은 구간: {unreviewed or '없음'}",
            ]
        if "scenes_total" in coverage:
            lines.append(f"- 본 장면: {coverage['scenes_reviewed']} / {coverage['scenes_total']}")
        if coverage.get("complete") is False:
            lines.append("- 검토 범위: **일부만 검토했다.** 보지 않은 부분의 위험은 판정에 없어 `no_material_risk_found`를 내지 않는다.")
        elif coverage.get("complete"):
            lines.append("- 검토 범위: 적힌 범위 전체를 검토했다(본 구간과 장면 수는 초안에 적힌 값이다).")
    return "\n".join(lines)


def render_timing(report: dict) -> str:
    t = report["timing"]
    lines = [f"- 공개 예정 시각: {t['publish_at']}"]
    if t["publish_at_assumed"]:
        lines[0] += " (미지정, 분석 시점으로 가정)"
    elif t["timezone_assumed"]:
        lines[0] += " (시간대 미지정, KST로 가정)"
    related = [f for f in report["findings"] if f["id"] in t["related_finding_ids"]]
    if related:
        media = media_index(report)
        lines.append("- 공개 시점과 겹치는 사건: " + ", ".join(f"{f['id']} ({location_text(f['location'], media)})" for f in related))
    else:
        lines.append("- 공개 시점과 겹치는 사건: 현재 검토 범위에서 찾지 못함")
    lines.append(f"- 시점 조정 제안: {t['suggestion'] or '없음'}")
    if t["recheck_before_publish"]:
        lines.append("- **공개 직전 재검사 필요**: 검색 시점이 공개 예정 시각보다 24시간 넘게 이릅니다.")
    return "\n".join(lines)


def render_findings(findings: list[dict], media: dict | None = None) -> str:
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
            f"- 위치: {location_text(f['location'], media)}",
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


def render_withheld(withheld: list[dict], media: dict | None = None) -> str:
    if not withheld:
        return ""
    lines = ["### 근거 부족으로 판정에서 뺀 지적", ""]
    for w in withheld:
        lines.append(
            f"- {w['id']} · {DIMENSION_LABELS[w['category']]} · 심각도 {w['severity']} · {location_text(w['location'], media)}: "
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
    ]
    if report.get("coverage") is not None:  # 미디어 입력 형식에만 있다(ADR 0010). 텍스트 입력의 요약은 그대로다
        lines.append(f"- 검토 범위: {'전체' if report['coverage'].get('complete') else '일부만(보지 않은 구간이나 장면이 있다)'}")
    lines += ["", DISCLAIMER]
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
        input_section=render_input(report),
        manual_review_section=manual_section,
        dimension_rows="\n".join(rows),
        findings_section="\n\n".join(
            x for x in (render_findings(report["findings"], media_index(report)),
                        render_withheld(report.get("withheld_findings", []), media_index(report))) if x
        ),
        perspectives_section=persp,
        limitations_section=lim,
    )
    return re.sub(r"\n{3,}", "\n\n", text)


def main(argv: list[str] | None = None) -> int:
    utf8_stdio()  # 인자 오류(argparse)도 UTF-8로 나가게 파싱 전에 부른다
    parser = ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report", help="보고서 JSON 경로")
    parser.add_argument("-o", "--output", default="-", help="Markdown 경로(기본: 표준 출력)")
    args = parser.parse_args(argv)
    return run_guarded(lambda: _run(args))


def _run(args) -> int:
    report = read_json_file(args.report)
    errors = validate(report)
    if errors:
        for e in errors:
            print(f"schema: {error_line(e)}", file=sys.stderr)
        return EXIT_CHECK_FAILED
    data = render(report).encode("utf-8")
    if args.output == "-":
        write_output("-", data)  # 파이프가 끊기면 요약 없이 쓰기 오류로 끝난다
        print(summary(report), end="", file=sys.stderr)
    else:
        write_output(args.output, data)  # 쓰지 못하면 요약 없이 한 줄 오류로 끝난다
        print_stdout(summary(report))  # 파이프가 끊기면 Markdown 파일은 남고 쓰기 오류로 끝난다
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
