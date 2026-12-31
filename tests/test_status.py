"""상태 계산(calculate_status.py)의 결정적 동작과 근거 규칙 테스트."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from calculate_status import (  # noqa: E402
    LIMIT_COMMUNITY,
    LIMIT_RECHECK,
    LIMIT_TZ_ASSUMED,
    check_rules,
    compute,
    reason_sources,
    run,
)
from generate_report import render  # noqa: E402
from narak_lib import DIMENSION_LABELS, load_json, validate  # noqa: E402

EXAMPLE_DRAFT = SKILL_DIR / "examples" / "spend-10m.draft.json"


def base_draft() -> dict:
    """검색을 마쳤고 발견 사항이 없는 초안."""
    draft = copy.deepcopy(load_json(EXAMPLE_DRAFT))
    draft["findings"] = []
    draft["perspectives"] = []
    draft["timing"]["related_finding_ids"] = []
    draft["freshness"]["as_of"] = "2026-12-10T18:00:00+09:00"
    for d in draft["dimensions"].values():
        d.update(level=0, confidence="high", finding_ids=[])
    draft["manual_review"] = {"required": False, "reasons": []}
    draft["limitations"] = []
    return draft


def finding(fid: str, severity: str, confidence: str = "high", basis: str = "textual_ambiguity") -> dict:
    f = copy.deepcopy(load_json(EXAMPLE_DRAFT)["findings"][1])
    f.update(id=fid, severity=severity, confidence=confidence)
    if basis == "current_event":
        f["basis"] = {"type": "current_event"}
        f["evidence"] = copy.deepcopy(load_json(EXAMPLE_DRAFT)["findings"][0]["evidence"])
    return f


def with_findings(*findings: dict) -> dict:
    """critical이 있으면 규칙대로 수동 검토 사유도 채운다."""
    draft = base_draft()
    draft["findings"] = list(findings)
    if any(f["severity"] == "critical" for f in findings):
        draft["manual_review"]["reasons"] = ["material_false_claim"]
    return draft


def source(url="https://example.com/news/1", title="보도", relevance="관련 사건", published_at="2026-12-08"):
    return {
        "url": url,
        "title": title,
        "published_at": published_at,
        "event_date": None,
        "retrieved_at": "2026-12-10T18:00:00+09:00",
        "relevance": relevance,
        "window": None,
        "warnings": [],
    }


def event_finding(*evidence: dict, severity="high") -> dict:
    f = finding("F001", severity, basis="current_event")
    f["evidence"] = list(evidence)
    return f


def rejection(draft, *args) -> str:
    """초안이 받아들여지지 않은 이유: 실행 오류, 또는 근거 부족으로 보류된 finding의 사유(ADR 0004)."""
    report, errors = run(draft, *args)
    if report is None:
        return " ".join(errors)
    return " ".join(r for w in report["withheld_findings"] for r in w["reasons"])


class MaxSeverityTests(unittest.TestCase):
    CASES = [
        ((), "none", "평온", "no_material_risk_found"),
        (("low",), "low", "눈치 보기", "no_material_risk_found"),
        (("low", "medium"), "medium", "댓글창 주의", "review_required"),
        (("medium", "high", "low"), "high", "나락 주의보", "review_required"),
        (("low", "critical"), "critical", "나락 경보", "hold_recommended"),
    ]

    def test_status_follows_most_severe_finding(self):
        for severities, max_sev, grade, status in self.CASES:
            with self.subTest(severities=severities):
                fs = [finding(f"F{i:03d}", s) for i, s in enumerate(severities, start=1)]
                report, errors = run(with_findings(*fs))
                self.assertEqual(errors, [])
                self.assertEqual(report["max_severity"], max_sev)
                self.assertEqual(report["grade"], grade)
                self.assertEqual(report["status"], status)

    def test_one_critical_is_not_diluted(self):
        # 가중 평균이었다면 낮은 항목들에 묻힐 수 있던 경우.
        fs = [finding("F001", "critical")] + [finding(f"F{i:03d}", "low") for i in range(2, 9)]
        report, errors = run(with_findings(*fs))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "hold_recommended")

    def test_confidence_is_lowest_among_top_findings(self):
        fs = [finding("F001", "high", "high"), finding("F002", "high", "medium"), finding("F003", "low", "low")]
        report, _ = run(with_findings(*fs))
        self.assertEqual(report["confidence"], "medium")

    def test_confidence_without_findings_uses_dimensions(self):
        draft = base_draft()
        draft["dimensions"]["factuality"]["confidence"] = "medium"
        report, _ = run(draft)
        self.assertEqual(report["confidence"], "medium")

    def test_spec_example(self):
        report, errors = run(load_json(EXAMPLE_DRAFT))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["grade"], "나락 주의보")
        self.assertEqual(report["max_severity"], "high")

    def test_no_numeric_score_in_report(self):
        report, _ = run(load_json(EXAMPLE_DRAFT))
        self.assertNotIn("score", report)
        self.assertNotIn("recommendation", report)


class InsufficientEvidenceTests(unittest.TestCase):
    def assert_insufficient(self, draft):
        report, errors = run(draft)
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIsNone(report["grade"])
        self.assertEqual(report["confidence"], "low")
        return report

    def test_no_web_search(self):
        draft = base_draft()
        draft["freshness"]["web_verified"] = False
        self.assert_insufficient(draft)

    def test_as_of_missing(self):
        draft = base_draft()
        draft["freshness"]["as_of"] = None
        report = self.assert_insufficient(draft)
        self.assertFalse(report["timing"]["recheck_before_publish"])

    def test_queries_missing(self):
        draft = base_draft()
        draft["freshness"]["queries"] = []
        self.assert_insufficient(draft)

    def test_social_context_not_reviewed(self):
        draft = base_draft()
        draft["dimensions"]["social_context"]["level"] = None
        self.assert_insufficient(draft)

    def test_critical_keeps_manual_review_when_insufficient(self):
        # 이슈 #2-1: 근거 부족 상태에서도 critical의 수동 검토 표시가 남아야 한다.
        for breaker in ("offline", "social_null"):
            with self.subTest(breaker=breaker):
                draft = with_findings(finding("F001", "critical"))
                if breaker == "offline":
                    draft["freshness"]["web_verified"] = False
                else:
                    draft["dimensions"]["social_context"]["level"] = None
                report = self.assert_insufficient(draft)
                self.assertEqual(report["max_severity"], "critical")
                self.assertTrue(report["manual_review"]["required"])
                md = render(report)
                self.assertIn("수동 검토 필요", md)

    def test_no_search_example(self):
        report, errors = run(load_json(SKILL_DIR / "examples" / "no-search.draft.json"))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "insufficient_evidence")


class ManualReviewTests(unittest.TestCase):
    def test_critical_without_reasons_rejected(self):
        # 이슈 #2-1 재현: critical 1건, reasons=[] → 온라인이면 hold인데 required=false였다.
        for web in (True, False):
            with self.subTest(web_verified=web):
                draft = base_draft()
                draft["findings"] = [finding("F001", "critical")]
                draft["freshness"]["web_verified"] = web
                report, errors = run(draft)
                self.assertIsNone(report)
                self.assertIn("manual_review.reasons", " ".join(errors))

    def test_pii_without_findings_needs_review(self):
        draft = base_draft()
        draft["manual_review"]["reasons"] = ["personal_information"]
        report, _ = run(draft)
        self.assertEqual(report["status"], "review_required")
        self.assertTrue(report["manual_review"]["required"])

    def test_hold_is_not_downgraded(self):
        draft = with_findings(finding("F001", "critical"))
        draft["manual_review"]["reasons"] = ["material_false_claim"]
        report, _ = run(draft)
        self.assertEqual(report["status"], "hold_recommended")

    def test_confirmed_identifier_in_extract_keeps_reason(self):
        # 이슈 #65 1번: 추출본이 확정한 식별자의 사유는 초안이 비워도 출처 "extract"로 남는다. 이름 후보는 해당하지 않는다.
        extract = load_json(SKILL_DIR / "examples" / "spend-10m.extract.json")
        for kind, expected in (("kr_phone", "review_required"), ("email", "review_required"),
                               ("kr_resident_registration_number", "review_required"),
                               ("kr_name", "no_material_risk_found")):
            with self.subTest(kind=kind):
                ex = {**extract, "pii_candidates": [{"line": 1, "type": kind, "match_length": 13}]}
                report, errors = run(base_draft(), ex)
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], expected)
                identified = expected == "review_required"
                self.assertEqual(report["manual_review"]["required"], identified)
                self.assertEqual(report["manual_review"]["sources"],
                                 [{"reason": "personal_information", "source": "extract"}] if identified else [])

    def test_low_third_party_work_gets_no_automatic_reason(self):
        # ADR 0019, 이슈 #20의 1·2번: 남의 저작물 지적은 low이면 자동 사유가 없다. 다른 property는 low여도 그대로 받는다.
        for prop, severity, expected in (("third_party_work", "low", []),
                                         ("third_party_work", "medium", ["third_party_work"]),
                                         ("third_party_work", "critical", ["third_party_work"]),
                                         ("other", "low", ["other_critical"]),
                                         ("missing_disclosure", "low", ["legal_judgment_needed"])):
            with self.subTest(prop=prop, severity=severity):
                f = finding("F001", severity)
                f["basis"] = {"type": "content_property", "property": prop}
                draft = with_findings(f)
                draft["manual_review"]["reasons"] = []
                self.assertEqual([s["reason"] for s in reason_sources(draft)], expected)

    def test_unchecked_copyright_is_insufficient(self):
        # ADR 0019: 남의 저작물을 확인하지 않았으면 no_material_risk_found가 나올 자리는 insufficient_evidence다.
        draft = base_draft()
        draft["copyright_check"] = {"result": "not_checked", "finding_ids": []}
        report = compute(draft)
        self.assertEqual((report["status"], report["grade"]), ("insufficient_evidence", None))
        draft["copyright_check"]["result"] = "none_seen"
        self.assertEqual(compute(draft)["status"], "no_material_risk_found")

    def test_required_flag_follows_reasons(self):
        draft = base_draft()
        draft["manual_review"] = {"required": True, "reasons": []}
        report, _ = run(draft)
        self.assertFalse(report["manual_review"]["required"])


class TimingTests(unittest.TestCase):
    def test_recheck_when_search_is_more_than_24h_early(self):
        draft = base_draft()
        draft["freshness"]["as_of"] = "2026-12-09T18:59:59+09:00"  # 24h + 1s 전
        report, _ = run(draft)
        self.assertTrue(report["timing"]["recheck_before_publish"])
        self.assertIn(LIMIT_RECHECK, report["limitations"])

    def test_no_recheck_at_exactly_24h(self):
        draft = base_draft()
        draft["freshness"]["as_of"] = "2026-12-09T19:00:00+09:00"
        report, _ = run(draft)
        self.assertFalse(report["timing"]["recheck_before_publish"])

    def test_recheck_across_timezones(self):
        draft = base_draft()
        draft["freshness"]["as_of"] = "2026-12-09T09:00:00Z"  # = 18:00 KST, 25h 전
        report, _ = run(draft)
        self.assertTrue(report["timing"]["recheck_before_publish"])

    def test_timezone_assumption_is_reported(self):
        draft = base_draft()
        draft["timing"]["timezone_assumed"] = True
        report, _ = run(draft)
        self.assertIn(LIMIT_TZ_ASSUMED, report["limitations"])

    def test_community_limitation_always_present(self):
        report, _ = run(base_draft())
        self.assertIn(LIMIT_COMMUNITY, report["limitations"])


class SourceValidityTests(unittest.TestCase):
    """이슈 #2-2, #2-3: 검증할 수 없거나 판정 시점 이후의 출처는 근거가 되지 못한다."""

    def errors_for(self, draft):
        return rejection(draft)

    def test_empty_source_cannot_support_critical(self):
        # 재현: url="https://", 제목·관련 설명 공백인 출처 하나로 hold_recommended가 나왔다.
        draft = with_findings(event_finding(source(url="https://", title="", relevance=""), severity="critical"))
        self.assertTrue(self.errors_for(draft))

    def test_hostless_or_blank_fields_rejected(self):
        for bad in (source(url="https://"), source(url="https:///path"), source(title="   "), source(relevance=" ")):
            with self.subTest(bad=bad):
                self.assertTrue(self.errors_for(with_findings(event_finding(bad))))

    def test_valid_source_accepted(self):
        report, errors = run(with_findings(event_finding(source())))
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "review_required")

    def test_source_after_publish_is_not_evidence(self):
        # 재현: 공개 12-10 19시 KST, 검색 18시, 유일한 기사 12-11 19시 → review_required가 나왔다.
        self.assertIn("current_event", self.errors_for(
            with_findings(event_finding(source(published_at="2026-12-11T19:00:00+09:00")))))

    def test_source_after_search_time_is_not_evidence(self):
        # 공개 전이지만 검색 시각(18:00) 뒤에 게시된 자료.
        self.assertTrue(self.errors_for(
            with_findings(event_finding(source(published_at="2026-12-10T18:30:00+09:00")))))

    def test_late_source_kept_with_warning(self):
        late = source(url="https://example.com/late", published_at="2026-12-11T19:00:00+09:00")
        report, errors = run(with_findings(event_finding(source(), late)))
        self.assertEqual(errors, [])
        kept = report["findings"][0]["evidence"]
        self.assertEqual(len(kept), 2)
        self.assertTrue(any("판정 근거에서 제외" in w for w in kept[1]["warnings"]))
        self.assertFalse(any("판정 근거에서 제외" in w for w in kept[0]["warnings"]))

    def test_search_before_applies_to_past_evaluation(self):
        draft = with_findings(event_finding(source(published_at="2026-12-08")))
        draft["freshness"]["search_before"] = "2026-12-05T00:00:00+09:00"
        self.assertTrue(self.errors_for(draft))
        draft["findings"][0]["evidence"][0]["published_at"] = "2026-12-04"
        report, errors = run(draft)
        self.assertEqual(errors, [])

    def test_undated_source_excluded_under_search_before(self):
        draft = with_findings(event_finding(source(published_at=None)))
        draft["freshness"]["search_before"] = "2026-12-05T00:00:00+09:00"
        self.assertTrue(self.errors_for(draft))


