"""나락 감지기 공용 모듈: 상수, 시각 처리, 스키마 검사.

표준 라이브러리만 쓴다. 스키마 검사는 schemas/report.schema.json이 쓰는
JSON Schema 기능의 부분집합(type, enum, const, required, properties,
additionalProperties, items, minimum, maximum, minLength, maxLength, minItems, pattern,
format date-time, 로컬 $ref, allOf, if/then/else, not)만 지원한다.
"""

from __future__ import annotations

import encodings.idna
import ipaddress
import json
import re
import sys
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "schemas" / "report.schema.json"

SCHEMA_VERSION = "0.11"
# 고치지 않고 받는 이전 schema_version. 버전마다 선택 필드만 더했으므로 이전 문서는 현재 버전의 문서로 그대로 유효하다
# (다만 input.kind가 image인 초안은 0.8부터 --image로 만든 추출본이 있어야 계산한다. ADR 0013. 0.9는 이미지마다의 QR 코드
# 확인 칸 qr_check를 더했고, 이 칸이 없는 0.8까지의 이미지 초안은 판정을 바꾸지 않고 기록이 없다고만 적는다. ADR 0017.
# 0.10은 영상에서 뽑은 모음 사진의 기록(영상의 duration_ms·sampling, 모음 사진의 video_sheet, 영역 위치의 start_ms·end_ms)을
# 더했다. ADR 0018. 0.11은 남의 저작물 확인 칸 copyright_check, property third_party_work, 수동 검토 사유 third_party_work를
# 더했고, 이 칸이 없는 0.10까지의 초안은 판정을 바꾸지 않는다(Markdown과 요약은 그대로, JSON은 schema_version만
# 다르다). ADR 0019).
# calculate_status.py는 이 버전의 초안을, generate_report.py는 이 버전의 보고서를 현재 버전으로 보고 검증한다.
# 계산 단계가 쓰는 보고서는 늘 SCHEMA_VERSION이다(ADR 0010).
LEGACY_SCHEMA_VERSIONS = ("0.6", "0.7", "0.8", "0.9", "0.10")
# QR 코드 확인 칸(qr_check)이 생기기 전의 버전(ADR 0017).
PRE_QR_SCHEMA_VERSIONS = ("0.6", "0.7", "0.8")
# 남의 저작물 확인 칸(copyright_check)이 생기기 전의 버전(ADR 0019).
PRE_COPYRIGHT_SCHEMA_VERSIONS = ("0.6", "0.7", "0.8", "0.9", "0.10")

KST = timezone(timedelta(hours=9))

DIMENSION_LABELS = {
    "social_context": "시의성 및 사회적 맥락 충돌",
    "misinterpretation": "오해·문맥 왜곡 가능성",
    "sensitivity": "사회적 감수성 및 당사자 영향",
    "spread_impact": "확산 시 평판 영향",
    "factuality": "사실관계·신뢰성",
    "legal_ethical": "법적·윤리적 검토 필요성",
}

LEVEL_LABELS = {0: "없음", 1: "낮음", 2: "중간", 3: "높음"}

SEVERITY_ORDER = ["low", "medium", "high", "critical"]

# 최고 심각도 → (등급, 상태). 발견 사항이 없으면 "none".
SEVERITY_OUTCOME = {
    "none": ("평온", "no_material_risk_found"),
    "low": ("눈치 보기", "no_material_risk_found"),
    "medium": ("댓글창 주의", "review_required"),
    "high": ("나락 주의보", "review_required"),
    "critical": ("나락 경보", "hold_recommended"),
}

CONFIDENCE_ORDER = ["low", "medium", "high"]

# content_property finding의 property → 계산 단계가 manual_review.reasons에 자동으로 넣는 사유(ADR 0004).
# 코드가 입증하는 것은 personal_information 중 인용 범위에 확정 식별자(전화번호·이메일·주민등록번호)가
# 있는 경우뿐이다. 이름 후보만 있거나 다른 property면 사람이 확인해야 해서 그 finding만으로는
# hold_recommended를 만들지 못한다(판정 심각도 상한 high).
CONTENT_PROPERTY_REASON = {
    "personal_information": "personal_information",
    "false_or_exaggerated_claim": "material_false_claim",
    "minor_or_victim_identification": "minor_or_victim_identification",
    "missing_disclosure": "legal_judgment_needed",
    "third_party_work": "third_party_work",
    "other": "other_critical",
}
# 심각도가 low이면 자동 사유를 넣지 않는 property(ADR 0019, 이슈 #20의 1번). 출처 한 줄로 끝나는 지적이 수동 검토와
# review_required로 커지지 않게 한다. 다른 property는 심각도와 관계없이 그대로 사유를 받는다(판정이 느슨해지지 않는다).
LOW_SEVERITY_NO_REASON_PROPERTIES = ("third_party_work",)
UNPROVABLE_SEVERITY_CAP = "high"

