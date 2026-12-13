"""출력 가림의 바닥: 맞닿은 식별자, 다시 찾기, 이름 치환 뒤의 후보, 가린 위치(이슈 #60, #61의 1~3번, ADR 0012).

- TextAdjacentTests(#60): 텍스트 입력도 가리고 남은 토막을 다시 찾아 맞닿은 식별자를 가리고, 가린 것과 같은 구간을 센다.
- SettleTests(#61-1): 다시 찾기(narak_text.settle)가 재귀 없이 끝나고, 결과가 PR #59의 재귀 구현과 같고, 하나씩 드러나는
  사슬(`"+82 10 1234 5678" * n`)의 뒷부분을 다시 훑지 않는다.
- NameReplacementTests(#61-2): 이름 치환까지 마친 최종 출력에 탐지를 다시 돌려도 후보가 없고, 추출본을 그대로 인용한 지적의
  대조가 통과한다.
- MaskedPositionTests(#61-3): 합성 입력에 넣은 식별자의 원래 위치와 실제로 가린 위치를 비교한다. 남는 조합은 알려진 한계로
  고정한다(tests/fixtures/masking-positions/expected.json).
- NoLessMaskingTests: main(PR #59 병합)의 가림 구간이 모두 남는다(무작위 입력).
- QueryMaskTests(PR #62 검증 1회차의 1번): 기록용 검색어의 가림(mask_query)은 main과 같다.
- PlaceholderLetterTests(같은 검증의 2번): 이름 치환이 가림이 넣은 통일 표기의 글자를 바꾸지 않는다.

입력은 모두 지어낸 값이다(번호는 010-1234-5678 꼴, 주소는 example.invalid).
"""

from __future__ import annotations

import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import narak_subtitle  # noqa: E402
import narak_text  # noqa: E402
from calculate_status import run  # noqa: E402
from extract_content import content_text, draft_skeleton, extract_bytes  # noqa: E402
from narak_subtitle import marked_spans, mask_marked, parse_subtitle  # noqa: E402
from narak_text import (  # noqa: E402
    _HEAD_PATTERNS,
    QUERY_REDACTED,
    _SURNAMES,
    CONTENT_PATTERNS,
    PLACEHOLDERS,
    Span,
    known_names,
    mask_pii,
    mask_query,
    normalize_for_check,
    pii_kinds_in_query,
    pii_spans,
    quote_spans,
    settle,
    settled_spans,
)
from generate_report import render  # noqa: E402
from search_support import check_queries  # noqa: E402
from test_status import base_draft  # noqa: E402

POSITIONS = ROOT / "tests" / "fixtures" / "masking-positions" / "expected.json"
LONG_EMAIL = "sample.long.subtitle@example.invalid"
PII = {"type": "content_property", "property": "personal_information"}


# ------------------------------------------------------------ 참조 구현 ---

def ref_settle(text: str, spans: list[Span], start: int = 0, end: int | None = None) -> list[Span]:
    """PR #59(main 9586380)의 narak_subtitle._settle 그대로(재귀). 새 구현과 결과를 비교한다."""
    end = len(text) if end is None else end
    out, pos = [], start
    for s in [*spans, None]:
        stop = end if s is None else s.start
        if stop > pos:
            new = [Span(pos + t.start, pos + t.end, t.kind) for t in pii_spans(text[pos:stop])]
            if new:
                out += ref_settle(text, new, pos, stop)
        if s is None:
            break
        out.append(s)
        pos = s.end
    return out


def ref_mask(text: str, spans: list[Span], names: tuple[str, ...] = ()) -> str:
    """main의 mask_pii(spans가 pii_spans일 때)와 narak_subtitle.mask_marked: 구간을 바꾸고 이름을 바꾼다."""
    out, pos = [], 0
    for s in spans:
        out += [text[pos:s.start], PLACEHOLDERS[s.kind]]
        pos = s.end
    out.append(text[pos:])
    masked = "".join(out)
    for name in names:
        masked = masked.replace(name, PLACEHOLDERS["kr_name"])
    return masked


def covered(text: str, spans: list[Span], names: tuple[str, ...], again: bool) -> tuple[str, set[int]]:
    """가린 글을 구간과 이름에서 다시 만들고, 가려진 원래 위치를 함께 돌려준다. 부르는 쪽이 실제 출력과 같은지 확인한다.

    again이면 지금의 가림(ADR 0012)이다: 이름은 원문 조각에서만 바꾸고(가림이 넣은 통일 표기의 글자는 그대로), 이름을 바꾼
    글에서 settled_spans로 다시 찾은 구간도 가린다. 아니면 main의 가림이다(이름을 통일 표기 안에서도 바꾼다).
    """
    pieces, pos = [], 0
    for s in spans:
        pieces += [(text[pos:s.start], pos), (PLACEHOLDERS[s.kind], (s.start, s.end))]
        pos = s.end
    pieces.append((text[pos:], pos))
    for name in names:
        nxt = []
        for piece, origin in pieces:
            if not isinstance(origin, int):
                nxt.append((piece if again else piece.replace(name, PLACEHOLDERS["kr_name"]), origin))
                continue
            for k, part in enumerate(piece.split(name)):
                if k:
                    nxt.append((PLACEHOLDERS["kr_name"], (origin, origin + len(name))))
                    origin += len(name)
                nxt.append((part, origin))
                origin += len(part)
        pieces = nxt
    extra = settled_spans("".join(p for p, _ in pieces)) if again else []
    if extra:
        split, offset = [], 0
        for piece, origin in pieces:
            if isinstance(origin, int):
                cur = 0
                for s in [s for s in extra if offset <= s.start and s.end <= offset + len(piece)]:
                    a, b = s.start - offset, s.end - offset
                    split += [(piece[cur:a], origin + cur), (PLACEHOLDERS[s.kind], (origin + a, origin + b))]
                    cur = b
                split.append((piece[cur:], origin + cur))
            else:
                split.append((piece, origin))
            offset += len(piece)
        pieces = split
    cov = set()
    for _, origin in pieces:
        if isinstance(origin, tuple):
            cov.update(range(*origin))
    return "".join(p for p, _ in pieces), cov


