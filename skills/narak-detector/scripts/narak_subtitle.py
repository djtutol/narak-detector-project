"""자막 파일(SRT, VTT)을 칸(cue) 단위로 읽는다(이슈 #45, ADR 0011). 표준 라이브러리만 쓴다.

extract_content.py가 추출본을 만들 때와 calculate_status.py가 원문을 다시 읽어 인용을 대조할 때 같은 함수를 쓴다.
형식은 파일 이름의 확장자(.srt, .vtt)로 정한다. 형식이 깨졌으면 SubtitleError를 내고, 그 메시지에는 줄 번호와
고정된 설명만 넣는다(자막 본문을 싣지 않는다).

받는 것과 다루는 방법:
- 줄은 str.splitlines()로 나눈다(텍스트 입력과 같은 줄 번호). BOM은 utf-8-sig 디코딩이 뗀다. CRLF와 CR도 줄바꿈이다.
- 칸 사이는 빈 줄(공백만 있는 줄 포함)이다. 빈 줄이 여러 개여도 된다.
- SRT: 번호 줄(숫자만, 생략 가능), 시간 줄 `HH:MM:SS,mmm --> HH:MM:SS,mmm`(시는 1~3자리, 쉼표), 본문 줄들.
- VTT: 첫 줄은 `WEBVTT`(뒤에 공백·탭과 글이 와도 된다)이고 첫 빈 줄까지가 머리말이다. `NOTE`, `STYLE`, `REGION` 블록은
  칸이 아니어서 건너뛴다. 칸은 칸 이름 줄(생략 가능), 시간 줄 `[HH:]MM:SS.mmm --> [HH:]MM:SS.mmm`(시는 2~3자리,
  마침표)과 칸 설정, 본문 줄들이다.
- 시간 줄 뒤의 글(VTT의 칸 설정, SRT의 좌표)은 칸 설정으로 보고 본문에 넣지 않는다.
- 본문 줄의 태그(`<i>`, `<b>`, `<c.class>`, `<v 화자>`, `<00:00:01.000>` 등 `<...>`)는 지우고 안의 글자는 남긴다.
  `<v 화자>`의 화자 이름은 본문이 아니라 칸의 화자(speakers)로 따로 둔다. SRT의 `{\\an8}` 같은 서식 지시도 지운다.
  VTT는 문자 참조(`&amp;`, `&lt;` 등)를 글자로 바꾼다(SRT에는 문자 참조 규칙이 없어 그대로 둔다). 값이 유니코드 범위
  (U+10FFFF)를 넘는 숫자 참조는 그 줄의 형식 오류다(ADR 0011).
- 깨진 파일: 시간 줄 형식이 틀림, 분·초가 60 이상, 끝 시각이 시작 시각보다 늦지 않음, 번호 줄 다음에 시간 줄이 없음,
  빈 줄 없이 다음 시간 줄이 이어짐, VTT의 첫 줄이 WEBVTT가 아님, 머리말(첫 줄 포함)·NOTE·STYLE·REGION에 `-->`가 있음,
  시간 줄이 없는 블록, 범위를 넘는 숫자 문자 참조, 칸이 하나도 없음.
- 시간이 겹치거나 파일 순서와 시간 순서가 다른 칸은 받는다(그대로 둔다). 인용 대조는 시간 순서로 잇는다(ADR 0011).
"""

from __future__ import annotations

import html
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import PureWindowsPath

from narak_cli import CliError
from narak_text import PLACEHOLDERS, Span, pii_spans

SUBTITLE_FORMATS = {".srt": "srt", ".vtt": "vtt"}
FORMAT_LABELS = {"srt": "SRT", "vtt": "VTT"}

_SRT_TIME = r"(\d{1,3}):(\d{2}):(\d{2}),(\d{3})"
_VTT_TIME = r"(?:(\d{2,3}):)?(\d{2}):(\d{2})\.(\d{3})"
_TIMING = {
    fmt: re.compile(rf"^{t}[ \t]+-->[ \t]+{t}(?:[ \t]+(.*))?$")
    for fmt, t in (("srt", _SRT_TIME), ("vtt", _VTT_TIME))
}
_TIMING_HINT = {"srt": "HH:MM:SS,mmm --> HH:MM:SS,mmm", "vtt": "[HH:]MM:SS.mmm --> [HH:]MM:SS.mmm"}
_VTT_HEADER = re.compile(r"^WEBVTT(?:[ \t].*)?$")
_VTT_NOTE = re.compile(r"^NOTE(?:[ \t].*)?$")
_VTT_STYLE_REGION = re.compile(r"^(?:STYLE|REGION)(?:[ \t].*)?$")
_TAG = re.compile(r"<[^<>\n]*>")
_VOICE = re.compile(r"^<v(?:\.[^ \t<>]*)?[ \t]+([^<>]*)>$")
_SRT_OVERRIDE = re.compile(r"\{\\[^{}\n]*\}")
# html.unescape가 찾는 문자 참조와 같은 모양(숫자 참조는 직접 범위를 확인한 뒤 바꾼다).
_CHARREF = re.compile(r"&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\t\n\f <&#;]{1,32};?)")
_MAX_CODEPOINT = 0x10FFFF