# 검색 시점이 공개 시각보다 이만큼 넘게 이르면 공개 직전 재검사를 요구한다.
RECHECK_GAP = timedelta(hours=24)

REQUIRED_WINDOWS = ["24h", "72h", "7d"]

# 시간대를 아는 market. 여기 없는 market은 시각에 시간대가 있어야 한다.
MARKET_TZ = {"KR": KST}

# 연도는 UTC 변환이 늘 가능한 범위로 제한한다(0001년 같은 값은 오프셋 변환에서 OverflowError).
MIN_YEAR, MAX_YEAR = 1900, 2999

# 출처 날짜의 허용 형식은 두 가지뿐이다. 숫자는 ASCII만 받는다(\d는 다른 문자 체계의 숫자도 받는다).
_DATE_ONLY = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$")
_RFC3339 = re.compile(
    r"^([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?"
    r"(?:([Zz])|([+-])([0-9]{2}):([0-9]{2}))$"
)
# 사용자가 적는 공개 시각(초안 수준)만 더 너그럽게 읽는다: 초·오프셋 생략, 공백 구분, ±hhmm.
_LENIENT_DATETIME = re.compile(
    r"^([0-9]{4})-([0-9]{2})-([0-9]{2})"
    r"(?:[Tt ]([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]+))?)?)?"
    r"(?:([Zz])|([+-])([0-9]{2}):?([0-9]{2}))?$"
)

# 출처 하나를 처리하다 날 수 있는 예외. 이 중 무엇이 나도 그 출처만 뺀다.
SOURCE_ERRORS = (ValueError, TypeError, AttributeError, KeyError, UnicodeError, OverflowError)

DATE_RULE = "YYYY-MM-DD 또는 RFC 3339 시각(YYYY-MM-DDTHH:MM:SS[.소수](Z|±HH:MM)), 연도 1900~2999"


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def norm_market(market: str) -> str:
    return market.strip().upper()


def market_tz(market: str):
    """market의 기준 시간대. 모르면 None."""
    return MARKET_TZ.get(norm_market(market))


def has_timezone(value: str) -> bool:
    m = _LENIENT_DATETIME.fullmatch(value.strip())
    return bool(m and (m.group(8) or m.group(9)))


def _check_year(year: int, value: str) -> None:
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise ValueError(f"연도가 {MIN_YEAR}~{MAX_YEAR} 밖이다: {value!r}")


def _build(m: re.Match, value: str) -> datetime:
    """_RFC3339·_LENIENT_DATETIME의 그룹(연월일, 시분초, 소수, Z, 부호, 오프셋 시·분)으로 datetime을 만든다.

    두 정규식의 그룹 배치는 같다. 시간대가 없으면 naive datetime이다.
    """
    y, mo, d, hh, mm, ss, frac, z, sign, oh, om = m.groups()
    _check_year(int(y), value)
    micro = int((frac or "0")[:6].ljust(6, "0"))
    dt = datetime(int(y), int(mo), int(d), int(hh or 0), int(mm or 0), int(ss or 0), micro)
    if z:
        return dt.replace(tzinfo=timezone.utc)
    if sign:
        if int(oh) > 23 or int(om) > 59:
            raise ValueError(f"오프셋 범위를 벗어났다: {value!r}")
        delta = timedelta(hours=int(oh), minutes=int(om))
        return dt.replace(tzinfo=timezone(delta if sign == "+" else -delta))
    return dt


def parse_date_strict(value) -> date:
    """정확히 YYYY-MM-DD인 날짜. 그 밖은 ValueError."""
    m = _DATE_ONLY.fullmatch(value) if isinstance(value, str) else None
    if not m:
        raise ValueError(f"YYYY-MM-DD 날짜가 아니다: {value!r}")
    _check_year(int(m.group(1)), value)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def parse_rfc3339(value) -> datetime:
    """RFC 3339 date-time(초 필수, 소수 초 선택, Z 또는 ±HH:MM 필수). 그 밖은 ValueError."""
    m = _RFC3339.fullmatch(value) if isinstance(value, str) else None
    if not m:
        raise ValueError(f"RFC 3339 시각이 아니다: {value!r}")
    return _build(m, value)