class SearchRecordTests(unittest.TestCase):
    """이슈 #2-5: 검색 기록이 비어 있으면 판정하지 않는다."""

    def test_blank_queries_and_no_windows(self):
        # 재현: queries=["   "], windows_checked=[] → no_material_risk_found(신뢰도 high)였다.
        draft = base_draft()
        draft["freshness"]["queries"] = ["   "]
        draft["freshness"]["windows_checked"] = []
        report, errors = run(draft)
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertEqual(report["freshness"]["queries"], [])

    def test_missing_windows_reported(self):
        draft = base_draft()
        draft["freshness"]["windows_checked"] = ["24h"]
        report, _ = run(draft)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertTrue(any("72h, 7d" in x for x in report["limitations"]))

    def test_blank_queries_dropped_but_real_ones_kept(self):
        draft = base_draft()
        draft["freshness"]["queries"] = ["  ", " 화재 참사 "]
        report, _ = run(draft)
        # 원문 없이 부르면 검색어 내용은 확인할 수 없어 개수만 남긴다(ADR 0004).
        self.assertEqual(report["freshness"]["queries"], ["[원문 미확인 검색어]"])
        self.assertEqual(report["status"], "no_material_risk_found")


class EvidenceRuleTests(unittest.TestCase):
    def errors_for(self, draft):
        return rejection(draft)

    def test_current_event_without_evidence_rejected(self):
        f = finding("F001", "high", basis="current_event")
        f["evidence"] = []
        self.assertIn("current_event", self.errors_for(with_findings(f)))

    def test_ambiguity_without_alternative_reading_rejected(self):
        f = finding("F001", "medium")
        f["basis"] = {"type": "textual_ambiguity", "alternative_reading": "  "}
        self.assertIn("alternative_reading", self.errors_for(with_findings(f)))

    def test_missing_basis_rejected_by_schema(self):
        f = finding("F001", "medium")
        del f["basis"]
        self.assertIn("basis", self.errors_for(with_findings(f)))

    def test_unknown_finding_reference_rejected(self):
        draft = base_draft()
        draft["dimensions"]["sensitivity"]["finding_ids"] = ["F009"]
        self.assertIn("F009", self.errors_for(draft))

    def test_high_level_needs_finding(self):
        draft = base_draft()
        draft["dimensions"]["sensitivity"]["level"] = 2
        self.assertIn("level 2", self.errors_for(draft))

    def test_duplicate_ids_rejected(self):
        self.assertIn("중복", self.errors_for(with_findings(finding("F001", "low"), finding("F001", "low"))))

    def test_location_bounds(self):
        f = finding("F001", "low")
        f["location"] = {"line_start": 5, "line_end": 3}
        self.assertIn("line_end", self.errors_for(with_findings(f)))
        f["location"] = {"line_start": 1, "line_end": 99}
        self.assertIn("줄 수", self.errors_for(with_findings(f)))

    def test_wrong_level_type_rejected_before_compute(self):
        draft = base_draft()
        draft["dimensions"]["factuality"]["level"] = "2"
        self.assertIn("level", self.errors_for(draft))

    def test_level_out_of_range_rejected(self):
        draft = base_draft()
        draft["dimensions"]["factuality"]["level"] = 4
        self.assertIn("level", self.errors_for(draft))

    def test_non_kr_market_needs_timezone(self):
        draft = base_draft()
        draft["market"] = "US"
        draft["freshness"]["as_of"] = "2026-12-10T18:00:00"
        self.assertTrue(self.errors_for(draft))

    def test_check_rules_passes_example(self):
        self.assertEqual(check_rules(load_json(EXAMPLE_DRAFT)), [])


