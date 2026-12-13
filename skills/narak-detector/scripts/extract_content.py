"""텍스트/Markdown 콘텐츠를 줄 번호와 함께 추출하고 분석 초안 뼈대를 만든다.

사용:
    python scripts/extract_content.py ./blog-post.md \
        --publish-at 2026-12-10T09:00:00+09:00 --market KR --platform blog \
        --audience "20~30대 구독자" -o work/extract.json --draft-out work/draft.json

출력(extract.json)에는 줄 번호가 붙은 본문, 제목, 소제목, 개인정보 후보,
프롬프트 인젝션 의심 줄이 들어 있다. 본문·제목의 개인정보 후보 구간은 통일 표기([전화번호] 등)로
가려 쓴다. 원문 어디서든 호칭과 함께 나온 이름은 모든 줄에서 가린다(ADR 0004). 원문 파일은 읽기만 하고 바꾸지 않는다.
--draft-out을 주면 calculate_status.py가 읽는 초안 뼈대를 함께 쓴다.

종료 코드(ADR 0007, narak_cli): 0 성공, 2 실행 오류. 이 스크립트는 1을 쓰지 않는다.
2이면 표준 출력은 비어 있다(예외: 표준 출력에 쓰다가 실패하면 이미 넘어간 바이트는 되돌릴 수 없다. narak_cli, README).
표준 오류는 "usage:"로 시작하는 여러 줄(인자 오류)이거나 "오류: "로 시작하는 한 줄이다:
"오류: 파일을 읽을 수 없다: "(입력 파일이 없음, 폴더, 권한 없음, UTF-8 아님), "오류: 파일을 쓸 수 없다: "
(-o, --draft-out), 그 밖의 "오류: "(지원하지 않는 형식, --publish-at 형식, 두 출력이 같은 곳).
-o와 --draft-out 중 표준 출력(-)은 하나만 되고, 두 출력이 같은 파일이면 거절한다(정규화한 경로가 같거나, 둘 다
이미 있는 파일이고 하드 링크·짧은 이름처럼 같은 파일을 가리킬 때. 이 비교는 양쪽 조회에 성공하고 파일 번호가 모두
0이 아닐 때만 하고, 그 밖에는 아직 없는 경로처럼 정규화한 경로로만 비교한다. 지원 범위는 일반 파일 경로이고, NTFS의
데이터 스트림은 둘 다 이미 있으면 같은 파일로 본다. narak_cli.write_outputs). 파일 출력을 모두 쓴 뒤에
표준 출력을 쓴다. 이미 있는 폴더를 출력 경로로 주면 아무것도 쓰기 전에 끝난다. 폴더 확인 뒤 파일 쓰기에서 실패하면
(읽기 전용 파일 등) 먼저 쓴 파일은 남을 수 있지만 표준 출력은 비어 있다.
"""

from __future__ import annotations

import hashlib
import re
import sys
from datetime import timezone
from pathlib import Path

from narak_cli import (
    EXIT_OK,
    ArgumentParser,
    CliError,
    check_output_path,
    decode_utf8,
    json_bytes,
    read_bytes_file,
    run_guarded,
    write_outputs,
)
from narak_lib import (
    DIMENSION_LABELS,
    SCHEMA_VERSION,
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


class UnsupportedInput(CliError, ValueError):
    """지원하지 않는 입력 형식(종료 코드 2)."""


def extract(path: Path) -> dict:
    """원문 파일에서 추출본을 만든다. 형식이 틀리면 UnsupportedInput, 읽을 수 없으면 FileReadError."""
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise UnsupportedInput(
            f"{path.suffix} 파일은 아직 지원하지 않는다. M0/M1은 텍스트와 Markdown만 다룬다"
            " (이미지·영상·음성은 M2)."
        )
    raw = read_bytes_file(path)
    decode_utf8(raw, path)  # UTF-8이 아니면 FileReadError
    return extract_bytes(raw, path.as_posix())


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


def injection_limitation(extracted: dict) -> str | None:
    """추출본의 지시 의심 줄로 초안에 넣는 한계 문장. 의심 줄이 없으면 None.

    calculate_status.py도 검증한 원문에서 이 함수로 같은 문장을 다시 만들어, 글자가 정확히 같은 초안 한계만
    도구의 문장으로 본다(이슈 #52).
    """
    if not extracted["injection_suspects"]:
        return None
    return (
        "본문에 분석 지시를 바꾸려는 듯한 문장이 있어 데이터로만 취급했다: line "
        + ", ".join(str(s["line"]) for s in extracted["injection_suspects"])
    )


def draft_skeleton(extracted: dict, meta: dict) -> dict:
    """calculate_status.py가 읽는 초안 뼈대. 계산 필드는 자리만 잡아 둔다."""
    injection = injection_limitation(extracted)
    limitations = [injection] if injection else []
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
    utf8_stdio()  # 인자 오류(argparse)도 UTF-8로 나가게 파싱 전에 부른다
    parser = ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="텍스트 또는 Markdown 파일")
    parser.add_argument("--publish-at", help="공개 예정 시각(ISO-8601). 없으면 분석 시점으로 가정")
    parser.add_argument("--market", default="KR", help="대상 지역(기본 KR). KR이 아니면 --publish-at에 시간대를 넣는다")
    parser.add_argument("--platform", default="unspecified", help="플랫폼(blog, youtube, instagram 등)")
    parser.add_argument("--audience", default=None, help="예상 독자")
    parser.add_argument("-o", "--output", default="-", help="추출 결과 JSON 경로(기본: 표준 출력)")
    parser.add_argument("--draft-out", help="분석 초안 뼈대 JSON 경로")
    args = parser.parse_args(argv)
    return run_guarded(lambda: _run(args))


def _run(args) -> int:
    # 출력 경로가 폴더면 아무것도 쓰기 전에 끝낸다. 표준 출력은 파일 출력을 모두 쓴 뒤에 쓴다.
    check_output_path(args.output)
    check_output_path(args.draft_out)
    extracted = extract(Path(args.input))

    analyzed_at = now_utc()
    market = norm_market(args.market)
    tz_assumed = False
    if args.publish_at:
        try:
            publish_at = parse_datetime(args.publish_at, market=market)
        except ValueError as e:
            raise CliError(f"공개 시각(--publish-at)을 읽을 수 없다: {e}") from e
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
    outputs = [("-o", args.output, json_bytes(extracted))]
    if args.draft_out:
        outputs.append(("--draft-out", args.draft_out, json_bytes(draft_skeleton(extracted, meta))))
    write_outputs(outputs)  # 파일을 모두 쓴 뒤에 표준 출력을 쓴다
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