def parse_source_time(value) -> date | datetime:
    """출처의 날짜·시각. 허용 형식은 YYYY-MM-DD(date)와 RFC 3339(datetime) 둘뿐이다."""
    if isinstance(value, str) and _DATE_ONLY.fullmatch(value):
        return parse_date_strict(value)
    try:
        return parse_rfc3339(value)
    except ValueError:
        raise ValueError(f"날짜를 읽을 수 없다({DATE_RULE}): {value!r}") from None


def parse_datetime(value: str, *, market: str = "KR") -> datetime:
    """초안 수준의 시각(공개 예정 시각, 검색 시각)을 읽는다.

    출처 날짜보다 너그럽다: 초·오프셋을 생략할 수 있다. 시간대가 없으면 market의 기준 시간대
    (KR이면 KST)로 본다. 기준 시간대를 모르는 market은 시간대를 요구한다(ValueError). 날짜만 있으면
    그날 00:00이다. 호출하는 쪽은 has_timezone()으로 가정 여부를 보고서에 남긴다.
    """
    m = _LENIENT_DATETIME.fullmatch(value.strip()) if isinstance(value, str) else None
    if not m:
        raise ValueError(f"ISO-8601 시각 형식이 아니다: {value!r}")
    dt = _build(m, value)
    if dt.tzinfo is None:
        tz = market_tz(market)
        if tz is None:
            raise ValueError(f"market {market}에서는 시각에 시간대가 필요하다: {value!r}")
        dt = dt.replace(tzinfo=tz)
    return dt


def reference_tz(market: str, publish_at: datetime):
    """날짜만 있는 값을 해석할 시간대.

    market 기준 시간대가 있으면 그것, 없으면 초안의 공개 시각 오프셋이다. 한 보고서 안에서는
    늘 같은 값이어서, 다른 시각(as_of, search_before)을 어떤 오프셋으로 적어도 결과가 같다.
    """
    return market_tz(market) or publish_at.tzinfo


def day_start(d: date, tz) -> datetime:
    return datetime.combine(d, time(0, 0, 0), tzinfo=tz)


def local_date(value: date | datetime, tz) -> date:
    """같은 시간대 기준의 날짜. date는 그대로 둔다."""
    return value.astimezone(tz).date() if isinstance(value, datetime) else value


def published_after(published: date | datetime, cutoff: datetime, ref_tz) -> bool:
    """게시 시점이 cutoff보다 늦은가. 모든 비교는 UTC 순간으로 한다.

    날짜만 있으면 ref_tz 기준 그날의 범위로 보고, 그날이 cutoff 뒤에 시작해야 늦은 것으로 본다
    (cutoff를 품은 날은 cutoff 이전 게시일 수 있어 늦지 않음).
    """
    cutoff_utc = cutoff.astimezone(timezone.utc)
    if isinstance(published, datetime):
        return published.astimezone(timezone.utc) > cutoff_utc
    return day_start(published, ref_tz).astimezone(timezone.utc) > cutoff_utc


def is_strict_datetime(value) -> bool:
    """RFC 3339 date-time인가(스키마 format date-time). parse_rfc3339와 같은 규칙이다."""
    try:
        parse_rfc3339(value)
    except ValueError:
        return False
    return True


# 글자 분류(Lo, Mn)로는 보이는 글자지만 화면에 아무것도 그리지 않는 문자: 한글 채움 문자와 변형 선택자.
_BLANK_LETTERS = frozenset("\u115f\u1160\u3164\uffa0")


def _is_blank(ch: str) -> bool:
    cp = ord(ch)
    return (unicodedata.category(ch).startswith("Z") or unicodedata.category(ch) in ("Cc", "Cf") or ch in _BLANK_LETTERS
            or 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF or 0x180B <= cp <= 0x180F)


def has_visible_text(value) -> bool:
    """공백(Z*), 제어(Cc), 서식(Cf, 예: U+200B), 한글 채움 문자(U+115F, U+1160, U+3164, U+FFA0), 변형 선택자(U+FE00~FE0F,
    U+E0100~E01EF, 몽골 문자 U+180B~180F)를 빼고도 글자가 남는가."""
    return any(not _is_blank(ch) for ch in str(value or ""))


# ------------------------------------------------------------------- URL ---

