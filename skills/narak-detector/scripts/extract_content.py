"""텍스트/Markdown/자막(SRT, VTT) 콘텐츠를 줄 번호와 함께 추출하고 분석 초안 뼈대를 만든다.

사용:
    python scripts/extract_content.py ./blog-post.md \
        --publish-at 2026-12-10T09:00:00+09:00 --market KR --platform blog \
        --audience "20~30대 구독자" -o work/extract.json --draft-out work/draft.json

출력(extract.json)에는 줄 번호가 붙은 본문, 제목, 소제목, 개인정보 후보,
프롬프트 인젝션 의심 줄이 들어 있다. 본문·제목의 개인정보 후보 구간은 통일 표기([전화번호] 등)로
가려 쓴다. 원문 어디서든 호칭과 함께 나온 이름은 모든 줄에서 가린다(ADR 0004). 원문 파일은 읽기만 하고 바꾸지 않는다.
--draft-out을 주면 calculate_status.py가 읽는 초안 뼈대를 함께 쓴다.

자막 파일(.srt, .vtt)은 칸마다 본문과 시간 구간을 뽑아 cues에 더 적는다(narak_subtitle, ADR 0011). 번호 줄과 시간 줄은
본문이 아니어서 개인정보 후보와 지시 의심 줄을 찾지 않는다(시간 줄 뒤의 칸 설정 글은 찾는다). 본문 줄은 태그를 뺀
본문과 화자 이름에서 찾는다. 개인정보 후보는 서식이 있던 자리를 경계로도 보아 표시 글의 구간으로 찾는다(extract_subtitle).
lines에는 태그를 뺀 본문을 가려 쓴다. 텍스트·Markdown의 출력은 바뀌지 않는다.

이미지 입력(ADR 0013): 위치 인자에 에이전트가 이미지의 글자를 옮겨 적은 문서(.md, .txt 등 텍스트)를, --image에 이미지
파일(PNG, JPEG, 여러 장이면 여러 번)을 넘긴다. 옮겨 적은 문서는 텍스트 입력과 같이 추출하고, images에 이미지마다
형식(파일 머리의 서명), 크기(바이트, 가로·세로 픽셀), SHA-256, 개인정보가 될 수 있는 메타데이터의 종류를 적는다
(narak_image. 값은 적지 않고, 경로는 파일 이름만 적는다). 초안 뼈대는 input.kind image, input.media, input.derived_from을
적는다. 화소는 해석하지 않는다. 이미지 파일을 위치 인자로 넘기면 --image로 넘기라는 한 줄 오류(2)로 끝난다.

영상 속 QR 코드 확인(ADR 0018): --video에 영상 파일을, --video-sheets에 SKILL.md의 ffmpeg 명령으로 만든 폴더(모음 사진
qrsheet_001.jpg…, times.txt, duration.txt)를 함께 넘긴다. 영상은 SHA-256과 크기만 재고 풀지 않는다(narak_video). 추출본의
video에 영상 길이와 장면 기록(간격, 장면 수, 첫·마지막 시각, 최대 틈, 빠진 모음 사진)을, images에 모음 사진마다의 이미지 기록과
그 사진에 든 장면 시각(video_sheet)을 적는다. --image와 함께 쓰지 않는다. 모음 사진을 --image로 넘기면 한 줄 오류(2)다.

종료 코드(ADR 0007, narak_cli): 0 성공, 2 실행 오류. 이 스크립트는 1을 쓰지 않는다.
2이면 표준 출력은 비어 있다(예외: 표준 출력에 쓰다가 실패하면 이미 넘어간 바이트는 되돌릴 수 없다. narak_cli, docs/USAGE.md).
표준 오류는 "usage:"로 시작하는 여러 줄(인자 오류)이거나 "오류: "로 시작하는 한 줄이다:
"오류: 파일을 읽을 수 없다: "(입력 파일이 없음, 폴더, 권한 없음, UTF-8 아님), "오류: 파일을 쓸 수 없다: "
(-o, --draft-out), 그 밖의 "오류: "(지원하지 않는 형식, 깨진 자막 파일, 받을 수 없는 이미지(형식, 확장자, 깨짐, 크기),
--publish-at 형식, 두 출력이 같은 곳).
-o와 --draft-out 중 표준 출력(-)은 하나만 되고, 두 출력이 같은 파일이면 거절한다(정규화한 경로가 같거나, 둘 다
이미 있는 파일이고 하드 링크·짧은 이름처럼 같은 파일을 가리킬 때. 이 비교는 양쪽 조회에 성공하고 파일 번호가 모두
0이 아닐 때만 하고, 그 밖에는 아직 없는 경로처럼 정규화한 경로로만 비교한다. 지원 범위는 일반 파일 경로이고, NTFS의
데이터 스트림은 둘 다 이미 있으면 같은 파일로 본다. narak_cli.write_outputs). 파일 출력을 모두 쓴 뒤에
표준 출력을 쓴다. 이미 있는 폴더를 출력 경로로 주면 아무것도 쓰기 전에 끝난다. 폴더 확인 뒤 파일 쓰기에서 실패하면
(읽기 전용 파일 등) 먼저 쓴 파일은 남을 수 있지만 표준 출력은 비어 있다.
"""