# ------------------------------------------------------------ 도우미 ---

def srt(body: str) -> str:
    return f"1\n00:00:01,000 --> 00:00:03,000\n{body}\n"


def vtt(body: str) -> str:
    return f"WEBVTT\n\n00:01.000 --> 00:03.000\n{body}\n"


def shown_texts(ex: dict) -> list[str]:
    """추출본의 사람용 글: 제목, 소제목, 줄, 지시 의심 줄, 자막이면 칸의 본문·화자·칸 이름."""
    texts = [ex["title"]["text"]] if ex.get("title") else []
    texts += [h["text"] for h in ex["headings"]] + [line["text"] for line in ex["lines"]]
    texts += [s["text"] for s in ex["injection_suspects"]]
    for c in ex.get("cues", []):
        texts += [c["text"], *c["speakers"], *([c["id"]] if c["id"] is not None else [])]
    return texts


def left_after_masking(ex: dict) -> list[tuple[str, str]]:
    """가린 글에 pii_spans를 다시 돌려 나온 (글, 후보). 통일 표기는 후보가 되지 않으므로 모두 통일 표기 밖이다."""
    return [(t, t[s.start:s.end]) for t in shown_texts(ex) for s in pii_spans(t)]


def pii_finding(fid: str, excerpt: str, location: dict, severity: str = "critical") -> dict:
    return {
        "id": fid, "excerpt": excerpt, "location": location, "category": "legal_ethical", "severity": severity,
        "confidence": "high", "basis": dict(PII), "interpretation": "[합성] 해석", "evidence": [],
        "counterargument": "[합성] 반론", "suggested_edit": "[합성] 수정", "edit_reason": "[합성] 이유",
    }


def judge(text: str, name: str, excerpt: str, line: int = 1) -> dict:
    """원문 text(이름 name)에 개인정보 critical 지적 하나(인용 excerpt)를 둔 초안을 계산한다. 자막은 1~3초 칸을 가리킨다."""
    raw = text.encode("utf-8")
    ex = extract_bytes(raw, name)
    draft = base_draft()
    draft["input"] = {"path": name, "line_count": ex["line_count"], "sha256": ex["sha256"]}
    if "format" in ex:
        draft["input"]["kind"] = "subtitle"
        loc = {"kind": "time_range", "start_ms": 1000, "end_ms": 3000}
    else:
        loc = {"line_start": line, "line_end": line}
    draft["findings"] = [pii_finding("F001", excerpt, loc)]
    draft["manual_review"]["reasons"] = ["personal_information"]
    report, errors = run(draft, ex, raw)
    assert errors == [], errors
    return report


def masked_line(text: str, name: str) -> str:
    """추출본에서 사람이 그대로 복사할 글: 텍스트는 첫 줄, 자막은 첫 칸의 본문."""
    ex = extract_bytes(text.encode("utf-8"), name)
    return ex["cues"][0]["text"] if "cues" in ex else ex["lines"][0]["text"]


# ------------------------------------------------------------ #60 ---

