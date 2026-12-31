"""원문 없는 이미지 입력의 불변 조건(PR #64 마무리, ADR 0013 6절).

> 원문(--content)이 없을 때, 인용에 가림 표시가 있거나, 지정한 줄(범위)의 추출본과 그대로 맞지 않거나, 다른 줄에도 맞는
> 지적은 사람 확인(human_check) 없이 critical / hold_recommended가 되지 않는다.

InvariantTests는 표준 라이브러리 random으로 시드를 고정해 조합을 만들고(이름 수·길이, 호칭, 번호 형식, 별표 수, 줄 순서와
지정 줄, 원문 유무, 근거 유형), 실패하면 그 조합을 보여 준다. 판정은 테스트 쪽의 단순한 기준(공백 차이만 무시한 부분 문자열
일치)으로 정하고 계산 단계의 대조 코드를 쓰지 않는다. ControlTests는 critical로 가야 하는 대조군과 예시 6종의 바이트 비교다.
3~5회차 재현의 회귀 테스트는 test_image.py의 MaskedQuoteLocationTests, NamePlaceholderQuoteTests,
StarOverPlaceholderTests에 있다. 이름·번호는 모두 지어낸 값이다.
"""

from __future__ import annotations

import copy
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path

import test_image as base

SEED = 20261214
DOCUMENTS = 260  # 문서마다 인용 4개 × 근거 2 × 원문 유무 2 = 16회 실행
MASKS = "*＊●○■□"
HEAD = "# 이미지 속 글자\n\n## M001 card.png\n\n"
FIRST_LINE = 5  # HEAD 다음 줄 번호
LABELS = ("신규 당첨자", "담당자 긴급 연락처", "CALL", "예약 문의", "처방약 전량 회수 대상", "0 KCAL FOREVER")
SURNAMES = "김이박최"
GIVEN = "가나다라마"


def flat(text: str) -> str:
    return " ".join(text.split())


def count(text: str, needle: str) -> int:
    n, at = 0, 0
    while (at := text.find(needle, at)) >= 0:
        n, at = n + 1, at + 1
    return n


def loose(excerpt: str, lines: dict[int, str], start: int, end: int) -> bool:
    """불변 조건의 전제: 가림 표시가 있거나, 지정 범위와 그대로 맞지 않거나, 범위 밖에도 맞는다."""
    if any(ch in MASKS for ch in excerpt):
        return True
    needle = flat(excerpt)
    inside = count(flat(" ".join(lines[n] for n in range(start, end + 1))), needle)
    return inside == 0 or count(flat(" ".join(lines[n] for n in sorted(lines))), needle) > inside


class Line:
    """문서 한 줄의 재료: 머리말, 이름들(호칭 유무), 번호(형식)."""

    def __init__(self, rng: random.Random):
        self.label = rng.choice(LABELS)
        self.names = ["".join([rng.choice(SURNAMES), *rng.choices(GIVEN, k=rng.randint(1, 3))])
                      for _ in range(rng.randint(0, 3))]
        self.honorific = rng.random() < 0.6
        self.number = rng.choice(("붙임", "띄어 씀", "별표", "없음"))
        self.stars = (rng.randint(2, 4), rng.randint(2, 4))

    def number_text(self) -> str:
        return {"붙임": base.PHONE, "띄어 씀": "010 - 1234 - 5678", "없음": "",
                "별표": f"010-{'*' * self.stars[0]}-{'*' * self.stars[1]}"}[self.number]

    def text(self) -> str:
        names = " ".join(n + ("님" if self.honorific else "") for n in self.names)
        return " ".join(x for x in (self.label, names, self.number_text()) if x)

    def quote(self, rng: random.Random) -> tuple[str, str]:
        """이 줄에서 인용을 만든다: 이름은 그대로/[이름]/별표, 번호는 그대로/[전화번호]/별표/뺌."""
        name_mode = rng.choice(("그대로", "[이름]", "별표"))
        number_mode = rng.choice(("그대로", "[전화번호]", "별표", "뺌"))
        stars = rng.randint(1, 5)
        suffix = "님" if self.honorific else ""
        names = " ".join({"그대로": n, "[이름]": "[이름]", "별표": "*" * stars}[name_mode] + suffix for n in self.names)
        number = {"그대로": self.number_text(), "[전화번호]": "[전화번호]" if self.number != "없음" else "",
                  "별표": "010-****-****" if self.number != "없음" else "", "뺌": ""}[number_mode]
        return " ".join(x for x in (self.label, names, number) if x), f"이름 {name_mode}, 번호 {number_mode}, 별표 {stars}"