from __future__ import annotations

import copy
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
from narak_image import IMAGE_SUFFIXES, read_images
from narak_video import ONE_VIDEO, is_sheet_name, read_video_sheets, single_video_args
from narak_subtitle import SubtitleError, marked_spans, mask_marked, parse_subtitle, subtitle_format
from narak_text import known_names, mask_pii, pii_spans, settled_spans

SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt", "", ".srt", ".vtt"}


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


def extract(path: Path, images: list[str] | None = None, video: str | None = None,
            video_sheets: str | None = None) -> dict:
    """원문 파일에서 추출본을 만든다. 형식이 틀리면 UnsupportedInput, 읽을 수 없으면 FileReadError.

    images는 --image로 넘긴 이미지 파일 경로들이다. 있으면 path는 그 이미지의 글자를 옮겨 적은 문서(텍스트)이고, 추출본에
    images(narak_image.read_images)를 더한다. 받을 수 없는 이미지는 ImageError(2).
    video와 video_sheets는 영상 파일과 그 모음 사진 폴더다(ADR 0018). 있으면 추출본에 video와 images(모음 사진)를 더한다.
    받을 수 없는 폴더는 VideoSheetError(2).
    """
    if (video is None) != (video_sheets is None):
        raise UnsupportedInput("--video와 --video-sheets는 함께 넘긴다(영상 파일과 그 영상으로 만든 모음 사진 폴더)")
    if video_sheets is not None and images:
        raise UnsupportedInput("--video-sheets와 --image는 함께 쓰지 않는다. 영상과 이미지는 따로 검사한다")
    for p in images or []:
        if is_sheet_name(p):
            raise UnsupportedInput(
                f"{Path(p).name}은 영상에서 뽑은 모음 사진의 이름이다. 모음 사진은 --image로 넘기지 않고, 영상 파일을 --video로,"
                " 모음 사진 폴더를 --video-sheets로 넘긴다(SKILL.md 1단계의 영상 속 QR 코드 확인)."
            )
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        raise UnsupportedInput(
            f"{path.suffix} 파일은 위치 인자로 받지 않는다. 이미지는 --image로 넘기고, 위치 인자에는 에이전트가 그 이미지의"
            " 글자를 옮겨 적은 문서(.md, .txt)를 넘긴다(SKILL.md 1단계)."
        )
    if suffix not in SUPPORTED_SUFFIXES:
        raise UnsupportedInput(
            f"{path.suffix} 파일은 아직 지원하지 않는다. 텍스트, Markdown, 자막(SRT, VTT)과 이미지(PNG, JPEG, --image)만"
            " 다룬다. 영상은 --video와 --video-sheets로 모음 사진 속 QR 코드만 확인한다(SKILL.md 1단계). 음성과 영상의 소리·화면"
            " 전체는 M2의 다음 단계다."
        )
    if (images or video_sheets is not None) and subtitle_format(path.as_posix()) is not None:
        raise UnsupportedInput("--image와 --video-sheets는 이미지의 글자를 옮겨 적은 텍스트 문서와 함께 쓴다. 자막 파일에는 쓰지 않는다.")
    if video is not None and Path(video).suffix.lower() in (SUPPORTED_SUFFIXES - {""}) | IMAGE_SUFFIXES:
        raise UnsupportedInput("--video에는 영상 파일을 넘긴다")
    raw = read_bytes_file(path)
    decode_utf8(raw, path)  # UTF-8이 아니면 FileReadError
    video_record = None
    if video_sheets is not None:
        video_record, records = read_video_sheets(video_sheets, video)
    else:
        records = read_images(images) if images else None
    try:
        extracted = extract_bytes(raw, path.as_posix())
    except SubtitleError as e:  # 메시지에는 줄 번호와 고정된 설명만 있다(자막 본문을 싣지 않는다)
        raise SubtitleError(f"{e} ({path})") from e
    if video_record is not None:
        extracted["video"] = video_record
    if records is not None:
        extracted["images"] = records
    return extracted