class SubtitleError(CliError, ValueError):
    """형식이 깨진 자막 파일(extract_content.py는 종료 코드 2, calculate_status.py는 초안 검증 실패 1)."""


@dataclass(frozen=True)
class LineMarks:
    """본문 줄 하나의 표시 글에서 서식(태그, SRT 서식 지시, VTT 문자 참조)이 있던 자리(ADR 0011 3절).

    cuts: 본문(text)에서 서식이 있던 위치(0~len). voice_cuts: 화자 이름마다 같은 것(문자 참조만).
    hidden: 지운 서식 안의 글(태그 속성 등, 화자 이름은 뺀다). 화면에 보이지 않는 글이다.
    """
    cuts: tuple[int, ...] = ()
    voice_cuts: tuple[tuple[int, ...], ...] = ()
    hidden: tuple[str, ...] = ()


@dataclass
class Cue:
    n: int  # 파일 안의 순서(1부터)
    start_ms: int
    end_ms: int
    timing_line: int
    cue_id: str | None = None  # VTT 칸 이름(SRT는 None)
    settings: str = ""  # 시간 줄 뒤의 글(칸 설정)
    # 본문 줄: (원문 줄 번호, 태그를 뺀 본문, 그 줄의 화자 이름들)
    body: list[tuple[int, str, list[str]]] = field(default_factory=list)
    marks: list[LineMarks] = field(default_factory=list)  # body와 같은 순서

    @property
    def text(self) -> str:
        return "\n".join(b for _, b, _ in self.body)

    @property
    def speakers(self) -> list[str]:
        return list(dict.fromkeys(v for _, _, vs in self.body for v in vs))


@dataclass
class Subtitle:
    fmt: str
    cues: list[Cue]
    index_lines: set[int]  # SRT 번호 줄(본문 아님)
    timing_lines: dict[int, str]  # 시간 줄 번호 -> 칸 설정(본문 아님)


def subtitle_format(path: str) -> str | None:
    """경로의 확장자로 자막 형식("srt", "vtt")을 정한다. 자막이 아니면 None.

    PureWindowsPath는 /와 \\를 모두 경로 구분자로 보므로, 초안의 input.path가 어느 운영체제에서 적혔든 같은 답을 낸다.
    """
    return SUBTITLE_FORMATS.get(PureWindowsPath(str(path)).suffix.lower())


def _fail(fmt: str, line: int | None, reason: str) -> SubtitleError:
    where = f"{line}번째 줄: " if line else ""
    return SubtitleError(f"자막({FORMAT_LABELS[fmt]}) 형식이 아니다: {where}{reason}")


def _ms(fmt: str, line: int, h: str | None, m: str, s: str, f: str) -> int:
    if int(m) >= 60 or int(s) >= 60:
        raise _fail(fmt, line, "분과 초는 00~59다")
    return ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(f)


def _timing(fmt: str, line_no: int, line: str) -> tuple[int, int, str] | None:
    """시간 줄이면 (시작, 끝, 칸 설정), 아니면 None. 시간 줄 모양인데 값이 틀리면 SubtitleError."""
    m = _TIMING[fmt].match(line.strip())
    if not m:
        return None
    g = m.groups()
    start, end = _ms(fmt, line_no, *g[0:4]), _ms(fmt, line_no, *g[4:8])
    if end <= start:
        raise _fail(fmt, line_no, "끝 시각이 시작 시각보다 늦어야 한다")
    return start, end, (g[8] or "").strip()


def _unescape(fmt: str, line_no: int, text: str) -> str:
    """VTT 문자 참조를 글자로 바꾼다. 이름 참조와 범위 안의 숫자 참조는 html.unescape와 같은 결과다.

    값이 U+10FFFF를 넘는 숫자 참조(자릿수가 아주 긴 것 포함)는 Python 판마다 결과가 달라(U+FFFD 또는 ValueError)
    그 줄의 형식 오류로 정한다(ADR 0011).
    """

    def one(m: re.Match) -> str:
        ref = m.group(1)
        if not ref.startswith("#"):
            return html.unescape(m.group(0))
        hexa = ref[1:2] in ("x", "X")
        digits = ref[2:] if hexa else ref[1:]
        digits = digits.rstrip(";").lstrip("0") or "0"
        if len(digits) > (6 if hexa else 7) or int(digits, 16 if hexa else 10) > _MAX_CODEPOINT:
            raise _fail(fmt, line_no, "숫자 문자 참조의 값이 유니코드 범위(U+10FFFF)를 넘는다")
        return html.unescape(f"&#{int(digits, 16 if hexa else 10)};")

    return _CHARREF.sub(one, text)


