"""남의 저작물 확인(copyright_check, property third_party_work, ADR 0019).

- 남의 저작물 지적은 심각도 low이면 수동 검토 사유를 받지 않는다(이슈 #20의 1, 2번). medium 이상은 사유 third_party_work를 받는다.
- 다른 property와 화면 지적, 개인정보 규칙은 그대로다.
- 확인하지 않았으면 그렇다고 남고 no_material_risk_found가 나오지 않는다. 찾지 못함도 "문제 없음"으로 쓰지 않는다.

시험의 글(소설 문단, 가사, 산문집 인용)과 그림은 모두 지어낸 것이다. 실제 작품이나 실제 표지는 넣지 않는다.
"""

from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import test_image as base  # noqa: E402
from calculate_status import (  # noqa: E402
    LIMIT_COPYRIGHT_LOW,
    LIMIT_COPYRIGHT_NOT_CHECKED,
    LIMIT_COPYRIGHT_SCOPE,
    run,
)
from extract_content import draft_skeleton, extract  # noqa: E402
from generate_report import STATUS_TEXT_COPYRIGHT, render, summary  # noqa: E402
from make_image_examples import cover_png  # noqa: E402
from narak_lib import load_json  # noqa: E402

EXAMPLES = SKILL_DIR / "examples"
PERSONAS = ("general_reader", "critical_reader", "affected_party", "fact_checker", "clip_editor")
NONE_SEEN = {"result": "none_seen", "finding_ids": []}
NOT_CHECKED = {"result": "not_checked", "finding_ids": []}
REASON_TEXT = "남의 저작물 이용 조건 확인(침해 여부는 판단하지 않음)"
SUMMARY_NONE_SEEN = "- 남의 저작물 확인: 찾지 못함(저작권 문제가 없다는 뜻이 아니다). 침해 여부는 판단하지 않았다\n"

# 지어낸 글. 3행 긴 인용(출처 없음), 5~8행 가사(출처 없음), 9행 짧은 인용(출처 있음), 10행 출처가 모자란 짧은 인용, 11행 전화번호.
POST = (
    "# 비 오는 날\n"
    "\n"
    "그날 밤 항구의 등대는 세 번 깜박이고 꺼졌다. 소년은 젖은 계단에 앉아 바다가 숨을 고르는 소리를 들었다. 아버지가 떠난 뒤로 그는 파도의 숫자를 셌다.\n"
    "\n"
    "창문에 맺힌 빗방울을 세다 잠이 들면\n"
    "꿈속의 너는 우산도 없이 웃고 있었지\n"
    "젖은 신발 끈을 다시 묶는 아침이 오면\n"
    "나는 또 너의 계절로 걸어 들어가\n"
    "\"느리게 걷는 사람만 골목의 냄새를 안다\"(가상의 작가, 『가상 산문집』)는 말처럼 천천히 걸었다.\n"
    "어느 책에서 \"비는 늦게 온 편지 같다\"는 구절을 읽었다.\n"
)
QUOTE = {"line": 3, "excerpt": "그날 밤 항구의 등대는 세 번 깜박이고 꺼졌다."}
LYRICS = {"line": 5, "line_end": 8, "excerpt": "창문에 맺힌 빗방울을 세다 잠이 들면"}
VAGUE = {"line": 10, "excerpt": "\"비는 늦게 온 편지 같다\"는 구절을 읽었다"}


def text_finding(fid: str, where: dict, severity: str = "medium", prop: str = "third_party_work") -> dict:
    return {"id": fid, "excerpt": where["excerpt"],
            "location": {"line_start": where["line"], "line_end": where.get("line_end", where["line"])},
            "category": "legal_ethical", "severity": severity, "confidence": "medium",
            "basis": {"type": "content_property", "property": prop},
            "interpretation": "남의 글로 보인다. 확인할 점: 직접 쓴 것인가, 출처를 적었나.",
            "evidence": [], "counterargument": "직접 쓴 글이면 문제가 아니다.",
            "suggested_edit": "출처를 적거나 한두 줄로 줄인다.", "edit_reason": "인용으로 설명하기 쉽다."}