class ComputedFieldTests(unittest.TestCase):
    def test_agent_supplied_computed_fields_are_overwritten(self):
        draft = with_findings(finding("F001", "high"))
        draft.update(grade="평온", status="no_material_risk_found", max_severity="none")
        report, _ = run(draft)
        self.assertEqual(report["status"], "review_required")

    def test_missing_computed_fields_are_filled(self):
        draft = base_draft()
        for key in ("status", "grade", "max_severity", "confidence"):
            draft.pop(key)
        report, errors = run(draft)
        self.assertEqual(errors, [])
        self.assertEqual(validate(report), [])

    def test_idempotent_and_deduplicated(self):
        once, _ = run(base_draft())
        twice, _ = run(once)
        self.assertEqual(once, twice)
        self.assertEqual(len(twice["limitations"]), len(set(twice["limitations"])))

    def test_input_is_not_mutated(self):
        draft = base_draft()
        before = copy.deepcopy(draft)
        compute(draft)
        self.assertEqual(draft, before)

    def test_all_dimensions_present(self):
        self.assertEqual(set(base_draft()["dimensions"]), set(DIMENSION_LABELS))


class RecheckRegressionTests(unittest.TestCase):
    """6a6cd1d 재검증(Codex)에서 다시 뚫린 입력의 변형."""

    def errors_for(self, draft):
        return rejection(draft)

    # 1. 출처 URL
    BAD_URLS = [
        "https://news example.org/story",       # 호스트에 공백
        "https://example.org:invalid/story",    # 숫자가 아닌 포트
        "https://example.org:99999/story",      # 범위 밖 포트
        "https://[broken/story",                # 깨진 IPv6 (urlparse 예외)
        "https://exa_mple.org/story",           # 호스트에 허용되지 않는 문자
        "https://-bad-.org/story",
        "https://example.org\u200b/story",      # 보이지 않는 문자
    ]

    def test_malformed_url_cannot_support_critical(self):
        for url in self.BAD_URLS:
            with self.subTest(url=url):
                draft = with_findings(event_finding(source(url=url), severity="critical"))
                self.assertIn("current_event", self.errors_for(draft))

    def test_valid_url_variants_accepted(self):
        for url in ["https://example.org:8443/story", "http://[2001:db8::1]/x", "https://한국.kr/기사", "https://EXAMPLE.org./a"]:
            with self.subTest(url=url):
                report, errors = run(with_findings(event_finding(source(url=url), severity="critical")))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "hold_recommended")

    # 2. 같은 순간이면 어떤 오프셋으로 적어도 같은 판정
    def us_draft(self, published_at: str) -> dict:
        draft = with_findings(event_finding(source(published_at=published_at), severity="critical"))
        draft["market"] = "US"
        draft["timing"]["publish_at"] = "2026-12-12T19:00:00-05:00"
        draft["freshness"]["as_of"] = "2026-12-12T18:00:00-05:00"
        return draft

    def test_search_before_same_instant_any_offset(self):
        for cutoff in ("2026-12-10T02:00:00Z", "2026-12-09T21:00:00-05:00", "2026-12-10T11:00:00+09:00"):
            with self.subTest(search_before=cutoff):
                draft = self.us_draft("2026-12-10")
                draft["freshness"]["search_before"] = cutoff
                self.assertIn("current_event", self.errors_for(draft))
                draft["findings"][0]["evidence"][0]["published_at"] = "2026-12-09"
                report, errors = run(draft)
                self.assertEqual(errors, [])

    def test_as_of_same_instant_any_offset(self):
        for as_of in ("2026-12-10T02:00:00Z", "2026-12-09T21:00:00-05:00"):
            with self.subTest(as_of=as_of):
                draft = self.us_draft("2026-12-10")
                draft["freshness"]["as_of"] = as_of
                self.assertIn("current_event", self.errors_for(draft))

    def test_unreadable_date_is_not_treated_as_unknown(self):
        # US 대상에서 시간대 없는 공개 뒤 시각은 "미상"이 아니라 읽을 수 없는 날짜다.
        self.assertIn("current_event", self.errors_for(self.us_draft("2026-12-12T11:00:00")))
        self.assertIn("current_event", self.errors_for(self.us_draft("12/09/2026")))

    def test_datetime_cutoff_compared_as_utc_instant(self):
        draft = self.us_draft("2026-12-10T01:59:59Z")
        draft["freshness"]["search_before"] = "2026-12-09T21:00:00-05:00"
        report, errors = run(draft)
        self.assertEqual(errors, [])
        draft["findings"][0]["evidence"][0]["published_at"] = "2026-12-10T11:00:01+09:00"
        self.assertTrue(self.errors_for(draft))

    # 3. 소수 초 (Python 3.10 회귀)
    def test_fractional_seconds_accepted(self):
        for frac in (".1", ".12", ".1234", ".123456", ".123456789"):
            with self.subTest(frac=frac):
                draft = base_draft()
                draft["analyzed_at"] = f"2026-12-10T18:00:00{frac}+09:00"
                draft["freshness"]["as_of"] = f"2026-12-10T18:00:00{frac}+09:00"
                report, errors = run(draft)
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "no_material_risk_found")

    # 4. 보이지 않는 문자만 있는 검색어
    def test_invisible_queries_ignored(self):
        for q in ("\u200b", "\u200b\u00a0\t", "\ufeff", "\u2060 \u3000"):
            with self.subTest(q=repr(q)):
                draft = base_draft()
                draft["freshness"]["queries"] = [q]
                report, errors = run(draft)
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "insufficient_evidence")
                self.assertEqual(report["freshness"]["queries"], [])

    def test_invisible_title_or_relevance_rejected(self):
        for kw in ({"title": "\u200b"}, {"relevance": "\u200b\u200c"}):
            with self.subTest(kw=kw):
                self.assertTrue(self.errors_for(with_findings(event_finding(source(**kw)))))