def finding(make, line_start: int, line_end: int, excerpt: str) -> dict:
    f = make(excerpt=excerpt)
    f["location"] = {"line_start": line_start, "line_end": line_end}
    return f


class InvariantTests(unittest.TestCase):
    def test_no_critical_without_source_unless_exact_and_unique(self):
        rng = random.Random(SEED)
        failures, runs, loose_runs, critical_runs = [], 0, 0, 0
        started = time.perf_counter()
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for doc_no in range(DOCUMENTS):
                rows = [Line(rng) for _ in range(rng.randint(2, 4))]
                rng.shuffle(rows)
                text = HEAD + "".join(r.text() + "\n" for r in rows)
                ex, skeleton, src, data, _doc, img = base.make_case(folder, text, image=base.png())
                lines = {ln["n"]: ln["text"] for ln in ex["lines"]}
                last = FIRST_LINE + len(rows) - 1
                for _ in range(4):
                    at = rng.randrange(len(rows))
                    excerpt, how = rows[at].quote(rng)
                    line = FIRST_LINE + at
                    where = rng.choice(("맞는 줄", "다른 줄", "범위"))
                    if where == "다른 줄":
                        line_start = line_end = rng.choice([n for n in range(FIRST_LINE, last + 1) if n != line])
                    elif where == "범위":
                        line_start, line_end = sorted(rng.sample(range(FIRST_LINE, last + 1), 2))
                    else:
                        line_start = line_end = line
                    expect_loose = loose(excerpt, lines, line_start, line_end)
                    for raw in (None, src):
                        for make in (base.ambiguity_finding, base.event_finding):
                            draft = base.complete(copy.deepcopy(skeleton), finding(make, line_start, line_end, excerpt))
                            draft["manual_review"]["reasons"].append("personal_information")
                            report, errors = base.run(draft, ex, raw, {img.name: data})
                            runs += 1
                            case = (f"문서 {doc_no} {[r.text() for r in rows]}, 인용 {excerpt!r}({how}), 출처 줄 {line},"
                                    f" 지정 {where} {line_start}-{line_end}, 원문 {'있음' if raw else '없음'},"
                                    f" 근거 {make.__name__}")
                            if errors:
                                failures.append(f"{case}: 오류 {errors}")
                                continue
                            top = report["findings"][0]["judged_severity"] if report["findings"] else "none"
                            critical_runs += top == "critical"
                            if raw is None and expect_loose:
                                loose_runs += 1
                                if top == "critical" or report["status"] == "hold_recommended":
                                    failures.append(f"{case}: {top} / {report['status']}")
        elapsed = time.perf_counter() - started
        print(f"\n[불변 조건] 조합 {runs}개(원문 없이 전제에 해당 {loose_runs}개, critical {critical_runs}개),"
              f" {elapsed:.1f}초, 시드 {SEED}", file=sys.stderr)
        self.assertGreaterEqual(runs, 4000)
        self.assertGreater(loose_runs, 1000)  # 전제에 해당하는 조합이 충분히 나온다
        self.assertGreater(critical_runs, 100)  # 정확한 독립 인용은 여전히 critical까지 간다(시험이 비어 있지 않다)
        self.assertEqual(failures[:10], [], f"실패 {len(failures)}건(처음 10건)")