def screen_finding(fid: str = "F001", severity: str = "medium", prop: str = "third_party_work") -> dict:
    return {"id": fid, "excerpt": "앨범 표지로 보이는 그림이 보인다",
            "location": {"kind": "image_region", "image_id": "M001", "region": {"x": 35, "y": 70, "width": 200, "height": 200}},
            "category": "legal_ethical", "severity": severity, "confidence": "medium",
            "basis": {"type": "content_property", "property": prop},
            "interpretation": "앱 화면 안에 표지로 보이는 그림이 있다.", "evidence": [],
            "counterargument": "직접 만든 그림이면 문제가 아니다.", "suggested_edit": "출처를 적거나 잘라 낸다.",
            "edit_reason": "필요한 만큼만 보인다."}


def complete(draft: dict, findings: list, check: dict | None) -> dict:
    """검색과 여섯 항목을 마치고 지적과 남의 저작물 확인(None이면 뼈대 그대로)을 넣는다."""
    draft["freshness"] = {"web_verified": True, "as_of": "2026-12-10T09:20:00+09:00",
                          "windows_checked": ["24h", "72h", "7d"], "queries": ["비 오는 날 감성 글"]}
    for d in draft["dimensions"].values():
        d.update(level=0, confidence="medium", rationale="해당 없음")
    for m in draft["input"].get("media", []):
        m["qr_check"] = copy.deepcopy(NONE_SEEN)
    draft["findings"] = copy.deepcopy(findings)
    for f in findings:
        dim = draft["dimensions"][f["category"]]
        dim.update(level=2, finding_ids=[*dim["finding_ids"], f["id"]])
    draft["perspectives"] = [{"persona": p, "summary": "요약"} for p in PERSONAS]
    if check is not None:
        draft["copyright_check"] = copy.deepcopy(check)
    return draft


def found(*ids: str) -> dict:
    return {"result": "found", "finding_ids": list(ids)}


class Case(unittest.TestCase):
    def text(self, findings=(), check=None, body: str = POST, mutate=None):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "post.md"
            doc.write_text(body, encoding="utf-8", newline="\n")
            ex = extract(doc)
            draft = complete(draft_skeleton(ex, base.META), list(findings), check)
            if mutate:
                mutate(draft)
            return run(draft, ex, doc.read_bytes())

    def image(self, findings=(), check=None, image: bytes | None = None, text: str = "## M001 shot.png\n\n(글자 없음)\n"):
        with tempfile.TemporaryDirectory() as d:
            doc, img = Path(d) / "image-text.md", Path(d) / "shot.png"
            doc.write_text("# 이미지 속 글자\n\n" + text, encoding="utf-8", newline="\n")
            img.write_bytes(image if image is not None else base.png(width=270, height=480))
            ex = extract(doc, [str(img)])
            draft = complete(draft_skeleton(ex, base.META), list(findings), check)
            return run(draft, ex, doc.read_bytes(), {img.name: img.read_bytes()})

    def ok(self, report_errors) -> dict:
        report, errors = report_errors
        self.assertEqual(errors, [])
        return report

    def verdict(self, report: dict) -> tuple:
        return report["status"], report["grade"], report["max_severity"], report["manual_review"]["required"]