class TextAdjacentTests(unittest.TestCase):
    """#60: 띄어 쓴 전화번호 바로 뒤의 주소처럼, pii_spans가 겹친 후보를 버려 가린 뒤에 값이 남던 텍스트 입력."""

    ISSUE_TABLE = [
        # (원문, main 9586380의 결과, 지금 결과, 지금 후보 종류)
        (f"전화 010 1234 5678{LONG_EMAIL} 문의", f"전화 [전화번호]{LONG_EMAIL} 문의", "전화 [전화번호][이메일] 문의",
         ["kr_phone", "email"]),
        ("전화 010-1234-5678abc@example.invalid 문의", "전화 [이메일] 문의", "전화 [이메일] 문의", ["email"]),
        ("전화 010-1234-5678 abc@example.invalid 문의", "전화 [전화번호] [이메일] 문의", "전화 [전화번호] [이메일] 문의",
         ["kr_phone", "email"]),
        ("대표 +82 10 1234 5678+82 10 1234 5678", "대표 [전화번호]+82 10 1234 5678", "대표 [전화번호][전화번호]",
         ["kr_phone", "kr_phone"]),
    ]

    def test_issue_table(self):
        for text, before, after, kinds in self.ISSUE_TABLE:
            with self.subTest(text):
                self.assertEqual(ref_mask(text, pii_spans(text)), before)
                self.assertEqual(mask_pii(text), after)
                ex = extract_bytes(text.encode("utf-8"), "a.md")
                self.assertEqual(ex["lines"][0]["text"], after)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], kinds)
                self.assertEqual(draft_skeleton(ex, {"analyzed_at": None, "publish_at": None, "publish_at_assumed": True,
                                                     "timezone_assumed": False, "market": "KR", "platform": "blog",
                                                     "audience": None})["manual_review"]["reasons"],
                                 ["personal_information"])

    def test_masked_text_has_no_candidates_left(self):
        # 식별자 8종을 둘씩 이어 붙인 64줄(구분 없음, 공백), 이슈의 표, 두 텍스트 예시 원문.
        values = [v for _, v in IDENTIFIERS]
        lines = [a + sep + b for a, b in itertools.product(values, repeat=2) for sep in ("", " ")]
        lines += [t for t, _, _, _ in self.ISSUE_TABLE]
        texts = [("pairs.md", "\n".join(lines))]
        texts += [(p.name, p.read_text(encoding="utf-8")) for p in (SKILL_DIR / "examples" / "spend-10m.md",
                                                                   ROOT / "tests" / "fixtures" / "report-v0.6" / "pii.md")]
        for name, text in texts:
            with self.subTest(name):
                self.assertEqual(left_after_masking(extract_bytes(text.encode("utf-8"), name)), [])

    def test_quote_of_masked_line_holds(self):
        text = f"전화 010 1234 5678{LONG_EMAIL} 문의"
        for excerpt, shown in (("전화 [전화번호][이메일] 문의", "전화 [전화번호][이메일] 문의"),  # 지금 추출본 그대로
                               ("[이메일] 문의", "[이메일] 문의"),  # 주소 부분만
                               (f"전화 [전화번호]{LONG_EMAIL} 문의", "전화 [전화번호][이메일] 문의")):  # main의 추출본 그대로
            with self.subTest(excerpt):
                report = judge(text, "a.md", excerpt)
                self.assertEqual((report["withheld_findings"], report["status"]), ([], "hold_recommended"))
                self.assertEqual(report["findings"][0]["excerpt"], shown)
                self.assertNotIn("example.invalid", json.dumps(report, ensure_ascii=False))

    def test_quote_not_in_source_is_withheld(self):
        text = f"전화 010 1234 5678{LONG_EMAIL} 문의"
        for excerpt in ("전화 [전화번호][이메일] 문의함", "전화 [이메일][전화번호] 문의", "전화 [전화번호][전화번호] 문의"):
            with self.subTest(excerpt):
                report = judge(text, "a.md", excerpt)
                self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])
                self.assertNotEqual(report["status"], "hold_recommended")


# ------------------------------------------------------------ #61-1 ---

class _Counting:
    """정규식 대리: finditer에 넘긴 글자 수를 센다(다시 훑은 양을 시간 대신 센다)."""

    def __init__(self, pattern, counter):
        self.pattern, self.counter = pattern, counter

    def finditer(self, text, *args):
        self.counter[0] += len(text)
        return self.pattern.finditer(text, *args)

    def match(self, *args):
        return self.pattern.match(*args)


def random_lines(seed: int, n: int) -> list[tuple[str, list[int]]]:
    """(글, 서식 자리) 무작위 줄. 식별자, 이어 붙인 사슬, 금칙어 이름, 통일 표기 글자, 숫자·한글·기호를 섞는다."""
    rng = random.Random(seed)
    ids = [v for _, v in IDENTIFIERS] + ["0082-10-1234-5678", "02-123-4567", "9913321234567", "x.y-z@test.example.invalid",
                                         "김가상 씨", "이별씨", "박가 님", "남궁가상님", "고객님", "김별", "김봄씨", "최가상씨는"]
    fill = list("0123456789abcxyzAB.-_+@ 가나다김이박씨님은을의") + [" ", "‐", "１", "\U0001f600", "[", "]"]
    out = []
    for _ in range(n):
        parts = []
        for _ in range(rng.randint(1, 9)):
            r = rng.random()
            if r < 0.45:
                parts.append(rng.choice(ids))
            elif r < 0.55:
                parts.append(rng.choice(list(PLACEHOLDERS.values())))
            elif r < 0.62:
                parts.append(rng.choice(ids[:4]) * rng.randint(2, 4))
            else:
                parts.append("".join(rng.choice(fill) for _ in range(rng.randint(0, 4))))
            parts.append(rng.choice(["", "", "", " ", "　", ",", "<", "\t"]))
        text = "".join(parts)
        out.append((text, sorted(rng.sample(range(len(text) + 1), min(len(text) + 1, rng.randint(0, 4))))))
    return out