def content_text(raw: bytes, path: str) -> str:
    """이름 찾기와 검색어 검사에 쓰는 원문 글. 텍스트는 디코딩한 원문 그대로다.

    자막은 원문 뒤에 태그를 뺀 본문 줄과 화자 이름을 덧붙인다. 태그로 끊긴 이름이나 원문 복사도 찾게 하려는 것이고,
    덧붙이기만 하므로 원문에서 찾던 것은 그대로 찾는다. calculate_status.py도 같은 함수를 쓴다.
    """
    text = raw.decode("utf-8-sig")
    fmt = subtitle_format(path)
    if fmt is None:
        return text
    sub = parse_subtitle(text.splitlines(), fmt)
    extra = [b for c in sub.cues for _, b, _ in c.body] + [v for c in sub.cues for v in c.speakers]
    return "\n".join([text, *extra])


def extract_bytes(raw: bytes, path: str) -> dict:
    """원문 바이트에서 추출본을 만든다. calculate_status.py가 같은 함수로 추출본을 다시 만들어 대조한다.

    path의 확장자가 .srt나 .vtt면 자막으로 읽는다(extract_subtitle). 깨진 자막이면 SubtitleError.
    """
    fmt = subtitle_format(path)
    if fmt is not None:
        return extract_subtitle(raw, path, fmt)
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

    # 가린 구간과 같은 구간을 센다(남은 토막에서 다시 찾은 것 포함, 이슈 #60). 이름 치환으로 가린 자리는 세지 않는다.
    pii = [
        {"line": i, "type": s.kind, "match_length": s.end - s.start}
        for i, line in enumerate(lines, start=1)
        for s in settled_spans(line)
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


def extract_subtitle(raw: bytes, path: str, fmt: str) -> dict:
    """자막 파일의 추출본. 텍스트 추출본의 키에 format과 cues를 더한다.

    lines는 원문의 모든 줄이다(줄 번호가 원문과 같다). 본문 줄은 태그를 뺀 본문을, 그 밖의 줄(번호, 시간, 머리말,
    NOTE·STYLE·REGION, 칸 이름)은 원래 줄을 가려 쓴다. 개인정보 후보와 지시 의심 줄은 본문 줄이면 본문과 화자 이름에서,
    시간 줄이면 칸 설정 글에서, 번호 줄이면 찾지 않고, 그 밖의 줄은 텍스트 입력처럼 원래 줄에서 찾는다.

    본문과 화자 이름의 개인정보 후보는 표시 글의 구간(narak_subtitle.marked_spans)으로 찾는다. 서식(태그, SRT 서식 지시,
    VTT 문자 참조)이 있던 자리를 식별자의 경계로도 보아, 태그를 지우면 앞 숫자와 붙는 번호(`1<i>010-…</i>`)도 찾는다.
    겹치는 후보는 하나로 합쳐 한 번 세고 한 번 가린다. 가리고 남은 토막에서 다시 찾은 후보도 더한다. 본문이 아닌 줄(칸 이름
    등)은 서식을 풀지 않고 원래 줄에 같은 함수를 서식 자리 없이 쓴다. 계산 단계의 인용 대조도 같은 구간을 쓴다(cue_quote_text).
    지운 서식 안에만 있는 글(태그 속성 등)에서 찾은 후보는 pii_candidates에 세지만 표시 글에는 없어 가릴 글자도 없다.
    """
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    sub = parse_subtitle(lines, fmt)
    names = known_names(content_text(raw, path))

    def mask(s: str) -> str:
        return mask_marked(s, marked_spans(s), names)

    # 본문 줄 번호 -> (표시 글, 화자 이름들, 가린 표시 글, 표시 글·화자 이름의 후보, 서식 안 글의 후보)
    body = {}
    for c in sub.cues:
        for (no, b, voices), m in zip(c.body, c.marks):
            spans = marked_spans(b, m.cuts)
            shown_spans = spans + [s for v, vc in zip(voices, m.voice_cuts) for s in marked_spans(v, vc)]
            hidden = [s for h in m.hidden for s in pii_spans(h)]
            body[no] = (b, voices, mask_marked(b, spans, names), shown_spans, hidden)

    def speakers(c) -> list[str]:
        """칸의 화자 이름(중복 없이)을 가린다. 같은 이름의 서식 자리는 모두 합쳐 본다."""
        cuts: dict[str, set] = {}
        for (_, _, voices), m in zip(c.body, c.marks):
            for v, vc in zip(voices, m.voice_cuts):
                cuts.setdefault(v, set()).update(vc)
        return [mask_marked(v, marked_spans(v, cuts[v]), names) for v in c.speakers]

    def shown(i: int, line: str) -> str:
        """lines에 쓰는 가린 글."""
        return body[i][2] if i in body else mask(line)

    def searched(i: int, line: str) -> list[str]:
        """지시 의심 줄을 찾는 글들(본문 줄이 아니면 개인정보 후보도 여기서 찾는다)."""
        if i in sub.index_lines:
            return []
        if i in sub.timing_lines:
            return [sub.timing_lines[i]] if sub.timing_lines[i] else []
        if i in body:
            return [body[i][0], *body[i][1]]
        return [line]

    def candidates(i: int, line: str) -> list[dict]:
        spans = body[i][3] + body[i][4] if i in body else [s for t in searched(i, line) for s in marked_spans(t)]
        return [{"line": i, "type": s.kind, "match_length": s.end - s.start} for s in spans]

    numbered = [{"n": i, "text": shown(i, line)} for i, line in enumerate(lines, start=1)]
    first = next((no for c in sub.cues for no, b, _ in c.body if b), None)
    title = {"line": first, "text": body[first][2]} if first else None
    pii = [c for i, line in enumerate(lines, start=1) for c in candidates(i, line)]
    injection = [
        {"line": i, "text": shown(i, line).strip()}
        for i, line in enumerate(lines, start=1)
        if any(p.search(t) for t in searched(i, line) for p in INJECTION_PATTERNS)
    ]
    cues = [
        {
            "n": c.n,
            "id": mask(c.cue_id) if c.cue_id is not None else None,
            "start_ms": c.start_ms,
            "end_ms": c.end_ms,
            "timing_line": c.timing_line,
            "text_lines": [c.body[0][0], c.body[-1][0]] if c.body else None,
            "speakers": speakers(c),
            "text": "\n".join(body[no][2] for no, _, _ in c.body),
        }
        for c in sub.cues
    ]
    return {
        "path": path,
        "sha256": sha256_of(raw),
        "line_count": len(lines),
        "char_count": len(text),
        "format": fmt,
        "title": title,
        "headings": [],
        "pii_candidates": pii,
        "injection_suspects": injection,
        "lines": numbered,
        "cues": cues,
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


# 이미지 입력의 뼈대가 derived_from.tool에 적는 값. 에이전트가 자기 이름(예: Claude Code)과 모델로 고쳐 적는다(SKILL.md).
HOST_AGENT_TOOL = "호스트 에이전트"


def image_input(extracted: dict, meta: dict) -> dict:
    """이미지 입력의 input 추가 키: 기계(에이전트)가 이미지에서 옮겨 적은 문서라는 기록(ADR 0013).

    media는 추출본의 images를 복사한 것이다(초안을 고쳐도 추출본이 같이 바뀌지 않게). 계산 단계는 초안의 media가 추출본의 images와 같고 derived_from.media_ids가 그
    id 전부인지 확인한다(초안이 추출 단계의 기록을 바꿀 수 없게).
    """
    images = extracted["images"]
    # 영상 속 QR 코드 확인(ADR 0018): 영상이 M001이고 모음 사진이 뒤따른다. 영상의 qr_check는 계산 단계가 모음 사진의
    # 결과로 채우는 계산 필드라 뼈대에 두지 않는다.
    video = [copy.deepcopy(extracted["video"])] if "video" in extracted else []
    return {
        "kind": "image",
        "derived_from": {
            "media_ids": [m["id"] for m in video + images],
            "document_sha256": extracted["sha256"],
            "tool": HOST_AGENT_TOOL,
            "tool_version": None,
            "model": None,
            "model_version": None,
            "created_at": meta["analyzed_at"],
        },
        # qr_check는 추출 단계의 기록이 아니라 에이전트가 이미지를 보고 채우는 칸이다. 채우지 않으면 not_checked로 남아
        # 계산 단계가 빠뜨린 것을 알아챈다(ADR 0017).
        "media": video + [dict(copy.deepcopy(m), qr_check={"result": "not_checked", "finding_ids": []}) for m in images],
    }


def draft_skeleton(extracted: dict, meta: dict) -> dict:
    """calculate_status.py가 읽는 초안 뼈대. 계산 필드는 자리만 잡아 둔다."""
    injection = injection_limitation(extracted)
    limitations = [injection] if injection else []
    metadata = any(m["metadata_kinds"] for m in extracted.get("images", []))
    reasons = ["personal_information"] if extracted["pii_candidates"] or metadata else []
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
            # 자막 파일은 사람이 쓴 자막으로 받는다(ADR 0011). 텍스트 입력의 뼈대에는 이 키가 없다.
            **({"kind": "subtitle"} if "format" in extracted else {}),
            # 이미지 입력은 에이전트가 이미지에서 옮겨 적은 문서다(ADR 0013).
            **(image_input(extracted, meta) if "images" in extracted else {}),
        },
        "freshness": {"web_verified": False, "as_of": None, "windows_checked": [], "queries": []},
        "dimensions": {
            k: {"level": None, "confidence": "low", "rationale": "", "finding_ids": []} for k in DIMENSION_LABELS
        },
        "findings": [],
        "perspectives": [],
        "manual_review": {"required": bool(reasons), "reasons": reasons},
        # 남의 저작물 확인(ADR 0019). 기본값이 확인하지 않음이라 에이전트가 빠뜨리면 계산 단계가 알아챈다.
        "copyright_check": {"result": "not_checked", "finding_ids": []},
        "limitations": limitations,
    }


def main(argv: list[str] | None = None) -> int:
    utf8_stdio()  # 인자 오류(argparse)도 UTF-8로 나가게 파싱 전에 부른다
    parser = ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="텍스트, Markdown 또는 자막(.srt, .vtt) 파일. --image가 있으면 그 이미지의 글자를 옮겨 적은 문서")
    parser.add_argument("--image", action="append", default=None, metavar="PATH",
                        help="이미지 파일(PNG, JPEG). 여러 장이면 여러 번 준다. 경로는 파일 이름만 기록한다")
    parser.add_argument("--video", action="append", default=None, metavar="PATH",
                        help="영상 속 QR 코드 확인: 영상 파일(SHA-256과 크기만 잰다). --video-sheets와 함께 한 번만 준다")
    parser.add_argument("--video-sheets", action="append", default=None, metavar="DIR",
                        help="SKILL.md의 ffmpeg 명령으로 만든 폴더(qrsheet_001.jpg…, times.txt, duration.txt)")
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
    if not single_video_args(args.video, args.video_sheets):
        raise UnsupportedInput(ONE_VIDEO)
    extracted = extract(Path(args.input), args.image, (args.video or [None])[0], (args.video_sheets or [None])[0])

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