class TextTests(Case):
    def test_long_unattributed_quote_is_reviewed(self):
        report = self.ok(self.text([text_finding("F001", QUOTE)], found("F001")))
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertEqual(report["manual_review"]["sources"], [{"reason": "third_party_work", "source": "F001"}])
        md = render(report)
        self.assertIn(f"- {REASON_TEXT}", md)
        self.assertIn("- 근거 유형: 원문 자체의 문제 (남의 저작물)", md)
        self.assertIn("- 결과: 남의 저작물로 보이는 것 있음 (F001)", md)
        self.assertIn("- 남의 저작물 확인: 남의 저작물로 보이는 것 있음 (F001). 침해 여부는 판단하지 않았다\n", summary(report))
        for word in ("침해다", "침해입니다", "문제없다", "문제 없음"):
            self.assertNotIn(word, md + summary(report))

    def test_lyrics_are_reviewed(self):
        report = self.ok(self.text([text_finding("F001", LYRICS)], found("F001")))
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertEqual(report["manual_review"]["reasons"], ["third_party_work"])

    def test_long_quote_and_lyrics_together(self):
        report = self.ok(self.text([text_finding("F001", QUOTE), text_finding("F002", LYRICS, "high")], found("F001", "F002")))
        self.assertEqual(self.verdict(report), ("review_required", "나락 주의보", "high", True))
        self.assertEqual([s["source"] for s in report["manual_review"]["sources"]], ["F001", "F002"])

    def test_short_attributed_quote_has_no_finding(self):
        # 9행의 짧고 출처가 있는 인용만 있는 글: 지적하지 않고 찾지 못함으로 적는다.
        body = "# 산책\n\n\"느리게 걷는 사람만 골목의 냄새를 안다\"(가상의 작가, 『가상 산문집』)는 말처럼 천천히 걸었다.\n"
        report = self.ok(self.text([], NONE_SEEN, body=body))
        self.assertEqual(self.verdict(report), ("no_material_risk_found", "평온", "none", False))
        self.assertIn(SUMMARY_NONE_SEEN, summary(report))
        self.assertIn(str(LIMIT_COPYRIGHT_SCOPE), report["limitations"])

    def test_low_attribution_gap_stays_light(self):
        # 출처 한 줄이면 되는 지적: 등급은 눈치 보기, 상태는 no_material_risk_found, 수동 검토 없음(이슈 #20의 1, 2번).
        report = self.ok(self.text([text_finding("F001", VAGUE, "low")], found("F001")))
        self.assertEqual(self.verdict(report), ("no_material_risk_found", "눈치 보기", "low", False))
        self.assertEqual(report["manual_review"], {"required": False, "reasons": [], "sources": []})
        self.assertIn(LIMIT_COPYRIGHT_LOW.format(ids="F001"), report["limitations"])
        md = render(report)
        self.assertNotIn("other_critical", md)
        self.assertNotIn("기타 중대 사유", md)
        self.assertNotIn("수동 검토 필요", md)

    def test_low_next_to_medium_keeps_only_the_medium_reason(self):
        report = self.ok(self.text([text_finding("F001", VAGUE, "low"), text_finding("F002", LYRICS)], found("F001", "F002")))
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertEqual(report["manual_review"]["sources"], [{"reason": "third_party_work", "source": "F002"}])

    def test_critical_is_capped_and_never_holds(self):
        report = self.ok(self.text([text_finding("F001", LYRICS, "critical")], found("F001")))
        self.assertEqual(self.verdict(report), ("review_required", "나락 주의보", "high", True))
        self.assertEqual(report["findings"][0]["judged_severity"], "high")

    def test_withheld_finding_is_named_in_the_section(self):
        bad = text_finding("F001", {"line": 3, "excerpt": "원문에 없는 문장을 인용했다"})
        report = self.ok(self.text([bad], found("F001")))
        self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])
        self.assertIn("- 결과: 남의 저작물로 보이는 것 있음 (F001(근거 부족으로 판정에서 뺌))", render(report))
        self.assertEqual(report["manual_review"]["reasons"], ["third_party_work"])  # 보류돼도 medium의 사유는 남는다


class ImageTests(Case):
    def test_album_cover_in_app_screen_example(self):
        name = "image-cover"
        report, errors = run(load_json(EXAMPLES / f"{name}.draft.json"), load_json(EXAMPLES / f"{name}.extract.json"),
                             (EXAMPLES / f"{name}.text.md").read_bytes(),
                             {"image-cover.png": (EXAMPLES / "image-cover.png").read_bytes()})
        self.assertEqual(errors, [])
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertEqual(report["manual_review"]["sources"], [{"reason": "third_party_work", "source": "F001"}])
        self.assertEqual(report["copyright_check"], found("F001"))
        finding = report["findings"][0]
        self.assertEqual((finding["basis"]["property"], finding["location"]["kind"]), ("third_party_work", "image_region"))
        for question in ("직접 만들었나", "허락이나 이용 조건", "필요한가", "얼마나 크게", "출처를 적었나", "상업적"):
            self.assertIn(question, finding["interpretation"])
        for edit in ("출처", "잘라 내거나", "흐리게", "다시 캡처", "이용 조건"):
            self.assertIn(edit, finding["suggested_edit"])

    def test_album_cover_screen_from_generated_image(self):
        report = self.ok(self.image([screen_finding()], found("F001"), image=cover_png(),
                                    text="## M001 shot.png\n\nNOW PLAYING\nSAMPLE COVER\nTRACK 01\n"))
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertNotIn("other_critical", report["manual_review"]["reasons"])

    def test_own_drawing_has_no_finding(self):
        report = self.ok(self.image([], NONE_SEEN))
        self.assertEqual(self.verdict(report), ("no_material_risk_found", "평온", "none", False))
        self.assertIn(SUMMARY_NONE_SEEN, summary(report))

    def test_small_background_cover_stays_light(self):
        # 화면 지적이어도 출처 한 줄로 끝나는 low는 수동 검토로 보내지 않는다. 화면 지적 한계 문장에도 넣지 않는다.
        report = self.ok(self.image([screen_finding(severity="low")], found("F001")))
        self.assertEqual(self.verdict(report), ("no_material_risk_found", "눈치 보기", "low", False))
        self.assertIn(LIMIT_COPYRIGHT_LOW.format(ids="F001"), report["limitations"])
        self.assertFalse(any("화면 위치(" in x and "F001" in x for x in report["limitations"]))