def with_coverage(draft: dict, **coverage) -> dict:
    draft["coverage"] = coverage
    return draft


def with_media(draft: dict, kind: str) -> dict:
    """기준 문서를 전사(transcript)로 보고 미디어 한 개(M001)를 붙인다. 파생 문서 해시는 기준 문서와 같다."""
    media = {"id": "M001", "kind": kind, "path": f"media/a.{kind}", "sha256": "a" * 64}
    if kind == "image":
        media.update(width=10, height=10)
    draft["input"].update(kind="transcript", media=[media], derived_from={
        "media_ids": ["M001"], "document_sha256": draft["input"]["sha256"], "tool": "example-asr",
        "tool_version": None, "model": None, "model_version": None, "created_at": "2026-12-10T09:00:00+09:00"})
    return draft


FULL = [{"start_ms": 0, "end_ms": 60000}]
GAP = [{"start_ms": 0, "end_ms": 30000}, {"start_ms": 40000, "end_ms": 60000}]


class CoverageStatusTests(unittest.TestCase):
    """이슈 #44 완료 기준 ③: 검토 범위가 부족한 초안에서 "위험 없음"(no_material_risk_found)이 나오지 않는다(ADR 0010).

    범위가 부족하다: 본 구간의 합이 0~duration_ms를 다 덮지 못하거나, scenes_reviewed가 scenes_total보다 작다.
    """

    def status(self, draft) -> dict:
        report, errors = run(draft)
        self.assertEqual(errors, [])
        return report

    def test_gap_in_time_coverage_blocks_no_risk(self):
        report = self.status(with_coverage(base_draft(), duration_ms=60000, reviewed_ranges=GAP))
        self.assertEqual((report["status"], report["grade"], report["confidence"]), ("insufficient_evidence", None, "low"))
        self.assertEqual(report["coverage"]["unreviewed_ranges"], [{"start_ms": 30000, "end_ms": 40000}])
        self.assertIs(report["coverage"]["complete"], False)
        self.assertTrue(any("보지 않은 구간 00:30-00:40" in x for x in report["limitations"]))

    def test_fewer_scenes_reviewed_blocks_no_risk(self):
        report = self.status(with_coverage(base_draft(), scenes_total=6, scenes_reviewed=4))
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertNotIn("unreviewed_ranges", report["coverage"])
        self.assertTrue(any("본 장면 4/6" in x for x in report["limitations"]))

    def test_nothing_reviewed_is_a_gap(self):
        report = self.status(with_coverage(base_draft(), duration_ms=1000, reviewed_ranges=[]))
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertEqual(report["coverage"]["unreviewed_ranges"], [{"start_ms": 0, "end_ms": 1000}])

    def test_low_finding_with_gap_is_not_no_risk(self):
        report = self.status(with_coverage(with_findings(finding("F001", "low")), duration_ms=60000, reviewed_ranges=GAP))
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertEqual(report["max_severity"], "low")

    def test_complete_coverage_keeps_no_risk(self):
        # 겹치는 구간도 합쳐 본다. 장면 수가 같으면 전체다.
        ranges = [{"start_ms": 0, "end_ms": 35000}, {"start_ms": 30000, "end_ms": 60000}]
        report = self.status(with_coverage(base_draft(), duration_ms=60000, reviewed_ranges=ranges,
                                           scenes_total=3, scenes_reviewed=3))
        self.assertEqual(report["status"], "no_material_risk_found")
        self.assertEqual(report["coverage"]["unreviewed_ranges"], [])
        self.assertIs(report["coverage"]["complete"], True)
        self.assertFalse(any("검토 범위가 전체가 아니다" in x for x in report["limitations"]))

    def test_found_risk_is_not_hidden_by_gap(self):
        # 본 범위에서 찾은 위험은 그대로 둔다. 범위가 모자라다는 한계는 남는다.
        for severity, expected in (("medium", "review_required"), ("high", "review_required"),
                                   ("critical", "hold_recommended")):
            with self.subTest(severity=severity):
                draft = with_coverage(with_findings(finding("F001", severity)), duration_ms=60000, reviewed_ranges=GAP)
                report = self.status(draft)
                self.assertEqual(report["status"], expected)
                self.assertTrue(any("검토 범위가 전체가 아니다" in x for x in report["limitations"]))

    def test_manual_review_reason_with_gap_stays_insufficient(self):
        # 검색을 못 한 경우와 같은 순서: 범위가 모자라 판단을 보류하고, 수동 검토 표시는 남긴다.
        draft = with_coverage(base_draft(), duration_ms=60000, reviewed_ranges=GAP)
        draft["manual_review"]["reasons"] = ["personal_information"]
        report = self.status(draft)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertTrue(report["manual_review"]["required"])

    def test_agent_supplied_coverage_results_are_recomputed(self):
        draft = with_coverage(base_draft(), duration_ms=60000, reviewed_ranges=GAP, unreviewed_ranges=[], complete=True)
        report = self.status(draft)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIs(report["coverage"]["complete"], False)

    def test_without_coverage_nothing_changes(self):
        report = self.status(base_draft())
        self.assertEqual(report["status"], "no_material_risk_found")
        self.assertNotIn("coverage", report)

    def test_audio_or_video_without_time_coverage_is_not_complete(self):
        # 음성·영상이 있는데 시간 범위를 적지 않으면 전체를 본 것으로 치지 않는다(검증 1회차 완료 기준 ③의 틈).
        for kind in ("audio", "video"):
            with self.subTest(kind=kind, coverage="없음"):
                report = self.status(with_media(base_draft(), kind))
                self.assertEqual((report["status"], report["grade"]), ("insufficient_evidence", None))
                self.assertNotIn("coverage", report)
                self.assertTrue(any("검토한 시간 범위(coverage.duration_ms, reviewed_ranges)가 없다" in x
                                    for x in report["limitations"]))
            with self.subTest(kind=kind, coverage="장면 수만"):
                draft = with_coverage(with_media(base_draft(), kind), scenes_total=1, scenes_reviewed=1)
                report = self.status(draft)
                self.assertEqual(report["status"], "insufficient_evidence")
                self.assertIs(report["coverage"]["complete"], False)
        report = self.status(with_coverage(with_media(base_draft(), "video"), duration_ms=60000, reviewed_ranges=FULL))
        self.assertEqual(report["status"], "no_material_risk_found")
        self.assertIs(report["coverage"]["complete"], True)

    def test_subtitle_or_still_image_keeps_coverage_optional(self):
        draft = with_media(base_draft(), "image")
        draft["input"]["kind"] = "subtitle"
        del draft["input"]["derived_from"]
        report = self.status(draft)
        self.assertEqual(report["status"], "no_material_risk_found")

    def test_coverage_values_are_reported_as_draft_records(self):
        report = self.status(with_coverage(base_draft(), duration_ms=60000, reviewed_ranges=FULL))
        self.assertIn("검토 범위(coverage)의 전체 길이, 본 구간, 장면 수는 초안에 적힌 기록이다.", " ".join(report["limitations"]))

    def test_invalid_coverage_rejected(self):
        cases = {
            "end_ms가 start_ms보다 크지 않다": dict(duration_ms=60000, reviewed_ranges=[{"start_ms": 5000, "end_ms": 5000}]),
            "전체 길이(coverage.duration_ms)를 넘는다": dict(duration_ms=60000, reviewed_ranges=[{"start_ms": 0, "end_ms": 60001}]),
            "scenes_reviewed가 scenes_total보다 크다": dict(scenes_total=2, scenes_reviewed=3),
            "필수 키 'reviewed_ranges'": dict(duration_ms=60000),
            "필수 키 'scenes_total'": dict(),
        }
        for expected, coverage in cases.items():
            with self.subTest(expected=expected):
                report, errors = run(with_coverage(base_draft(), **coverage))
                self.assertIsNone(report)
                self.assertIn(expected, " ".join(errors))