class SettleTests(unittest.TestCase):
    """#61-1: 다시 찾기의 재귀와 시간."""

    def test_head_patterns_only_drop_leading_lookbehind(self):
        # settle은 토막의 첫 자리를 뒤보기를 뺀 정규식으로 맞춘다. 정규식의 다른 자리에 뒤보기가 있으면 이 방법이 틀린다.
        for kind, pattern in CONTENT_PATTERNS.items():
            with self.subTest(kind):
                head = _HEAD_PATTERNS[kind].pattern
                self.assertNotIn("(?<", head)
                prefix = pattern.pattern[: len(pattern.pattern) - len(head)]
                self.assertTrue(pattern.pattern.endswith(head))
                self.assertIn(prefix, ("", "(?<![0-9])", "(?<![가-힣])"))

    def test_same_spans_as_recursive_reference(self):
        lines = random_lines(20261214, 3000)
        chains = [("+82 10 1234 5678" * n, []) for n in (1, 2, 3, 7)] + [
            ("010 1234 5678" + LONG_EMAIL + "+82 10 1234 5678" * 5 + "a@example.invalid" * 3, [13, 49]),
            ("김별씨" + "+82 10 1234 5678" * 4 + "고객님" * 3 + "+82 10 1234 5678" * 3, [3, 40])]
        for text, cuts in lines + chains:
            base = pii_spans(text)
            self.assertEqual(settle(text, base), ref_settle(text, base), text)
            with mock.patch.object(narak_subtitle, "settle", ref_settle):
                expected = marked_spans(text, cuts)
            self.assertEqual(marked_spans(text, cuts), expected, (text, cuts))

    def test_empty_and_bounded_settle_match_reference(self):
        # 함수 단위: 초기 구간이 빈 호출과 start·end를 준 호출(PR #62 검증 1회차의 4번). 첫 줄은 첫 이메일 후보 안에서
        # 시작해 그 밖에서 끝나는 후보를 꼬리의 첫 자리 뒤에서 다시 찾아야 하는 입력이다.
        text = "010 1234 5678@example.invalida@example.invalid"
        self.assertEqual(settle(text, []), [Span(0, 13, "kr_phone"), Span(14, 46, "email")])
        self.assertEqual(settle(text, []), ref_settle(text, []))
        rng = random.Random(1215)
        lines = [t for t, _ in random_lines(1215, 1500)] + [text, "+82 10 1234 5678" * 6, "김별씨" + LONG_EMAIL * 2]
        for line in lines:
            self.assertEqual(settle(line, []), ref_settle(line, []), line)
            for _ in range(3):
                a = rng.randint(0, len(line))
                b = rng.randint(a, len(line))
                self.assertEqual(settle(line, [], a, b), ref_settle(line, [], a, b), (line, a, b))

    def test_chain_finishes_without_rescanning_the_rest(self):
        for n in (1000, 5000):
            with self.subTest(n=n):
                text = "+82 10 1234 5678" * n
                counter = [0]
                patterns = {k: _Counting(p, counter) for k, p in CONTENT_PATTERNS.items()}
                with mock.patch.object(narak_text, "CONTENT_PATTERNS", patterns):
                    spans = settled_spans(text)
                    self.assertEqual(marked_spans(text, [16]), spans)
                self.assertEqual(spans, [Span(16 * i, 16 * (i + 1), "kr_phone") for i in range(n)])
                # 한 번 훑는 데 정규식 4개 × 글 길이. 처음 찾기, 첫 토막, 서식 자리의 두 조각(marked_spans)을 합쳐도
                # 글 길이의 몇 배다. 뒷부분을 매번 다시 훑으면 n × 글 길이에 가깝다.
                self.assertLess(counter[0], 20 * len(text))
                self.assertEqual(mask_pii(text), "[전화번호]" * n)

    def test_chain_subtitle_cli_exits_zero(self):
        # 이슈 #61 완료 기준: 국제형 번호 1,000개를 공백 없이 이은 한 줄(16,000자)의 SRT·VTT 추출이 종료 0이고 원값이 없다.
        body = "+82 10 1234 5678" * 1000
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("chain.srt", srt(body)), ("chain.vtt", vtt(body))):
                with self.subTest(name):
                    path = Path(d) / name
                    path.write_text(text, encoding="utf-8")
                    res = subprocess.run([sys.executable, str(SKILL_DIR / "scripts" / "extract_content.py"), str(path),
                                          "--publish-at", "2026-12-10T09:00:00+09:00"], capture_output=True, text=True,
                                         encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                    self.assertEqual((res.returncode, res.stderr), (0, ""))
                    ex = json.loads(res.stdout)
                    self.assertEqual(ex["cues"][0]["text"], "[전화번호]" * 1000)
                    self.assertEqual(len(ex["pii_candidates"]), 1000)
                    self.assertNotIn("1234", res.stdout)


# ------------------------------------------------------------ #61-2 ---

class NameReplacementTests(unittest.TestCase):
    """#61-2: 원문에서 찾은 이름을 나머지 자리에서 바꾼 뒤 생기는 이름 후보."""

    CASES = {
        # 닫는 대괄호 뒤의 성씨: 김봄
        "after bracket": ("김별씨 김별김봄씨", "[이름]씨 [이름]김봄씨", "[이름]씨 [이름][이름]씨"),
        # 띄어 쓴 호칭 뒤에 여는 대괄호: 김가상
        "before bracket": ("예약자 김가상 씨김별 그리고 김별님", "예약자 김가상 씨[이름] 그리고 [이름]님",
                           "예약자 [이름] 씨[이름] 그리고 [이름]님"),
    }

    def test_text_and_subtitle_cases(self):
        for label, (text, before, after) in self.CASES.items():
            names = known_names(text)
            with self.subTest(label):
                self.assertEqual(ref_mask(text, pii_spans(text), names), before)  # main의 텍스트·자막 가림
                self.assertEqual(mask_pii(text, names), after)
                self.assertEqual(mask_marked(text, marked_spans(text), names), after)
                for name, source in (("a.md", text), ("a.srt", srt(text)), ("a.vtt", vtt(text))):
                    ex = extract_bytes(source.encode("utf-8"), name)
                    self.assertEqual(masked_line(source, name), after, name)
                    self.assertEqual(left_after_masking(ex), [], name)

    def test_every_surname_after_replaced_name(self):
        # 성씨 목록의 모든 성씨 + 한 글자 + 씨가 바뀐 이름 바로 뒤에 올 때(앞뒤 글자를 바꿔 가며), 최종 출력에 후보가 없다.
        lines = [f"{lead}김별{s}봄{tail}" for s in _SURNAMES.split("|")
                 for lead, tail in (("", "씨"), (" ", " 님"), ("1", "씨는"), ("가", "님"))]
        text = "김별씨\n" + "\n".join(lines)
        names = known_names(text)
        self.assertEqual(names, ("김별",))
        before = sum(bool(pii_spans(ref_mask(t, pii_spans(t), names))) for t in lines)
        self.assertGreater(before, 0)  # main에서는 남는다
        for line in lines:
            self.assertEqual(pii_spans(mask_pii(line, names)), [], line)
        for name, source in (("a.md", text), ("a.vtt", "WEBVTT\n\n" + "\n\n".join(
                f"00:{i // 60:02d}:{i % 60:02d}.000 --> 00:{i // 60:02d}:{i % 60:02d}.500\n{t}"
                for i, t in enumerate(text.splitlines())))):
            with self.subTest(name):
                self.assertEqual(left_after_masking(extract_bytes(source.encode("utf-8"), name)), [])

    def test_quote_copied_from_extract_holds(self):
        # 새로 가린 이름([이름]씨)과 전화번호를 함께 그대로 인용한 지적은 그 구간이 있어 남는다(cue_quote_text, quote_spans).
        body = "예약 김별씨 확인 김별김봄씨 연락처 010-1234-5678 주세요"
        for name, text in (("a.md", body), ("a.srt", srt(body)), ("a.vtt", vtt(body))):
            shown = masked_line(text, name)
            self.assertEqual(shown, "예약 [이름]씨 확인 [이름][이름]씨 연락처 [전화번호] 주세요")
            for excerpt, kept in (("[이름]씨 연락처 [전화번호] 주세요", "[이름]씨 연락처 [전화번호] 주세요"),  # 지금 추출본
                                  ("김봄씨 연락처 [전화번호] 주세요", "[이름]씨 연락처 [전화번호] 주세요")):  # main의 추출본
                with self.subTest(name=name, excerpt=excerpt):
                    report = judge(text, name, excerpt)
                    self.assertEqual((report["withheld_findings"], report["status"]), ([], "hold_recommended"))
                    self.assertEqual(report["findings"][0]["excerpt"], kept)
                    self.assertNotIn("김봄", json.dumps(report, ensure_ascii=False))
            with self.subTest(name=name, excerpt="없는 인용"):
                report = judge(text, name, "[이름]씨 연락처 [전화번호] 줘요")
                self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])

    def test_known_quote_limits_unchanged(self):
        # 이 변경으로 풀리지 않은 두 경우(ADR 0011 한계): 지금 동작을 고정한다. 추출본 줄 전체를 그대로 인용하면 빠진다.
        cases = {
            "repeated name": "김가상 씨 예약 010-1234-5678 이름 김가상",  # 마지막 [이름]은 이름 치환으로 가린 자리
            "literal placeholder": "표기 [전화번호] 예약 010-1234-5678 주세요",  # 첫 [전화번호]는 원문의 글자
        }
        for label, body in cases.items():
            for name, text in (("a.md", body), ("a.srt", srt(body)), ("a.vtt", vtt(body))):
                with self.subTest(label=label, name=name):
                    report = judge(text, name, masked_line(text, name))
                    self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])
                    self.assertEqual(report["status"], "review_required")