_LDH_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_DIGITS_AND_DOTS = re.compile(r"^[0-9.]+$")
# 브라우저(WHATWG URL)는 마지막 라벨이 숫자나 0x 숫자면 호스트를 IPv4로 읽는다. 도메인으로 받지 않는다.
_NUMERIC_TLD = re.compile(r"^(0x[0-9a-f]*|[0-9]+)$")


def _ace_label_ok(label: str) -> bool:
    """ASCII 라벨 하나: 1~63자, 글자·숫자·하이픈, 양끝 하이픈 금지, 3~4번째 하이픈은 xn--만.

    xn-- 라벨은 punycode로 풀려야 하고, 푼 값을 IDNA로 다시 인코딩하면 같은 라벨이어야 한다.
    """
    if not _LDH_LABEL.fullmatch(label):
        return False
    if label[2:4] != "--":
        return True
    if not label.startswith("xn--"):
        return False
    try:
        decoded = label[4:].encode("ascii").decode("punycode")
        return (bool(decoded) and not decoded.isascii() and not _starts_with_mark(decoded)
                and _idna_label(decoded) == label)
    except SOURCE_ERRORS:
        return False


def _starts_with_mark(label: str) -> bool:
    """첫 글자가 결합 부호(M*)인가. IDNA 2008(RFC 5891 4.2.3.2)은 이런 라벨을 금지한다."""
    return bool(label) and unicodedata.category(label[0]).startswith("M")


def _idna_label(label: str) -> str:
    """유니코드 라벨을 IDNA(표준 라이브러리 encodings.idna, IDNA 2003) ASCII 라벨로 바꾼다."""
    return encodings.idna.ToASCII(label).decode("ascii").lower()


def _domain_ok(host: str) -> bool:
    name = host[:-1] if host.endswith(".") else host
    if not name:
        return False
    labels = []
    for label in name.split("."):
        if not label:
            return False
        if not label.isascii():
            if any(unicodedata.category(ch) in ("Cc", "Cf") or unicodedata.category(ch).startswith("Z")
                   for ch in label) or _starts_with_mark(label):
                return False
            label = _idna_label(label)
        label = label.lower()
        if not _ace_label_ok(label):
            return False
        labels.append(label)
    return len(".".join(labels)) <= 253 and not _NUMERIC_TLD.fullmatch(labels[-1])


_PORT = re.compile(r"^[0-9]{1,5}$")
# 브라우저가 점으로 읽는 유니코드 문자(IDNA 구분자). 도메인 라벨 안에 두지 않는다.
_UNICODE_DOTS = ("。", "．", "｡")


def _split_hostport(hostport: str) -> tuple[str, str | None, bool]:
    """'host', 'host:port', '[v6]', '[v6]:port'를 (host, port, 대괄호 여부)로 나눈다. 형식이 틀리면 ValueError."""
    if hostport.startswith("["):
        host, sep, rest = hostport[1:].partition("]")
        if not sep or (rest and not rest.startswith(":")):
            raise ValueError("IPv6 호스트의 대괄호가 맞지 않는다")
        return host, (rest[1:] if rest else None), True
    host, sep, port = hostport.partition(":")
    return host, (port if sep else None), False


