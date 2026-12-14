"""원문 텍스트 규칙: 개인정보 구간, 출력용 가림, 인용 대조, 검색어 검사(ADR 0004).

표준 라이브러리만 쓴다. 원문 대조는 원래 글자로 하고, 출력에 쓰는 문자열은 mask_pii로 가린다.
검색어 검사는 원래 문자열을 보존하고 검사 전용 정규화본(normalize_for_check)으로만 판정한다.

이름(호칭 휴리스틱)은 가림 전용이다. 자동 hold 근거가 되는 것은 코드가 형식으로 확정하는
식별자(IDENTIFIER_KINDS: 전화번호, 이메일, 주민등록번호)뿐이다.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit, urlunsplit

# ------------------------------------------------------------ 개인정보 ---

# 출력에서 개인정보 구간을 바꾸는 통일 표기. 인용에서도 이 표기로 한 구간 전체를 가릴 수 있다.
PLACEHOLDERS = {
    "kr_name": "[이름]",
    "kr_phone": "[전화번호]",
    "email": "[이메일]",
    "kr_resident_registration_number": "[주민등록번호]",
}
KIND_LABELS = {
    "kr_name": "이름",
    "kr_phone": "전화번호",
    "email": "이메일",
    "kr_resident_registration_number": "주민등록번호",
}

DASHES = "\\-\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
_SEP = f"[ .{DASHES}]?"

# 코드가 형식으로 확정하는 식별자. personal_information 자동 hold는 이것만 근거로 한다.
IDENTIFIER_KINDS = frozenset({"kr_phone", "email", "kr_resident_registration_number"})

# 한국 성씨 + 이름 1~2글자 + 호칭(님·씨, 앞에 공백 하나 허용). 가림 전용 휴리스틱이다.
_SURNAMES = (
    "남궁|황보|제갈|선우|독고|사공|서문|"
    "김|이|박|최|정|강|조|윤|장|임|한|오|서|신|권|황|안|송|전|홍|유|고|문|양|손|배|백|허|남|심|노|"
    "하|곽|성|차|주|우|구|민|류|나|진|지|엄|채|원|천|방|공|현|함|변|염|여|추|도|소|석|선|설|마|길|"
    "연|위|표|명|기|반|왕|금|옥|육|인|맹|제|모|탁|국|어|은|편|용|예|경|봉"
)
# 성씨로 시작하지만 이름이 아닌 호칭어. 앞 두세 글자가 여기 있으면 이름으로 보지 않는다.
NAME_STOPWORDS = {
    "고객", "선생", "사장", "회장", "부장", "과장", "차장", "팀장", "원장", "교수", "구독자", "시청자",
    "이웃", "손님", "주인", "기사", "작가", "대표", "감독", "강사", "우리", "이분", "그분", "저분",
    "한분", "마음", "정말", "진짜", "조상", "부모", "선배", "후배", "동생", "신부", "신랑", "도사",
    "여사", "박사", "석사", "의사", "변호사", "회원", "당첨자", "문의자", "연구원", "이모", "고모",
}

CONTENT_PATTERNS = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "kr_phone": re.compile(
        rf"(?<![0-9])(?:\+82{_SEP}0?|0082{_SEP}0?|0)(?:1[016789]|2|[3-6][1-5])"
        rf"{_SEP}[0-9]{{3,4}}{_SEP}[0-9]{{4}}(?![0-9])"
    ),
    "kr_resident_registration_number": re.compile(r"(?<![0-9])[0-9]{6}[- ]?[1-4][0-9]{6}(?![0-9])"),
    # 띄어 쓴 호칭('김가상 씨')은 뒤에 한글이 없거나 조사가 올 때만 본다('이번 씨앗' 같은 낱말 제외).
    "kr_name": re.compile(
        rf"(?<![가-힣])(?:{_SURNAMES})[가-힣]{{1,2}}(?=[님씨]| [님씨](?:[^가-힣]|$|[가께는도를에와은을의이]))"
    ),
}


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str


def _choose(text: str, found: list[Span]) -> list[Span]:
    """후보(정규식 순서, 각 정규식 안에서는 찾은 순서)에서 이름 금칙어를 빼고, 겹치면 먼저 시작한 것(같으면 긴 것)만 남긴다."""
    found = [s for s in found if not (s.kind == "kr_name" and text[s.start:s.end] in NAME_STOPWORDS)]
    found.sort(key=lambda s: (s.start, -(s.end - s.start)))
    spans, last_end = [], -1
    for s in found:
        if s.start >= last_end:
            spans.append(s)
            last_end = s.end
    return spans


def pii_spans(text: str) -> list[Span]:
    """개인정보 후보 구간(겹치지 않음, 앞에서부터). 탐지의 기본 단위다. 출력의 가림과 후보 수는 settled_spans로 한다."""
    return _choose(text, [Span(m.start(), m.end(), kind)
                          for kind, pattern in CONTENT_PATTERNS.items() for m in pattern.finditer(text)])


# 토막의 첫 자리에서 쓰는 정규식: 맨 앞의 부정 뒤보기(`(?<![0-9])` 등)를 뺀 것. 토막을 떼어 낸 글의 첫 자리에서는 앞 글자가
# 없어 부정 뒤보기가 늘 통과하므로, 원래 글에서 pos를 그 자리로 주고 이 정규식으로 맞추면 떼어 낸 글에서 맞춘 결과와 같다.
# 정규식의 다른 자리에는 뒤보기가 없다(tests/test_masking.py가 확인한다).
_HEAD_PATTERNS = {kind: re.compile(re.sub(r"^\(\?<![^()]*\)", "", p.pattern)) for kind, p in CONTENT_PATTERNS.items()}


def _tail_matches(text: str, a: int, b: int, kind: str, base: tuple[list[int], list[int]]) -> list[tuple[int, int]]:
    """text[a:b]에서 kind 정규식의 finditer가 낼 구간 가운데 후보가 될 수 있는 것(원래 글의 위치).

    base는 같은 끝(b)을 가진 더 넓은 토막을 통째로 훑은 결과(그 정규식의 구간 시작들과 끝들)이고, a는 그 토막에서 고른
    마지막 구간의 끝 이후다. 첫 자리 a는 뒤보기를 뺀 정규식으로 맞추고, 그다음부터는 원래 정규식을 pos로 맞춘다(앞 한 글자가
    토막 안이라 떼어 낸 글과 같다). base가 시도했던 자리(base 구간의 안쪽이 아닌 자리)에 닿으면 거기서부터는 base와 같은
    결과이고, base는 a 이후에 후보를 남기지 않았으므로(남았다면 골랐을 것이다) 멈춘다. 그래서 사슬(`"+82 10 1234 5678" * n`)의
    뒷부분을 다시 훑지 않는다.
    """
    starts, ends = base
    out = []
    head = _HEAD_PATTERNS[kind].match(text, a, b)
    if head:
        out.append((a, head.end()))
    cur = head.end() if head else a + 1
    pattern = CONTENT_PATTERNS[kind]
    while cur < b:
        i = bisect_left(starts, cur) - 1
        if i < 0 or ends[i] <= cur:
            break
        m = pattern.match(text, cur, b)
        if m:
            out.append((cur, m.end()))
            cur = m.end()
        else:
            cur += 1
    return out


def settle(text: str, spans: list[Span], start: int = 0, end: int | None = None) -> list[Span]:
    """spans(겹치지 않음, 앞에서부터, [start, end) 안)에 그 밖에 남은 토막마다 pii_spans로 찾은 구간을 더한다.

    새로 찾은 구간 사이의 토막도 새 구간이 없을 때까지 다시 본다. 토막의 양 끝은 가린 뒤의 통일 표기 자리라, 토막만 떼어
    찾은 결과가 가린 글에서 찾은 결과와 같다(통일 표기의 글자 `[`, `]`, 한글은 전화번호·이메일·주민등록번호 꼴에 들지 않는다).
    그래서 이 구간으로 가린 글에 pii_spans를 다시 돌려도 통일 표기 밖에서 새 후보가 나오지 않는다(구간 가림 직후. 이름 치환은
    finish_mask). 결과는 토막마다 재귀로 pii_spans를 부르던 방법(PR #59)과 같고, 재귀 대신 할 일 목록을 쓴다. 토막의 마지막
    구간 뒤에 남은 토막은 처음부터 다시 훑지 않고 _tail_matches로 바뀔 수 있는 앞부분만 본다.
    """
    end = len(text) if end is None else end
    out = list(spans)
    jobs, pos = [], start
    for s in spans:
        if s.start > pos:
            jobs.append((pos, s.start, None))
        pos = s.end
    if end > pos:
        jobs.append((pos, end, None))
    while jobs:
        a, b, base = jobs.pop()
        if base is None:
            piece = text[a:b]
            raw = {kind: [(a + m.start(), a + m.end()) for m in p.finditer(piece)] for kind, p in CONTENT_PATTERNS.items()}
            tail_base = {kind: ([s for s, _ in ms], [e for _, e in ms]) for kind, ms in raw.items()}
        else:
            raw = {kind: _tail_matches(text, a, b, kind, base[kind]) for kind in CONTENT_PATTERNS}
            tail_base = base
        new = _choose(text, [Span(s, e, kind) for kind, ms in raw.items() for s, e in ms])
        if not new:
            continue
        out += new
        pos = a
        for s in new:
            if s.start > pos:
                jobs.append((pos, s.start, None))
            pos = s.end
        if b > pos:
            jobs.append((pos, b, tail_base))
    return sorted(out, key=lambda s: s.start)


def settled_spans(text: str) -> list[Span]:
    """출력에서 가리고 후보로 세는 구간: pii_spans에 남은 토막에서 다시 찾은 구간을 더한 것(settle).

    pii_spans는 겹치는 후보 가운데 먼저 시작한 것만 남긴다. 그래서 `010 1234 5678sample…@example.invalid`의 이메일(앞의
    `5678`부터 맞는다)이나 `+82 10 1234 5678+82 10 1234 5678`의 두 번째 번호(앞 숫자 때문에 경계가 맞지 않는다)는
    pii_spans만으로는 가린 뒤에 그대로 남는다(이슈 #60).
    """
    return settle(text, pii_spans(text))


def known_names(text: str) -> tuple[str, ...]:
    """원문 전체에서 찾은 이름(호칭 앞 부분). 모든 출력과 검색어에서 위치·호칭과 관계없이 가린다."""
    return tuple(sorted({text[s.start:s.end] for s in pii_spans(text) if s.kind == "kr_name"}, key=len, reverse=True))


def _apply(text: str, spans: list[Span]) -> str:
    out, pos = [], 0
    for s in spans:
        out += [text[pos:s.start], PLACEHOLDERS[s.kind]]
        pos = s.end
    out.append(text[pos:])
    return "".join(out)


def _free_chars(used: set[str], count: int) -> list[str]:
    """글과 이름에 없는 사용자 정의 영역 글자 count개. finish_mask가 통일 표기 자리를 잠시 한 글자로 둘 때 쓴다."""
    out = []
    for lo, hi in ((0xE000, 0xF8FF), (0xF0000, 0xFFFFD), (0x100000, 0x10FFFD)):
        for cp in range(lo, hi + 1):
            if chr(cp) not in used:
                out.append(chr(cp))
                if len(out) == count:
                    return out
    raise ValueError("빈 사용자 정의 영역 글자가 모자란다")


def finish_mask(text: str, spans: list[Span], names: tuple[str, ...] = (),
                locate: bool = False) -> tuple[str, list[Span]]:
    """출력용 가림: (가린 글, 이름 치환 뒤에 새로 찾은 후보의 원문 구간. locate가 거짓이면 빈 목록).

    spans(settle을 거친 구간)를 통일 표기로 바꾸고, 원문에서 찾은 이름(names)을 남은 원문 조각에서 바꾼다. 가림이 넣은 통일
    표기의 글자는 이름 치환이 바꾸지 않는다(이름이 `이메일`이어도 `[이메일]`은 남는다. PR #62 검증 1회차의 2번). 그래서 이름을
    바꾸는 동안 가림이 넣은 자리와 바꾼 이름의 자리를 원문과 이름에 없는 한 글자(_free_chars)로 둔다. 이름은 한글만이고 그
    글자를 포함하지 않으므로, 원문 조각에서의 치환 결과는 이전(가린 글 전체에 str.replace)과 같다. 원문에 사용자가 직접 쓴
    `[이메일]` 같은 글자는 원문 조각이라 이전처럼 바꾼다.
    이름을 바꾸면 그 앞뒤 글자가 `[`, `]`가 되어 새 이름 후보가 생길 수 있다(`김별씨 김별김봄씨`의 `김봄`, `김가상 씨김별`의
    `김가상`. 이슈 #61의 2번). 그래서 이름을 바꾼 글에 settled_spans를 한 번 더 돌려 나온 구간도 가린다. 이름 치환은 한글만
    바꾸므로 이렇게 새로 나오는 것은 이름 후보뿐이고, 그 구간으로 가린 뒤에는 settle의 조건대로 통일 표기 밖에 후보가 없다(이름
    치환까지 마친 출력 기준). 새 구간 가운데 원문 조각 안에 든 것은 원문의 글자와 하나씩 맞는다. locate가 참이면 그 원문
    위치를 한 번의 순회로 구해 돌려주어 인용 대조(quote_spans, narak_subtitle.cue_quote_text)가 가린 출력과 같은 구간을
    쓰게 한다.
    """
    masked = _apply(text, spans)
    if not names:
        return masked, []
    lengths = sorted({len(n) for n in names})
    marks = _free_chars(set(text).union(*names), len(PLACEHOLDERS) + len(lengths))
    kind_mark = dict(zip(PLACEHOLDERS, marks))
    len_mark = dict(zip(lengths, marks[len(PLACEHOLDERS):]))
    out, pos = [], 0
    for s in spans:
        out += [text[pos:s.start], kind_mark[s.kind]]
        pos = s.end
    out.append(text[pos:])
    marked = "".join(out)
    for name in names:
        marked = marked.replace(name, len_mark[len(name)])
    table = {ord(m): PLACEHOLDERS[k] for k, m in kind_mark.items()}
    table.update({ord(m): PLACEHOLDERS["kr_name"] for m in len_mark.values()})
    replaced = marked.translate(table)
    if replaced == masked:
        return masked, []
    extra = settled_spans(replaced)
    if not extra:
        return replaced, []
    final = _apply(replaced, extra)
    if not locate:
        return final, []
    # marked를 원문 조각과 표시 글자로 나눠 한 번 지나가며, 원문 조각 안에 든 새 구간의 원문 위치를 구한다.
    kind_of = {m: k for k, m in kind_mark.items()}
    len_of = {m: n for n, m in len_mark.items()}
    located, out_pos, origin, k, j = [], 0, 0, 0, 0
    for run in re.split("([" + "".join(marks) + "])", marked):
        if run in kind_of:
            out_pos += len(PLACEHOLDERS[kind_of[run]])
            origin = spans[k].end
            k += 1
        elif run in len_of:
            out_pos += len(PLACEHOLDERS["kr_name"])
            origin += len_of[run]
        elif run:
            a, b = out_pos, out_pos + len(run)
            while j < len(extra) and extra[j].start < a:
                j += 1
            while j < len(extra) and extra[j].end <= b:
                located.append(Span(origin + extra[j].start - a, origin + extra[j].end - a, extra[j].kind))
                j += 1
            out_pos, origin = b, origin + len(run)
    return final, located


def mask_pii(text: str, names: tuple[str, ...] = ()) -> str:
    """출력용: 개인정보 후보 구간(settled_spans)과 원문에서 찾은 이름을 통일 표기([전화번호] 등)로 바꾼다(finish_mask)."""
    if not isinstance(text, str):
        return text
    return finish_mask(text, settled_spans(text), names)[0]


def quote_spans(text: str, names: tuple[str, ...] = ()) -> list[Span]:
    """텍스트 입력의 인용 대조에 쓰는 구간: 줄마다 추출본의 가림(mask_pii)과 같은 구간이다.

    settled_spans에 이름 치환 뒤 새로 찾은 후보(finish_mask)를 더한다. 이름 치환으로 가린 자리 자체(호칭 없이 되풀이된 이름)는
    넣지 않는다(이전과 같다, ADR 0011 한계).
    """
    spans, offset = [], 0
    for line in text.split("\n"):
        found = settled_spans(line)
        found += finish_mask(line, found, names, locate=True)[1]
        spans += [Span(offset + s.start, offset + s.end, s.kind) for s in sorted(found, key=lambda s: s.start)]
        offset += len(line) + 1
    return spans


# ------------------------------------------------------------ 인용 대조 ---

# 인용에서 가림 문자와 공백을 뺀 실제 글자(문자·숫자)가 이만큼은 있어야 원문 근거로 본다.
MIN_QUOTE_CHARS = 6
MASK_CHAR = "*"


@dataclass(frozen=True)
class QuoteMatch:
    spans: tuple[Span, ...]  # 인용 범위에 든 개인정보 후보 구간
    masked: str  # 출력용 인용(개인정보 구간을 통일 표기로)


def _tokens(excerpt: str) -> list[tuple[str, str]]:
    """인용을 (종류, 값) 토큰으로: ws(공백), ph(통일 표기, 값은 kind), mask(*), char."""
    tokens, i = [], 0
    by_text = {v: k for k, v in PLACEHOLDERS.items()}
    while i < len(excerpt):
        ph = next((t for t in by_text if excerpt.startswith(t, i)), None)
        if ph:
            tokens.append(("ph", by_text[ph]))
            i += len(ph)
            continue
        ch = excerpt[i]
        tokens.append(("ws", ch) if ch.isspace() else ("mask", ch) if ch == MASK_CHAR else ("char", ch))
        i += 1
    return tokens


def match_quote(excerpt: str, text: str, spans: list[Span] | None = None) -> QuoteMatch | None:
    """인용(excerpt)이 원문 text 안에 실제로 있으면 첫 번째 QuoteMatch, 아니면 None(iter_quote_matches의 첫 값)."""
    return next(iter_quote_matches(excerpt, text, spans), None)


def iter_quote_matches(excerpt: str, text: str, spans: list[Span] | None = None, placeholder_only: frozenset = frozenset()):
    """인용(excerpt)이 원문 text 안에 맞는 자리마다 QuoteMatch를 앞에서부터 낸다(시작 자리마다 하나).

    placeholder_only에 든 종류의 구간에는 `*`가 맞지 않고 통일 표기 토큰만 맞는다. 가린 글(추출본)을 원문 대신 대조할 때
    `[이름]` 같은 통일 표기 글자를 별표가 대신하지 못하게 한다(계산 단계, 원문 없는 이미지 입력). 기본은 빈 집합(이전과 같다).

    공백 차이는 무시한다. `*`는 원문의 개인정보 후보 글자(또는 원문의 `*` 자체)에만 맞는다.
    통일 표기([전화번호] 등)는 같은 종류의 개인정보 후보 구간 하나 전체와 맞는다.
    최소 길이는 인용이 맞은 원문 구간의 문자·숫자 수로 센다. 그래서 가린 인용과 가리지 않은 인용이
    같은 판정을 받는다(예: '연락처: [전화번호]'는 원문 '연락처: 010-…'과 같은 길이로 센다).
    spans는 text의 개인정보 후보 구간(겹치지 않음)이다. 주지 않으면 settled_spans(text)다. 계산 단계는 추출본에서 가린 구간과
    같은 구간을 넘긴다: 텍스트 입력은 quote_spans(이름 치환 뒤 후보 포함), 자막은 narak_subtitle.cue_quote_text.
    """
    if not isinstance(excerpt, str) or not excerpt.strip():
        return
    spans = settled_spans(text) if spans is None else list(spans)
    owner = {}
    for idx, s in enumerate(spans):
        for p in range(s.start, s.end):
            owner[p] = idx
    chars, sid = [], []
    for p, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            sid.append(owner.get(p))
    first = {}
    last = {}
    for q, i in enumerate(sid):
        if i is not None:
            first.setdefault(i, q)
            last[i] = q + 1
    tokens = _tokens(excerpt)
    body = [t for t in tokens if t[0] != "ws"]

    for start in range(len(chars)):
        pos, aligned = start, []
        for kind, val in body:
            if pos >= len(chars):
                break
            if kind == "char" and chars[pos] == val:
                aligned.append(sid[pos])
                pos += 1
            elif kind == "mask" and ((sid[pos] is not None and spans[sid[pos]].kind not in placeholder_only)
                                     or chars[pos] == MASK_CHAR):
                aligned.append(sid[pos])
                pos += 1
            elif kind == "ph" and sid[pos] is not None and spans[sid[pos]].kind == val and first[sid[pos]] == pos:
                aligned.append(sid[pos])
                pos = last[sid[pos]]
            else:
                break
        else:
            if sum(1 for ch in chars[start:pos] if unicodedata.category(ch)[0] in ("L", "N")) < MIN_QUOTE_CHARS:
                continue
            covered = sorted({i for i in sid[start:pos] if i is not None})
            yield QuoteMatch(tuple(spans[i] for i in covered), _masked_quote(tokens, aligned, spans))


def _masked_quote(tokens, aligned, spans) -> str:
    """대조한 인용을 출력용으로: 같은 개인정보 구간에 맞은 토큰은 통일 표기 하나로 합친다."""
    out, pending_ws, current, it = [], [], None, iter(aligned)
    for kind, val in tokens:
        if kind == "ws":
            pending_ws.append(val)
            continue
        owner = next(it)
        if owner is not None and owner == current:
            pending_ws = []  # 같은 구간 안의 공백은 표기에 흡수
            continue
        out += pending_ws
        pending_ws = []
        current = owner
        out.append(PLACEHOLDERS[spans[owner].kind] if owner is not None else val)
    out += pending_ws
    return "".join(out)


# ---------------------------------------------------------- 검색어 검사 ---

MAX_COPIED_CHARS = 30
MAX_QUERY_CHARS = 80

_DASH_RE = re.compile(f"[{DASHES}]")
# 구분자(공백·대시·점·괄호·슬래시·+, 세 글자까지)로 이어진 숫자 덩어리들. 덩어리 경계는 보존한다.
_NUMBER_RUN = re.compile(r"[0-9]+(?:[ .()/+\-]{1,3}[0-9]+)*")
_PHONE_DIGITS = re.compile(r"(?:(?:0082|82)0?|0)(?:1[016789]|2|[3-6][1-5])[0-9]{7,8}")
_RRN_DIGITS = re.compile(r"[0-9]{6}[1-4][0-9]{6}")


def normalize_for_check(text: str) -> str:
    """검사 전용 정규화. 원래 문자열은 바꾸지 않고 이 값으로만 판정한다.

    퍼센트 디코딩과 NFKC를 값이 바뀌지 않을 때까지(최대 3번) 하고, 서식 문자(Cf, 예: U+200B)를
    지우고, 제어 문자·공백을 공백 하나로, 여러 대시를 '-'로 바꾼다.
    """
    s = str(text)
    for _ in range(3):
        nxt = unicodedata.normalize("NFKC", unquote(s))
        if nxt == s:
            break
        s = nxt
    s = "".join("" if unicodedata.category(ch) == "Cf" else " " if unicodedata.category(ch) == "Cc" else ch
                for ch in s)
    s = _DASH_RE.sub("-", s)
    return " ".join(s.split())


def squash(text: str) -> str:
    return "".join(str(text).split())


def number_kinds(normalized: str) -> set[str]:
    """숫자 덩어리 경계를 지키며 찾은 전화번호·주민번호 종류.

    구분자로 이어진 덩어리 열에서 연속한 덩어리 묶음마다 숫자를 이어 붙여 형식과 맞춰 본다.
    그래서 옆에 붙은 연도나 두 번째 번호가 앞 번호를 가리지 못한다.
    """
    kinds = set()
    for run in _NUMBER_RUN.finditer(normalized):
        chunks = re.findall(r"[0-9]+", run.group())
        for i in range(len(chunks)):
            digits = ""
            for chunk in chunks[i:]:
                digits += chunk
                if len(digits) > 14:
                    break
                if _PHONE_DIGITS.fullmatch(digits):
                    kinds.add("kr_phone")
                if _RRN_DIGITS.fullmatch(digits):
                    kinds.add("kr_resident_registration_number")
    return kinds


def pii_kinds_in_query(normalized: str, names: tuple[str, ...] = ()) -> list[str]:
    """정규화한 검색어에 든 개인정보 종류. 전화번호·주민번호는 number_kinds로 판정한다.

    names(원문에서 찾은 이름)가 호칭 없이 들어 있어도 이름으로 본다.
    """
    kinds = number_kinds(normalized)
    if any(squash(n) in squash(normalized) for n in names):
        kinds.add("kr_name")
    if CONTENT_PATTERNS["email"].search(squash(normalized)):
        kinds.add("email")
    if any(s.kind == "kr_name" for s in pii_spans(normalized)):
        kinds.add("kr_name")
    return [k for k in PLACEHOLDERS if k in kinds]


def query_problems(queries: list[str], content: str) -> list[dict]:
    """검색어 규칙을 어긴 검색어 목록({index(1부터), query, reasons}). 빈 목록이면 모두 통과.

    check-queries(보내기 전)와 calculate_status.py(보낸 뒤)가 같은 함수를 쓴다. 규칙: 원래 문자열이
    80자 이하, 정규화본이 원문(같은 정규화)을 공백 무시 30자 이상 그대로 담지 않음, 정규화본에
    개인정보 형식(전화번호, 이메일, 주민등록번호, 호칭 붙은 이름)이 없음.
    """
    body = squash(normalize_for_check(content))
    names = known_names(content)
    problems = []
    for index, q in enumerate(queries, start=1):
        q = str(q)
        reasons = []
        if len(q) > MAX_QUERY_CHARS:
            reasons.append(f"검색어가 {MAX_QUERY_CHARS}자를 넘는다")
        sq = squash(normalize_for_check(q))
        if any(sq[i:i + MAX_COPIED_CHARS] in body for i in range(0, len(sq) - MAX_COPIED_CHARS + 1)):
            reasons.append(f"원문을 {MAX_COPIED_CHARS}자 이상 그대로 담고 있다")
        kinds = pii_kinds_in_query(normalize_for_check(q), names)
        if kinds:
            reasons.append("개인정보 형식(" + ", ".join(KIND_LABELS[k] for k in kinds) + ")을 담고 있다")
        if reasons:
            problems.append({"index": index, "query": q, "reasons": reasons})
    return problems


QUERY_REDACTED = "[개인정보가 있는 검색어]"


def mask_query(query: str, names: tuple[str, ...] = ()) -> str:
    """기록용 검색어: 개인정보 구간을 통일 표기로 바꾸고, 그래도 정규화본에 개인정보가 남으면 통째로 가린다.

    출력 본문의 가림(mask_pii: 남은 토막 다시 찾기, 이름 치환 뒤 후보)은 쓰지 않는다. 한 번의 구간 가림(pii_spans)과 이름
    치환 직후의 글로 통째로 가릴지 정한다(main 9586380과 같은 결과). 다시 찾기로 부분만 가리면 통째로 가리던 검색어에서
    같은 검색어의 다른 자리에 있는 이름이나 번호가 드러난다(PR #62 검증 1회차의 1번). 검색어 표시는 #61의 6번에서 다룬다.
    """
    if not isinstance(query, str):
        return query
    masked = _apply(query, pii_spans(query))
    for name in names:
        masked = masked.replace(name, PLACEHOLDERS["kr_name"])
    return QUERY_REDACTED if pii_kinds_in_query(normalize_for_check(masked), names) else masked


# ------------------------------------------------------------ 출처 링크 ---

URL_MASK = "[가림]"


def display_url(url: str, names: tuple[str, ...] = ()) -> str:
    """보고서에 보일 출처 링크. 판정은 원래 URL로 하고, 표시용은 개인정보를 가린다.

    사용자 정보(user@)는 빼고, 경로·쿼리·프래그먼트 중 정규화본에 개인정보 형식이나 원문의 이름이
    있는 부분은 통째로 URL_MASK로 바꾼다. URL로 나눌 수 없으면 문자열 전체를 같은 규칙으로 본다.
    """
    if not isinstance(url, str):
        return url

    def clean(part: str) -> str:
        return URL_MASK if part and pii_kinds_in_query(normalize_for_check(part), names) else part

    try:
        parts = urlsplit(url)
        host = parts.netloc.rpartition("@")[2]
        if not parts.scheme or not host:
            return clean(url)
        return urlunsplit((parts.scheme, host, clean(parts.path), clean(parts.query), clean(parts.fragment)))
    except ValueError:
        return clean(url)
