"""출처 검사 허용 목록(URL, 날짜·시각)과 출처별 오류 격리 회귀 테스트.

Codex 3차 검증(768dadb)의 재현 입력과 경계값을 표로 둔다. 같은 표를 normalize와
calculate 양쪽에 흘려, 두 단계가 같은 규칙으로 판단하는지도 본다.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from calculate_status import run  # noqa: E402
from generate_report import render  # noqa: E402
from narak_lib import (  # noqa: E402
    KST,
    load_json,
    load_schema,
    parse_datetime,
    parse_source_time,
    url_problem,
    validate,
)
from search_support import normalize  # noqa: E402
from test_status import event_finding, source, with_findings  # noqa: E402

PUBLISH = datetime(2026, 12, 10, 9, 0, tzinfo=KST)
RETRIEVED = "2026-12-10T08:00:00+09:00"

VALID_URLS = [
    "https://example.org/news",
    "https://example.org",
    "HTTPS://Example.ORG/news",  # scheme·호스트 대소문자 무관
    "http://example.org:8443/a",
    "https://example.org./a",  # 끝 점(FQDN)
    "https://a-b.example/x",
    "https://" + "a" * 63 + ".example/x",  # 라벨 63자
    "https://192.0.2.1/x",
    "https://[2001:db8::1]/x",
    "https://[2001:db8::1]:8443/x",
    "https://[::ffff:192.0.2.1]/x",
    "https://bücher.example/a",  # 정상 IDN
    "https://xn--bcher-kva.example/a",  # 같은 IDN의 punycode
    "https://한국.kr/기사",
    "https://reader@example.org/a",  # 사용자 정보
    "https://reader:secret@example.org:443/a",
]

INVALID_URLS = [
    "https://192.0.2.999/news",  # Codex: 숫자·점 호스트는 IP 규칙으로만
    "https://1.2.3/x",
    "https://01.2.3.4/x",
    "https://192.0.2.1./x",
    "https://0x7f.1/x",  # 숫자 TLD: 브라우저는 IPv4로 읽는다
    "https://example.123/x",
    "https://xn--a.example/report",  # Codex: punycode가 정상으로 풀리지 않음
    "https://xn--zz.example/x",
    "https://ab--cd.example/x",  # 3~4번째 하이픈은 xn--만
    "https://%65xample.org/x",  # Codex: 퍼센트 인코딩 호스트
    "https://exa_mple.org/x",
    "https://-bad-.example/x",
    "https://a..b/x",
    "https://" + "a" * 64 + ".example/x",  # 라벨 64자
    "https://" + ".".join(["a" * 63] * 4) + "/x",  # 전체 253자 초과
    "https://exa mple.org/x",
    "https://exa​mple.org/x",  # U+200B
    "https://example.org⁠/x",  # U+2060
    "https://example.org:invalid/x",
    "https://example.org:65536/x",
    "https://example.org:0/x",
    "https://example.org:/x",  # 빈 포트(파이썬 버전마다 다르게 읽는다)
    "https://example.org:１２/x",  # 전각 숫자 포트
    "https://example。org/x",  # 유니코드 마침표
    "https://́news.example/article",  # Codex: 결합 부호(U+0301)로 시작하는 라벨
    "https://news.́example/article",
    "https://xn--" + "́a".encode("punycode").decode("ascii") + ".example/x",  # 푼 값이 결합 부호로 시작
    "https://[broken/x",
    "https://[2001:db8::1]x/x",
    "https://[fe80::1%25eth0]/x",  # zone id
    "https://[v1.abc]/x",
    "https://[192.0.2.1]/x",
    "https:///path",
    "https://user@/x",
    "ftp://example.org/x",
    "javascript:alert(1)",
    "example.org/x",
    "",
    None,
    123,
]

VALID_TIMES = [
    ("2026-12-10", date(2026, 12, 10)),
    ("2026-12-10T18:00:00Z", datetime(2026, 12, 10, 18, tzinfo=timezone.utc)),
    ("2026-12-10t18:00:00z", datetime(2026, 12, 10, 18, tzinfo=timezone.utc)),
    ("2026-12-10T18:00:00+09:00", datetime(2026, 12, 10, 9, tzinfo=timezone.utc)),
    ("2026-12-10T18:00:00.123456789-05:00", datetime(2026, 12, 10, 23, 0, 0, 123456, tzinfo=timezone.utc)),
    ("1900-01-01", date(1900, 1, 1)),  # 연도 하한
    ("2999-12-31", date(2999, 12, 31)),  # 연도 상한
    ("1900-01-01T00:00:00+23:59", datetime(1899, 12, 31, 0, 1, tzinfo=timezone.utc)),
    ("2999-12-31T23:59:59-23:59", datetime(3000, 1, 1, 23, 58, 59, tzinfo=timezone.utc)),
]

INVALID_TIMES = [
    "2026-12-10Z",  # Codex: 날짜에 오프셋
    "2026-12-10\n",  # Codex: 끝 LF ($는 마지막 개행 앞에서도 맞는다)
    "2026-12-10T18:00:00+09:00\n",
    "2026-12-10\r\n",
    "2026-12-10+00:00",  # Codex
    "2026-12-10T18:00+09:00",  # 초 없음
    "2026-12-10T18:00:00",  # 시간대 없음
    "2026-12-10 18:00:00+09:00",
    "2026-12-10T18:00:00+0900",
    "2026-12-10T18:00:00+24:00",
    "2026-12-10T24:00:00Z",
    "2026-12-10T18:00:60Z",
    "0001-01-01T00:00:00+01:00",  # Codex: OverflowError로 normalize 전체가 실패했다
    "0001-01-01",
    "1899-12-31",
    "1899-12-31T23:59:59Z",
    "3000-01-01",
    "3000-01-01T00:00:00Z",
    "2026-02-30",
    "2026-12-1",
    "２０２６-12-10",  # 전각 숫자
    "12/09/2026",
    "yesterday",
    "",
    20261209,
    [],
    {},
]


class UrlAllowlistTests(unittest.TestCase):
    def test_valid_urls(self):
        for url in VALID_URLS:
            with self.subTest(url=url):
                self.assertIsNone(url_problem(url))

    def test_invalid_urls(self):
        for url in INVALID_URLS:
            with self.subTest(url=url):
                self.assertIsNotNone(url_problem(url))

    def test_normalize_and_calculate_agree(self):
        # 같은 URL을 두 단계가 같게 판단한다: 받으면 normalize 결과로 critical 판정까지 가고, 막으면 둘 다 뺀다.
        for url in VALID_URLS + INVALID_URLS:
            with self.subTest(url=url):
                src = {"url": url, "title": "t", "relevance": "r", "published_at": "2026-12-08"}
                out = normalize([src], PUBLISH, RETRIEVED)
                accepted = url_problem(url) is None
                self.assertEqual(len(out["evidence"]), int(accepted))
                self.assertEqual(len(out["excluded"]), int(not accepted))
                ev = out["evidence"][0] if accepted else {**source(), "url": url}
                report, errors = run(with_findings(event_finding(ev, severity="critical")))
                if accepted:
                    self.assertEqual(errors, [])
                    self.assertEqual(report["status"], "hold_recommended")
                else:
                    self.assertIsNone(report)
                    self.assertTrue(any("current_event" in e for e in errors), errors)


class DateAllowlistTests(unittest.TestCase):
    def test_valid_times(self):
        for value, expected in VALID_TIMES:
            with self.subTest(value=value):
                parsed = parse_source_time(value)
                self.assertEqual(type(parsed), type(expected))
                if isinstance(parsed, datetime):
                    self.assertEqual(parsed.astimezone(timezone.utc), expected)
                else:
                    self.assertEqual(parsed, expected)

    def test_invalid_times(self):
        for value in INVALID_TIMES:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_source_time(value)

    def test_every_date_field_uses_the_allowlist(self):
        for key in ("published_at", "event_date"):
            for value in INVALID_TIMES:
                with self.subTest(key=key, value=value):
                    src = {"url": "https://example.org/a", "title": "t", "relevance": "r", key: value}
                    out = normalize([src], PUBLISH, RETRIEVED)
                    self.assertEqual(out["evidence"], [])
                    self.assertIn("읽을 수 없다", out["excluded"][0]["reason"])
                    self.assert_calculate_drops(key, value)

    def test_retrieved_at_must_be_rfc3339(self):
        for value in INVALID_TIMES + ["2026-12-10"]:
            with self.subTest(value=value):
                src = {"url": "https://example.org/a", "title": "t", "relevance": "r", "retrieved_at": value}
                out = normalize([src], PUBLISH, RETRIEVED)
                self.assertEqual(out["evidence"], [])
                self.assertIn("retrieved_at", out["excluded"][0]["reason"])
                self.assert_calculate_drops("retrieved_at", value)

    def assert_calculate_drops(self, key, value):
        # 계산 단계도 같은 값을 받은 단독 critical 근거를 빼서, 공개 보류가 아니라 근거 없음 오류가 된다.
        report, errors = run(with_findings(event_finding({**source(), key: value}, severity="critical")))
        self.assertIsNone(report)
        self.assertTrue(any("current_event" in e for e in errors), errors)

    def test_draft_level_time_rejects_out_of_range_year(self):
        for value in ("0001-01-01T00:00:00+01:00", "3000-01-01T00:00:00Z", "1899-12-31"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_datetime(value)

    def test_codex_us_date_with_offset_is_unreadable(self):
        # Codex 재현: 미국 공개, search_before 이후 날짜를 "2026-12-10Z"로 적으면 hold가 나왔다.
        for published_at in ("2026-12-10Z", "2026-12-10+00:00"):
            with self.subTest(published_at=published_at):
                draft = with_findings(event_finding(source(published_at=published_at), severity="critical"))
                draft["market"] = "US"
                draft["timing"]["publish_at"] = "2026-12-12T19:00:00-05:00"
                draft["freshness"]["as_of"] = "2026-12-12T18:00:00-05:00"
                draft["freshness"]["search_before"] = "2026-12-10T02:00:00Z"
                report, errors = run(draft)
                self.assertIsNone(report)
                self.assertTrue(any("current_event" in e for e in errors), errors)


# 출처 하나만 깨진 경우들. 좋은 출처와 섞어 넣으면 깨진 것만 빠져야 한다.
BROKEN_FIELDS = [
    ("retrieved_at", "yesterday"),  # Codex
    ("event_date", []),  # Codex
    ("published_at", "0001-01-01T00:00:00+01:00"),  # Codex: OverflowError
    ("published_at", "2026-12-10Z"),
    ("published_at", 20261209),
    ("url", "https://192.0.2.999/news"),
    ("url", "https://xn--a.example/report"),
    ("url", ["https://example.org"]),
    ("title", 5),
    ("title", "​"),
    ("relevance", None),
]
# calculate에서만 의미가 있는 필드(evidence 스키마의 나머지).
BROKEN_REPORT_FIELDS = BROKEN_FIELDS + [
    ("window", "someday"),
    ("warnings", "not a list"),
    ("unexpected_key", "x"),
]


class PerSourceIsolationTests(unittest.TestCase):
    def good(self) -> dict:
        return {"url": "https://example.org/good", "title": "좋은 출처", "relevance": "관련",
                "published_at": "2026-12-08"}

    def test_normalize_isolates_each_broken_source(self):
        for key, value in BROKEN_FIELDS:
            with self.subTest(key=key, value=value):
                bad = {**self.good(), "url": "https://example.org/bad", key: value}
                out = normalize([self.good(), bad, "not an object", self.good()], PUBLISH, RETRIEVED)
                self.assertEqual(len(out["evidence"]), 2)
                self.assertEqual(len(out["excluded"]), 2)
                self.assertTrue(all(item["reason"] for item in out["excluded"]))

    def test_normalize_output_always_fits_schema(self):
        schema = load_schema()
        ev_schema = {**schema["$defs"]["evidence"], "$defs": schema["$defs"]}
        ex_schema = {**schema["$defs"]["excluded_source"], "$defs": schema["$defs"]}
        sources = [{**self.good(), key: value} for key, value in BROKEN_FIELDS]
        sources += [{**self.good(), "url": url} for url in VALID_URLS + INVALID_URLS]
        sources += [{**self.good(), "published_at": v} for v, _ in VALID_TIMES]
        out = normalize(sources, PUBLISH, RETRIEVED)
        for ev in out["evidence"]:
            self.assertEqual(validate(ev, ev_schema), [], ev)
        for ex in out["excluded"]:
            self.assertEqual(validate(ex, ex_schema), [], ex)

    def test_calculate_isolates_each_broken_source(self):
        for key, value in BROKEN_REPORT_FIELDS:
            with self.subTest(key=key, value=value):
                bad = {**source(url="https://example.org/bad"), key: value}
                draft = with_findings(event_finding(source(), bad, "not an object", severity="critical"))
                report, errors = run(draft)
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "hold_recommended")
                f = report["findings"][0]
                self.assertEqual([ev["url"] for ev in f["evidence"]], ["https://example.com/news/1"])
                self.assertEqual(len(f["excluded_evidence"]), 2)
                self.assertTrue(all(item["reason"] for item in f["excluded_evidence"]))
                self.assertIn("판정 근거에서 뺀 출처", render(report))

    def test_calculate_without_usable_source_is_rule_error(self):
        for key, value in BROKEN_REPORT_FIELDS:
            with self.subTest(key=key, value=value):
                draft = with_findings(event_finding({**source(), key: value}, severity="critical"))
                report, errors = run(draft)
                self.assertIsNone(report)
                self.assertTrue(any("current_event" in e for e in errors), errors)

    def test_draft_level_fields_still_fail_whole_run(self):
        cases = [
            ("timing", "publish_at", "yesterday"),
            ("timing", "publish_at", "0001-01-01T00:00:00+01:00"),
            ("freshness", "as_of", "0001-01-01T00:00:00+01:00"),
            ("freshness", "search_before", "2026-12-10Z"),
        ]
        for section, key, value in cases:
            with self.subTest(field=f"{section}.{key}", value=value):
                draft = with_findings(event_finding(source(), severity="critical"))
                draft[section][key] = value
                report, errors = run(draft)
                self.assertIsNone(report)
                self.assertTrue(errors)

    def test_cli_codex_repro_exit_codes(self):
        # Codex 재현: 좋은 출처 하나 + 깨진 출처 하나 → normalize 0(제외 1), calculate 0(hold).
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        with tempfile.TemporaryDirectory() as d:
            draft_path = Path(d) / "draft.json"
            draft_path.write_text(json.dumps(with_findings(event_finding(source(), severity="critical")),
                                             ensure_ascii=False), encoding="utf-8")
            for key, value in BROKEN_FIELDS[:3]:
                with self.subTest(key=key, value=value):
                    src_path, ev_path = Path(d) / "src.json", Path(d) / "ev.json"
                    src_path.write_text(json.dumps([self.good(), {**self.good(), key: value}]), encoding="utf-8")
                    res = subprocess.run(
                        [sys.executable, "scripts/search_support.py", "normalize", str(src_path),
                         "--draft", str(draft_path), "-o", str(ev_path)],
                        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    out = load_json(ev_path)
                    self.assertEqual((len(out["evidence"]), len(out["excluded"])), (1, 1))

                    draft = copy.deepcopy(load_json(draft_path))
                    draft["findings"][0]["evidence"] = [*out["evidence"], {**source(), key: value}]
                    calc_path = Path(d) / "calc.json"
                    calc_path.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
                    res = subprocess.run(
                        [sys.executable, "scripts/calculate_status.py", str(calc_path)],
                        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    report = json.loads(res.stdout)
                    self.assertEqual(report["status"], "hold_recommended")
                    self.assertEqual(len(report["findings"][0]["excluded_evidence"]), 1)


if __name__ == "__main__":
    unittest.main()
