"""호스트 에이전트의 웹 검색을 보조하는 결정적 도구. 직접 검색하거나 수집하지 않는다.

검색 자체는 Claude Code / Codex 같은 호스트 에이전트의 웹 검색 기능이 한다.
이 스크립트는 그 앞뒤의 세 가지만 한다.

    windows        공개 시각 기준 조사 구간(24h, 72h, 7d)을 계산한다.
    check-queries  검색어가 미공개 원문이나 개인정보 형식을 담고 있지 않은지 검사한다.
                   통과한 문자열을 그대로 보낸다. 바꾸면(날짜 추가 포함) 다시 검사한다.
    normalize      호스트 검색으로 찾은 출처 목록을 evidence 형식으로 정리하고 경고를 붙인다.

종료 코드(ADR 0006). 보장하는 범위는 check-queries 전체와 세 하위 명령의 파일 읽기다.
    0  성공. check-queries는 표준 출력이 {"ok": true, "problems": []}인 JSON이다(-h는 도움말과 0).
    1  check-queries의 검색어 거절. 표준 출력이 "ok": false와 problems(순번·사유)를 가진 JSON이다.
       1을 거절로 읽는 것은 하위 명령이 check-queries이고 표준 출력이 이 JSON일 때뿐이다.
    2  실행 오류. 표준 출력은 비어 있다. 표준 오류의 첫머리로 종류를 가린다.
       - "오류: 파일을 읽을 수 없다: "로 시작하는 한 줄: 파일이 없거나, 폴더이거나, 권한이 없거나,
         UTF-8이 아니다. 세 하위 명령의 입력 파일(--content, --draft, 출처 JSON)에 같다.
       - "usage:"로 시작: 인자가 잘못됐다(argparse).
       - 그 밖의 "오류: "로 시작하는 한 줄: 입력값이나 내용이 잘못됐다(--publish-at 형식, JSON 형식, 날짜 등).
    "오류: " 줄에 넣는 경로와 사유의 줄바꿈 문자는 \\n처럼 이스케이프해 한 줄로 유지한다.
    아직 보장하지 않는 것: windows·normalize에서 초안의 키가 없거나 출처 JSON이 배열이 아닐 때,
    normalize -o에 쓸 수 없을 때는 트레이스백과 함께 1로 끝날 수 있다(이슈 #28).

사용:
    python scripts/search_support.py windows --draft work/draft.json
    python scripts/search_support.py check-queries --content post.md "화재 참사" "연말 파티 논란"
    python scripts/search_support.py normalize sources.json --draft work/draft.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from narak_lib import (
    dump_json,
    iso,
    local_date,
    market_tz,
    norm_market,
    now_utc,
    SOURCE_ERRORS,
    excluded_entry,
    parse_datetime,
    parse_source,
    published_after,
    reference_tz,
    utf8_stdio,
)
from narak_text import known_names, mask_query, query_problems

WINDOWS = [("24h", timedelta(hours=24)), ("72h", timedelta(hours=72)), ("7d", timedelta(days=7))]

WARN_DATE_ONLY = "게시 시각 미상(날짜만 있음). 그날의 가장 늦은 시각 기준으로 구간을 정했다"
WARN_NO_PUBLISHED = "게시일을 확인하지 못했다"
WARN_FUTURE = "게시일이 공개 예정 시각보다 늦다. 날짜를 다시 확인한다"
WARN_AFTER_SEARCH = "게시일이 검색 시각보다 늦다. 날짜를 다시 확인한다"
WARN_NO_EVENT = "사건 발생일을 확인하지 못했다(게시일과 다를 수 있다)"
WARN_EVENT_AFTER = "사건 발생일이 기사 게시일보다 늦다. 출처를 다시 확인한다"


def windows(publish_at: datetime) -> list[dict]:
    return [
        {"window": name, "from": iso(publish_at - delta), "to": iso(publish_at)} for name, delta in WINDOWS
    ]


def check_queries(queries: list[str], content: str) -> list[dict]:
    """문제가 있는 검색어 목록({index, query, reasons})을 돌려준다. 빈 목록이면 모두 통과.

    규칙은 narak_text.query_problems다. 출력의 query는 개인정보를 가린 값이다(원래 값은 사용자가 이미 안다).
    UTF-8로 적을 수 없는 문자(짝 없는 surrogate)는 \\udc80처럼 적어, 거절이 출력 오류(2)로 바뀌지 않게 한다.
    """
    names = known_names(content)
    return [
        {**p, "query": mask_query(p["query"], names).encode("utf-8", "backslashreplace").decode("utf-8")}
        for p in query_problems(queries, content)
    ]


# str.splitlines()가 줄을 나누는 문자. 오류 메시지를 한 줄로 유지하려고 이스케이프한다.
_LINE_BREAKS = {c: c.encode("unicode_escape").decode("ascii")
                for c in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"}


def one_line(text: str) -> str:
    return text.translate(str.maketrans(_LINE_BREAKS))


class FileReadError(Exception):
    def __init__(self, path: str, reason: str):
        super().__init__(f"파일을 읽을 수 없다: {path} ({reason})")


def read_text_file(path: str) -> str:
    """UTF-8 텍스트 파일을 읽는다. 읽을 수 없으면 FileReadError(한 줄 사유)를 낸다."""
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        raise FileReadError(path, e.strerror or type(e).__name__) from e
    except UnicodeDecodeError as e:
        raise FileReadError(path, "UTF-8 텍스트가 아니다") from e


def read_json_file(path: str):
    """JSON 파일을 읽는다. 파일을 읽을 수 없으면 FileReadError, 형식이 틀리면 ValueError를 낸다."""
    return json.loads(read_text_file(path))


def _latest_moment(published: date | datetime, publish_at: datetime, market: str) -> datetime:
    """날짜만 있으면 그날(market 기준 시간대) 가장 늦은 시각을 쓴다. 공개일이면 공개 시각."""
    if isinstance(published, datetime):
        return published
    tz = reference_tz(market, publish_at)
    end_of_day = datetime.combine(published, time(23, 59, 59), tzinfo=tz)
    return min(end_of_day, publish_at)


def classify_window(published: date | datetime, publish_at: datetime, market: str = "KR") -> str:
    if published_after(published, publish_at, reference_tz(market, publish_at)):
        return "future"
    age = publish_at - _latest_moment(published, publish_at, market)
    for name, delta in WINDOWS:
        if age <= delta:
            return name
    return "long_term"


def event_after_published(event: date | datetime, published: date | datetime, publish_at: datetime, market: str) -> bool:
    """둘 다 시각이면 같은 시간축(UTC 순간)에서, 하나라도 날짜만 있으면 기준 시간대의 날짜로 비교한다."""
    if isinstance(event, datetime) and isinstance(published, datetime):
        return event.astimezone(timezone.utc) > published.astimezone(timezone.utc)
    tz = reference_tz(market, publish_at)
    return local_date(event, tz) > local_date(published, tz)


def normalize(sources: list[dict], publish_at: datetime, retrieved_default: str, market: str = "KR") -> dict:
    """출처 목록을 evidence 형식으로 바꾼다. 근거로 쓸 수 없는 출처는 excluded로 뺀다.

    출처마다 검사(narak_lib.parse_source: URL, 제목, 관련 설명, 게시일, 사건 발생일, 검색 시각)와
    구간·경고 계산을 한 번에 하고, 어디서든 실패하면 그 출처만 사유와 함께 excluded로 뺀다.
    """
    evidence, excluded = [], []
    for src in sources:
        try:
            evidence.append(_normalize_one(src, publish_at, retrieved_default, market))
        except SOURCE_ERRORS as e:
            excluded.append(excluded_entry(src, str(e) or type(e).__name__))
    return {"evidence": evidence, "excluded": excluded}


def _normalize_one(src, publish_at: datetime, retrieved_default: str, market: str) -> dict:
    parsed = parse_source(src, retrieved_default=retrieved_default)
    ref_tz = reference_tz(market, publish_at)
    published, event = parsed["published"], parsed["event"]
    warnings = []
    window = None
    if published is None:
        warnings.append(WARN_NO_PUBLISHED)
    else:
        window = classify_window(published, publish_at, market)
        if not isinstance(published, datetime):
            warnings.append(WARN_DATE_ONLY)
        if window == "future":
            warnings.append(WARN_FUTURE)
        if published_after(published, parsed["retrieved"], ref_tz):
            warnings.append(WARN_AFTER_SEARCH)
    if event is None:
        warnings.append(WARN_NO_EVENT)
    elif published is not None and event_after_published(event, published, publish_at, market):
        warnings.append(WARN_EVENT_AFTER)
    return {
        "url": parsed["url"],
        "title": parsed["title"],
        "published_at": parsed["published_at"],
        "event_date": parsed["event_date"],
        "retrieved_at": parsed["retrieved_at"],
        "relevance": parsed["relevance"],
        "window": window,
        "warnings": warnings,
    }


def resolve_target(args, now: datetime) -> tuple[datetime, str]:
    """(공개 시각, market). --draft가 있으면 초안의 정규화된 값을 쓴다."""
    if args.draft:
        draft = read_json_file(args.draft)
        market = norm_market(draft["market"])
        return parse_datetime(draft["timing"]["publish_at"], market=market), market
    market = norm_market(args.market)
    if args.publish_at:
        return parse_datetime(args.publish_at, market=market), market
    tz = market_tz(market) or timezone.utc
    return now.astimezone(tz), market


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
    sub = parser.add_subparsers(dest="cmd", required=True)

    def target_args(p):
        p.add_argument("--draft", help="extract_content.py가 만든 초안. 공개 시각과 market을 여기서 읽는다(권장)")
        p.add_argument("--publish-at", help="공개 예정 시각. --draft가 없을 때만 쓴다. 없으면 지금")
        p.add_argument("--market", default="KR", help="--draft가 없을 때만 쓴다")

    p_win = sub.add_parser("windows", help="조사 구간 계산")
    target_args(p_win)

    p_chk = sub.add_parser("check-queries", help="검색어 원문 유출 검사")
    p_chk.add_argument("--content", required=True, help="분석 대상 파일")
    p_chk.add_argument("queries", nargs="+")

    p_norm = sub.add_parser("normalize", help="출처 목록 정리")
    p_norm.add_argument("sources", help="출처 목록 JSON(배열)")
    target_args(p_norm)
    p_norm.add_argument("-o", "--output", default="-")

    args = parser.parse_args(argv)
    now = now_utc()

    try:
        if args.cmd == "windows":
            publish_at, _ = resolve_target(args, now)
            dump_json(windows(publish_at), None)
            return 0
        if args.cmd == "check-queries":
            content = read_text_file(args.content)
            problems = check_queries(args.queries, content)
            dump_json({"ok": not problems, "problems": problems}, None)
            return 0 if not problems else 1
        if args.cmd == "normalize":
            publish_at, market = resolve_target(args, now)
            result = normalize(read_json_file(args.sources), publish_at, iso(now), market=market)
            dump_json(result, args.output)
            for item in result["excluded"]:
                print(f"제외: {item['url']} ({item['reason']})", file=sys.stderr)
            return 0
    except (FileReadError, ValueError) as e:
        print(f"오류: {one_line(str(e))}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