def _sub_tracking(pattern: re.Pattern, repl, text: str, cuts: set[int]) -> tuple[str, set[int]]:
    """pattern.sub(repl, text)와 같은 글과, 바꾼 자리의 양 끝을 더한 서식 위치.

    이전 단계의 위치는 새 글의 위치로 옮긴다. 바뀐 구간 안쪽의 위치는 그 구간의 양 끝이 대신한다.
    """
    out, new_cuts, pos, delta = [], set(), 0, 0
    old = sorted(cuts)
    k = 0
    for m in pattern.finditer(text):
        r = repl(m)
        while k < len(old) and old[k] < m.start():
            new_cuts.add(old[k] + delta)
            k += 1
        while k < len(old) and old[k] <= m.end():
            k += 1  # 바뀐 구간 안(양 끝 포함)은 아래 두 위치가 대신한다
        out.append(text[pos:m.start()])
        start = m.start() + delta
        new_cuts.update((start, start + len(r)))
        out.append(r)
        delta += len(r) - (m.end() - m.start())
        pos = m.end()
    new_cuts.update(p + delta for p in old[k:])
    out.append(text[pos:])
    return "".join(out), new_cuts


def _strip_tracking(text: str, cuts: set[int]) -> tuple[str, tuple[int, ...]]:
    stripped = text.strip()
    lead = len(text) - len(text.lstrip())
    return stripped, tuple(sorted({min(max(p - lead, 0), len(stripped)) for p in cuts}))


def _body_line(fmt: str, line: str, line_no: int = 0) -> tuple[str, list[str], LineMarks]:
    """본문 줄 하나에서 (태그를 뺀 본문, 화자 이름들, 서식이 있던 자리).

    본문과 화자 이름의 글자는 이전과 같다(태그 삭제 → SRT 서식 지시 삭제 또는 VTT 문자 참조 → 앞뒤 공백 제거).
    """
    voices, hidden = [], []

    def drop(m: re.Match) -> str:
        voice = _VOICE.match(m.group(0))
        if voice and voice.group(1).strip():
            voices.append(voice.group(1).strip())
            hidden.append(m.group(0)[:voice.start(1)] + " " + m.group(0)[voice.end(1):])
        else:
            hidden.append(m.group(0))
        return ""

    text, cuts = _sub_tracking(_TAG, drop, line, set())
    voice_cuts = [set() for _ in voices]
    if fmt == "srt":
        text, cuts = _sub_tracking(_SRT_OVERRIDE, lambda m: hidden.append(m.group(0)) or "", text, cuts)
    else:
        def one(m: re.Match) -> str:  # 참조 하나씩 _unescape(범위 검사 포함)로 바꾼다. 결과는 한 번에 바꾼 것과 같다
            return _unescape(fmt, line_no, m.group(0))

        text, cuts = _sub_tracking(_CHARREF, one, text, cuts)
        pairs = [_sub_tracking(_CHARREF, one, v, set()) for v in voices]
        voices, voice_cuts = [v for v, _ in pairs], [c for _, c in pairs]
    text, cuts = _strip_tracking(text, cuts)
    marks = LineMarks(cuts, tuple(tuple(sorted(c)) for c in voice_cuts), tuple(hidden))
    return text, voices, marks


# 서식 경계에 닿는 후보를 찾을 조각의 최대 길이. 전화번호(+82와 구분자 포함 약 20자), 주민등록번호(14자),
# 호칭 붙은 이름(4자와 호칭 확인 3자)보다 길다. 이보다 긴 후보(긴 이메일 등)는 (가)와 (다)로 찾는다(marked_spans).
_WINDOW = 32
_LOOKAHEAD = 3  # 정규식이 후보 뒤에서 확인하는 최대 글자 수(이름의 " 씨" 다음 한 글자)