class MachineIdentifierBasisTests(unittest.TestCase):
    """이미지 입력(ADR 0013 6절): 옮겨 적은 글자의 확정 식별자가 인용 범위에 든 줄 위치 지적은 근거 유형과 관계없이
    human_check가 없으면 high로 제한된다(검증 1회차 발견 1). 자세한 경우는 tests/test_image.py의 BasisBypassTests."""

    EX = SKILL_DIR / "examples"

    def card(self, basis: dict, **extra) -> dict:
        draft = load_json(self.EX / "image-card.draft.json")
        draft["findings"][0].update(basis=basis, **extra)
        report, errors = run(draft, load_json(self.EX / "image-card.extract.json"),
                             (self.EX / "image-card.text.md").read_bytes(),
                             {"image-card.png": (self.EX / "image-card.png").read_bytes()})
        self.assertEqual(errors, [])
        return report

    def test_basis_change_does_not_hold_without_human_check(self):
        ambiguity = {"type": "textual_ambiguity", "alternative_reading": "가게 번호 또는 개인 연락처로 읽힌다."}
        report = self.card(ambiguity)
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))
        media = load_json(self.EX / "image-card.draft.json")["input"]["media"][0]
        check = {"media_id": "M001", "media_sha256": media["sha256"], "checked_by": "작성자 본인"}
        report = self.card(ambiguity, human_check=check)
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("hold_recommended", "critical"))

    def test_location_off_by_one_does_not_hold(self):
        # 검증 2회차 발견 1: 인용(CALL [전화번호])은 그대로 두고 위치만 6행으로 옮겨도 high다. 자세한 경우는
        # tests/test_image.py의 UnconfirmedIdentifierTests.
        for basis in ({"type": "textual_ambiguity", "alternative_reading": "가게 번호 또는 개인 연락처로 읽힌다."},
                      {"type": "current_event"}):
            with self.subTest(basis=basis["type"]):
                extra = {"evidence": load_json(self.EX / "spend-10m.draft.json")["findings"][0]["evidence"][:1]} \
                    if basis["type"] == "current_event" else {}
                report = self.card(basis, location={"line_start": 6, "line_end": 6}, **extra)
                self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))

    def test_masked_quote_off_by_one_does_not_hold(self):
        # 검증 3회차 차단 1: 별표 가림·띄어 쓴 번호 인용을 6행으로 지정해도 high다(문서 전체 대조).
        ambiguity = {"type": "textual_ambiguity", "alternative_reading": "가게 번호 또는 개인 연락처로 읽힌다."}
        for excerpt in ("CALL 010-****-****", "CALL 010 - 1234 - 5678"):
            with self.subTest(excerpt=excerpt):
                report = self.card(ambiguity, excerpt=excerpt, location={"line_start": 6, "line_end": 6})
                self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))
                self.assertEqual(report["findings"][0]["excerpt"], "CALL [전화번호]")


if __name__ == "__main__":
    unittest.main()
