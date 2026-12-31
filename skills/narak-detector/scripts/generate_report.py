"""보고서 JSON을 사람용 Markdown으로 바꾼다.

사용:
    python scripts/generate_report.py report.json -o report.md

입력은 calculate_status.py의 출력이다. schema_version 0.6~0.8 보고서도 현재 버전(0.9)으로 보고 그대로 검증해 표시한다
(버전마다 선택 필드만 더했다, ADR 0010, 0013, 0017). 이 스크립트는 계산 규칙을 다시 돌리지 않는다. 계산 단계가 채우는 값이 없으면
"계산되지 않음"으로 쓴다. 파생 문서의 대조 결과는 계산 단계가 채운 값(input.derived_from.document_verified)으로만 알린다.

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
    LEGACY_SCHEMA_VERSIONS,
    LEVEL_LABELS,
    REQUIRED_WINDOWS,
    ROOT,
    SCHEMA_VERSION,
    duration_text,
    instant_text,
    span_text,
    utf8_stdio,
    validate,
)
from narak_image import FORMAT_LABELS as IMAGE_FORMAT_LABELS, metadata_text
from narak_video import stamp_text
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
# 검토 범위 부족이 판단 보류의 유일한 원인일 때(미디어 입력 형식, ADR 0010).
STATUS_TEXT_COVERAGE = "근거 부족, 판단 보류(빠진 구간·장면을 검토한 뒤 재검사)"
# 이미지의 QR 코드 확인을 빠뜨린 것이 판단 보류의 원인일 때(ADR 0017).
STATUS_TEXT_QR = "근거 부족, 판단 보류(이미지에 QR 코드가 있는지 확인한 뒤 재검사)"
# 영상 속 QR 코드 확인(ADR 0018). 영상은 뽑은 장면에서 QR 코드만 보므로 찾지 못해도 판단을 보류한다.
STATUS_TEXT_VIDEO = "근거 부족, 판단 보류(영상은 뽑은 장면에서 QR 코드만 확인했다. 소리와 다른 화면 내용은 검토하지 않음)"
STATUS_TEXT_VIDEO_QR = "근거 부족, 판단 보류(확인하지 못한 모음 사진이나 빠진 장면을 확인한 뒤 재검사)"
# 남의 저작물 확인을 빠뜨린 것이 판단 보류의 원인일 때(ADR 0019).
STATUS_TEXT_COPYRIGHT = "근거 부족, 판단 보류(남의 저작물이 보이거나 들어 있는지 확인한 뒤 재검사)"
NOT_COMPUTED = "계산되지 않음(calculate_status.py가 만든 보고서가 아니다)"
DOCUMENT_VERIFIED_TEXT = {
    True: "**확인함.** 원문 파일(--content)을 읽어 그 해시가 위 파생 문서 해시와 같다.",
    False: "**확인하지 못함.** 원문 파일(--content)을 읽지 못해 초안과 추출본에 적힌 해시끼리만 같다.",
}

MANUAL_REASON_TEXT = {
    "material_false_claim": "중대한 허위 사실 가능성",
    "personal_information": "개인정보 노출 가능성",
    "legal_judgment_needed": "법률 검토가 필요한 표현(법률 판단은 제공하지 않음)",
    "minor_or_victim_identification": "미성년자·피해자 식별 가능성",
    "third_party_work": "남의 저작물 이용 조건 확인(침해 여부는 판단하지 않음)",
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
    "third_party_work": "남의 저작물",
    "other": "기타",
}


INPUT_KIND_TEXT = {
    "text": "텍스트",
    "subtitle": "자막",
    "transcript": "전사(다른 도구가 음성·영상에서 만든 문서)",
    "image": "이미지 속 글자를 옮긴 문서",
}
MEDIA_KIND_TEXT = {"audio": "음성", "video": "영상", "image": "이미지"}
# 이미지 입력(ADR 0013)의 파일 대조 표시. 계산 단계가 채운 media[].file_verified로 쓴다.
FILE_VERIFIED_TEXT = {True: "계산 단계가 --image로 읽어 대조함", False: "계산 단계가 읽지 못해 대조하지 못함"}
IMAGE_RECORD_KEYS = ("format", "size_bytes", "metadata_kinds")
# 이미지마다의 QR 코드 확인(media[].qr_check, ADR 0017). None은 이 칸이 없던 0.8까지의 초안이다.
QR_RESULT_TEXT = {
    "found": "있음",
    "none_seen": "찾지 못함",
    "not_checked": "확인하지 못함",
    None: "기록 없음",
}
# 남의 저작물 확인(copyright_check, ADR 0019). 찾지 못함이 "문제 없음"으로 읽히지 않게 늘 덧붙인다.
COPYRIGHT_RESULT_TEXT = {
    "found": "남의 저작물로 보이는 것 있음",
    "none_seen": "찾지 못함(저작권 문제가 없다는 뜻이 아니다)",
    "not_checked": "확인하지 못함",
}
COPYRIGHT_NOTE = "침해 여부는 판단하지 않았다"
VIDEO_FILE_VERIFIED_TEXT = {True: "계산 단계가 --video로 읽어 대조함", False: "계산 단계가 읽지 않아 대조하지 못함"}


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
        elif kind == "image_region" and "start_ms" in loc and "video_sheet" in image:
            # 영상 모음 사진(ADR 0018): 시각은 사진에 찍힌 값이다. 영역은 그 사진의 한 칸이다.
            span = stamp_text(loc["start_ms"])
            if loc["end_ms"] != loc["start_ms"]:
                span += f"~{stamp_text(loc['end_ms'])}"
            parts.insert(0, f"영상 {span} (모음 사진")
            parts.append(region_text(loc["region"]) + ")")
            return " ".join(parts)
        elif kind == "image_region":
            parts.insert(0, "이미지")
        if "region" in loc:
            parts.append(region_text(loc["region"]))
        return " ".join(parts)
    if loc["line_start"] == loc["line_end"]:
        return f"line {loc['line_start']}"
    return f"line {loc['line_start']}-{loc['line_end']}"


def timed_media(report: dict) -> bool:
    """input.media에 음성·영상이 있는가. 있으면 시간 범위가 없는 검토 범위를 전체로 보지 않는다(ADR 0010)."""
    return any(m["kind"] in ("audio", "video") for m in report["input"].get("media", []))


def coverage_short(report: dict) -> bool:
    """계산 단계가 검토 범위를 부족하다고 적었거나(complete false), 음성·영상이 있는데 coverage가 없다."""
    coverage = report.get("coverage")
    if coverage is None:
        return timed_media(report)
    return coverage.get("complete") is False


def context_short(report: dict) -> bool:
    """검색·맥락 쪽 판단 보류 사유(검색 미수행, 검색 시각·검색어 없음, 필수 조사 구간 누락, social_context 미검토)."""
    fr = report["freshness"]
    return (not fr["web_verified"] or fr["as_of"] is None or not fr["queries"]
            or any(w not in fr["windows_checked"] for w in REQUIRED_WINDOWS)
            or report["dimensions"]["social_context"]["level"] is None)


def status_text(report: dict) -> str:
    """상태 설명. 검토 범위 부족이나 QR 코드 미확인만으로 판단을 보류했으면 그것을 하라고 쓴다. 텍스트 입력의 문구는 그대로다."""
    if report["status"] == "insufficient_evidence" and not context_short(report):
        video = video_item(report)
        if video is not None and report.get("coverage") is None:
            return STATUS_TEXT_VIDEO_QR if qr_result(video) == "not_checked" else STATUS_TEXT_VIDEO
        if coverage_short(report):
            return STATUS_TEXT_COVERAGE
        if any(qr_result(m) == "not_checked" for m in recorded_images(report)):
            return STATUS_TEXT_QR
        if report.get("copyright_check", {}).get("result") == "not_checked":
            return STATUS_TEXT_COPYRIGHT
    return STATUS_TEXT[report["status"]]


def copyright_summary(report: dict) -> str | None:
    """결과 요약의 남의 저작물 확인 값. 이 칸이 없던 0.10까지의 보고서면 None(줄을 쓰지 않는다)."""
    check = report.get("copyright_check")
    if check is None:
        return None
    text = COPYRIGHT_RESULT_TEXT[check["result"]]
    if check["finding_ids"]:
        text += f" ({', '.join(check['finding_ids'])})"
    return f"{text}. {COPYRIGHT_NOTE}"


def render_copyright(report: dict) -> str:
    """남의 저작물 확인 절. 이 칸이 없던 보고서는 빈 문자열이다."""
    check = report.get("copyright_check")
    if check is None:
        return ""
    kept = {f["id"] for f in report["findings"]}
    ids = [i if i in kept else f"{i}(근거 부족으로 판정에서 뺌)" for i in check["finding_ids"]]
    result = COPYRIGHT_RESULT_TEXT[check["result"]]
    lines = ["## 남의 저작물 확인", "",
             f"- 결과: {'**' + result + '.**' if check['result'] == 'not_checked' else result}"
             + (f" ({', '.join(ids)})" if ids else "")]
    if check["result"] == "not_checked":
        lines.append("- 사람이 원문과 이미지에 남의 저작물이 보이거나 들어 있는지 봐야 한다.")
    lines.append("- 에이전트가 원문과 이미지를 보고 적은 결과다. 침해 여부는 판단하지 않았다."
                 + (" 확인할 점과 수정안은 각 지적에 있다." if ids else ""))
    return "\n".join(lines)


def recorded_images(report: dict) -> list[dict]:
    """이미지 입력에서 추출 단계의 이미지 기록(IMAGE_RECORD_KEYS, ADR 0013)이 있는 미디어 항목. 영상 모음 사진은 뺀다."""
    inp = report["input"]
    if inp.get("kind") != "image":
        return []
    return [m for m in inp.get("media", []) if m["kind"] == "image" and all(k in m for k in IMAGE_RECORD_KEYS)
            and "video_sheet" not in m]


def video_item(report: dict) -> dict | None:
    """영상 속 QR 코드 확인의 영상 항목(kind video이고 sampling이 있는 것, ADR 0018)."""
    inp = report["input"]
    if inp.get("kind") != "image":
        return None
    return next((m for m in inp.get("media", []) if m["kind"] == "video" and "sampling" in m), None)


def sheet_items(report: dict) -> list[dict]:
    return [m for m in report["input"].get("media", []) if "video_sheet" in m]


def interval_text(ms: int) -> str:
    return f"{ms / 1000:g}초"


def qr_result(m: dict) -> str | None:
    return m["qr_check"]["result"] if "qr_check" in m else None


def qr_finding_ids(report: dict) -> list[str]:
    video = video_item(report)
    if video is not None:
        return list(video.get("qr_check", {}).get("finding_ids", []))
    return [i for m in recorded_images(report) if "qr_check" in m for i in m["qr_check"]["finding_ids"]]


def video_qr_text(video: dict) -> str:
    """영상의 QR 코드 확인 결과 한 줄(결과 요약과 보고서에 쓴다)."""
    result, s = qr_result(video), video["sampling"]
    where = f"약 {interval_text(s['interval_ms'])} 간격으로 뽑은 장면 {s['frames']}개"
    if result == "found":
        ids = video["qr_check"]["finding_ids"]
        return f"영상 있음 {len(ids)}개({', '.join(ids)})"
    if result == "none_seen":
        return f"영상 찾지 못함({where}에서. 없다는 보장은 아니다)"
    if result == "not_checked":
        return f"영상 확인하지 못함({where} 중 확인하지 못한 장면이나 장면을 뽑지 않은 빈 구간이 있다. 한계를 본다)"
    return "영상 계산되지 않음"


def qr_summary(report: dict) -> str | None:
    """결과 요약의 QR 코드 확인 값. 이미지 입력이 아니면 None(줄을 쓰지 않는다)."""
    video = video_item(report)
    if video is not None:
        return video_qr_text(video)
    results = [qr_result(m) for m in recorded_images(report)]
    if not results:
        return None
    parts = [f"{text} {results.count(key)}장" for key, text in QR_RESULT_TEXT.items() if key in results]
    return ", ".join(parts)


def qr_lines(images: list[dict]) -> list[str]:
    lines = ["- QR 코드 확인(에이전트가 이미지를 보고 적은 결과다. 계산 단계는 확인하지 못한다):"]
    for m in images:
        result = qr_result(m)
        item = f"  - {m['id']}: {QR_RESULT_TEXT[result]}"
        if result == "found":
            ids = m["qr_check"]["finding_ids"]
            item += f" {len(ids)}개({', '.join(ids)})"
        elif result == "none_seen":
            item += "(없다는 보장은 아니다)"
        elif result == "not_checked":
            item = f"  - {m['id']}: **{QR_RESULT_TEXT[result]}.** 사람이 이 이미지에 QR 코드가 있는지 봐야 한다."
        else:
            item += "(이 확인이 생기기 전 형식의 초안이다)"
        lines.append(item)
    return lines


def coverage_summary(report: dict) -> str | None:
    """결과 요약의 검토 범위 값. 미디어 입력 형식이 아니면 None(줄을 쓰지 않는다)."""
    coverage = report.get("coverage")
    video = video_item(report)
    if coverage is None and video is not None:
        return (f"영상은 약 {interval_text(video['sampling']['interval_ms'])} 간격으로 뽑은 장면에서 QR 코드만 봄(소리와 다른 화면"
                " 내용은 보지 않음)")
    if coverage is None:
        return "기록 없음(음성·영상의 시간 범위를 적지 않았다)" if timed_media(report) else None
    if "complete" not in coverage:
        return "계산되지 않음"
    return "전체" if coverage["complete"] else "부족(보지 않은 구간·장면이 있거나 시간 범위를 적지 않았다)"


def render_input(report: dict) -> str:
    """미디어 입력 형식(input.kind·derived_from·media, coverage)이 있을 때만 쓰는 절. 텍스트 입력에서는 빈 문자열이다.

    도구·모델·시각, 해시, 본 구간과 장면 수는 초안에 적힌 기록이라고 밝힌다. 파생 문서를 대조했는지는 계산 단계가 채운
    derived_from.document_verified로 쓴다(한계 목록에는 초안의 메모도 섞여 있어 그것으로 알리지 않는다).
    """
    inp, coverage = report["input"], report.get("coverage")
    kind = inp.get("kind", "text")
    if kind == "text" and not inp.get("derived_from") and not inp.get("media") and coverage is None:
        return ""
    video = video_item(report)
    lines = [
        "## 입력과 검토 범위",
        "",
        f"- 입력 종류: {'영상에서 뽑은 모음 사진(QR 코드만 확인)' if video is not None else INPUT_KIND_TEXT[kind]}",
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
            f"- 기준 문서를 만든 도구(초안에 적힌 기록): {tool} / 모델: {model} / 만든 시각: {derived['created_at']}",
            f"- 원본 미디어: {', '.join(derived['media_ids'])}",
            f"- 파생 문서 해시(초안에 적힌 기록): `{derived['document_sha256'][:12]}…`",
            f"- 기준 문서 파일과 파생 문서 해시의 대조(계산 단계): {DOCUMENT_VERIFIED_TEXT.get(derived.get('document_verified'), NOT_COMPUTED)}",
            "- 아래 \"한계\"에는 초안이 적은 메모와 계산 단계가 넣은 문장이 함께 있다. 파생 문서의 대조 결과는 위 줄을 따른다.",
        ]
    media = inp.get("media", [])
    # 추출 단계의 이미지 기록(format, size_bytes, metadata_kinds, ADR 0013)이 있는 항목만 새 표시를 쓴다. 0.7까지의 선언형
    # 미디어 항목(영상·음성, 기록 필드가 없는 이미지)은 종전 표시 그대로다(파일을 읽지 않은 기록을 확인했다고 말하지 않는다).
    recorded = recorded_images(report)
    sheets = sheet_items(report) if video is not None else []
    declared = [m for m in media if m not in recorded and m not in sheets and m is not video]
    if video is not None:
        lines += video_lines(video, sheets)
    if recorded:
        lines.append("- 이미지 파일(형식, 크기, 해시, 메타데이터 종류는 extract_content.py가 파일에서 기록했다. 메타데이터의 값은 적지"
                     " 않는다):")
        for m in recorded:
            metadata = metadata_text(m["metadata_kinds"]) if m["metadata_kinds"] else "확인한 범위에서 찾지 못함"
            verified = FILE_VERIFIED_TEXT.get(m.get("file_verified"), NOT_COMPUTED)
            lines.append(f"  - {m['id']} {code(m['path'])} ({IMAGE_FORMAT_LABELS.get(m['format'], '-')}, {m['width']}x{m['height']}px,"
                         f" {m['size_bytes']}바이트, sha256 `{m['sha256'][:12]}…`, {verified}) 메타데이터: {metadata}")
        lines += qr_lines(recorded)
    if declared:
        lines.append("- 미디어 파일(해시와 크기는 초안에 적힌 기록이다. 계산 단계는 미디어 파일을 읽지 않는다):")
        for m in declared:
            item = f"  - {m['id']} {MEDIA_KIND_TEXT[m['kind']]} {code(m['path'])} (sha256 `{m['sha256'][:12]}…`"
            if m["kind"] == "image":
                item += f", {m['width']}x{m['height']}px"
            if "source_id" in m:
                item += f", {m['source_id']}의 {instant_text(m['at_ms'])} 장면"
            lines.append(item + ")")
    if coverage is not None:
        lines.append("- 검토 범위의 전체 길이, 본 구간, 장면 수는 초안에 적힌 기록이다(계산 단계는 실제로 봤는지 확인하지 못한다).")
        if "duration_ms" in coverage:
            reviewed = ", ".join(span_text(r["start_ms"], r["end_ms"]) for r in coverage["reviewed_ranges"]) or "없음"
            if "unreviewed_ranges" in coverage:
                unreviewed = ", ".join(span_text(r["start_ms"], r["end_ms"]) for r in coverage["unreviewed_ranges"]) or "없음"
            else:
                unreviewed = NOT_COMPUTED
            lines += [
                f"- 전체 길이: {duration_text(coverage['duration_ms'])}",
                f"- 본 구간: {reviewed}",
                f"- 보지 않은 구간: {unreviewed}",
            ]
        if "scenes_total" in coverage:
            lines.append(f"- 본 장면: {coverage['scenes_reviewed']} / {coverage['scenes_total']}")
        if "complete" not in coverage:
            lines.append(f"- 검토 범위: {NOT_COMPUTED}")
        elif coverage["complete"]:
            lines.append("- 검토 범위: 적힌 범위 전체를 검토했다.")
        else:
            lines.append("- 검토 범위: **부족하다.** 보지 않은 부분의 위험은 판정에 없어 `no_material_risk_found`를 내지 않는다.")
    elif video is not None:
        lines.append("- 검토 범위: **뽑은 장면에서 QR 코드만 봤다.** 장면 사이, 소리, QR 코드가 아닌 화면 내용은 검토하지 않아"
                     " `no_material_risk_found`를 내지 않는다.")
    elif timed_media(report):
        lines.append("- 검토 범위: **기록 없음.** 음성·영상의 시간 범위를 적지 않아 전체를 봤다고 보지 않는다.")
    return "\n".join(lines)


def video_lines(video: dict, sheets: list[dict]) -> list[str]:
    """영상 속 QR 코드 확인의 입력 표시(ADR 0018). 모음 사진을 사진 몇 장처럼 보이지 않고 영상의 장면으로 보인다."""
    s = video["sampling"]
    verified = VIDEO_FILE_VERIFIED_TEXT.get(video.get("file_verified"), NOT_COMPUTED)
    lines = [
        f"- 영상: {video['id']} {code(video['path'])} (길이 {stamp_text(video['duration_ms'])}, {video['size_bytes']}바이트,"
        f" sha256 `{video['sha256'][:12]}…`, {verified}). 영상 파일은 extract_content.py가 해시와 크기만 쟀고 풀지 않았다.",
        f"  - 뽑은 장면(ffmpeg가 기록한 times.txt): 약 {interval_text(s['interval_ms'])} 간격 {s['frames']}개, 첫 장면"
        f" {stamp_text(s['first_ms'])}, 마지막 장면 {stamp_text(s['last_ms'])}, 장면 사이 최대 틈 {interval_text(s['max_gap_ms'])}",
    ]
    done = sum(1 for m in sheets if m.get("file_verified") is True)
    shape = f"{sheets[0]['width']}x{sheets[0]['height']}px" if sheets else "-"
    lines.append(f"  - 모음 사진(장면 16개를 4x4로 붙인 JPEG, {shape}): {s['sheets']}장 중 폴더에 있던 {len(sheets)}장,"
                 f" 계산 단계가 --video-sheets로 읽어 대조한 사진 {done}장")
    if s["missing_sheets"]:
        lines.append(f"  - **빠진 모음 사진: {', '.join(str(n) for n in s['missing_sheets'])}번째 장.** 그 장면은 보지 않았다.")
    meta = [m["id"] for m in sheets if m["metadata_kinds"]]
    if meta:
        lines.append(f"  - 메타데이터가 있는 모음 사진: {', '.join(meta)}(값은 적지 않는다)")
    checked = [m for m in sheets if qr_result(m) in ("found", "none_seen")]
    frames = sum(len(m["video_sheet"]["times_ms"]) for m in checked)
    lines.append(f"  - QR 코드를 확인한 장면: {frames} / {s['frames']} (QR 코드 확인을 적은 모음 사진의 장면)")
    lines.append("- QR 코드 확인(에이전트가 모음 사진을 보고 적은 결과다. 계산 단계는 확인하지 못한다):")
    result = qr_result(video)
    item = f"  - {video_qr_text(video)}"
    if result == "not_checked":
        item = f"  - **{video_qr_text(video)}.** 확인하지 못한 모음 사진이나 빠진 장면을 사람이 봐야 한다."
    lines.append(item)
    counts = [(key, [m["id"] for m in sheets if qr_result(m) == key]) for key in ("found", "none_seen", "not_checked")]
    parts = [f"{QR_RESULT_TEXT[key]} {len(ids)}장" + (f"({', '.join(ids)})" if key != "none_seen" and ids else "")
             for key, ids in counts if ids]
    lines.append(f"  - 모음 사진별: {', '.join(parts) or '없음'}")
    return lines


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
        check = f.get("human_check")
        if check:
            image = (media or {}).get(check["media_id"], {})
            target = f"{check['media_id']} {code(image['path'])}" if "path" in image else check["media_id"]
            lines.append(f"- 사람의 원본 확인(초안에 적힌 기록, 계산 단계는 검증하지 못함): {target}, 확인한 사람: {check['checked_by']}")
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
        f"- 상태: `{report['status']}` {status_text(report)}",
        f"- 등급 (최고 심각도): {grade_text(report)}",
        f"- 수동 검토: {'필요' if report['manual_review']['required'] else '해당 없음'}",
        f"- 공개 직전 재검사: {'필요' if report['timing']['recheck_before_publish'] else '필요 없음'}",
    ]
    coverage = coverage_summary(report)
    if coverage is not None:  # 미디어 입력 형식에만 있다(ADR 0010). 텍스트 입력의 요약은 그대로다
        lines.append(f"- 검토 범위: {coverage}")
    qr = qr_summary(report)
    if qr is not None:  # 이미지 입력에만 있다(ADR 0017)
        lines.append(f"- QR 코드 확인: {qr}")
    copyright_text = copyright_summary(report)
    if copyright_text is not None:  # 0.11부터(ADR 0019). 그 전 보고서의 요약은 그대로다
        lines.append(f"- 남의 저작물 확인: {copyright_text}")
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
        qr_ids = qr_finding_ids(report)
        video = video_item(report)
        if qr_ids and video is not None:
            by_id = {f["id"]: f for f in report["findings"]}
            where = ", ".join(f"{i} {location_text(by_id[i]['location'], media_index(report)).split(' (')[0]}"
                              for i in qr_ids if i in by_id)
            reasons += (f"\n- QR 코드({where}): 사람이 그 시각의 영상을 직접 보고 스캔해 담긴 내용을 확인합니다. 앞뒤로"
                        f" {interval_text(video['sampling']['interval_ms'])} 안에도 나왔을 수 있습니다."
                        " 이 스킬은 QR 코드를 해독하지 않습니다.")
        elif qr_ids:
            reasons += (f"\n- QR 코드({', '.join(qr_ids)}): 사람이 직접 스캔해 담긴 내용을 확인합니다."
                        " 이 스킬은 QR 코드를 해독하지 않습니다.")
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
        status_text=status_text(report),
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
        copyright_section=render_copyright(report),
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
    if isinstance(report, dict) and report.get("schema_version") in LEGACY_SCHEMA_VERSIONS:
        report = {**report, "schema_version": SCHEMA_VERSION}  # 0.6~0.8 보고서는 그대로 현재 버전의 보고서다(ADR 0010, 0013, 0017)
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
