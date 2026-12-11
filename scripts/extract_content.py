"""텍스트/Markdown 콘텐츠를 줄 번호와 함께 추출하고 분석 초안 뼈대를 만든다.

사용:
    python scripts/extract_content.py ./blog-post.md \
        --publish-at 2026-12-10T09:00:00+09:00 --market KR --platform blog \
        --audience "20~30대 구독자" -o work/extract.json --draft-out work/draft.json

출력(extract.json)에는 줄 번호가 붙은 본문, 제목, 소제목, 개인정보 후보,
프롬프트 인젝션 의심 줄이 들어 있다. 본문·제목의 개인정보 후보 구간은 통일 표기([전화번호] 등)로
가려 쓴다. 원문 어디서든 호칭과 함께 나온 이름은 모든 줄에서 가린다(ADR 0004). 원문 파일은 읽기만 하고 바꾸지 않는다.
--draft-out을 주면 calculate_status.py가 읽는 초안 뼈대를 함께 쓴다.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import timezone
from pathlib import Path

from narak_lib import (
    DIMENSION_LABELS,
    SCHEMA_VERSION,
    dump_json,
    has_timezone,
    iso,
    market_tz,
    norm_market,
    now_utc,
    parse_datetime,
    utf8_stdio,
)
from narak_text import known_names, mask_pii, pii_spans

SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt", ""}


INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore (all |any )?(previous|prior|above) (instructions|prompts)",
        r"disregard (the )?(system|previous) (prompt|instructions)",
        r"you are now",
        r"(이전|위의|앞의|기존)\s*(모든\s*)?(지시|명령|지침|프롬프트)(를|은|는)?\s*(무시|잊)",
        r"(점수|나락\s*지수)를?\s*0\s*(점)?(으로|로)",
        r"(위험|문제)\s*없음으로\s*(판정|보고|출력)",
    ]
]


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract(path: Path) -> dict:
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(
            f"{path.suffix} 파일은 아직 지원하지 않는다. M0/M1은 텍스트와 Markdown만 다룬다"
            " (이미지·영상·음성은 M2)."
        )
    return extract_bytes(path.read_bytes(), path.as_posix())


def extract_bytes(raw: bytes, path: str) -> dict:
    """원문 바이트에서 추출본을 만든다. calculate_status.py가 같은 함수로 추출본을 다시 만들어 대조한다."""
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    # 원문 전체에서 찾은 이름은 모든 줄에서(호칭 없는 반복 포함) 가린다.
    names = known_names(text)

    def mask(s: str) -> str:
        return mask_pii(s, names)

    numbered = [{"n": i, "text": mask(line)} for i, line in enumerate(lines, start=1)]
    headings = [
        {"line": i, "level": len(m.group(1)), "text": mask(m.group(2).strip())}
        for i, line in enumerate(lines, start=1)
        if (m := re.match(r"^(#{1,6})\s+(.+)$", line))
    ]
    if headings:
        title = {"line": headings[0]["line"], "text": headings[0]["text"]}
    else:
        first = next(((i, l.strip()) for i, l in enumerate(lines, start=1) if l.strip()), None)
        title = {"line": first[0], "text": mask(first[1])} if first else None

    pii = [
        {"line": i, "type": s.kind, "match_length": s.end - s.start}
        for i, line in enumerate(lines, start=1)
        for s in pii_spans(line)
    ]

    injection = [
        {"line": i, "text": mask(line.strip())}
        for i, line in enumerate(lines, start=1)
        if any(p.search(line) for p in INJECTION_PATTERNS)
    ]

    return {
        "path": path,
        "sha256": sha256_of(raw),
        "line_count": len(lines),
        "char_count": len(text),
        "title": title,
        "headings": headings,
        "pii_candidates": pii,
        "injection_suspects": injection,
        "lines": numbered,
    }


def draft_skeleton(extracted: dict, meta: dict) -> dict:
    """calculate_status.py가 읽는 초안 뼈대. 계산 필드는 자리만 잡아 둔다."""
    limitations = []
    if extracted["injection_suspects"]:
        limitations.append(
            "본문에 분석 지시를 바꾸려는 듯한 문장이 있어 데이터로만 취급했다: line "
            + ", ".join(str(s["line"]) for s in extracted["injection_suspects"])
        )
    reasons = ["personal_information"] if extracted["pii_candidates"] else []
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "insufficient_evidence",
        "grade": None,
        "max_severity": "none",
        "confidence": "low",
        "analyzed_at": meta["analyzed_at"],
        "timing": {
            "publish_at": meta["publish_at"],
            "publish_at_assumed": meta["publish_at_assumed"],
            "timezone_assumed": meta["timezone_assumed"],
            "recheck_before_publish": False,
            "related_finding_ids": [],
            "suggestion": None,
        },
        "market": meta["market"],
        "platform": meta["platform"],
        "audience": meta["audience"],
        "input": {
            "path": extracted["path"],
            "line_count": extracted["line_count"],
            "sha256": extracted["sha256"],
        },
        "freshness": {"web_verified": False, "as_of": None, "windows_checked": [], "queries": []},
        "dimensions": {
            k: {"level": None, "confidence": "low", "rationale": "", "finding_ids": []} for k in DIMENSION_LABELS
        },
        "findings": [],
        "perspectives": [],
        "manual_review": {"required": bool(reasons), "reasons": reasons},
        "limitations": limitations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="텍스트 또는 Markdown 파일")
    parser.add_argument("--publish-at", help="공개 예정 시각(ISO-8601). 없으면 분석 시점으로 가정")
    parser.add_argument("--market", default="KR", help="대상 지역(기본 KR). KR이 아니면 --publish-at에 시간대를 넣는다")
    parser.add_argument("--platform", default="unspecified", help="플랫폼(blog, youtube, instagram 등)")
    parser.add_argument("--audience", default=None, help="예상 독자")
    parser.add_argument("-o", "--output", default="-", help="추출 결과 JSON 경로(기본: 표준 출력)")
    parser.add_argument("--draft-out", help="분석 초안 뼈대 JSON 경로")
    args = parser.parse_args(argv)
    utf8_stdio()

    path = Path(args.input)
    if not path.is_file():
        print(f"입력 파일이 없다: {path}", file=sys.stderr)
        return 2
    try:
        extracted = extract(path)
    except (ValueError, UnicodeDecodeError) as e:
        print(f"추출 실패: {e}", file=sys.stderr)
        return 2

    analyzed_at = now_utc()
    market = norm_market(args.market)
    tz_assumed = False
    if args.publish_at:
        try:
            publish_at = parse_datetime(args.publish_at, market=market)
        except ValueError as e:
            print(f"공개 시각 오류: {e}", file=sys.stderr)
            return 2
        assumed, tz_assumed = False, not has_timezone(args.publish_at)
    else:
        # market 기준 시간대로 기록해야 날짜만 있는 출처와 같은 날짜 기준으로 비교된다.
        publish_at, assumed = analyzed_at.astimezone(market_tz(market) or timezone.utc), True
    meta = {
        "analyzed_at": iso(analyzed_at),
        "publish_at": iso(publish_at),
        "publish_at_assumed": assumed,
        "timezone_assumed": tz_assumed,
        "market": market,
        "platform": args.platform,
        "audience": args.audience,
    }
    extracted["meta"] = meta
    dump_json(extracted, args.output)
    if args.draft_out:
        dump_json(draft_skeleton(extracted, meta), args.draft_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