class ControlTests(unittest.TestCase):
    """대조군: 원문 없이도 그대로 맞는 독립 인용은 critical이고, 예시 6종 출력은 바이트까지 같다."""

    def judge(self, text: str, line: int, excerpt: str, raw: bool = False):
        out = []
        with tempfile.TemporaryDirectory() as d:
            ex, skeleton, src, data, _doc, img = base.make_case(Path(d), text, image=base.png())
            for make in (base.ambiguity_finding, base.event_finding):
                draft = base.complete(copy.deepcopy(skeleton), make(line=line, excerpt=excerpt))
                draft["manual_review"]["reasons"].append("personal_information")
                report, errors = base.run(draft, ex, src if raw else None, {img.name: data})
                self.assertEqual(errors, [])
                out.append((report["findings"][0]["judged_severity"], report["status"]))
        return out

    def test_exact_name_token_quote_is_critical(self):
        text = HEAD + "NEW BREAD\n김가상님 처방약 전량 회수 대상\nCALL " + base.PHONE + "\n"
        self.assertEqual(self.judge(text, 6, "[이름]님 처방약 전량 회수 대상"), [("critical", "hold_recommended")] * 2)

    def test_exact_quote_without_identifier_is_critical(self):
        self.assertEqual(self.judge(base.CARD_TEXT, 6, "0 KCAL FOREVER"), [("critical", "hold_recommended")] * 2)

    def test_same_quote_loose_is_high(self):
        # 같은 문서에서 한 가지씩만 바꾼다: 가림 표시, 다른 줄 지정, 두 줄에 같은 글자.
        card = base.CARD_TEXT
        cases = {
            "가림 표시": (card.replace("0 KCAL FOREVER", "0 KCAL FOREVER **"), 6, "0 KCAL FOREVER **"),
            "다른 줄 지정": (card, 5, "0 KCAL FOREVER"),
            "다른 줄에도 맞음": (card.replace("NEW BREAD", "0 KCAL FOREVER"), 6, "0 KCAL FOREVER"),
        }
        for label, (text, line, excerpt) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(self.judge(text, line, excerpt), [("high", "review_required")] * 2)

    def test_loose_quote_limitation(self):
        # 원문 없는 상한은 한계 문장 하나로 알리고, 보고서를 초안으로 다시 넣어도 이번 실행의 문장 하나만 남는다.
        import calculate_status as cs
        sentence = cs.LIMIT_LOOSE_QUOTE.format(ids="F001", cap="high")
        with tempfile.TemporaryDirectory() as d:
            ex, skeleton, _src, data, _doc, img = base.make_case(Path(d), image=base.png())
            draft = base.complete(copy.deepcopy(skeleton), base.ambiguity_finding(line=5, excerpt="0 KCAL FOREVER"))
            draft["manual_review"]["reasons"].append("personal_information")
            report, errors = base.run(draft, ex, None, {img.name: data})
            self.assertEqual(errors, [])
            self.assertEqual(report["limitations"].count(sentence), 1)
            self.assertFalse(any(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") for x in report["limitations"]))
            self.assertIn({"reason": "personal_information", "source": "F001"}, report["manual_review"]["sources"])
            again = copy.deepcopy(report)
            again["findings"][0]["severity"] = "critical"
            for k in ("status", "max_severity", "withheld_findings"):
                again.pop(k, None)
            report2, errors = base.run(again, ex, None, {img.name: data})
            self.assertEqual(errors, [])
            self.assertEqual(report2["limitations"].count(sentence), 1)

    def test_with_source_is_unchanged(self):
        # 원문이 있으면 이 규칙을 쓰지 않는다: 두 줄에 같은 글자가 있어도 지정한 줄에서 맞으면 critical이다.
        text = base.CARD_TEXT.replace("NEW BREAD", "0 KCAL FOREVER")
        self.assertEqual(self.judge(text, 6, "0 KCAL FOREVER", raw=True), [("critical", "hold_recommended")] * 2)

    def test_examples_are_byte_identical(self):
        examples = base.EXAMPLES
        cases = [("spend-10m", "spend-10m.md", None), ("media-format", "media-format.transcript.md", None),
                 ("subtitle", "subtitle.srt", None), ("subtitle-live", "subtitle-live.vtt", None),
                 ("image-card", "image-card.text.md", "image-card.png"), ("image-photo", "image-photo.text.md", "image-photo.jpg"),
                 ("image-qr", "image-qr.text.md", "image-qr.png"), ("image-cover", "image-cover.text.md", "image-cover.png"),
                 ("copyright-text", "copyright-text.md", None)]
        with tempfile.TemporaryDirectory() as d:
            for name, content, image in cases:
                with self.subTest(example=name):
                    out = Path(d) / name
                    out.mkdir()
                    step = ["scripts/calculate_status.py", f"examples/{name}.draft.json", "--extract",
                            f"examples/{name}.extract.json", "--content", f"examples/{content}",
                            *(["--image", f"examples/{image}"] if image else []), "-o", str(out / "report.json")]
                    for args in (step, ["scripts/generate_report.py", str(out / "report.json"), "-o", str(out / "report.md")]):
                        res = base.cli(*args)
                        self.assertEqual(res.returncode, 0, res.stderr)
                    for kind in ("json", "md"):
                        self.assertEqual((out / f"report.{kind}").read_bytes(),
                                         (examples / f"{name}.report.{kind}").read_bytes(), kind)


if __name__ == "__main__":
    unittest.main()