class ReviewFixTests(Case):
    """PR #40 1차 검증에서 찾은 조합."""

    def test_qr_check_cannot_point_at_a_copyright_finding(self):
        # QR 코드의 수동 검토는 어떤 조합에서도 사라지지 않는다. low 저작물 지적을 QR 기록에 넣으면 사유 없이 평온해졌다.
        draft = load_json(EXAMPLES / "image-cover.draft.json")
        draft["findings"][0]["severity"] = "low"
        draft["input"]["media"][0]["qr_check"] = found("F001")
        report, errors = run(draft, load_json(EXAMPLES / "image-cover.extract.json"),
                             (EXAMPLES / "image-cover.text.md").read_bytes(),
                             {"image-cover.png": (EXAMPLES / "image-cover.png").read_bytes()})
        self.assertIsNone(report)
        self.assertTrue(any("QR 코드 지적 F001" in e and "third_party_work" in e for e in errors), errors)

    def test_draft_reason_conflicting_with_none_seen_is_rejected(self):
        report, errors = self.text([], NONE_SEEN, mutate=lambda d: d["manual_review"].update(reasons=["third_party_work"]))
        self.assertIsNone(report)
        self.assertTrue(any("copyright_check" in e and "third_party_work" in e for e in errors), errors)

    def test_dropped_slot_keeps_withheld_finding_id(self):
        bad = text_finding("F001", {"line": 3, "excerpt": "원문에 없는 문장을 인용했다"})
        report = self.ok(self.text([bad], None, mutate=lambda d: d.pop("copyright_check")))
        self.assertEqual([w["id"] for w in report["withheld_findings"]], ["F001"])
        self.assertEqual(report["copyright_check"], {"result": "not_checked", "finding_ids": ["F001"]})


class OtherRulesUnchangedTests(Case):
    """다른 유형의 판정은 느슨해지지 않는다."""

    def test_other_low_still_reviewed(self):
        for prop, reason in (("other", "other_critical"), ("missing_disclosure", "legal_judgment_needed"),
                             ("false_or_exaggerated_claim", "material_false_claim")):
            with self.subTest(prop=prop):
                report = self.ok(self.text([text_finding("F001", VAGUE, "low", prop)], NONE_SEEN))
                self.assertEqual(self.verdict(report), ("review_required", "눈치 보기", "low", True))
                self.assertEqual(report["manual_review"]["sources"], [{"reason": reason, "source": "F001"}])

    def test_screen_low_of_other_kind_still_reviewed(self):
        report = self.ok(self.image([screen_finding(severity="low", prop="other")], NONE_SEEN))
        self.assertEqual(self.verdict(report), ("review_required", "눈치 보기", "low", True))
        self.assertEqual(report["manual_review"]["reasons"], ["other_critical"])

    def test_identifier_reason_survives_a_light_copyright_finding(self):
        body = POST + "문의: 010-1234-5678\n"
        report = self.ok(self.text([text_finding("F001", VAGUE, "low")], found("F001"), body=body))
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])


