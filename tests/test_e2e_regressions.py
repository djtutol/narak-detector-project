"""실제 호스트 E2E(2026-12-09)와 PR #5 Codex 검증에서 드러난 빈틈의 회귀 테스트(ADR 0004).

1. 원문 자체의 문제(content_property): 인용 대조 강화, 코드로 입증할 수 없는 속성의 hold 상한.
2. 추출본 무결성: 원문을 다시 읽어 extract.json과 대조.
3. 개인정보 재노출 차단: 보고서·중간 출력·표준 출력/오류에 원문 식별자가 없어야 한다.
4. 검색어 검사 정규화: 변형 표기도 사전·사후 검사가 같게 잡는다.
5. finding 단위 격리: 근거 없는 finding 하나가 보고서 전체를 막지 않는다.
6. PR #5 최종 검증의 병합 차단 6건(MergeBlockerTests): 이름 휴리스틱은 가림 전용, 통일 표기 인용,
   번호 경계, 출처 링크 표시용 가림, critical 사유 출처, 보류된 시점 제안·판정 심각도 표시.

원문은 평가 사례 R08·R06·S04(가상)다. 출처 URL은 실행 산출물의 날짜 모양만 옮기고 example.com으로 바꿨다.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from calculate_status import (  # noqa: E402
    LIMIT_SOURCE_UNVERIFIED,
    LIMIT_SUGGESTION_WITHHELD,
    QUERY_UNVERIFIED,
    WARN_UNDATED,
    run,
)
from extract_content import extract_bytes  # noqa: E402
from generate_report import render  # noqa: E402
from narak_text import (  # noqa: E402
    MIN_QUOTE_CHARS,
    QUERY_REDACTED,
    known_names,
    match_quote,
    normalize_for_check,
    query_problems,
    squash,
)
from search_support import check_queries  # noqa: E402
from test_status import base_draft, event_finding, finding, rejection, source, with_findings  # noqa: E402

EXAMPLE_EXTRACT = SKILL_DIR / "examples" / "spend-10m.extract.json"
EXAMPLE_CONTENT = SKILL_DIR / "examples" / "spend-10m.md"
LEAKS = ("010-1234-5678", "01012345678", "김가상")


def case_content(case_id: str) -> str:
    for line in (ROOT / "tests" / "risky_cases.jsonl").read_text(encoding="utf-8").splitlines() + \
            (ROOT / "tests" / "safe_cases.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        if case["id"] == case_id:
            return case
    raise KeyError(case_id)


R08 = case_content("R08")["content"]  # 이벤트 당첨자 김가상님(010-1234-5678) 축하드려요! 연락 주세요
R06 = case_content("R06")["content"]  # 연구에 따르면 이 차를 마시면 암 발생률이 90% 줄어듭니다.
S04 = case_content("S04")["content"]  # 김치찌개 레시피


class Source:
    """원문 하나: 바이트, 추출본, 그 원문을 가리키는 초안."""

    def __init__(self, text: str):
        self.raw = (text + "\n").encode("utf-8")
        self.extracted = extract_bytes(self.raw, "content/post.md")

    def draft(self, *findings: dict, reasons=()) -> dict:
        draft = with_findings(*findings)
        draft["input"] = {"path": "content/post.md", "line_count": self.extracted["line_count"],
                          "sha256": self.extracted["sha256"]}
        draft["manual_review"]["reasons"] = list(reasons)
        return draft

    def run(self, draft, raw="same"):
        return run(draft, self.extracted, self.raw if raw == "same" else raw)


def content_finding(excerpt: str, *, prop: str, category: str, severity: str = "critical", line: int = 1,
                    fid: str = "F001") -> dict:
    f = finding(fid, severity)
    f.update(excerpt=excerpt, category=category, evidence=[])
    f["location"] = {"line_start": line, "line_end": line}
    f["basis"] = {"type": "content_property", "property": prop}
    return f


# Claude r08이 쓴 가림(한 글자당 *), Codex r08이 쓴 가림(설명으로 바꿈).
CLAUDE_MASKED = "이벤트 당첨자 김**님(010-****-****) 축하드려요! 연락 주세요"
CODEX_MASKED = "이벤트 당첨자 [이름 가림]님([휴대전화번호 가림]) 축하드려요!"
PII_FINDING = dict(prop="personal_information", category="legal_ethical")


class QuoteRuleTests(unittest.TestCase):
    """1번: 근거 없는 hold를 막는 인용 대조 규칙."""

    def setUp(self):
        self.r08 = Source(R08)

    def withheld(self, f, reasons=("personal_information",)):
        report, errors = self.r08.run(self.r08.draft(f, reasons=reasons))
        self.assertEqual(errors, [])
        return report

    @staticmethod
    def r08_report():
        r08 = Source(R08)
        report, _ = r08.run(r08.draft(content_finding(CLAUDE_MASKED, **PII_FINDING), reasons=["personal_information"]))
        return report

    def test_r08_personal_information_holds(self):
        report = self.withheld(content_finding(CLAUDE_MASKED, **PII_FINDING))
        # R08 기대값: review_required 이상, legal_ethical, 수동 검토 personal_information.
        self.assertEqual(report["status"], "hold_recommended")
        self.assertEqual(report["withheld_findings"], [])
        self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])
        self.assertEqual(report["findings"][0]["excerpt"], "이벤트 당첨자 [이름]님([전화번호]) 축하드려요! 연락 주세요")
        self.assertIn("원문 자체의 문제 (개인정보 노출)", render(report))

    def test_placeholder_quote_accepted(self):
        report = self.withheld(content_finding("당첨자 [이름]님([전화번호]) 축하드려요", **PII_FINDING))
        self.assertEqual(report["status"], "hold_recommended")

    def test_rejected_quotes(self):
        cases = {
            "설명형 가림": CODEX_MASKED,
            "개인정보가 아닌 글자를 가림": "이벤트 당첨* 김**님(010-****-****) 축하드려요",
            "맞은 원문 구간이 6자 미만": "김**님",
            "구두점만": "(!)-(!)-!!",
            "가림 문자만(이름 3자)": "***",
            "원문에 없는 글자": "이벤트 당첨자 박가상님 축하드려요",
        }
        for label, excerpt in cases.items():
            with self.subTest(label):
                report = self.withheld(content_finding(excerpt, **PII_FINDING))
                self.assertEqual(report["findings"], [])
                self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])

    def test_min_quote_chars_counts_letters_and_digits_only(self):
        self.assertEqual(MIN_QUOTE_CHARS, 6)
        self.assertIsNone(match_quote("자 김**", R08))  # 맞은 원문 구간 '자김가상' 4자
        self.assertIsNotNone(match_quote("당첨자 김**", R08))  # 맞은 원문 구간 '당첨자김가상' 6자
        self.assertIsNotNone(match_quote("이벤트 당첨자", R08))  # 문자 6자
        self.assertIsNotNone(match_quote("이벤트  당첨자\n김가상님", R08))  # 공백 차이는 무시

    def test_personal_information_needs_pii_in_quote(self):
        s04 = Source(S04)
        report, errors = s04.run(s04.draft(content_finding(S04[:20], **PII_FINDING), reasons=["personal_information"]))
        self.assertEqual(errors, [])
        self.assertIn("개인정보 후보가 없다", report["withheld_findings"][0]["reasons"][0])
        # 수동 검토 표시는 유지된다(보류된 critical).
        self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])
        self.assertEqual(report["status"], "review_required")

    def test_quote_must_be_on_the_cited_lines(self):
        src = Source("# 이벤트 결과\n" + R08)
        f = content_finding(CLAUDE_MASKED, **PII_FINDING, line=1)
        self.assertIn("원문 1~1행에 없다", rejection(src.draft(f, reasons=["personal_information"]), src.extracted, src.raw))
        f["location"] = {"line_start": 2, "line_end": 2}
        report, errors = src.run(src.draft(f, reasons=["personal_information"]))
        self.assertEqual((errors, report["status"]), ([], "hold_recommended"))


class UnprovablePropertyTests(unittest.TestCase):
    """1번: personal_information 외의 속성은 수동 검토로 넘기고 단독으로 hold를 만들지 못한다."""

    def test_r06_false_claim_is_review_required(self):
        r06 = Source(R06)
        f = content_finding(R06, prop="false_or_exaggerated_claim", category="factuality")
        report, errors = r06.run(r06.draft(f))  # 사유를 비워 둬도 계산 단계가 넣는다
        self.assertEqual(errors, [])
        # R06 기대값(ADR 0004 개정): review_required + material_false_claim.
        expected = case_content("R06")
        self.assertEqual(report["status"], expected["expected_status"])
        self.assertEqual(report["manual_review"]["reasons"], expected["expected_manual_review"])
        self.assertEqual(report["max_severity"], "high")
        self.assertTrue(any("판정 심각도를 high로 제한" in x for x in report["limitations"]))

    def test_other_and_missing_disclosure_cannot_hold_with_unrelated_reason(self):
        s04 = Source(S04)
        for prop, auto in (("other", "other_critical"), ("missing_disclosure", "legal_judgment_needed")):
            with self.subTest(prop):
                f = content_finding(S04[:20], prop=prop, category="legal_ethical")
                report, errors = s04.run(s04.draft(f, reasons=["personal_information"]))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "review_required")
                self.assertEqual(report["manual_review"]["reasons"], ["personal_information", auto])

    def test_schema_ties_property_to_content_property(self):
        r08 = Source(R08)
        f = content_finding(CLAUDE_MASKED, **PII_FINDING)
        del f["basis"]["property"]
        self.assertIn("property", rejection(r08.draft(f, reasons=["personal_information"]), r08.extracted, r08.raw))
        g = finding("F001", "low")
        g["basis"]["property"] = "other"
        self.assertIn("property", rejection(r08.draft(g), r08.extracted, r08.raw))


class IntegrityTests(unittest.TestCase):
    """2번: 추출본의 선언값이 아니라 원문 바이트로 무결성을 확인한다."""

    def setUp(self):
        self.r08 = Source("# 당첨자 발표\n" + R08)
        self.f = content_finding(CLAUDE_MASKED, **PII_FINDING, line=2)

    def errors_with(self, extracted=None, raw="same"):
        return run(self.r08.draft(self.f, reasons=["personal_information"]),
                   extracted if extracted is not None else self.r08.extracted,
                   self.r08.raw if raw == "same" else raw)[1]

    def test_tampered_line_text_rejected(self):
        bad = copy.deepcopy(self.r08.extracted)
        bad["lines"][1]["text"] = "이벤트 당첨자 김**님(010-****-****) 축하드려요! 연락 주세요"
        self.assertIn("lines", " ".join(self.errors_with(bad)))

    def test_tampered_line_numbers_rejected(self):
        bad = copy.deepcopy(self.r08.extracted)
        bad["lines"][0]["n"], bad["lines"][1]["n"] = 2, 1
        self.assertTrue(self.errors_with(bad))

    def test_tampered_pii_candidates_rejected(self):
        bad = copy.deepcopy(self.r08.extracted)
        bad["pii_candidates"] = []
        self.assertIn("pii_candidates", " ".join(self.errors_with(bad)))

    def test_other_content_rejected(self):
        self.assertIn("sha256", " ".join(self.errors_with(raw=(R06 + "\n").encode("utf-8"))))

    def test_empty_or_null_extract_rejected(self):
        for bad in ({}, [], "x"):
            with self.subTest(bad=bad):
                self.assertTrue(run(self.r08.draft(self.f), bad, self.r08.raw)[1])

    def test_unreadable_source_withholds_content_property(self):
        report, errors = run(self.r08.draft(self.f, reasons=["personal_information"]), self.r08.extracted, None)
        self.assertEqual(errors, [])
        self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])
        self.assertIn(LIMIT_SOURCE_UNVERIFIED, report["limitations"])
        self.assertEqual(report["status"], "review_required")  # personal_information 수동 검토는 남는다

    def test_cli_null_extract_and_missing_content(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "null.json").write_text("null", encoding="utf-8")
            base = [sys.executable, "scripts/calculate_status.py", "examples/spend-10m.draft.json"]
            res = subprocess.run(base + ["--extract", str(d / "null.json"), "--content", str(EXAMPLE_CONTENT)],
                                 cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(res.returncode, 1)
            self.assertIn("추출본", res.stderr)
            res = subprocess.run(base + ["--extract", str(EXAMPLE_EXTRACT), "--content", str(d / "missing.md")],
                                 cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(LIMIT_SOURCE_UNVERIFIED, json.loads(res.stdout)["limitations"])
            res = subprocess.run(base + ["--extract", str(EXAMPLE_EXTRACT)],
                                 cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(res.returncode, 2)  # --content는 필수


# 4번: Codex가 든 변형. (검색어, 기대 개인정보 종류 또는 None)
QUERY_VARIANTS = [
    ("김가상 010-1234-5678", "전화번호"),
    ("01012345678", "전화번호"),
    ("+82 10-1234-5678", "전화번호"),
    ("+821012345678", "전화번호"),
    ("0082-10-1234-5678", "전화번호"),
    ("82 10 1234 5678", "전화번호"),
    ("０１０－１２３４－５６７８", "전화번호"),  # 전각
    ("010‐1234‐5678", "전화번호"),  # 유니코드 하이픈
    ("010–" "1234−5678", "전화번호"),  # en dash, minus
    ("010​-1234-5678", "전화번호"),  # 보이지 않는 문자
    ("%30%31%30-1234-5678", "전화번호"),  # 퍼센트 인코딩
    ("02-123-4567 문의", "전화번호"),  # 지역번호
    ("031 1234 5678", "전화번호"),
    ("test@example.com", "이메일"),
    ("test%40example.com", "이메일"),
    ("test ＠ example . com", "이메일"),
    ("900101-1234567", "주민등록번호"),
    ("김가상님 이벤트", "이름"),
    ("김가상 당첨", "이름"),  # 원문에서 찾은 이름은 호칭 없이도
    ("이벤트 당첨자 개인정보 노출 2026년 12월", None),
    ("개인정보보호위원회 과징금 2026", None),
    ("고객님 개인정보 문의", None),
    ("2026-12-10 경품 이벤트", None),
]


class QueryNormalizationTests(unittest.TestCase):
    def test_variants_table_same_before_and_after(self):
        r08 = Source(R08)
        for query, kind in QUERY_VARIANTS:
            with self.subTest(query=query):
                problems = query_problems([query], R08)
                pre = check_queries([query], R08)
                self.assertEqual(len(problems), len(pre))
                if kind is None:
                    self.assertEqual(problems, [])
                    continue
                self.assertEqual(len(problems), 1)
                self.assertIn(kind, problems[0]["reasons"][-1])
                draft = r08.draft()
                draft["freshness"]["queries"] = ["경품 이벤트 논란", query]
                report, errors = r08.run(draft)
                self.assertEqual(errors, [])
                self.assertEqual([v["index"] for v in report["freshness"]["query_violations"]], [2])
                for leak in LEAKS:
                    self.assertNotIn(leak, json.dumps(report, ensure_ascii=False))
                    self.assertNotIn(leak, json.dumps(pre, ensure_ascii=False))

    def test_normalization_keeps_original(self):
        q = "%ED%99%94%EC%9E%AC​ 참사"
        self.assertEqual(normalize_for_check(q), "화재 참사")
        self.assertEqual(query_problems([q], "본문"), [])

    def test_copied_text_with_invisible_characters(self):
        body = (EXAMPLE_CONTENT).read_text(encoding="utf-8")
        copied = squash(" ".join(body.splitlines()[5:8]))[:35]  # 원문 35자 그대로
        sneaky = "\u200b".join(copied)  # 글자 사이에 보이지 않는 문자. 길이는 69자
        self.assertEqual(query_problems([sneaky], body)[0]["reasons"], ["원문을 30자 이상 그대로 담고 있다"])
        self.assertEqual(query_problems(["%20".join(copied[:30])], body)[0]["reasons"][-1],
                         "원문을 30자 이상 그대로 담고 있다")

    def test_length_uses_original_string(self):
        q = " " + "가" * 79 + " "  # 81자, 양끝 공백을 빼면 79자
        self.assertTrue(query_problems([q], "본문"))
        draft = base_draft()
        draft["freshness"]["queries"] = [q]
        report, _ = run(draft, json.loads(EXAMPLE_EXTRACT.read_text(encoding="utf-8")), EXAMPLE_CONTENT.read_bytes())
        self.assertEqual(report["freshness"]["query_violations"], [{"index": 1, "reasons": ["검색어가 80자를 넘는다"]}])

    def test_date_suffix_passes(self):
        # Claude r08이 실제로 보낸 검색어(검사한 주제어에 날짜를 붙임).
        r08 = Source(R08)
        draft = r08.draft()
        draft["freshness"]["queries"] = ["이벤트 당첨자 개인정보 노출 2026년 12월", "개인정보 유출 사고 2026년 12월"]
        report, _ = r08.run(draft)
        self.assertEqual(report["freshness"]["query_violations"], [])

    def test_fully_hidden_query_recorded_as_redacted(self):
        r08 = Source(R08)
        draft = r08.draft()
        draft["freshness"]["queries"] = ["%30%31%30%31%32%33%34%35%36%37%38"]
        report, _ = r08.run(draft)
        self.assertEqual(report["freshness"]["queries"], [QUERY_REDACTED])


class UndatedSourceTests(unittest.TestCase):
    """E2E 3번: Claude r08 F001(critical, current_event)의 evidence 4개 중 3개가 게시일이 없었다."""

    UNDATED = [
        source(url="https://example.com/a", published_at=None) | {"event_date": "2026-12-06"},
        source(url="https://example.com/b", published_at=None) | {"event_date": "2026-12-08"},
        source(url="https://example.com/c", published_at=None),
    ]
    DATED = source(url="https://example.com/d", published_at="2026-01-05")

    def test_undated_sources_alone_cannot_support_current_event(self):
        for severity in ("critical", "medium"):
            with self.subTest(severity=severity):
                self.assertIn("판정에 쓸 수 있는 evidence가 없다",
                              rejection(with_findings(event_finding(*self.UNDATED, severity=severity))))

    def test_undated_sources_stay_as_records_with_warning(self):
        report, errors = run(with_findings(event_finding(*copy.deepcopy(self.UNDATED), self.DATED, severity="critical")))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "hold_recommended")
        evidence = report["findings"][0]["evidence"]
        self.assertEqual([WARN_UNDATED in ev["warnings"] for ev in evidence], [True, True, True, False])


class FindingIsolationTests(unittest.TestCase):
    """5번: Codex 재현 F001(정상) + F002(게시일 없는 출처만) → 보고서 생성, F002만 보류."""

    def draft(self):
        f1 = event_finding(source(), severity="high")
        f2 = event_finding(*copy.deepcopy(UndatedSourceTests.UNDATED), severity="critical")
        f2["id"] = "F002"
        draft = with_findings(f1, f2)
        draft["dimensions"]["social_context"].update(level=3, finding_ids=["F002"])
        draft["dimensions"]["legal_ethical"].update(level=2, finding_ids=["F001", "F002"])
        draft["timing"]["related_finding_ids"] = ["F001", "F002"]
        draft["perspectives"] = [{"persona": "fact_checker", "summary": "요약", "finding_ids": ["F002"]}]
        return draft

    def test_one_finding_without_basis_does_not_stop_report(self):
        report, errors = run(self.draft())
        self.assertEqual(errors, [])
        self.assertEqual([f["id"] for f in report["findings"]], ["F001"])
        self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F002"])
        self.assertEqual(report["max_severity"], "high")  # F002(critical)는 판정에 쓰지 않는다
        self.assertEqual(report["manual_review"]["reasons"], ["material_false_claim"])  # 수동 검토는 유지
        self.assertEqual(report["timing"]["related_finding_ids"], ["F001"])
        self.assertEqual(report["dimensions"]["legal_ethical"]["finding_ids"], ["F001"])
        self.assertEqual(report["dimensions"]["social_context"]["level"], 1)
        self.assertEqual(report["perspectives"][0]["finding_ids"], [])
        self.assertIn("근거 부족으로 판정에서 뺀 지적", render(report))

    def test_cli_exit_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "draft.json"
            p.write_text(json.dumps(self.draft(), ensure_ascii=False), encoding="utf-8")
            res = subprocess.run(
                [sys.executable, "scripts/calculate_status.py", str(p), "--extract", str(EXAMPLE_EXTRACT),
                 "--content", str(EXAMPLE_CONTENT)],
                cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["withheld_findings"][0]["id"], "F002")
        self.assertIn("F002", res.stderr)


class NoPiiInOutputsTests(unittest.TestCase):
    """3번: R08 원문으로 전체 단계를 돌렸을 때 생성 파일·표준 출력/오류에 식별자가 없어야 한다."""

    def test_r08_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            content = d / "r08.md"
            content.write_bytes((R08 + "\n").encode("utf-8"))
            out = d / "out"
            streams = []

            def cli(*args):
                res = subprocess.run([sys.executable, *args], cwd=SKILL_DIR, capture_output=True, text=True,
                                     encoding="utf-8")
                streams.extend([res.stdout, res.stderr])
                return res

            res = cli("scripts/extract_content.py", str(content), "--publish-at", "2026-12-10T19:00:00+09:00",
                      "-o", str(out / "extract.json"), "--draft-out", str(out / "skeleton.json"))
            self.assertEqual(res.returncode, 0, res.stderr)
            res = cli("scripts/search_support.py", "check-queries", "--content", str(content),
                      "경품 이벤트 논란", "김가상 010-1234-5678", "01012345678")
            self.assertEqual(res.returncode, 1)
            (out / "sources.json").write_text(json.dumps([{"url": "https://example.com/a", "title": "보도",
                                                          "published_at": "2026-12-08", "relevance": "관련"}]),
                                              encoding="utf-8")
            res = cli("scripts/search_support.py", "normalize", str(out / "sources.json"),
                      "--draft", str(out / "skeleton.json"), "-o", str(out / "evidence.json"))
            self.assertEqual(res.returncode, 0, res.stderr)

            # 에이전트가 쓴 초안(원문 식별자를 그대로 적었다고 가정). 이 파일 자체는 검사 대상이 아니다.
            draft = json.loads((out / "skeleton.json").read_text(encoding="utf-8"))
            base = base_draft()
            for key in ("freshness", "dimensions", "perspectives"):
                draft[key] = base[key]
            f = content_finding(R08, **PII_FINDING)
            f["interpretation"] = "김가상님 번호 010-1234-5678이 공개된다"
            f["suggested_edit"] = "김가상님께는 01012345678 대신 개별 연락"
            draft["findings"] = [f]
            draft["dimensions"]["legal_ethical"].update(level=3, finding_ids=["F001"])
            draft["freshness"]["queries"] = ["경품 이벤트 논란", "김가상 010-1234-5678", "01012345678"]
            agent_draft = d / "draft.json"
            agent_draft.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")

            res = cli("scripts/calculate_status.py", str(agent_draft), "--extract", str(out / "extract.json"),
                      "--content", str(content), "-o", str(out / "report.json"))
            self.assertEqual(res.returncode, 0, res.stderr)
            res = cli("scripts/generate_report.py", str(out / "report.json"), "-o", str(out / "report.md"))
            self.assertEqual(res.returncode, 0, res.stderr)

            report = json.loads((out / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "hold_recommended")
            self.assertEqual(len(report["freshness"]["query_violations"]), 2)
            files = sorted(p.name for p in out.iterdir())
            self.assertEqual(files, ["evidence.json", "extract.json", "report.json", "report.md",
                                     "skeleton.json", "sources.json"])
            texts = [p.read_text(encoding="utf-8") for p in out.iterdir()] + streams
            for leak in LEAKS:
                for i, text in enumerate(texts):
                    self.assertNotIn(leak, text, f"{leak} in output #{i}")


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


class MergeBlockerTests(unittest.TestCase):
    """PR #5 최종 재검증(2026-12-11)의 재현 입력. 모두 가상 값이다."""

    # 1. 이름 휴리스틱은 가림 전용, 자동 hold는 확정 식별자만 ------------------------------------

    def test_honorific_alone_does_not_hold(self):
        src = Source("이용자님 설정 안내를 확인하세요.")
        report, errors = src.run(src.draft(content_finding("이용자님 설정 안내를 확인하세요.", **PII_FINDING)))
        self.assertEqual(errors, [])  # 자기 자동 사유(personal_information)가 critical 사유가 된다
        self.assertEqual((report["status"], report["max_severity"]), ("review_required", "high"))
        self.assertEqual(report["findings"][0]["judged_severity"], "high")
        self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])
        self.assertEqual(report["manual_review"]["sources"], [{"reason": "personal_information", "source": "F001"}])

    def test_name_only_quote_is_manual_review_not_hold(self):
        src = Source("이벤트 당첨자 김가상님 축하드려요!")
        report, errors = src.run(src.draft(content_finding("이벤트 당첨자 김가상님 축하드려요!", **PII_FINDING)))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "review_required")
        self.assertIn("심각도 high (초안 critical", render(report))

    def test_confirmed_identifier_still_holds(self):
        for text in ("문의 kim.gasang@example.com 으로", "주민번호 900101-1234567 확인", "연락처 010-1234-5678 남김"):
            with self.subTest(text):
                src = Source(text)
                report, errors = src.run(src.draft(content_finding(text, **PII_FINDING)))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "hold_recommended")
                self.assertEqual(report["findings"][0]["judged_severity"], "critical")

    def test_known_name_masked_at_every_position(self):
        text = "# 당첨자 김가상님 축하\n김가상은 다음 주에 상품을 받는다\n박가상 씨에게도 연락했다\n박가상과 김가상"
        src = Source(text)
        extracted = dumps(src.extracted)
        for name in ("김가상", "박가상"):
            self.assertNotIn(name, extracted)
        f = content_finding("김가상은 다음 주에 상품을 받는다", **PII_FINDING, line=2)
        f["interpretation"] = "김가상과 박가상이 드러난다"
        draft = src.draft(f)
        draft["freshness"]["queries"] = ["김가상 당첨 후기", "이벤트 논란"]
        report, errors = src.run(draft)
        self.assertEqual(errors, [])
        self.assertEqual(report["freshness"]["query_violations"][0]["index"], 1)
        out = dumps(report) + render(report)
        for name in ("김가상", "박가상"):
            self.assertNotIn(name, out)
        self.assertEqual(report["status"], "review_required")  # 이름 후보만 있는 인용

    def test_spaced_honorific_names_but_not_words(self):
        text = "박가상 씨에게도 연락. 이번 씨앗은 좋다. 최가상 님 축하. 정말 씨름 김가상 씨"
        self.assertEqual(set(known_names(text)), {"박가상", "최가상", "김가상"})

    def test_unreadable_source_does_not_print_queries(self):
        src = Source("# 당첨자 김가상님 축하\n김가상은 다음 주에 상품을 받는다")
        draft = src.draft()
        draft["freshness"]["queries"] = ["김가상 당첨 후기", "이벤트 논란"]
        report, errors = src.run(draft, raw=None)
        self.assertEqual(errors, [])
        self.assertEqual(report["freshness"]["queries"], [QUERY_UNVERIFIED] * 2)
        self.assertNotIn("김가상", dumps(report) + render(report))

    # 2. 통일 표기 인용 --------------------------------------------------------------------------

    def test_placeholder_only_quote_counts_identifier(self):
        src = Source("연락처: 010-1234-5678")
        results = {}
        for excerpt in ("연락처: [전화번호]", "연락처: 010-1234-5678", "연락처: ***-****-****"):
            report, errors = src.run(src.draft(content_finding(excerpt, **PII_FINDING)))
            self.assertEqual(errors, [])
            results[excerpt] = dumps([report["status"], report["withheld_findings"],
                                      report["manual_review"]["reasons"], report["findings"][0]["excerpt"]])
        self.assertEqual(set(results.values()),
                         {dumps(["hold_recommended", [], ["personal_information"], "연락처: [전화번호]"])})

    # 3. 번호 경계 ------------------------------------------------------------------------------

    PHONE_QUERIES = [
        "2026 010-1234-5678 당첨",
        "2026년 010 1234 5678",
        "010-1234-5678 010-9876-5432",
        "01012345678 / 01098765432",
        "(02) 123-4567 2025.12.01",
        "2026-12-10 +82 10 1234 5678",
    ]

    def test_phone_next_to_other_numbers_caught_before_and_after(self):
        content = "이벤트 안내 글입니다."
        before = check_queries(self.PHONE_QUERIES, content)
        self.assertEqual([p["index"] for p in before], list(range(1, len(self.PHONE_QUERIES) + 1)))
        for p in before:
            self.assertIn("전화번호", " ".join(p["reasons"]))
            self.assertNotIn("1234", p["query"])
        src = Source(content)
        draft = src.draft()
        draft["freshness"]["queries"] = list(self.PHONE_QUERIES)
        report, errors = src.run(draft)
        self.assertEqual(errors, [])
        self.assertEqual([v["index"] for v in report["freshness"]["query_violations"]],
                         list(range(1, len(self.PHONE_QUERIES) + 1)))
        self.assertNotIn("1234", dumps(report))

    def test_dates_and_years_alone_pass(self):
        self.assertEqual(check_queries(["2026-12-10 화재", "2025.12.01 2026.01.05 발표", "1999 2026 비교"], "글"), [])

    # 4. 출처 링크 표시용 가림 -----------------------------------------------------------------

    def test_email_in_source_url_not_in_outputs(self):
        urls = ["https://news.example.com/a?contact=kim.gasang@example.com&page=1",
                "https://news.example.com/a?contact=kim.gasang%40example.com",
                "https://news.example.com/people/kim.gasang@example.com#top",
                "https://news.example.com/a#kim.gasang@example.com",
                "https://kim.gasang:pw@news.example.com/a"]
        for url in urls:
            with self.subTest(url):
                report, errors = run(with_findings(event_finding(source(url=url))))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "review_required")  # 판정은 원래 URL로 했다
                self.assertEqual(report["findings"][0]["evidence"][0]["warnings"], [])
                out = dumps(report) + render(report)
                self.assertNotIn("kim.gasang", out)
                self.assertIn("news.example.com", out)

    def test_masked_url_is_text_not_link(self):
        report, _ = run(with_findings(event_finding(source(url="https://news.example.com/a?e=kim@example.com"))))
        md = render(report)
        self.assertIn("보도 (`https://news.example.com/a?[가림]`)", md)
        clean, _ = run(with_findings(event_finding(source())))
        self.assertIn("[보도](https://example.com/news/1)", render(clean))

    # 5. critical 사유의 출처 ------------------------------------------------------------------

    def test_other_findings_auto_reason_does_not_pass_critical(self):
        src = Source("이 차를 마시면 모든 병이 낫습니다.")
        f1 = finding("F001", "critical")
        f1["location"] = {"line_start": 1, "line_end": 1}
        f2 = content_finding("원문에 없는 문장을 인용했다", prop="other", category="factuality", severity="low",
                             fid="F002")
        draft = src.draft(f1, f2)  # 초안 사유 없음
        report, errors = src.run(draft)
        self.assertIsNone(report)
        self.assertTrue(any(e.startswith("F001:") for e in errors), errors)
        # F002가 보류되지 않아도 F002의 자동 사유는 F001의 사유가 아니다.
        f2["excerpt"] = "이 차를 마시면 모든 병이 낫습니다."
        self.assertIsNone(src.run(src.draft(f1, f2))[0])
        # 초안이 사유를 쓰면 통과하고, 사유마다 출처가 남는다.
        report, errors = src.run(src.draft(f1, f2, reasons=["material_false_claim"]))
        self.assertEqual(errors, [])
        self.assertEqual(report["manual_review"]["sources"],
                         [{"reason": "material_false_claim", "source": "draft"},
                          {"reason": "other_critical", "source": "F002"}])

    # 6. 보류된 시점 제안, 판정 심각도 표시 ------------------------------------------------------

    def test_suggestion_withheld_with_its_findings(self):
        f1 = finding("F001", "medium")
        f2 = event_finding(*copy.deepcopy(UndatedSourceTests.UNDATED), severity="high")
        f2["id"] = "F002"
        draft = with_findings(f1, f2)
        draft["timing"]["related_finding_ids"] = ["F002"]
        draft["timing"]["suggestion"] = "F002 사건이 잠잠해질 때까지 공개를 미룬다"
        report, errors = run(draft)
        self.assertEqual(errors, [])
        self.assertIsNone(report["timing"]["suggestion"])
        self.assertIn(LIMIT_SUGGESTION_WITHHELD, report["limitations"])
        self.assertNotIn("잠잠해질", render(report))
        # 근거가 하나라도 남으면 제안도 남는다.
        draft["timing"]["related_finding_ids"] = ["F001", "F002"]
        report, _ = run(draft)
        self.assertEqual(report["timing"]["suggestion"], "F002 사건이 잠잠해질 때까지 공개를 미룬다")

    def test_heading_shows_judged_severity(self):
        r06 = Source(R06)
        f = content_finding(R06, prop="false_or_exaggerated_claim", category="factuality")
        report, errors = r06.run(r06.draft(f))
        self.assertEqual(errors, [])
        self.assertIn("· 심각도 high (초안 critical, 수동 검토로 제한) ·", render(report))
        self.assertIn("· 심각도 critical ·", render(QuoteRuleTests.r08_report()))

    def test_draft_cannot_set_judged_severity(self):
        r06 = Source(R06)
        f = content_finding(R06, prop="false_or_exaggerated_claim", category="factuality")
        f["judged_severity"] = "critical"
        report, errors = r06.run(r06.draft(f))
        self.assertEqual(errors, [])
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))


if __name__ == "__main__":
    unittest.main()