# ------------------------------------------------------------ 검증 1회차 ---

def main_mask_query(query: str, names: tuple[str, ...]) -> str:
    """main 9586380의 mask_query: 한 번의 구간 가림(pii_spans)과 이름 치환 뒤에 개인정보가 남으면 통째로 가린다."""
    masked = ref_mask(query, pii_spans(query), names)
    return QUERY_REDACTED if pii_kinds_in_query(normalize_for_check(masked), names) else masked


class QueryMaskTests(unittest.TestCase):
    """기록용 검색어(check-queries의 problems[].query, 계산 JSON의 freshness.queries)는 main처럼 가린다.

    출력 본문처럼 다시 찾기로 일부만 가리면, main이 통째로 가리던 검색어에서 같은 검색어의 다른 자리에 있는 이름이나 번호가
    드러난다(PR #62 검증 1회차의 1번).
    """

    SOURCE = "김별씨 연락 010-1234-5678"
    QUERIES = ["김별김봄씨 김봄", "010 1234 5678a@example.invalid 010 1234 5678010 1234 5678",
               "010 1234 5678a@example.invalida@example.invalid"]

    def test_review_queries_are_redacted(self):
        names = known_names(self.SOURCE)
        self.assertEqual([mask_query(q, names) for q in self.QUERIES], [QUERY_REDACTED] * 3)
        self.assertEqual([p["query"] for p in check_queries(self.QUERIES, self.SOURCE)], [QUERY_REDACTED] * 3)
        with tempfile.TemporaryDirectory() as d:
            content = Path(d) / "z.md"
            content.write_text(self.SOURCE + "\n", encoding="utf-8")
            res = subprocess.run([sys.executable, str(SKILL_DIR / "scripts" / "search_support.py"), "check-queries",
                                  "--content", str(content), "--", *self.QUERIES], capture_output=True, text=True,
                                 encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(res.returncode, 1)
        self.assertEqual([p["query"] for p in json.loads(res.stdout)["problems"]], [QUERY_REDACTED] * 3)
        raw = (self.SOURCE + "\n").encode("utf-8")
        ex = extract_bytes(raw, "z.md")
        draft = base_draft()
        draft["input"] = {"path": "z.md", "line_count": ex["line_count"], "sha256": ex["sha256"]}
        draft["freshness"]["queries"] = ["동네 빵집 예약 안내", *self.QUERIES]
        report, errors = run(draft, ex, raw)
        self.assertEqual(errors, [])
        self.assertEqual(report["freshness"]["queries"], ["동네 빵집 예약 안내", *[QUERY_REDACTED] * 3])
        shown = json.dumps(report, ensure_ascii=False) + render(report)
        for raw_value in ("김봄", "1234", "example.invalid"):
            self.assertNotIn(raw_value, shown)

    def test_same_as_main_on_combined_queries(self):
        # 이름, 번호 여러 표기, 이메일, 일반어를 셋씩 순서 있게 고르고 구분 없이 또는 공백으로 이었다(14 × 14 × 14 × 2).
        source = "김별씨 연락 010-1234-5678 이메일씨 전화님"
        names = known_names(source)
        self.assertEqual(set(names), {"김별", "이메일", "전화"})
        tokens = ["김별", "김별씨", "김봄씨", "이메일씨", "전화", "010-1234-5678", "010 1234 5678", "01012345678",
                  "+82 10 1234 5678", "991332-1234567", "a@example.invalid", LONG_EMAIL, "동네 빵집", "예약"]
        queries = [sep.join(c) for c in itertools.product(tokens, repeat=3) for sep in ("", " ")]
        self.assertEqual(len(queries), 5488)
        diff = [q for q in queries if mask_query(q, names) != main_mask_query(q, names)]
        self.assertEqual(diff, [])


class PlaceholderLetterTests(unittest.TestCase):
    """이름 치환은 원문 조각에서만 한다: 가림이 넣은 통일 표기([이메일] 등)의 글자는 이름과 겹쳐도 바뀌지 않는다.

    PR #62 검증 1회차의 2번. 원문에 사용자가 직접 쓴 통일 표기의 글자는 원문 조각이라 이전처럼 바뀐다
    (NameReplacementTests.test_known_quote_limits_unchanged).
    """

    REPRO = {
        # 원문: (추출본, 보고서에 보이는 인용)
        "이메일씨 010 1234 5678a@example.invalid": ("[이름]씨 [전화번호][이메일]", "[이름]씨 [전화번호][[이름]]"),
        "이메님 010 1234 5678a@example.invalid": ("[이름]님 [전화번호][이메일]", "[이름]님 [전화번호][[이름]일]"),
    }

    def test_quote_of_extract_holds(self):
        # 추출본 줄을 그대로 인용한 critical 지적이 남는다(095eb83은 세 형식 모두, main은 SRT·VTT에서 빠졌다).
        # 보고서에 보이는 인용은 보고서의 모든 글을 다시 가리는 mask_tree(mask_pii)가 인용 글의 `[이메일]`을 글자로 보고
        # 이름을 바꾼 것이다. main의 텍스트 입력도 같은 인용이 같게 보인다. 이 변경 밖이라 지금 동작을 고정한다.
        for body, (shown, displayed) in self.REPRO.items():
            for name, text in (("a.md", body), ("a.srt", srt(body)), ("a.vtt", vtt(body))):
                with self.subTest(body=body, name=name):
                    self.assertEqual(masked_line(text, name), shown)
                    report = judge(text, name, shown)
                    self.assertEqual((report["withheld_findings"], report["status"]), ([], "hold_recommended"))
                    self.assertEqual(report["findings"][0]["excerpt"], displayed)
                    out = json.dumps(report, ensure_ascii=False) + render(report)
                    for raw_value in ("example.invalid", "1234", body.split(" ")[0]):
                        self.assertNotIn(raw_value, out)

    def test_names_sharing_placeholder_letters(self):
        # 이름이 통일 표기의 글자와 겹치는 경우. 마지막 자리는 호칭 없이 되풀이된 이름(이름 치환으로 가린다).
        values = "010-1234-5678 a@example.invalid 991332-1234567"
        masked_values = "[전화번호] [이메일] [주민등록번호]"
        for person in ("전화번호", "주민등록번호"):  # 이름 후보가 아니다(성씨 + 1~2글자가 아님): main과 같다
            text = f"{person}씨 {values} 김별님 다시 {person}"
            names = known_names(text)
            self.assertEqual(names, ("김별",))
            self.assertEqual(mask_pii(text, names), ref_mask(text, pii_spans(text), names))
        for person in ("이메일", "이메", "전화", "주민", "주민등", "이름"):
            text = f"{person}씨 {values} 김별님 다시 {person}"
            names = known_names(text)
            self.assertIn(person, names)
            with self.subTest(person):
                after = f"[이름]씨 {masked_values} [이름]님 다시 [이름]"
                self.assertEqual(mask_pii(text, names), after)
                self.assertEqual(mask_marked(text, marked_spans(text), names), after)
                self.assertNotEqual(ref_mask(text, pii_spans(text), names), after)  # main은 통일 표기 안도 바꾼다
                for name, source in (("a.md", text), ("a.srt", srt(text)), ("a.vtt", vtt(text))):
                    ex = extract_bytes(source.encode("utf-8"), name)
                    self.assertEqual(masked_line(source, name), after, name)
                    self.assertEqual(left_after_masking(ex), [], name)

    def test_placeholder_written_in_source_is_a_source_piece(self):
        # 원문의 `[이메일]`은 원문 조각이라 main처럼 그 안의 이름도 바꾼다. 가림이 넣은 [이메일]은 그대로다.
        text = "표기 [이메일] 이메일씨 a@example.invalid"
        names = known_names(text)
        self.assertEqual(mask_pii(text, names), "표기 [[이름]] [이름]씨 [이메일]")
        self.assertEqual(ref_mask(text, pii_spans(text), names), "표기 [[이름]] [이름]씨 [[이름]]")  # main

    def test_located_spans_match_output(self):
        # 이름 치환 뒤 새로 찾은 구간의 원문 위치(quote_spans)가 가린 출력과 맞는다: 그 구간을 처음부터 주고 가리면(이름은
        # 원문 조각에서만 바꾼다) 출력과 같고, 더 찾을 것이 없다.
        for text in ("김별씨 김별김봄씨", "예약자 김가상 씨김별 그리고 김별님", "이메일씨 이메일김봄씨 a@example.invalid",
                     "김별씨 " + "김별김봄씨 " * 50):
            names = known_names(text)
            spans = quote_spans(text, names)
            with self.subTest(text[:30]):
                self.assertEqual(narak_text.finish_mask(text, spans, names, locate=True), (mask_pii(text, names), []))


# ------------------------------------------------------------ #61-3 ---

# 4회차 검증 보고서의 식별자 8종: 전화번호 4종(하이픈, 공백, 연속 숫자, 국제형), 주민등록번호 꼴, 긴·짧은 이메일, 호칭 붙은 이름.
IDENTIFIERS = [("hy", "010-1234-5678"), ("sp", "010 1234 5678"), ("cont", "01012345678"), ("intl", "+82 10 1234 5678"),
               ("rrn", "991332-1234567"), ("elong", LONG_EMAIL), ("eshort", "a@example.invalid"), ("name", "김가상님")]
# 576줄(둘씩 64, 셋씩 512) 대신 둘씩 64줄과 셋씩 가운데 8번째마다 64줄을 쓴다.
COMBOS = [*itertools.product(range(8), repeat=2), *list(itertools.product(range(8), repeat=3))[::8]]
JOINS = {"sub": ("none", "space", "tag", "ref"), "text": ("none", "space", "tag")}


def build(combo: tuple[int, ...], join: str) -> tuple[str, str, list[tuple[int, int]], list[tuple[int, int]]]:
    """(원래 줄, 표시 글, 표시 글에서 각 값의 위치, 원래 줄에서 각 값의 위치). 이름의 호칭은 위치에서 뺀다."""
    raw, shown, in_shown, in_raw = "", "", [], []
    for k, i in enumerate(combo):
        kind, value = IDENTIFIERS[i]
        cut = 1 if kind == "name" else 0
        if k and join == "space":
            raw, shown = raw + " ", shown + " "
        lead, body, tail = "", value, ""
        if k and join == "tag":
            lead, tail = "<i>", "</i>"
        elif k and join == "ref":
            body = f"&#{ord(value[0])};{value[1:]}"
        in_shown.append((len(shown), len(shown) + len(value) - cut))
        in_raw.append((len(raw) + len(lead), len(raw) + len(lead) + len(body) - cut))
        raw, shown = raw + lead + body + tail, shown + value
    return raw, shown, in_shown, in_raw


def residuals(mode: str, join: str) -> dict[str, dict]:
    """조합 줄마다 {줄 이름: {"left": 다시 탐지한 후보 수, "kept": [(값 종류, 남은 글자)]}}. 실제 추출본과 위치를 함께 쓴다."""
    rows = [build(c, join) for c in COMBOS]
    if mode == "sub":
        source = "WEBVTT\n\n" + "\n\n".join(f"00:{i // 60:02d}:{i % 60:02d}.000 --> 00:{i // 60:02d}:{i % 60:02d}.500\n{r[0]}"
                                            for i, r in enumerate(rows))
        ex = extract_bytes(source.encode("utf-8"), "a.vtt")
        names = known_names(content_text(source.encode("utf-8"), "a.vtt"))
        cues = parse_subtitle(source.splitlines(), "vtt").cues
        texts = [c.body[0][1] for c in cues]
        spans = [marked_spans(c.body[0][1], c.marks[0].cuts) for c in cues]
        shown = [c["text"] for c in ex["cues"]]
    else:
        source = "\n".join(r[0] for r in rows)
        ex = extract_bytes(source.encode("utf-8"), "a.md")
        names = known_names(source)
        texts = [r[0] for r in rows]
        spans = [settled_spans(t) for t in texts]
        shown = [line["text"] for line in ex["lines"]]
    out = {}
    for combo, (raw, disp, in_shown, in_raw), text, sp, sh in zip(COMBOS, rows, texts, spans, shown):
        rebuilt, cov = covered(text, sp, names, again=True)
        assert rebuilt == sh, (rebuilt, sh)  # 위치 계산이 실제 출력과 같은 가림을 다시 만든다
        kept = []
        for i, (a, b) in zip(combo, in_shown if mode == "sub" else in_raw):
            left = "".join(text[p] for p in range(a, b) if p not in cov)
            if left:
                kept.append([IDENTIFIERS[i][0], left])
        out["+".join(IDENTIFIERS[i][0] for i in combo)] = {"left": len(pii_spans(sh)), "kept": kept}
    return out


def all_residuals() -> dict[str, dict]:
    return {f"{mode}:{join}": {k: v["kept"] for k, v in residuals(mode, join).items() if v["kept"]}
            for mode, joins in JOINS.items() for join in joins}


class MaskedPositionTests(unittest.TestCase):
    """#61-3: 식별자의 원래 위치와 실제로 가린 위치의 비교. 다시 탐지 0개와 별개로 값의 전부나 일부가 남는지 본다.

    남는 조합(expected.json)은 알려진 한계다(이슈 #61의 3번, 탐지 정규식과 번호 경계 규칙은 바꾸지 않았다).
    - 숫자로 바로 붙은 번호(`010 1234 5678010 1234 5678` 등): 앞 번호는 뒤 숫자, 뒤 번호는 앞 숫자 때문에 경계 규칙에 걸려 후보가 없다.
      그 뒤에 주소가 붙으면 주소의 이메일 후보가 번호 끝자리를 가져가 앞부분(`010 1234 `)만 남는다.
    - 이어 붙인 두 이메일: 앞 주소의 도메인이 뒤 주소의 아이디까지 가져가 뒤 주소의 `@example.invalid`(또는 `@`)가 남는다.
    """

    def test_no_candidates_left_after_masking(self):
        for mode, joins in JOINS.items():
            for join in joins:
                with self.subTest(mode=mode, join=join):
                    self.assertEqual({k: v["left"] for k, v in residuals(mode, join).items() if v["left"]}, {})

    def test_residuals_are_the_known_limits(self):
        actual = all_residuals()
        self.assertEqual(actual, json.loads(POSITIONS.read_text(encoding="utf-8")))
        numbers = {"hy", "sp", "cont", "intl", "rrn"}
        # 공백 한 칸과 텍스트의 태그(글자 그대로)는 남지 않는다.
        self.assertEqual({k for k, rows in actual.items() if rows}, {"sub:none", "text:none", "sub:tag", "sub:ref"})
        for key, rows in actual.items():
            for combo, kept in rows.items():
                for kind, left in kept:
                    with self.subTest(key=key, combo=combo, kind=kind):
                        if kind in numbers:  # 숫자로 붙은 번호: 통째로, 또는 끝 네 자리를 뺀 앞부분
                            self.assertEqual(key.split(":")[1], "none")
                            self.assertTrue(left == dict(IDENTIFIERS)[kind] or dict(IDENTIFIERS)[kind].startswith(left))
                        else:  # 이어 붙인 이메일: '@'부터의 뒷부분
                            self.assertIn(kind, ("elong", "eshort"))
                            self.assertTrue(left.startswith("@") and dict(IDENTIFIERS)[kind].endswith(left))

    def test_named_cases(self):
        # 과제에 적힌 두 경우는 남는다(알려진 한계). #60의 맞닿은 조합은 텍스트에서도 남지 않는다.
        self.assertEqual(mask_pii("010 1234 5678010 1234 5678"), "010 1234 5678010 1234 5678")
        self.assertEqual(masked_line(vtt("010 1234 5678010 1234 5678"), "a.vtt"), "010 1234 5678010 1234 5678")
        self.assertEqual(masked_line(vtt(f"{LONG_EMAIL}<i>{LONG_EMAIL}</i>"), "a.vtt"), "[이메일]@example.invalid")
        self.assertEqual(mask_pii(LONG_EMAIL + LONG_EMAIL), "[이메일]@example.invalid")
        self.assertEqual(mask_pii("a@example.invalida@example.invalid"), "[이메일]@example.invalid")
        text = residuals("text", "none")
        for combo in ("sp+elong", "sp+eshort", "intl+elong", "hy+intl", "sp+intl", "intl+intl", "rrn+intl", "cont+intl"):
            self.assertEqual(text[combo]["kept"], [], combo)


# ------------------------------------------------------------ 가림이 줄지 않음 ---

class NoLessMaskingTests(unittest.TestCase):
    """main의 가림 구간이 모두 남는다: main이 가리던 원래 글자는 지금도 가린다(무작위 입력, 4회차 보고서와 다른 시드)."""

    def test_main_masked_positions_still_masked(self):
        lines = random_lines(1214, 3000)
        names = known_names("\n".join(t for t, _ in lines))
        self.assertTrue(names)
        for text, cuts in lines:
            old_text, old_cov = covered(text, pii_spans(text), names, again=False)
            new_text, new_cov = covered(text, settled_spans(text), names, again=True)
            self.assertEqual((old_text, new_text), (ref_mask(text, pii_spans(text), names), mask_pii(text, names)))
            self.assertLessEqual(old_cov, new_cov, text)
            spans = marked_spans(text, cuts)
            with mock.patch.object(narak_subtitle, "settle", ref_settle):
                self.assertEqual(spans, marked_spans(text, cuts))
            old_text, old_cov = covered(text, spans, names, again=False)
            new_text, new_cov = covered(text, spans, names, again=True)
            self.assertEqual((old_text, new_text), (ref_mask(text, spans, names), mask_marked(text, spans, names)))
            self.assertLessEqual(old_cov, new_cov, text)
            # 서식 자리가 없는 줄(칸 이름, 본문이 아닌 줄)의 구간과 가림은 텍스트의 mask_pii와 같다(ADR 0011 표).
            self.assertEqual(marked_spans(text), settled_spans(text))
            self.assertEqual(mask_marked(text, marked_spans(text), names), mask_pii(text, names))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--regenerate-positions":
        POSITIONS.parent.mkdir(parents=True, exist_ok=True)
        POSITIONS.write_text(json.dumps(all_residuals(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                             newline="\n")
    else:
        unittest.main()