class CheckRecordTests(Case):
    def test_skeleton_default_is_not_checked(self):
        report = self.ok(self.text([], None))
        self.assertEqual(report["copyright_check"], NOT_CHECKED)
        self.assertEqual(self.verdict(report), ("insufficient_evidence", None, "none", False))
        self.assertIn(str(LIMIT_COPYRIGHT_NOT_CHECKED), report["limitations"])
        self.assertIn(f"- 상태: `insufficient_evidence` {STATUS_TEXT_COPYRIGHT}\n", summary(report))
        self.assertIn("- 남의 저작물 확인: 확인하지 못함. 침해 여부는 판단하지 않았다\n", summary(report))
        self.assertIn("- 결과: **확인하지 못함.**", render(report))

    def test_dropped_slot_is_not_checked(self):
        report = self.ok(self.text([text_finding("F001", QUOTE)], None, mutate=lambda d: d.pop("copyright_check")))
        self.assertEqual(report["copyright_check"], {"result": "not_checked", "finding_ids": ["F001"]})
        self.assertEqual(report["status"], "review_required")  # 찾은 위험은 그대로 둔다

    def test_not_checked_with_found_risk_keeps_status(self):
        report = self.ok(self.text([text_finding("F001", QUOTE)], {"result": "not_checked", "finding_ids": ["F001"]}))
        self.assertEqual(self.verdict(report), ("review_required", "댓글창 주의", "medium", True))
        self.assertIn(str(LIMIT_COPYRIGHT_NOT_CHECKED), report["limitations"])

    def test_not_checked_low_only_is_insufficient(self):
        report = self.ok(self.text([text_finding("F001", VAGUE, "low")], {"result": "not_checked", "finding_ids": ["F001"]}))
        self.assertEqual(self.verdict(report), ("insufficient_evidence", None, "low", False))

    def test_old_draft_without_slot_is_unchanged(self):
        def old(draft):
            draft["schema_version"] = "0.10"
            draft.pop("copyright_check")

        report = self.ok(self.text([], None, mutate=old))
        self.assertNotIn("copyright_check", report)
        self.assertEqual(self.verdict(report), ("no_material_risk_found", "평온", "none", False))
        self.assertFalse(any("남의 저작물" in x for x in report["limitations"]))
        self.assertNotIn("남의 저작물", summary(report) + render(report))

    def test_old_version_number_with_slot_uses_the_slot(self):
        report = self.ok(self.text([], NOT_CHECKED, mutate=lambda d: d.update(schema_version="0.10")))
        self.assertEqual(report["status"], "insufficient_evidence")

    def test_rule_errors(self):
        quote, other = text_finding("F001", QUOTE), text_finding("F002", LYRICS, prop="other")
        cases = [
            ([quote], {"result": "found", "finding_ids": []}, "남의 저작물 지적(F001)을 finding_ids에 넣는다"),
            ([], {"result": "found", "finding_ids": []}, "result가 found이면"),
            ([quote], {"result": "none_seen", "finding_ids": ["F001"]}, "result가 none_seen이면"),
            ([quote], {"result": "none_seen", "finding_ids": []}, "남의 저작물 지적(F001)을 finding_ids에 넣는다"),
            ([quote, other], found("F001", "F002"), "F002의 근거가 property third_party_work인 content_property가 아니다"),
            ([quote], found("F001", "F001"), "finding_ids가 중복된다"),
            ([quote], found("F001", "F009"), "없는 finding F009를 가리킨다"),
        ]
        for findings, check, message in cases:
            with self.subTest(check=check, message=message):
                report, errors = self.text(findings, check)
                self.assertIsNone(report)
                self.assertTrue(any(message in e for e in errors), errors)


class ExampleTests(unittest.TestCase):
    def test_text_example(self):
        report, errors = run(load_json(EXAMPLES / "copyright-text.draft.json"), load_json(EXAMPLES / "copyright-text.extract.json"),
                             (EXAMPLES / "copyright-text.md").read_bytes())
        self.assertEqual(errors, [])
        self.assertEqual(report, load_json(EXAMPLES / "copyright-text.report.json"))
        self.assertEqual(render(report), (EXAMPLES / "copyright-text.report.md").read_text(encoding="utf-8"))
        self.assertEqual(report["copyright_check"], found("F001", "F002"))
        self.assertEqual((report["status"], report["manual_review"]["reasons"]), ("review_required", ["third_party_work"]))
        self.assertTrue(all(f["id"] != "F003" for f in report["findings"]))  # 16행 짧은 출처 인용은 지적하지 않았다

    def test_examples_are_fictional(self):
        for name in ("copyright-text", "image-cover"):
            with self.subTest(name=name):
                self.assertTrue(any("[합성 예시]" in x for x in load_json(EXAMPLES / f"{name}.draft.json")["limitations"]))
        self.assertIn("지어낸 것이다", (EXAMPLES / "copyright-text.md").read_text(encoding="utf-8"))


class ReferenceTests(unittest.TestCase):
    def test_reference_cites_checked_articles_without_conclusions(self):
        text = (SKILL_DIR / "references" / "copyright.md").read_text(encoding="utf-8")
        for needle in ("제28조(공표된 저작물의 인용)", "제35조의5(저작물의 공정한 이용)", "제37조(출처의 명시)",
                       "법률 제21595호", "2027-01-01", "law.go.kr"):
            self.assertIn(needle, text)
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("references/copyright.md", skill)


if __name__ == "__main__":
    unittest.main()