def url_problem(url) -> str | None:
    """근거로 쓸 수 있는 URL이 아니면 그 이유, 쓸 수 있으면 None. 출처 URL 검사는 모두 이 함수를 쓴다.

    허용 목록:
    - scheme은 http/https(대소문자 무관), 호스트가 있어야 한다.
    - urllib.parse의 hostname·port 접근이 예외 없이 끝나야 하고, 포트는 ASCII 숫자 1~65535만(빈 포트 금지).
    - 호스트는 (1) 대괄호 안의 IPv6(zone id 금지), (2) 숫자와 점만 있으면 점 네 개 십진 IPv4,
      (3) 그 밖에는 라벨별 LDH·xn-- 왕복을 통과하는 IDNA 도메인(숫자 TLD 금지, 전체 253자 이하).
    """
    if not isinstance(url, str):
        return "URL이 문자열이 아니다"
    if any(ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf") for ch in url):
        return "URL에 공백이나 보이지 않는 문자가 있다"
    try:
        parts = urlsplit(url)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            return "호스트가 있는 http(s) URL이 아니다"
        parts.hostname
        parts.port  # 버전마다 받는 범위가 다르므로 아래에서 다시 좁힌다
        host, port, bracketed = _split_hostport(parts.netloc.rpartition("@")[2])
        if port is not None and not (_PORT.fullmatch(port) and 0 < int(port) <= 65535):
            return "URL의 포트가 1~65535 ASCII 숫자가 아니다"
        if not host:
            return "호스트가 있는 http(s) URL이 아니다"
        if bracketed:
            if "%" in host:
                return "URL의 IPv6 호스트에 zone id가 있다"
            ipaddress.IPv6Address(host)
            return None
        if _DIGITS_AND_DOTS.fullmatch(host):
            ipaddress.IPv4Address(host)  # 점 네 개 십진수만. 192.0.2.999, 1.2.3, 01.2.3.4는 ValueError
            return None
        if any(dot in host for dot in _UNICODE_DOTS) or not _domain_ok(host):
            return "URL의 호스트가 유효한 도메인이 아니다"
    except SOURCE_ERRORS as e:
        return f"URL의 호스트나 포트를 해석할 수 없다({e})"
    return None


# ------------------------------------------------------------- 출처 하나 ---

def parse_source(src, *, retrieved_default: str | None = None) -> dict:
    """출처 하나의 모든 필드를 허용 목록으로 검사하고 읽은 값을 돌려준다.

    normalize와 calculate가 같은 함수를 쓴다. 문제가 하나라도 있으면 사유를 모두 담아 ValueError.
    retrieved_at이 없을 때 retrieved_default를 쓴다(normalize). 없으면 retrieved_at이 필수다.
    """
    if not isinstance(src, dict):
        raise ValueError("출처 항목이 객체가 아니다")
    problems = []
    problem = url_problem(src.get("url"))
    if problem:
        problems.append(problem)
    for key, label in (("title", "제목"), ("relevance", "관련 근거 설명")):
        value = src.get(key)
        if not isinstance(value, str) or not has_visible_text(value):
            problems.append(f"{label}이 비어 있거나 문자열이 아니다")

    parsed = {}
    for key, label in (("published_at", "게시일"), ("event_date", "사건 발생일")):
        value = src.get(key)
        parsed[key] = None
        if value is None:
            continue
        try:
            parsed[key] = parse_source_time(value)
        except ValueError:
            problems.append(f"{label}을 읽을 수 없다({DATE_RULE}): {value!r}")

    retrieved_raw = src.get("retrieved_at")
    if retrieved_raw is None:
        retrieved_raw = retrieved_default
    try:
        retrieved = parse_rfc3339(retrieved_raw)
    except ValueError:
        retrieved = None
        problems.append(f"검색 시각(retrieved_at)이 RFC 3339 시각이 아니다: {retrieved_raw!r}")

    if problems:
        raise ValueError(", ".join(problems))
    return {
        "url": src["url"],
        "title": src["title"].strip(),
        "relevance": src["relevance"].strip(),
        "published_at": src.get("published_at"),
        "event_date": src.get("event_date"),
        "retrieved_at": retrieved_raw,
        "published": parsed["published_at"],
        "event": parsed["event_date"],
        "retrieved": retrieved,
    }


def excluded_entry(src, reason: str) -> dict:
    """빠진 출처의 기록(url, title, reason). 원래 값이 문자열이 아니어도 문자열로 남긴다."""
    src = src if isinstance(src, dict) else {}
    return {"url": str(src.get("url") or ""), "title": str(src.get("title") or ""), "reason": reason}


def utf8_stdio() -> None:
    """CLI의 표준 출력·오류를 UTF-8로 고정한다(Windows 기본 인코딩에서도 한국어가 깨지지 않게).

    인자 오류(argparse)도 UTF-8로 나가게 인자를 읽기 전에 부른다. 표준 오류는 짝 없는 surrogate 같은
    문자를 \\udc80처럼 적어, 그런 문자가 든 경로·인자 오류가 트레이스백으로 끝나지 않게 한다(ADR 0006, 0007).
    표준 출력이 없거나 닫혀 있으면 그대로 둔다. 표준 출력에 쓸 때 쓰기 오류(종료 코드 2)로 끝난다(narak_cli).
    """
    for stream, errors in ((sys.stdout, None), (sys.stderr, "backslashreplace")):
        try:
            if errors:
                stream.reconfigure(encoding="utf-8", errors=errors)
            else:
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def iso(dt: datetime) -> str:
    return dt.isoformat()


HOUR_SECONDS = 3600


def clock(ms: int, *, up: bool = False, hours: bool = False) -> str:
    """밀리초를 mm:ss로 쓴다(hours=True면 h:mm:ss). 초 미만은 버린다(up=True면 올린다)."""
    seconds = -(-ms // 1000) if up else ms // 1000
    h, rest = divmod(seconds, HOUR_SECONDS)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if hours else f"{h * 60 + m:02d}:{s:02d}"


def span_text(start_ms: int, end_ms: int) -> str:
    """시간 구간 표시. 시작은 내리고 끝은 올려, 보이는 구간이 실제 구간을 늘 덮는다.

    올린 끝이 한 시간 이상이면 두 값 모두 h:mm:ss로 쓴다(ADR 0010).
    """
    hours = -(-end_ms // 1000) >= HOUR_SECONDS
    return f"{clock(start_ms, hours=hours)}-{clock(end_ms, up=True, hours=hours)}"


def instant_text(ms: int) -> str:
    """시각 하나(프레임 시각) 표시. 초 미만은 버린다. 한 시간 이상이면 h:mm:ss."""
    return clock(ms, hours=ms // 1000 >= HOUR_SECONDS)


def duration_text(ms: int) -> str:
    """전체 길이 표시. 초 미만은 올린다. 한 시간 이상이면 h:mm:ss."""
    return clock(ms, up=True, hours=-(-ms // 1000) >= HOUR_SECONDS)


def duplicates(items: list) -> list:
    """두 번 이상 나온 값(정렬). 집합으로 한 번만 훑는다."""
    seen, dupes = set(), set()
    for item in items:
        (dupes if item in seen else seen).add(item)
    return sorted(dupes)


def load_json(path: str | Path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def dump_json(data, path: str | Path | None) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path is None or str(path) == "-":
        sys.stdout.buffer.write(text.encode("utf-8"))
    else:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(text.encode("utf-8"))


# ---------------------------------------------------------------- schema ---

_TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def load_schema() -> dict:
    return load_json(SCHEMA_PATH)


def validate(instance, schema: dict | None = None) -> list[str]:
    """스키마 위반 목록을 돌려준다. 빈 목록이면 통과."""
    root = schema if schema is not None else load_schema()
    errors: list[str] = []
    _validate(instance, root, root, "$", errors)
    return errors


def _resolve(ref: str, root: dict) -> dict:
    if not ref.startswith("#/"):
        raise ValueError(f"지원하지 않는 $ref: {ref}")
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _shown(value, path: str) -> str:
    """오류에 적을 값. QR 코드 확인 칸에는 스캔한 내용(비밀번호, 토큰, 주소)을 잘못 넣을 수 있어 값을 적지 않는다(ADR 0017)."""
    return "(값 숨김)" if ".qr_check" in path else repr(value)


def _validate(value, schema: dict, root: dict, path: str, errors: list[str]) -> None:
    if "$ref" in schema:
        _validate(value, _resolve(schema["$ref"], root), root, path, errors)
        return
    for sub in schema.get("allOf", []):
        _validate(value, sub, root, path, errors)
    if "if" in schema:
        probe: list[str] = []
        _validate(value, schema["if"], root, path, probe)
        branch = schema.get("then") if not probe else schema.get("else")
        if branch is not None:
            _validate(value, branch, root, path, errors)
    if "not" in schema:
        probe = []
        _validate(value, schema["not"], root, path, probe)
        if not probe:
            errors.append(f"{path}: 허용되지 않는 형태다({schema.get('description', 'not')})")

    types = schema.get("type")
    if types is not None:
        types = types if isinstance(types, list) else [types]
        if not any(_TYPE_CHECKS[t](value) for t in types):
            errors.append(f"{path}: 타입이 {types}가 아니다 ({type(value).__name__})")
            return

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {_shown(value, path)}는 허용값 {schema['enum']}에 없다")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: {value!r}는 {schema['const']!r}여야 한다")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} > {schema['maximum']}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: 길이가 {schema['minLength']}보다 짧다")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: 길이가 {schema['maxLength']}보다 길다")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {_shown(value, path)}가 패턴 {schema['pattern']}와 맞지 않다")
        if schema.get("format") == "date-time" and not is_strict_datetime(value):
            errors.append(f"{path}: 시간대가 있는 ISO-8601 시각이 아니다 ({value!r})")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: 필수 키 {key!r}가 없다")
        props = schema.get("properties", {})
        for key, sub in value.items():
            if key in props:
                _validate(sub, props[key], root, f"{path}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: 허용되지 않은 키 {_shown(key, path)}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: 항목이 {schema['minItems']}개보다 적다")
        if "items" in schema:
            for i, item in enumerate(value):
                _validate(item, schema["items"], root, f"{path}[{i}]", errors)