def marked_spans(text: str, cuts=()) -> list[Span]:
    """표시 글의 개인정보 후보 구간(겹치지 않음, 앞에서부터).

    서식이 있던 자리는 식별자의 경계일 수도 있다고 본다(태그를 지우면 `1<i>010-…</i>`가 `1010-…`이 된다).
    (가) 표시 글 전체에서 찾은 구간, (나) 서식 자리에서 시작하거나 끝나는 조각(길이 _WINDOW 이하)에서 찾은 구간 중
    그 자리에서 시작하거나 끝나는 것을 모은다. 조각의 다른 쪽 끝이 서식 자리나 글의 끝이 아니면, 정규식이 그 끝 너머를
    보지 못한 후보는 버린다. 겹치는 구간은 하나로 합친다(종류는 가장 긴 후보의 것).
    (다) 합친 구간 밖에 남은 토막마다 pii_spans를 다시 돌려 새 구간이 없을 때까지 더한다(_settle). 그래서 이 구간으로
    가린 글에 pii_spans를 다시 돌려도 통일 표기 밖에서 새 후보가 나오지 않는다. pii_spans는 겹치는 후보 가운데 먼저
    시작한 것만 남기므로(`010 1234 5678sample…@…`의 이메일은 앞 `5678`부터 맞아 전화번호와 겹친다), (가)만으로는
    버려진 후보가 가린 뒤에 그대로 남을 수 있다.
    서식이 없으면 (가)와 (다)만 한다. 경계 하나에서 보는 조각은 앞뒤 _WINDOW칸 안의 경계와 창 끝까지라 양쪽 _WINDOW개씩
    많아야 2 × _WINDOW개이고, 그 경계들은 정렬한 위치에서 이진 탐색으로 고른다.
    """
    found = pii_spans(text)
    n = len(text)
    inner = sorted({c for c in cuts if 0 < c < n})
    if not inner:
        return _settle(text, found)
    edges = [0, *inner, n]
    edge_set = set(edges)
    for c in inner:
        right = edges[bisect_right(edges, c):bisect_right(edges, c + _WINDOW)]
        for e in {*right, min(n, c + _WINDOW)}:
            piece, real = text[c:e], e in edge_set
            found += [Span(c + s.start, c + s.end, s.kind) for s in pii_spans(piece)
                      if s.start == 0 and (real or s.end + _LOOKAHEAD <= len(piece))]
        left = edges[bisect_left(edges, c - _WINDOW):bisect_left(edges, c)]
        for b in {*left, max(0, c - _WINDOW)}:
            piece, real = text[b:c], b in edge_set
            found += [Span(b + s.start, b + s.end, s.kind) for s in pii_spans(piece)
                      if s.end == len(piece) and (real or s.start >= 1)]
    groups: list[list] = []
    for s in sorted(set(found), key=lambda s: (s.start, -(s.end - s.start))):
        if groups and s.start < groups[-1][1]:
            groups[-1][1] = max(groups[-1][1], s.end)
            groups[-1][2].append(s)
        else:
            groups.append([s.start, s.end, [s]])
    merged = [Span(a, b, max(ss, key=lambda s: (s.end - s.start, -s.start)).kind) for a, b, ss in groups]
    return _settle(text, merged)


def _settle(text: str, spans: list[Span], start: int = 0, end: int | None = None) -> list[Span]:
    """spans(겹치지 않음, 앞에서부터, [start, end) 안)에 그 밖에 남은 토막마다 pii_spans로 찾은 구간을 더한다.

    새로 찾은 구간 사이의 토막도 다시 본다. 토막의 양 끝은 가린 뒤의 통일 표기 자리라, 토막만 떼어 찾은 결과가
    가린 글에서 찾은 결과와 같다(통일 표기의 글자 `[`, `]`, 한글은 전화번호·이메일·주민등록번호 꼴에 들지 않는다).
    """
    end = len(text) if end is None else end
    out, pos = [], start
    for s in [*spans, None]:
        stop = end if s is None else s.start
        if stop > pos:
            new = [Span(pos + t.start, pos + t.end, t.kind) for t in pii_spans(text[pos:stop])]
            if new:
                out += _settle(text, new, pos, stop)
        if s is None:
            break
        out.append(s)
        pos = s.end
    return out


def mask_marked(text: str, spans: list[Span], names: tuple[str, ...] = ()) -> str:
    """narak_text.mask_pii와 같은 가림을 주어진 구간(marked_spans)으로 한다."""
    out, pos = [], 0
    for s in spans:
        out += [text[pos:s.start], PLACEHOLDERS[s.kind]]
        pos = s.end
    out.append(text[pos:])
    masked = "".join(out)
    for name in names:
        masked = masked.replace(name, PLACEHOLDERS["kr_name"])
    return masked


