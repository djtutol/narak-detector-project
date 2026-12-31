"""미디어 입력 형식(schema_version 0.7, 이슈 #44, ADR 0010): 위치 형식, 입력 종류와 파생 문서, 검토 범위, 표시.

이 단계는 형식, 스키마, 계산 단계의 검증, 보고서 표시만 다룬다. 미디어 파일 입력은 받지 않는다(extract_content.py는
이미지·음성·영상을 거절한다. 자막 파일(.srt, .vtt)은 #45부터 받는다: tests/test_subtitle.py). 예시와 시험 자료의 미디어 경로, 해시, 도구 이름은 모두 지어낸 값이다.
검토 범위가 상태에 주는 영향(완료 기준 ③)은 tests/test_status.py의 CoverageStatusTests에 있다.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from calculate_status import LIMIT_COPYRIGHT_SCOPE, LIMIT_DERIVED_DECLARED, LIMIT_DERIVED_VERIFIED, run  # noqa: E402
from extract_content import draft_skeleton, extract  # noqa: E402
from generate_report import location_text, render, summary  # noqa: E402
from narak_lib import load_json, load_schema, span_text, validate  # noqa: E402
from narak_text import mask_pii  # noqa: E402

EXAMPLES = SKILL_DIR / "examples"
MEDIA_DRAFT = EXAMPLES / "media-format.draft.json"
MEDIA_EXTRACT = EXAMPLES / "media-format.extract.json"
MEDIA_CONTENT = EXAMPLES / "media-format.transcript.md"
MEDIA_REPORT = EXAMPLES / "media-format.report.json"
# main 356057a·25d49dd(schema_version 0.6)에서 만든 텍스트 입력의 보고서. 두 커밋의 출력은 같다.
FIXTURES = ROOT / "tests" / "fixtures" / "report-v0.6"


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def media_draft() -> dict:
    return load_json(MEDIA_DRAFT)


def media_run(draft: dict, raw: bytes | None = None) -> tuple[dict | None, list[str]]:
    return run(draft, load_json(MEDIA_EXTRACT), MEDIA_CONTENT.read_bytes() if raw is None else raw)


class ExampleFormatTests(unittest.TestCase):
    """완료 기준 ①: 새 위치 형식과 검토 범위 필드가 스키마와 예시에 있다."""

    def test_schema_has_location_kinds_and_coverage(self):
        schema = load_schema()
        defs = schema["$defs"]
        self.assertEqual(schema["properties"]["schema_version"]["const"], "0.11")  # 0.11: 남의 저작물 확인(ADR 0019)
        for name in ("location_lines", "location_time_range", "location_frame", "location_image_region",
                     "region", "media_file", "derived_from", "coverage"):
            self.assertIn(name, defs)
        self.assertEqual(defs["location_time_range"]["required"], ["kind", "start_ms", "end_ms"])
        self.assertEqual(set(defs["coverage"]["properties"]),
                         {"duration_ms", "reviewed_ranges", "scenes_total", "scenes_reviewed",
                          "unreviewed_ranges", "complete"})
        self.assertEqual(schema["properties"]["input"]["properties"]["kind"]["enum"],
                         ["text", "subtitle", "transcript", "image"])

    def test_example_uses_every_location_kind_and_coverage(self):
        report = load_json(MEDIA_REPORT)
        locations = [f["location"] for f in report["findings"]] + [w["location"] for w in report["withheld_findings"]]
        self.assertEqual({loc.get("kind", "lines") for loc in locations}, {"lines", "time_range", "frame", "image_region"})
        self.assertEqual(report["input"]["kind"], "transcript")
        self.assertIn("derived_from", report["input"])
        self.assertEqual(set(report["coverage"]), {"duration_ms", "reviewed_ranges", "scenes_total", "scenes_reviewed",
                                                   "unreviewed_ranges", "complete"})
        self.assertEqual(validate(report), [])
        self.assertEqual(validate(media_draft()), [])

    def test_committed_media_example_is_current(self):
        report, errors = media_run(media_draft())
        self.assertEqual(errors, [])
        self.assertEqual(report, load_json(MEDIA_REPORT))
        self.assertEqual(render(report), (EXAMPLES / "media-format.report.md").read_text(encoding="utf-8"))

    def test_media_example_with_jsonschema_if_available(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema 미설치(CI에서 실행)")
        jsonschema.validate(load_json(MEDIA_REPORT), load_schema())
        jsonschema.validate(media_draft(), load_schema())

    def test_media_example_hashes_are_synthetic_and_document_hash_matches(self):
        draft = media_draft()
        self.assertEqual(draft["input"]["derived_from"]["document_sha256"],
                         hashlib.sha256(MEDIA_CONTENT.read_bytes()).hexdigest())
        self.assertTrue(any("지어낸 값" in x for x in draft["limitations"]))


class TextRegressionTests(unittest.TestCase):
    """완료 기준 ②: 텍스트 입력의 보고서는 스키마 버전 필드 말고는 전과 같다.

    시험 자료는 main(schema_version 0.6)이 같은 초안으로 만든 보고서 JSON, Markdown, 결과 요약, 표준 오류다.
    0.6 초안은 고치지 않고 계산할 수 있어야 하므로(ADR 0010) 초안의 버전을 0.6으로 둔 것과 0.7로 바꾼 것을 모두 본다.
    그 뒤의 버전(0.8 ADR 0013, 0.9 ADR 0017, 0.10 ADR 0018)도 이전 초안을 고치지 않고 받으므로 버전만 바꾼 것을 모두 본다. 보고서는 0.11이다.
    예시 초안은 0.11부터 남의 저작물 확인 칸(copyright_check)이 있다. 이전 버전의 초안에는 이 칸이 없었으므로 칸을 빼고 본다(ADR 0019).
    0.11 초안에 "찾지 못함"을 적으면 그 칸, 한계 한 줄, 보고서의 절과 요약 한 줄만 더해진다(test_v011_draft_adds_only_the_copyright_record).
    """

    CASES = {
        "spend-10m": ("examples/spend-10m.draft.json", "examples/spend-10m.extract.json", "examples/spend-10m.md"),
        "no-search": ("examples/no-search.draft.json", "examples/spend-10m.extract.json", "examples/spend-10m.md"),
        "spend-10m.no-content": ("examples/spend-10m.draft.json", "examples/spend-10m.extract.json", None),
        "pii": (FIXTURES / "pii.draft.json", FIXTURES / "pii.extract.json", FIXTURES / "pii.md"),
    }

    def check(self, name: str, version: str) -> None:
        draft_path, extract_path, content_path = self.CASES[name]
        draft = load_json(SKILL_DIR / draft_path)
        draft["schema_version"] = version
        draft.pop("copyright_check", None)
        raw = (SKILL_DIR / content_path).read_bytes() if content_path else None
        report, errors = run(draft, load_json(SKILL_DIR / extract_path), raw)
        self.assertEqual(errors, [])
        expected = load_json(FIXTURES / f"{name}.report.json")
        self.assertEqual(expected["schema_version"], "0.6")
        self.assertEqual(report["schema_version"], "0.11")
        self.assertEqual({**report, "schema_version": "0.6"}, expected)
        self.assertEqual(render(report), (FIXTURES / f"{name}.report.md").read_text(encoding="utf-8"))
        self.assertEqual(summary(report), summary(expected))

    def test_reports_equal_except_schema_version(self):
        for name in self.CASES:
            for version in ("0.6", "0.7", "0.8", "0.9", "0.10"):
                with self.subTest(case=name, draft_version=version):
                    self.check(name, version)

    def test_v011_draft_adds_only_the_copyright_record(self):
        # 남의 저작물을 찾지 못했다고 적은 0.11 초안: 판정과 다른 출력은 그대로이고 그 기록만 더해진다(ADR 0019).
        for name in self.CASES:
            with self.subTest(case=name):
                draft_path, extract_path, content_path = self.CASES[name]
                draft = load_json(SKILL_DIR / draft_path)
                draft.update(schema_version="0.11", copyright_check={"result": "none_seen", "finding_ids": []})
                raw = (SKILL_DIR / content_path).read_bytes() if content_path else None
                report, errors = run(draft, load_json(SKILL_DIR / extract_path), raw)
                self.assertEqual(errors, [])
                expected = load_json(FIXTURES / f"{name}.report.json")
                self.assertEqual(report.pop("copyright_check"), {"result": "none_seen", "finding_ids": []})
                self.assertIn(str(LIMIT_COPYRIGHT_SCOPE), report["limitations"])
                report["limitations"].remove(str(LIMIT_COPYRIGHT_SCOPE))
                self.assertEqual({**report, "schema_version": "0.6"}, expected)
                with_record = {**report, "copyright_check": {"result": "none_seen", "finding_ids": []}}
                old_lines, new_lines = summary(expected).splitlines(), summary(with_record).splitlines()
                self.assertEqual([x for x in new_lines if not x.startswith("- 남의 저작물 확인: ")], old_lines)

    def test_cli_legacy_draft_same_stderr_and_summary(self):
        # 0.6 초안 파일 그대로 CLI로 계산하고 보고서를 만든다. 종료 코드, 표준 오류, 결과 요약이 main과 같다.
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "r.json"
            res = cli("scripts/calculate_status.py", str(FIXTURES / "pii.draft.json"), "--extract",
                      str(FIXTURES / "pii.extract.json"), "--content", str(FIXTURES / "pii.md"), "-o", str(out))
            self.assertEqual((res.returncode, res.stdout), (0, ""))
            self.assertEqual(res.stderr, (FIXTURES / "pii.calc.stderr.txt").read_text(encoding="utf-8"))
            self.assertEqual({**load_json(out), "schema_version": "0.6"}, load_json(FIXTURES / "pii.report.json"))
            res = cli("scripts/generate_report.py", str(out), "-o", str(Path(d) / "r.md"))
            self.assertEqual((res.returncode, res.stderr), (0, ""))
            self.assertEqual(res.stdout, (FIXTURES / "pii.summary.txt").read_text(encoding="utf-8"))

    def test_draft_skeleton_has_no_media_fields(self):
        skeleton = draft_skeleton(extract(SKILL_DIR / "examples" / "spend-10m.md"), {
            "analyzed_at": "2026-12-09T10:00:00+09:00", "publish_at": "2026-12-10T09:00:00+09:00",
            "publish_at_assumed": False, "timezone_assumed": False, "market": "KR", "platform": "x", "audience": None})
        self.assertEqual(skeleton["schema_version"], "0.11")
        self.assertEqual(set(skeleton["input"]), {"path", "line_count", "sha256"})
        self.assertNotIn("coverage", skeleton)

    def test_older_drafts_still_rejected(self):
        draft = load_json(EXAMPLES / "spend-10m.draft.json")
        draft["schema_version"] = "0.5"
        report, errors = run(draft)
        self.assertIsNone(report)
        self.assertEqual(errors, ["$.schema_version: '0.5'는 '0.11'여야 한다"])

    def test_media_files_still_rejected_by_extractor(self):
        # .srt와 .vtt는 #45부터 받는다(tests/test_subtitle.py). 이미지(.png)는 #46부터 --image로 받고, 위치 인자로 넘기면
        # 같은 종료 코드 2로 --image를 쓰라고 안내한다(tests/test_image.py).
        for suffix in (".mp3", ".mp4"):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as d:
                path = Path(d) / f"x{suffix}"
                path.write_text("1\n00:00:01,000 --> 00:00:02,000\n안녕\n", encoding="utf-8")
                res = cli("scripts/extract_content.py", str(path))
                self.assertEqual((res.returncode, res.stdout), (2, ""))
                self.assertIn("아직 지원하지 않는다", res.stderr)


class DerivedDocumentTests(unittest.TestCase):
    """완료 기준 ④: 파생 문서의 해시가 맞지 않으면 계산 단계가 실패한다."""

    MESSAGE = "파생 문서의 해시(input.derived_from.document_sha256)"

    def test_matching_hash_passes(self):
        report, errors = media_run(media_draft())
        self.assertEqual(errors, [])
        self.assertEqual(report["input"]["derived_from"]["document_sha256"], report["input"]["sha256"])

    def test_mismatched_hash_fails(self):
        draft = media_draft()
        draft["input"]["derived_from"]["document_sha256"] = "0" * 64
        report, errors = media_run(draft)
        self.assertIsNone(report)
        self.assertEqual(len(errors), 1)
        self.assertIn(self.MESSAGE, errors[0])

    def test_mismatched_hash_fails_without_content(self):
        # 원문을 읽지 못해도 선언값(input.sha256)과 대조해 실패한다.
        draft = media_draft()
        draft["input"]["derived_from"]["document_sha256"] = "0" * 64
        report, errors = run(draft, load_json(MEDIA_EXTRACT), None)
        self.assertIsNone(report)
        self.assertIn(self.MESSAGE, errors[0])

    def test_document_edited_after_tool_made_it_fails(self):
        # 도구가 만든 뒤 전사를 고치고 다시 추출하면 input.sha256은 새 문서와 맞지만 도구의 기록과 다르다.
        edited = MEDIA_CONTENT.read_bytes() + "진행자: 덧붙인 줄.\n".encode("utf-8")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "media-format.transcript.md"
            path.write_bytes(edited)
            extracted = extract(path)
        draft = media_draft()
        draft["input"].update(sha256=extracted["sha256"], line_count=extracted["line_count"])
        report, errors = run(draft, extracted, edited)
        self.assertIsNone(report)
        self.assertIn(self.MESSAGE, errors[0])

    def test_cli_exit_1_with_draft_line(self):
        draft = media_draft()
        draft["input"]["derived_from"]["document_sha256"] = "f" * 64
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "draft.json"
            p.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
            res = cli("scripts/calculate_status.py", str(p), "--extract", str(MEDIA_EXTRACT), "--content", str(MEDIA_CONTENT))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertTrue(res.stderr.startswith("draft: " + self.MESSAGE), res.stderr)
        self.assertEqual(len(res.stderr.splitlines()), 1)

    def test_transcript_and_image_need_derived_from(self):
        for kind in ("transcript", "image"):
            with self.subTest(kind=kind):
                draft = media_draft()
                draft["input"]["kind"] = kind
                del draft["input"]["derived_from"]
                report, errors = media_run(draft)
                self.assertIsNone(report)
                self.assertIn("필수 키 'derived_from'", " ".join(errors))


class MediaRuleTests(unittest.TestCase):
    """새 필드의 값은 계산 단계가 검증한다: 형식(스키마), 범위, 순서, 참조, 영역이 이미지 안인지."""

    def rejected(self, change) -> str:
        draft = media_draft()
        change(draft)
        report, errors = media_run(draft)
        self.assertIsNone(report, "초안이 받아들여졌다")
        return " ".join(errors)

    def finding(self, draft: dict, fid: str) -> dict:
        return next(f for f in draft["findings"] if f["id"] == fid)

    def test_time_range_rules(self):
        def loc(d):
            return self.finding(d, "F002")["location"]
        self.assertIn("F002: end_ms가 start_ms보다 크지 않다", self.rejected(lambda d: loc(d).update(start_ms=30000, end_ms=30000)))
        self.assertIn("F002: 시간 위치가 전체 길이(coverage.duration_ms)를 넘는다", self.rejected(lambda d: loc(d).update(end_ms=95001)))
        self.assertIn("F002: 시간 위치(time_range)는 input.kind가 subtitle이나 transcript일 때만 쓴다",
                      self.rejected(lambda d: d["input"].update(kind="text")))
        self.assertIn("$.findings[1].location.start_ms: -1 < 0", self.rejected(lambda d: loc(d).update(start_ms=-1)))

    def test_image_location_rules(self):
        def loc(d, fid):
            return self.finding(d, fid)["location"]
        self.assertIn("F004: image_id M009가 input.media의 이미지가 아니다", self.rejected(lambda d: loc(d, "F004").update(image_id="M009")))
        self.assertIn("F004: image_id M001가 input.media의 이미지가 아니다", self.rejected(lambda d: loc(d, "F004").update(image_id="M001")))
        self.assertIn("F003: 장면(frame) 위치의 이미지 M003에 source_id와 at_ms가 없다",
                      self.rejected(lambda d: loc(d, "F003").update(image_id="M003")))
        self.assertIn("F004: 영역(region)이 이미지 M003의 크기(1280x720) 밖으로 나간다",
                      self.rejected(lambda d: loc(d, "F004")["region"].update(x=1000, width=281)))
        self.assertIn("F003: 영역(region)이 이미지 M002의 크기(1280x720) 밖으로 나간다",
                      self.rejected(lambda d: loc(d, "F003")["region"].update(y=601)))

    def test_region_on_the_edge_is_inside(self):
        draft = media_draft()
        self.finding(draft, "F004")["location"]["region"] = {"x": 0, "y": 0, "width": 1280, "height": 720}
        self.assertEqual(media_run(draft)[1], [])

    def test_media_rules(self):
        media = lambda d, i: d["input"]["media"][i]  # noqa: E731
        self.assertIn("input.media의 id가 중복된다: ['M002']", self.rejected(lambda d: media(d, 2).update(id="M002")))
        self.assertIn("input.media M002: source_id M003가 input.media의 영상(video)이 아니다",
                      self.rejected(lambda d: media(d, 1).update(source_id="M003")))
        self.assertIn("input.media M002: at_ms가 전체 길이(coverage.duration_ms) 이상이다",
                      self.rejected(lambda d: media(d, 1).update(at_ms=95000)))
        self.assertIn("input.derived_from: 없는 미디어 M007를 가리킨다(input.media)",
                      self.rejected(lambda d: d["input"]["derived_from"].update(media_ids=["M007"])))
        self.assertIn("필수 키 'width'", self.rejected(lambda d: media(d, 2).pop("width")))
        self.assertIn("width는 이미지에만 쓴다", self.rejected(lambda d: media(d, 0).update(width=10)))

    def test_old_line_location_rules_unchanged(self):
        def loc(d):
            return self.finding(d, "F001")["location"]
        self.assertIn("F001: line_end가 line_start보다 작다", self.rejected(lambda d: loc(d).update(line_start=3, line_end=2)))
        self.assertIn("F001: 위치가 입력 줄 수(6)를 넘는다", self.rejected(lambda d: loc(d).update(line_end=7)))


class WithholdTests(unittest.TestCase):
    """content_property는 줄 위치에서만 인용을 대조한다. 다른 위치면 판정에서 빠진다. 다른 근거 유형은 그대로다."""

    def test_non_line_content_property_withheld_with_reason(self):
        report, _ = media_run(media_draft())
        withheld = {w["id"]: w for w in report["withheld_findings"]}
        self.assertEqual(set(withheld), {"F003", "F004"})
        self.assertIn("위치가 줄(lines)이 아니어서(frame)", withheld["F003"]["reasons"][0])
        self.assertIn("위치가 줄(lines)이 아니어서(image_region)", withheld["F004"]["reasons"][0])
        # 보류돼도 content_property의 자동 수동 검토 사유는 남는다(기존 규칙).
        self.assertIn({"reason": "personal_information", "source": "F003"}, report["manual_review"]["sources"])

    def test_time_range_content_property_withheld(self):
        draft = media_draft()
        f = next(f for f in draft["findings"] if f["id"] == "F001")
        f["location"] = {"kind": "time_range", "start_ms": 5000, "end_ms": 9000}
        report, errors = media_run(draft)
        self.assertEqual(errors, [])
        self.assertIn("F001", {w["id"] for w in report["withheld_findings"]})

    def test_textual_ambiguity_with_time_range_is_judged(self):
        report, _ = media_run(media_draft())
        self.assertIn("F002", {f["id"] for f in report["findings"]})


class MaskingTests(unittest.TestCase):
    """새 필드 가운데 사람이 적는 글(경로, 도구·모델 이름과 버전)은 기존 글과 같은 가림을 거친다."""

    def test_free_text_fields_are_masked(self):
        draft = media_draft()
        pii = "010-1234-5678"
        draft["input"]["media"][0]["path"] = f"media/{pii}.mp4"
        derived = draft["input"]["derived_from"]
        derived.update(tool=f"도구 {pii}", tool_version=f"v {pii}", model=f"모델 {pii}", model_version=f"m {pii}")
        report, errors = media_run(draft)
        self.assertEqual(errors, [])
        text = json.dumps(report, ensure_ascii=False) + render(report)
        self.assertNotIn(pii, text)
        self.assertEqual(report["input"]["media"][0]["path"], "media/[전화번호].mp4")
        self.assertEqual(report["input"]["derived_from"]["tool"], "도구 [전화번호]")
        self.assertEqual(report["input"]["derived_from"]["model_version"], "m [전화번호]")

    def test_machine_values_are_not_masked(self):
        draft = media_draft()
        report, _ = media_run(draft)
        self.assertEqual(report["input"]["derived_from"]["document_sha256"], draft["input"]["derived_from"]["document_sha256"])
        self.assertEqual(report["input"]["derived_from"]["created_at"], draft["input"]["derived_from"]["created_at"])
        self.assertEqual([m["sha256"] for m in report["input"]["media"]], [m["sha256"] for m in draft["input"]["media"]])

    def test_automatic_limitations_carry_no_draft_text(self):
        # 계산이 넣는 새 한계 문장(가림 제외, ToolText)에는 시간 표시와 정수만 들어간다.
        draft = media_draft()
        draft["input"]["derived_from"]["tool"] = "김철수님 도구"
        report, _ = media_run(draft)
        auto = [x for x in report["limitations"] if "coverage" in x or "input.derived_from" in x or "input.media" in x]
        self.assertEqual(len(auto), 4)  # 범위 기록, 범위 부족, 파생 문서, 미디어 미대조
        self.assertFalse(any("김철수" in x for x in auto))


class LegacyReportTests(unittest.TestCase):
    """검증 1회차 발견 2: generate_report.py는 0.6 보고서를 그대로 받는다. Markdown과 요약이 main과 바이트 단위로 같다."""

    def test_v06_reports_render_like_main(self):
        for name in ("spend-10m", "no-search", "spend-10m.no-content", "pii"):
            with self.subTest(case=name), tempfile.TemporaryDirectory() as d:
                out = Path(d) / "r.md"
                res = cli("scripts/generate_report.py", str(FIXTURES / f"{name}.report.json"), "-o", str(out))
                self.assertEqual((res.returncode, res.stderr), (0, ""))
                self.assertEqual(out.read_bytes(), (FIXTURES / f"{name}.report.md").read_bytes())
                self.assertEqual(res.stdout, summary(load_json(FIXTURES / f"{name}.report.json")))
        res = cli("scripts/generate_report.py", str(FIXTURES / "pii.report.json"), "-o", os.devnull)
        self.assertEqual(res.stdout, (FIXTURES / "pii.summary.txt").read_text(encoding="utf-8"))

    def test_older_reports_still_rejected(self):
        report = load_json(FIXTURES / "pii.report.json")
        report["schema_version"] = "0.5"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            res = cli("scripts/generate_report.py", str(p), "-o", str(Path(d) / "r.md"))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertEqual(res.stderr, "schema: $.schema_version: '0.5'는 '0.11'여야 한다\n")


class SourceVerificationWordingTests(unittest.TestCase):
    """검증 1회차 발견 1·5: 원문을 읽어 대조했을 때만 대조했다고 쓴다. Markdown 생성기는 스스로 대조를 단정하지 않는다."""

    VERIFIED = "원문 파일(--content)을 읽어 그 해시가 초안에 적힌 파생 문서 해시(document_sha256)와 같은 것을 확인했다"
    DECLARED = "원문 파일(--content)을 읽지 못해 기준 문서 파일은 확인하지 못했다. 초안과 추출본에 적힌 해시끼리"

    def test_verified_only_when_content_was_read(self):
        report, _ = media_run(media_draft())
        text = " ".join(report["limitations"])
        self.assertIn(self.VERIFIED, text)
        self.assertNotIn(self.DECLARED, text)
        report, errors = run(media_draft(), load_json(MEDIA_EXTRACT), None)
        self.assertEqual(errors, [])
        text = " ".join(report["limitations"])
        self.assertIn(self.DECLARED, text)
        self.assertNotIn(self.VERIFIED, text)
        self.assertIn("도구, 모델, 버전, 만든 시각은 초안에 적힌 기록이라 확인하지 못했고", text)

    def test_cli_missing_content_does_not_claim_verification(self):
        with tempfile.TemporaryDirectory() as d:
            out, md = Path(d) / "r.json", Path(d) / "r.md"
            res = cli("scripts/calculate_status.py", str(MEDIA_DRAFT), "--extract", str(MEDIA_EXTRACT),
                      "--content", str(Path(d) / "missing.md"), "-o", str(out))
            self.assertEqual(res.returncode, 0)
            self.assertEqual(cli("scripts/generate_report.py", str(out), "-o", str(md)).returncode, 0)
            text = out.read_text(encoding="utf-8") + md.read_text(encoding="utf-8")
        self.assertIn(self.DECLARED, text)
        self.assertNotIn(self.VERIFIED, text)
        self.assertNotIn("계산 단계가 대조", text)

    def test_markdown_marks_draft_records(self):
        md = render(media_run(media_draft())[0])
        self.assertIn("- 기준 문서를 만든 도구(초안에 적힌 기록): example-asr 1.0", md)
        self.assertIn("- 파생 문서 해시(초안에 적힌 기록): `5822301a1c31…`\n", md)
        self.assertIn("- 기준 문서 파일과 파생 문서 해시의 대조(계산 단계): **확인함.**", md)
        self.assertIn("- 아래 \"한계\"에는 초안이 적은 메모와 계산 단계가 넣은 문장이 함께 있다.", md)
        self.assertIn("- 검토 범위의 전체 길이, 본 구간, 장면 수는 초안에 적힌 기록이다", md)
        self.assertNotIn("계산 단계가 대조", md)

    def test_uncomputed_draft_is_not_presented_as_computed(self):
        draft = media_draft()  # 계산하지 않은 초안을 그대로 표시한다
        md, text = render(draft), summary(draft)
        self.assertIn("- 보지 않은 구간: 계산되지 않음", md)
        self.assertIn("- 검토 범위: 계산되지 않음", md)
        self.assertNotIn("보지 않은 구간: 없음", md)
        self.assertNotIn("계산 단계가 대조", md)
        self.assertIn("- 검토 범위: 계산되지 않음", text)
        # 텍스트 입력의 초안은 이전처럼 미디어 절 없이 표시한다.
        text_draft = load_json(EXAMPLES / "spend-10m.draft.json")
        self.assertNotIn("입력과 검토 범위", render(text_draft))
        self.assertNotIn("검토 범위", summary(text_draft))


class DraftVerificationSentenceTests(unittest.TestCase):
    """검증 2회차 발견 1: 초안에 미리 적은 파생 문서 대조 문장이 계산 결과처럼 읽히지 않는다.

    대조 결과는 계산 단계가 채우는 input.derived_from.document_verified 하나로 남고, Markdown은 그 값으로 쓴다. 두 자동
    문장과 글자가 정확히 같은 초안 한계는 받지 않는다. 한 글자라도 다르면 초안의 글로 남아 가려진다(이슈 #52와 같다).
    """

    VERIFIED, DECLARED = str(LIMIT_DERIVED_VERIFIED), str(LIMIT_DERIVED_DECLARED)
    MD_VERIFIED = "- 기준 문서 파일과 파생 문서 해시의 대조(계산 단계): **확인함.**"
    MD_DECLARED = "- 기준 문서 파일과 파생 문서 해시의 대조(계산 단계): **확인하지 못함.**"

    def run_with(self, limitations: list[str], *, content: bool) -> dict:
        draft = media_draft()
        draft["limitations"] = limitations
        if content:
            report, errors = media_run(draft)
        else:
            report, errors = run(draft, load_json(MEDIA_EXTRACT), None)
        self.assertEqual(errors, [])
        return report

    def test_verified_sentence_in_draft_without_content(self):
        report = self.run_with([self.VERIFIED], content=False)
        self.assertIs(report["input"]["derived_from"]["document_verified"], False)
        self.assertEqual(report["limitations"].count(self.DECLARED), 1)
        self.assertNotIn(self.VERIFIED, report["limitations"])
        md = render(report)
        self.assertIn(self.MD_DECLARED, md)
        self.assertNotIn(self.MD_VERIFIED, md)
        self.assertNotIn(self.VERIFIED, md)

    def test_declared_sentence_in_draft_with_content(self):
        report = self.run_with([self.DECLARED], content=True)
        self.assertIs(report["input"]["derived_from"]["document_verified"], True)
        self.assertEqual(report["limitations"].count(self.VERIFIED), 1)
        self.assertNotIn(self.DECLARED, report["limitations"])
        md = render(report)
        self.assertIn(self.MD_VERIFIED, md)
        self.assertNotIn(self.MD_DECLARED, md)
        self.assertNotIn(self.DECLARED, md)

    def test_repeated_sentences_leave_one_matching_sentence(self):
        for content, expected in ((True, self.VERIFIED), (False, self.DECLARED)):
            with self.subTest(content=content):
                report = self.run_with([self.VERIFIED, self.DECLARED, self.VERIFIED, self.DECLARED], content=content)
                derived = [x for x in report["limitations"] if x in (self.VERIFIED, self.DECLARED)]
                self.assertEqual(derived, [expected])

    def test_variants_stay_draft_text_and_are_masked(self):
        tails = {"이름": (" 김가상님 확인", "[이름]님"), "이메일": (" virtual.person@example.com", "[이메일]"),
                 "전화번호": (" 010-1234-5678", "[전화번호]")}
        for sentence in (self.VERIFIED, self.DECLARED):
            for kind, (tail, mark) in tails.items():
                for variant in (sentence + tail, tail.strip() + " " + sentence):
                    with self.subTest(sentence=sentence[60:80], kind=kind, variant=variant[:12]):
                        report = self.run_with([variant], content=False)
                        text = json.dumps(report, ensure_ascii=False) + render(report)
                        self.assertNotIn(tail.strip(), text)
                        self.assertTrue(any(mark in x for x in report["limitations"]), report["limitations"])
        # 공백이나 문장부호만 다른 변형도 초안의 글이다. 계산 결과의 값과 표시는 바뀌지 않는다.
        for variant in (self.VERIFIED + " ", self.VERIFIED.rstrip(".")):
            with self.subTest(variant=repr(variant[-3:])):
                report = self.run_with([variant], content=False)
                self.assertIn(variant, report["limitations"])
                self.assertIs(report["input"]["derived_from"]["document_verified"], False)
                self.assertIn(self.MD_DECLARED, render(report))

    def test_draft_value_is_overwritten(self):
        for content, written in ((False, True), (True, False)):
            with self.subTest(content=content, written=written):
                draft = media_draft()
                draft["input"]["derived_from"]["document_verified"] = written
                report, errors = (media_run(draft) if content else run(draft, load_json(MEDIA_EXTRACT), None))
                self.assertEqual(errors, [])
                self.assertIs(report["input"]["derived_from"]["document_verified"], content)

    def test_uncomputed_draft_shows_not_computed(self):
        draft = media_draft()
        self.assertNotIn("document_verified", draft["input"]["derived_from"])
        md = render(draft)
        self.assertIn("- 기준 문서 파일과 파생 문서 해시의 대조(계산 단계): 계산되지 않음", md)
        self.assertNotIn("**확인함.**", md)
        draft["input"]["derived_from"]["document_verified"] = True  # 초안에 적은 값은 계산 전 표시에서도 믿지 않는다
        self.assertEqual(validate(draft, load_schema()), [])

    def test_text_draft_sentence_is_not_dropped(self):
        # 파생 문서가 없는 초안에서는 같은 문장도 그대로 초안의 한계다(계산 단계가 그 문장을 넣지 않는다).
        draft = load_json(EXAMPLES / "spend-10m.draft.json")
        draft["limitations"] = [*draft["limitations"], self.VERIFIED]
        report, errors = run(draft, load_json(EXAMPLES / "spend-10m.extract.json"), (EXAMPLES / "spend-10m.md").read_bytes())
        self.assertEqual(errors, [])
        self.assertIn(self.VERIFIED, report["limitations"])
        self.assertNotIn("derived_from", report["input"])


class TimestampTests(unittest.TestCase):
    """검증 1회차 발견 3: derived_from.created_at은 가리지 않는 기계 값이라 숫자를 더 담지 못하게 한다(소수 초 6자리까지)."""

    def created_at_errors(self, value: str) -> list[str]:
        draft = media_draft()
        draft["input"]["derived_from"]["created_at"] = value
        return validate(draft)

    def test_more_than_six_fraction_digits_rejected(self):
        for value in ("2026-12-10T09:00:00.01000000000Z", "2026-12-10T09:00:00.0101234567+09:00",
                      "2026-12-10T09:00:00.1234567Z"):
            with self.subTest(value=value):
                self.assertIn("소수 초는 6자리까지다", " ".join(self.created_at_errors(value)))
        for value in ("2026-12-10T09:00:00Z", "2026-12-10T09:00:00.5+09:00", "2026-12-10T09:00:00.010123Z"):
            with self.subTest(value=value):
                self.assertEqual(self.created_at_errors(value), [])

    def test_cli_rejects_phone_in_fraction(self):
        draft = media_draft()
        draft["input"]["derived_from"]["created_at"] = "2026-12-10T09:00:00.01000000000Z"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "draft.json"
            p.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
            res = cli("scripts/calculate_status.py", str(p), "--extract", str(MEDIA_EXTRACT), "--content", str(MEDIA_CONTENT))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertNotIn("01000000000", res.stderr.replace("2026-12-10T09:00:00.01000000000Z", ""))

    def test_values_with_pii_shapes_are_rejected(self):
        for value in ("2026-12-10T09:00:00.010-1234-5678Z", "2026-12-10T09:00:00Z 010-1234-5678",
                      "2026-12-10T09:00:00Z a@example.com", "김가상님 2026-12-10T09:00:00Z",
                      "2026-12-10T09:00:00+09:00\n", "2026-12-10 09:00:00+09:00"):
            with self.subTest(value=value):
                self.assertNotEqual(self.created_at_errors(value), [])

    def test_accepted_values_never_contain_masked_patterns(self):
        # 통과하는 값은 날짜·시각 숫자, 소수 초 6자리 이하, 시간대뿐이다. 가림 규칙이 그 안에서 찾는 것이 없다.
        import random
        rng = random.Random(44)
        names = ("김가상", "가상", "박가상")
        fractions = ["", ".0", ".010", ".010123", ".999999", ".012345", ".000000"]
        zones = ["Z", "z", "+09:00", "-05:30", "+00:00", "+14:00"]
        values = [f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{s:02d}{frac}{zone}"
                  for y, mo, d, h, mi, s in [(2010, 10, 10, 10, 10, 10), (2026, 12, 10, 9, 0, 0), (1999, 1, 1, 0, 1, 0)]
                  for frac in fractions for zone in zones]
        for _ in range(500):
            frac = "." + "".join(rng.choice("0123456789") for _ in range(rng.randint(1, 6))) if rng.random() < .8 else ""
            values.append(f"{rng.randint(1900, 2999):04d}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}T"
                          f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}{frac}{rng.choice(zones)}")
        for value in values:
            self.assertEqual(self.created_at_errors(value), [], value)
            self.assertEqual(mask_pii(value, names), value, value)


class ScreenFindingTests(unittest.TestCase):
    """검증 1회차 발견 4: 화면 위치(frame, image_region)의 지적은 근거 유형과 관계없이 수동 검토 사유를 붙이고 판정 심각도를
    high로 제한한다(ADR 0009 결정 3, ADR 0004의 상한). 그 지적만으로는 공개 보류가 되지 않는다."""

    def draft(self, severity: str, location: dict, reasons: list[str], basis: str = "textual_ambiguity") -> dict:
        draft = media_draft()
        f = copy.deepcopy(draft["findings"][1])  # F002(textual_ambiguity)
        f.update(id="F001", excerpt="화면 속 손동작", severity=severity, location=location,
                 interpretation="해당 화면의 손동작이 모욕으로 읽힐 수 있다.")
        f["basis"]["alternative_reading"] = "손을 흔들며 인사하는 동작이다."
        if basis == "current_event":
            f["basis"] = {"type": "current_event"}
            f["evidence"] = [{"url": "https://example.com/news/1", "title": "합성 보도", "published_at": "2026-12-09",
                              "event_date": None, "retrieved_at": "2026-12-10T09:10:00+09:00", "relevance": "관련 사건",
                              "window": "24h", "warnings": []}]
        draft["findings"] = [f]
        draft["timing"]["related_finding_ids"] = []
        for key, dim in draft["dimensions"].items():
            dim["finding_ids"] = ["F001"] if key == "misinterpretation" else []
            dim["level"] = 2 if key == "misinterpretation" else min(dim["level"], 1)
        draft["manual_review"]["reasons"] = reasons
        draft["coverage"] = {"duration_ms": 95000, "reviewed_ranges": [{"start_ms": 0, "end_ms": 95000}],
                             "scenes_total": 6, "scenes_reviewed": 6}
        return draft

    FRAME = {"kind": "frame", "image_id": "M002", "region": {"x": 880, "y": 40, "width": 360, "height": 120}}
    IMAGE = {"kind": "image_region", "image_id": "M003", "region": {"x": 0, "y": 0, "width": 10, "height": 10}}

    def test_medium_screen_finding_goes_to_manual_review(self):
        for location in (self.FRAME, self.IMAGE):
            with self.subTest(kind=location["kind"]):
                report, errors = media_run(self.draft("medium", location, []))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "review_required")
                self.assertTrue(report["manual_review"]["required"])
                self.assertIn({"reason": "other_critical", "source": "F001"}, report["manual_review"]["sources"])
                self.assertTrue(any("화면 위치(장면 frame, 이미지 영역 image_region)의 지적(F001)" in x
                                    for x in report["limitations"]))

    def test_critical_screen_finding_alone_does_not_hold(self):
        for basis in ("textual_ambiguity", "current_event"):
            for reasons in ([], ["personal_information"]):
                with self.subTest(basis=basis, reasons=reasons):
                    report, errors = media_run(self.draft("critical", self.FRAME, reasons, basis))
                    self.assertEqual(errors, [])
                    self.assertEqual((report["status"], report["max_severity"]), ("review_required", "high"))
                    self.assertEqual(report["findings"][0]["judged_severity"], "high")
                    self.assertIn("수동 검토로 제한", render(report))

    def test_other_line_critical_still_holds(self):
        draft = self.draft("critical", self.FRAME, ["personal_information"])
        line = copy.deepcopy(draft["findings"][0])
        line.update(id="F002", location={"line_start": 4, "line_end": 4}, excerpt="옆집 빵은 이제 끝났죠")
        draft["findings"].append(line)
        draft["dimensions"]["misinterpretation"]["finding_ids"] = ["F001", "F002"]
        report, errors = media_run(draft)
        self.assertEqual(errors, [])
        self.assertEqual((report["status"], report["max_severity"]), ("hold_recommended", "critical"))

    def test_time_and_line_locations_unchanged(self):
        for location in ({"kind": "time_range", "start_ms": 21300, "end_ms": 24800}, {"line_start": 4, "line_end": 4}):
            with self.subTest(location=location):
                report, errors = media_run(self.draft("critical", location, ["personal_information"]))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "hold_recommended")
                self.assertNotIn({"reason": "other_critical", "source": "F001"}, report["manual_review"]["sources"])


class OneLineAndIdTests(unittest.TestCase):
    """검증 1회차 발견 7·8: 새 한 줄 필드의 줄바꿈·제어 문자, id·해시 끝의 LF, media_ids 중복을 거절한다."""

    def errors(self, change) -> str:
        draft = media_draft()
        change(draft)
        report, errors = media_run(draft)
        self.assertIsNone(report, "초안이 받아들여졌다")
        return " ".join(errors)

    def test_one_line_fields_reject_newlines_and_controls(self):
        for bad in ("a\nb", "a\r\n## 가짜 장면", "a\tb", "a\u2028b", "a\x85b", "a\x00b"):
            for field in ("tool", "tool_version", "model", "model_version"):
                with self.subTest(field=field, value=bad):
                    self.assertIn("한 줄 문자열이다", self.errors(lambda d: d["input"]["derived_from"].update({field: bad})))
            with self.subTest(field="path", value=bad):
                self.assertIn("한 줄 문자열이다", self.errors(lambda d: d["input"]["media"][1].update(path=f"media/{bad}.png")))

    def test_one_line_fields_keep_ordinary_text(self):
        draft = media_draft()
        draft["input"]["derived_from"].update(tool="example asr | v`1`", model=None, tool_version=None)
        draft["input"]["media"][0]["path"] = "media/my file (1).mp4"
        self.assertEqual(media_run(draft)[1], [])

    def test_trailing_newline_in_ids_and_hashes(self):
        media = lambda d, i: d["input"]["media"][i]  # noqa: E731
        cases = {
            "media id": lambda d: media(d, 2).update(id="M003\n"),
            "source_id": lambda d: media(d, 1).update(source_id="M001\n"),
            "media sha256": lambda d: media(d, 0).update(sha256="a" * 64 + "\n"),
            "media_ids": lambda d: d["input"]["derived_from"].update(media_ids=["M001\n"]),
            "document_sha256": lambda d: d["input"]["derived_from"].update(
                document_sha256=d["input"]["derived_from"]["document_sha256"] + "\n"),
            "image_id": lambda d: d["findings"][3]["location"].update(image_id="M003\n"),
        }
        for name, change in cases.items():
            with self.subTest(field=name):
                self.assertIn("보다 길다", self.errors(change))

    def test_trailing_newline_rejected_by_jsonschema_too(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema 미설치(CI에서 실행)")
        draft = media_draft()
        draft["input"]["media"][2]["id"] = "M003\n"
        draft["input"]["derived_from"]["tool"] = "a\nb"
        draft["input"]["derived_from"]["created_at"] = "2026-12-10T09:00:00.1234567Z"
        errors = list(jsonschema.Draft202012Validator(load_schema()).iter_errors(draft))
        self.assertEqual(len(errors), 3, [e.message for e in errors])

    def test_duplicate_media_ids_rejected(self):
        self.assertIn("input.derived_from.media_ids가 중복된다: ['M001']",
                      self.errors(lambda d: d["input"]["derived_from"].update(media_ids=["M001", "M001"])))


class CoverageStatusTextTests(unittest.TestCase):
    """검증 1회차 발견 9: 검토 범위 부족이 판단 보류의 유일한 원인이면 빠진 범위를 검토하라고 쓴다."""

    COVERAGE_TEXT = "근거 부족, 판단 보류(빠진 구간·장면을 검토한 뒤 재검사)"
    CONTEXT_TEXT = "근거 부족, 판단 보류(최신 맥락 확인 후 재검사)"

    def no_finding_draft(self) -> dict:
        draft = media_draft()
        draft["findings"] = []
        draft["perspectives"] = []
        for dim in draft["dimensions"].values():
            dim.update(level=0, finding_ids=[])
        return draft

    def test_coverage_only(self):
        report, errors = media_run(self.no_finding_draft())
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIn(self.COVERAGE_TEXT, summary(report))
        self.assertIn(self.COVERAGE_TEXT, render(report))
        self.assertNotIn(self.CONTEXT_TEXT, summary(report))

    def test_missing_time_coverage_only(self):
        draft = self.no_finding_draft()
        del draft["coverage"]
        report, _ = media_run(draft)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIn(self.COVERAGE_TEXT, summary(report))
        self.assertIn("- 검토 범위: 기록 없음(음성·영상의 시간 범위를 적지 않았다)", summary(report))
        self.assertIn("- 검토 범위: **기록 없음.**", render(report))

    def test_context_gap_keeps_old_text(self):
        draft = self.no_finding_draft()
        draft["freshness"]["web_verified"] = False
        report, _ = media_run(draft)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIn(self.CONTEXT_TEXT, summary(report))


class DisplayTests(unittest.TestCase):
    """Markdown 표시: 시간은 mm:ss(한 시간 이상이면 h:mm:ss), 이미지는 파일과 영역."""

    def test_time_format(self):
        self.assertEqual(span_text(21300, 24800), "00:21-00:25")   # 시작은 내리고 끝은 올린다
        self.assertEqual(span_text(0, 1000), "00:00-00:01")
        self.assertEqual(span_text(600000, 3599000), "10:00-59:59")
        self.assertEqual(span_text(3599500, 3600200), "0:59:59-1:00:01")  # 올린 끝이 한 시간 이상이면 둘 다 h:mm:ss
        self.assertEqual(span_text(3723000, 7384999), "1:02:03-2:03:05")

    def test_location_text_per_kind(self):
        media = {m["id"]: m for m in media_draft()["input"]["media"]}
        self.assertEqual(location_text({"line_start": 2, "line_end": 2}), "line 2")
        self.assertEqual(location_text({"kind": "lines", "line_start": 2, "line_end": 4}), "line 2-4")
        self.assertEqual(location_text({"kind": "time_range", "start_ms": 3_660_000, "end_ms": 3_663_500}),
                         "1:01:00-1:01:04")
        self.assertEqual(location_text({"kind": "frame", "image_id": "M002"}, media), "장면 00:42 M002 `media/scene-0042.png`")
        self.assertEqual(
            location_text({"kind": "image_region", "image_id": "M003", "region": {"x": 1, "y": 2, "width": 3, "height": 4}}, media),
            "이미지 M003 `media/thumbnail.png` 영역 x 1, y 2, 3x4px")

    def test_report_shows_input_and_coverage_only_for_media_format(self):
        report, _ = media_run(media_draft())
        md = render(report)
        for text in ("## 입력과 검토 범위", "- 입력 종류: 전사", "- 인용 대조 기준 문서: `examples/media-format.transcript.md`",
                     "- 보지 않은 구간: 01:00-01:10", "- 본 장면: 4 / 6", "- 위치: 00:21-00:25",
                     "장면 00:42 M002 `media/scene-0042.png` 영역 x 880, y 40, 360x120px"):
            self.assertIn(text, md)
        self.assertLess(md.index("## 공개 타이밍"), md.index("## 입력과 검토 범위"))
        self.assertIn("- 검토 범위: 부족(", summary(report))
        self.assertIn("- 검토 범위: **부족하다.**", md)
        self.assertNotIn("일부만", md + summary(report))
        text_report = load_json(EXAMPLES / "spend-10m.report.json")
        self.assertNotIn("입력과 검토 범위", render(text_report))
        self.assertNotIn("검토 범위", summary(text_report))

    def test_backtick_in_path_does_not_break_code_span(self):
        draft = media_draft()
        draft["input"]["media"][2]["path"] = "media/a`b.png"
        report, _ = media_run(draft)
        self.assertIn("`media/a'b.png`", render(report))


if __name__ == "__main__":
    unittest.main()