def cue_quote_text(cues: list["Cue"]) -> tuple[str, list[Span]]:
    """칸들의 본문을 줄바꿈으로 이은 글과 그 글의 개인정보 후보 구간(줄마다 marked_spans). 인용 대조에 쓴다."""
    parts, spans, offset = [], [], 0
    for c in cues:
        for (_, text, _), m in zip(c.body, c.marks):
            spans += [Span(offset + s.start, offset + s.end, s.kind) for s in marked_spans(text, m.cuts)]
            parts.append(text)
            offset += len(text) + 1
    return "\n".join(parts), spans


def _blocks(lines: list[str], first: int = 0) -> list[list[tuple[int, str]]]:
    """빈 줄로 나눈 블록들. 각 블록은 (줄 번호(1부터), 줄) 목록이다."""
    blocks, current = [], []
    for i in range(first, len(lines)):
        if lines[i].strip():
            current.append((i + 1, lines[i]))
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def parse_subtitle(lines: list[str], fmt: str) -> Subtitle:
    """자막 파일의 줄 목록(splitlines 결과)을 읽는다. 깨졌으면 SubtitleError."""
    timing_re = _TIMING[fmt]
    cues, index_lines, timing_lines = [], set(), {}
    start = 0
    if fmt == "vtt":
        if not lines or not _VTT_HEADER.match(lines[0].rstrip()):
            raise _fail(fmt, 1, "첫 줄이 WEBVTT로 시작하지 않는다")
        start = next((i for i, ln in enumerate(lines) if not ln.strip()), len(lines))
        if "-->" in lines[0]:
            raise _fail(fmt, 1, "WEBVTT 줄에 -->가 있다(WEBVTT 뒤에는 공백·탭과 설명 글만 온다)")
        for i in range(1, start):
            if "-->" in lines[i]:
                raise _fail(fmt, i + 1, "머리말 안에 -->가 있다(머리말 뒤에 빈 줄이 없다)")

    for block in _blocks(lines, start):
        first_no, first = block[0]
        if fmt == "vtt" and _VTT_NOTE.match(first.rstrip()):
            bad = next((no for no, ln in block if "-->" in ln), None)
            if bad:
                raise _fail(fmt, bad, "NOTE 블록 안에 -->가 있다(NOTE 뒤에 빈 줄이 없다)")
            continue
        timed = [k for k, (no, ln) in enumerate(block[:2]) if timing_re.match(ln.strip()) or "-->" in ln]
        if fmt == "vtt" and _VTT_STYLE_REGION.match(first.rstrip()) and not timed:
            bad = next((no for no, ln in block if "-->" in ln), None)
            if bad:
                kind = first.split()[0]
                raise _fail(fmt, bad, f"{kind} 블록 안에 -->가 있다({kind} 뒤에 빈 줄이 없다)")
            continue
        if not timed:
            reason = "번호 줄 다음에 시간 줄이 없다" if fmt == "srt" and first.strip().isdigit() else "시간 줄이 없는 블록이다"
            raise _fail(fmt, first_no, reason + f"({_TIMING_HINT[fmt]})")
        k = timed[0]
        no, ln = block[k]
        parsed = _timing(fmt, no, ln)
        if parsed is None:
            raise _fail(fmt, no, f"시간 줄 형식이 아니다({_TIMING_HINT[fmt]})")
        cue_id = None
        if k == 1:
            if fmt == "srt":
                if not first.strip().isdigit():
                    raise _fail(fmt, first_no, "번호 줄은 숫자만 쓴다")
                index_lines.add(first_no)
            else:
                cue_id = first.strip()
        cue = Cue(n=len(cues) + 1, start_ms=parsed[0], end_ms=parsed[1], timing_line=no, cue_id=cue_id,
                  settings=parsed[2])
        timing_lines[no] = parsed[2]
        for body_no, body in block[k + 1:]:
            if timing_re.match(body.strip()):
                raise _fail(fmt, body_no, "빈 줄 없이 다음 칸의 시간 줄이 이어진다")
            text, voices, marks = _body_line(fmt, body, body_no)
            cue.body.append((body_no, text, voices))
            cue.marks.append(marks)
        cues.append(cue)
    if not cues:
        raise _fail(fmt, None, "자막 칸이 하나도 없다")
    return Subtitle(fmt, cues, index_lines, timing_lines)


def cues_in_range(cues: list[Cue], start_ms: int, end_ms: int) -> list[Cue]:
    """시간 구간 안에 시작과 끝이 모두 드는 칸들을 시간 순서(시작, 끝, 파일 순서)로."""
    inside = [c for c in cues if start_ms <= c.start_ms and c.end_ms <= end_ms]
    return sorted(inside, key=lambda c: (c.start_ms, c.end_ms, c.n))
