"""영상 속 QR 코드 확인: ffmpeg로 뽑은 모음 사진을 받는 입력과 기록(ADR 0018).

- 찾음, 찾지 못함, 모음 사진 빠짐, 확인하지 못한 사진, 대조하지 못한 폴더: VerdictTests
- 폴더와 기록이 틀리면 추출·계산 단계가 받지 않는다(간격 기록 누락 포함): FolderTests
- 초안의 시각·위치·모음 사진별 확인이 틀리면 초안 오류다: RuleTests
- 모음 사진을 일반 이미지(--image)로 넘기면 받지 않는다, CLI 인자: CliTests
- 옛 초안(0.9)과 기존 입력의 판정은 바뀌지 않는다: CompatibilityTests
- 예시와 지침: ExampleTests
모음 사진은 tools/make_video_example.py로 만든 합성 예시(examples/video-qr-sheets)를 복사해 쓴다. QR 코드에는 문서용 예시
주소(example.com)만 들어 있고, 영상 파일은 저장소에 없어 아무 바이트로 대신한다(추출 단계는 해시와 크기만 잰다).
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

import test_image as base  # noqa: E402

from calculate_status import (  # noqa: E402
    LIMIT_SAMPLING_GAPS,
    LIMIT_SHEETS_MISSING,
    LIMIT_VIDEO_SCOPE,
    run,
)
from extract_content import UnsupportedInput, draft_skeleton, extract  # noqa: E402
from generate_report import render, summary  # noqa: E402
from narak_lib import load_json  # noqa: E402
from narak_video import VideoSheetError, is_sheet_name, sampling_record, scan_folder, sheet_record  # noqa: E402

SKILL = base.SKILL_DIR
EXAMPLES = SKILL / "examples"
SHEETS = EXAMPLES / "video-qr-sheets"
NOTE = "# 이미지 속 글자\n\n## M001 clip.mp4 (영상)\n\n(영상 속 QR 코드만 확인했다)\n"
NONE_SEEN = {"result": "none_seen", "finding_ids": []}
NOT_CHECKED = {"result": "not_checked", "finding_ids": []}
# 예시 영상의 QR 코드는 2.0~3.4초에 나오고, 모음 사진 1장(0~3.0초)과 2장(3.2~5.8초)에 걸친다.
# 1920x1352 모음 사진의 칸은 480x338이고, 아래 영역의 가운데는 1장의 11번째 칸(2.0초)이다.
REGION = {"x": 1260, "y": 793, "width": 106, "height": 106}


def found(*ids: str) -> dict:
    return {"result": "found", "finding_ids": list(ids)}


def video_finding(fid: str = "F001", start: int = 2000, end: int = 3200, sheet: str = "M002", region=None,
                  **extra) -> dict:
    f = base.screen_finding(fid, "high", region=region or dict(REGION), image_id=sheet)
    f["location"].update(start_ms=start, end_ms=end)
    f.update(excerpt="QR 코드가 보인다", interpretation="추측: 입장권의 QR 코드로 보인다. 모르는 점: 담긴 내용.",
             suggested_edit="그 시각의 영상을 직접 보고 스캔해 확인한 뒤 QR 코드 전체를 덮는다.", **extra)
    return f


def sheet_inputs(folder: Path) -> tuple[dict, dict]:
    """calculate_status.py --video-sheets가 하는 것처럼 폴더를 다시 읽어 (images, video)를 만든다."""
    scan = scan_folder(folder)
    images = {path.name: sheet_record(path.read_bytes(), path, number, "M000", scan["times_ms"])
              for number, path in sorted(scan["sheets"].items())}
    return images, {"duration_ms": scan["duration_ms"], "sampling": sampling_record(scan)}


class VideoCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.sheets = self.dir / "sheets"
        shutil.copytree(SHEETS, self.sheets)
        self.video = self.dir / "clip.mp4"
        self.video.write_bytes(b"synthetic video bytes")
        self.doc = self.dir / "image-text.md"
        self.doc.write_text(NOTE, encoding="utf-8", newline="\n")

    def tearDown(self):
        self._tmp.cleanup()

    def extract(self) -> dict:
        return extract(self.doc, None, str(self.video), str(self.sheets))

    def draft(self, *findings, checks=None) -> tuple[dict, dict]:
        """추출본과 채운 초안. checks는 모음 사진마다의 칸(없으면 찾지 못함)."""
        ex = self.extract()
        draft = draft_skeleton(ex, base.META)
        base.complete(draft, *findings)
        sheets = [m for m in draft["input"]["media"] if m.get("video_sheet")]
        for m, c in zip(sheets, checks or [NONE_SEEN] * len(sheets)):
            m["qr_check"] = copy.deepcopy(c)
        return ex, draft

    def calc(self, *findings, checks=None, mutate=None, verify=True) -> tuple[dict | None, list[str]]:
        ex, draft = self.draft(*findings, checks=checks)
        if mutate:
            mutate(draft)
        images, video = sheet_inputs(self.sheets) if verify else ({}, None)
        return run(draft, ex, self.doc.read_bytes(), images, video)

    def ok(self, *args, **kwargs) -> dict:
        report, errors = self.calc(*args, **kwargs)
        self.assertEqual(errors, [])
        return report

    def errors(self, *args, **kwargs) -> str:
        report, errors = self.calc(*args, **kwargs)
        self.assertIsNone(report)
        self.assertTrue(errors)
        return "\n".join(errors)

    @staticmethod
    def video_item(report: dict) -> dict:
        return report["input"]["media"][0]


class VerdictTests(VideoCase):
    def test_found_goes_to_manual_review_without_hold(self):
        report = self.ok(video_finding(), checks=[found("F001"), found("F001")])
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["max_severity"], "high")
        self.assertEqual(self.video_item(report)["qr_check"], found("F001"))
        text = render(report)
        self.assertIn("영상 00:00:02.000~00:00:03.200", text)
        self.assertIn("사람이 그 시각의 영상을 직접 보고 스캔해", text)
        self.assertIn("QR 코드 확인: 영상 있음 1개(F001)", summary(report))

    def test_none_seen_is_never_no_material_risk(self):
        report = self.ok()
        self.assertEqual(self.video_item(report)["qr_check"], NONE_SEEN)
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIsNone(report.get("coverage"))
        text = render(report)
        self.assertIn("영상 찾지 못함(약 0.2초 간격으로 뽑은 장면 30개에서. 없다는 보장은 아니다)", text)
        self.assertTrue(any(l.startswith(LIMIT_VIDEO_SCOPE.split("{")[0]) for l in report["limitations"]))
        for words in ("간격(0.2초)보다 짧게 나온 QR 코드", "작게 보이는 QR", "소리와"):
            self.assertIn(words, text)

    def test_missing_sheet_is_not_none_seen(self):
        (self.sheets / "qrsheet_002.jpg").unlink()
        report = self.ok(checks=[NONE_SEEN])
        video = self.video_item(report)
        self.assertEqual(video["sampling"]["missing_sheets"], [2])
        self.assertEqual(video["qr_check"]["result"], "not_checked")
        prefix = LIMIT_SHEETS_MISSING.split("{")[0]
        self.assertTrue(any(l.startswith(prefix) for l in report["limitations"]))
        self.assertIn("영상 확인하지 못함", render(report))

    def test_sheet_left_unchecked_is_not_none_seen(self):
        report = self.ok(checks=[NONE_SEEN, NOT_CHECKED])
        self.assertEqual(self.video_item(report)["qr_check"]["result"], "not_checked")

    def test_unverified_folder_is_not_none_seen(self):
        report = self.ok(verify=False)
        self.assertEqual(self.video_item(report)["qr_check"]["result"], "not_checked")
        self.assertFalse(self.video_item(report)["file_verified"])

    def test_found_is_kept_even_if_another_sheet_is_unchecked(self):
        report = self.ok(video_finding(start=2000, end=3000), checks=[found("F001"), NOT_CHECKED])
        self.assertEqual(self.video_item(report)["qr_check"], found("F001"))


class FolderTests(VideoCase):
    def rewrite_times(self, fn):
        path = self.sheets / "times.txt"
        path.write_text(fn(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")

    def assert_refused(self, words: str):
        with self.assertRaises(VideoSheetError) as cm:
            self.extract()
        self.assertIn(words, str(cm.exception))

    def test_missing_interval_record(self):
        self.rewrite_times(lambda t: "\n".join(l for l in t.splitlines() if "qr_interval" not in l) + "\n")
        self.assert_refused("간격 기록(qr_interval=)이 없다")

    def test_missing_times_file(self):
        (self.sheets / "times.txt").unlink()
        self.assert_refused("times.txt")

    def test_times_after_duration(self):
        (self.sheets / "duration.txt").write_text("4.000000\n", encoding="utf-8")
        with self.assertRaises(VideoSheetError):
            self.extract()

    def test_no_sheets(self):
        for p in self.sheets.glob("qrsheet_*.jpg"):
            p.unlink()
        with self.assertRaises(VideoSheetError):
            self.extract()

    def test_sheet_changed_after_extraction(self):
        ex, draft = self.draft()
        data = bytearray((self.sheets / "qrsheet_001.jpg").read_bytes())
        data[-3] ^= 0xFF
        (self.sheets / "qrsheet_001.jpg").write_bytes(bytes(data))
        images, video = sheet_inputs(self.sheets)
        report, errors = run(draft, ex, self.doc.read_bytes(), images, video)
        self.assertIsNone(report)
        self.assertTrue(errors)


def times_text(times: list[int], intervals: list[str] | None = None) -> str:
    """ffmpeg metadata=mode=print 형식의 times.txt."""
    intervals = intervals or ["0.2"] * len(times)
    return "".join(f"frame:{i}    pts:{t}    pts_time:{t / 1000:.3f}\nqr_interval={v}\n"
                   for i, (t, v) in enumerate(zip(times, intervals)))


class IntervalRecordTests(VideoCase):
    """간격 기록 검사를 망가뜨리면 실패하는 시험(검증 1회차 7)."""

    rewrite_times = FolderTests.rewrite_times
    assert_refused = FolderTests.assert_refused

    def test_mixed_interval_values(self):
        times = [i * 200 for i in range(30)]
        self.rewrite_times(lambda t: times_text(times, ["0.2"] * 29 + ["0.5"]))
        self.assert_refused("장면마다 간격 기록이 다르다")

    def test_scene_closer_than_interval(self):
        times = [0, 100] + [200 + i * 200 for i in range(28)]
        self.rewrite_times(lambda t: times_text(times))
        self.assert_refused("장면 사이가 간격 기록보다 짧다")


class SamplingGapTests(VideoCase):
    """장면 기록과 모음 사진이 함께 끊기면 빈 구간을 알리고 "찾지 못함"으로 적지 않는다(검증 1회차 2).

    예시 폴더는 6초 영상의 0~5.8초 장면 30개(모음 사진 2장)다. 기록과 사진을 함께 줄여 처음부터 그렇게 만든 폴더처럼 둔다.
    """

    def cut(self, times: list[int], duration: str = "6.000000", keep_second_sheet: bool = False):
        (self.sheets / "times.txt").write_text(times_text(times), encoding="utf-8", newline="\n")
        (self.sheets / "duration.txt").write_text(duration + "\n", encoding="utf-8", newline="\n")
        if not keep_second_sheet:
            (self.sheets / "qrsheet_002.jpg").unlink()

    def assert_gaps(self, report: dict, spans: str, result: str = "not_checked"):
        video = self.video_item(report)
        self.assertEqual(video["qr_check"]["result"], result)
        self.assertEqual(video["sampling"]["missing_sheets"], [])
        gap = [l for l in report["limitations"] if l.startswith(LIMIT_SAMPLING_GAPS.split("{")[0])]
        self.assertEqual(len(gap), 1, report["limitations"])
        self.assertIn(f"그 구간({spans})", gap[0])
        if result == "not_checked":
            self.assertIn("영상 확인하지 못함", render(report))
            self.assertEqual(report["status"], "insufficient_evidence")

    def test_only_the_front_is_left(self):
        self.cut([i * 200 for i in range(16)])
        self.assert_gaps(self.ok(checks=[NONE_SEEN]), "00:00:03.000~00:00:06.000")

    def test_single_scene_at_zero(self):
        self.cut([0])
        self.assert_gaps(self.ok(checks=[NONE_SEEN]), "00:00:00.000~00:00:06.000")

    def test_starts_late(self):
        self.cut([3600 + i * 200 for i in range(12)])
        self.assert_gaps(self.ok(checks=[NONE_SEEN]), "00:00:00.000~00:00:03.600")

    def test_hole_in_the_middle(self):
        self.cut([0, 200, 3600, 3800], duration="4.000000")
        self.assert_gaps(self.ok(checks=[NONE_SEEN]), "00:00:00.200~00:00:03.600")

    def test_found_is_kept(self):
        self.cut([i * 200 for i in range(16)])
        report = self.ok(video_finding(start=2000, end=3000), checks=[found("F001")])
        self.assert_gaps(report, "00:00:03.000~00:00:06.000", result="found")
        self.assertEqual(report["status"], "review_required")

    def test_normal_folder_has_no_gap(self):
        report = self.ok()
        self.assertFalse([l for l in report["limitations"] if l.startswith(LIMIT_SAMPLING_GAPS.split("{")[0])])


class RuleTests(VideoCase):
    def test_unreferenced_sheet_finding_is_refused(self):
        # 사진마다의 결과를 모두 none_seen으로 두고 지적만 남기면 영상 요약이 "찾지 못함"이 되던 경로(검증 1회차 1)
        text = self.errors(video_finding(), checks=[NONE_SEEN, NONE_SEEN])
        self.assertIn("M002", text)
        self.assertIn("M003", text)

    def test_unreferenced_finding_on_one_sheet(self):
        text = self.errors(video_finding(start=2000, end=3000), checks=[NONE_SEEN, NONE_SEEN])
        self.assertIn("M002", text)
        self.assertNotIn("M003", text)

    def test_all_referenced_gives_found_and_manual_line(self):
        report = self.ok(video_finding(), checks=[found("F001"), found("F001")])
        self.assertEqual(self.video_item(report)["qr_check"], found("F001"))
        self.assertIn("QR 코드(F001 영상 00:00:02.000~00:00:03.200): 사람이 그 시각의 영상을 직접 보고 스캔해", render(report))

    def test_coverage_is_refused(self):
        def add(draft):
            draft["coverage"] = {"duration_ms": 6000, "reviewed_ranges": [{"start_ms": 0, "end_ms": 6000}]}
        self.assertIn("coverage", self.errors(mutate=add))

    def test_time_must_be_a_stamped_time(self):
        self.errors(video_finding(start=2100, end=3200), checks=[found("F001"), found("F001")])

    def test_time_required(self):
        f = video_finding()
        del f["location"]["start_ms"]
        self.errors(f, checks=[found("F001"), found("F001")])

    def test_region_cell_must_be_inside_the_span(self):
        # 영역 가운데는 2.0초 칸인데 시각은 2.4~3.2초다
        self.errors(video_finding(start=2400, end=3200), checks=[found("F001"), found("F001")])

    def test_end_before_start(self):
        self.errors(video_finding(start=3200, end=2000), checks=[found("F001"), found("F001")])

    def test_every_overlapping_sheet_lists_the_finding(self):
        self.errors(video_finding(), checks=[found("F001"), NONE_SEEN])

    def test_time_only_on_video_sheets(self):
        report, errors = self.calc(video_finding(sheet="M001"), checks=[found("F001"), found("F001")])
        self.assertIsNone(report)


class CliTests(VideoCase):
    def cli_extract(self, *extra: str):
        return base.cli("scripts/extract_content.py", str(self.doc), "-o", str(self.dir / "ex.json"),
                        "--draft-out", str(self.dir / "draft.json"), *extra)

    def test_sheet_name_as_image_is_refused(self):
        with self.assertRaises(UnsupportedInput) as cm:
            extract(self.doc, [str(self.sheets / "qrsheet_001.jpg")])
        self.assertIn("--video-sheets", str(cm.exception))
        result = self.cli_extract("--image", str(self.sheets / "qrsheet_001.jpg"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--video-sheets", result.stderr)

    def test_repeated_video_arguments_are_refused(self):
        other = self.dir / "other.mp4"
        other.write_bytes(b"another video")
        result = self.cli_extract("--video", str(other), "--video-sheets", str(self.sheets),
                                  "--video", str(self.video), "--video-sheets", str(self.sheets))
        self.assertEqual(result.returncode, 2)
        self.assertIn("한 번씩만", result.stderr)
        self.assertFalse((self.dir / "ex.json").exists())
        for extra in (("--video-sheets", str(self.sheets), "--video-sheets", str(self.sheets)),
                      ("--video-sheets", str(self.sheets), "--video", str(self.video), "--video", str(other))):
            with self.subTest(extra=extra):
                result = self.end_to_end(*extra)
                self.assertEqual(result.returncode, 1)
                self.assertIn("한 번씩만", result.stderr)

    def test_video_and_sheets_go_together(self):
        for extra in (("--video", str(self.video)), ("--video-sheets", str(self.sheets))):
            self.assertNotEqual(self.cli_extract(*extra).returncode, 0)

    def end_to_end(self, *calc_extra: str):
        self.assertEqual(self.cli_extract("--video", str(self.video), "--video-sheets", str(self.sheets)).returncode, 0)
        draft = load_json(self.dir / "draft.json")
        base.complete(draft)
        base.write_json(self.dir / "draft.json", draft)
        return base.cli("scripts/calculate_status.py", str(self.dir / "draft.json"), "--extract", str(self.dir / "ex.json"),
                        "--content", str(self.doc), "-o", str(self.dir / "report.json"), *calc_extra)

    def test_video_hash_is_checked(self):
        result = self.end_to_end("--video-sheets", str(self.sheets), "--video", str(self.video))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = load_json(self.dir / "report.json")
        self.assertTrue(self.video_item(report)["file_verified"])
        self.assertEqual(self.video_item(report)["qr_check"], NONE_SEEN)

    def test_other_video_is_refused(self):
        other = self.dir / "other.mp4"
        other.write_bytes(b"another video")
        result = self.end_to_end("--video-sheets", str(self.sheets), "--video", str(other))
        self.assertNotEqual(result.returncode, 0)

    def test_without_folder_warns_and_is_not_none_seen(self):
        result = self.end_to_end()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--video-sheets", result.stderr)
        self.assertEqual(self.video_item(load_json(self.dir / "report.json"))["qr_check"]["result"], "not_checked")

    def test_sheets_with_image_is_refused(self):
        result = self.end_to_end("--video-sheets", str(self.sheets), "--image", str(self.sheets / "qrsheet_001.jpg"))
        self.assertNotEqual(result.returncode, 0)

    def test_sheets_for_plain_image_draft_is_refused(self):
        ex, draft, _, _, doc, img = base.make_case(self.dir)
        base.complete(draft)
        result = base.cli("scripts/calculate_status.py", base.write_json(self.dir / "d.json", draft),
                          "--extract", base.write_json(self.dir / "e.json", ex), "--content", str(doc),
                          "--video-sheets", str(self.sheets), "-o", str(self.dir / "r.json"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--video-sheets", result.stderr)


class SheetAsImageTests(unittest.TestCase):
    """이름만 바꾼 모음 사진을 일반 이미지로 넣는 경로(검증 1회차 4)."""

    COPIES = ("qrsheet_001.jpg", "QRSHEET_001.JPG", "qrsheet_001.jpeg", "qrsheet_0001.jpe", "qrsheet_001 (1).jpg",
              "qrsheet_001(2).jpg", "qrsheet_001 - 복사본.jpg", "qrsheet_001 - Copy (2).jpg", "qrsheet_001 copy.jpg",
              "qrsheet_001 copy 2.jpg")
    OTHERS = ("sheet_001.jpg", "qrsheet_1.jpg", "qrsheet_001.png", "my qrsheet_001.jpg", "qrsheet_001_edit.jpg")

    def test_name_range(self):
        for name in self.COPIES:
            self.assertTrue(is_sheet_name(name), name)
        for name in self.OTHERS:
            self.assertFalse(is_sheet_name(name), name)

    def test_extract_refuses_copies(self):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "image-text.md"
            doc.write_text(base.CARD_TEXT, encoding="utf-8", newline="\n")
            for name in self.COPIES:
                img = Path(d) / name
                shutil.copyfile(SHEETS / "qrsheet_001.jpg", img)
                with self.subTest(name=name), self.assertRaises(UnsupportedInput):
                    extract(doc, [str(img)])

    def test_calc_refuses_an_old_extract_of_a_sheet(self):
        # 이전 계산기로 만든(또는 이름을 바꿔 추출한 뒤 되돌린) 일반 이미지 추출본에 모음 사진 이름이 있으면 거절한다
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, img, _, _ = base.make_case(Path(d), image=(SHEETS / "qrsheet_001.jpg").read_bytes(),
                                                       image_name="photo.jpg")
            base.complete(draft)
            for name in ("qrsheet_001.jpg", "qrsheet_001 (1).jpg", "qrsheet_001.jpeg"):
                e, dr = copy.deepcopy(ex), copy.deepcopy(draft)
                e["images"][0]["path"] = dr["input"]["media"][0]["path"] = name
                with self.subTest(name=name):
                    report, errors = run(dr, e, raw, {name: img})
                    self.assertIsNone(report)
                    self.assertIn("영상 모음 사진", "\n".join(errors))
                    self.assertNotIn(name, "\n".join(errors))
            report, errors = run(draft, ex, raw, {"photo.jpg": img})
            self.assertEqual(errors, [])  # 이름을 마음대로 바꾼 것은 알아보지 못한다(지침과 한계 문장이 맡는다)


class CompatibilityTests(unittest.TestCase):
    def test_v09_image_draft_gives_the_same_verdict(self):
        draft = load_json(EXAMPLES / "image-qr.draft.json")
        ex = load_json(EXAMPLES / "image-qr.extract.json")
        raw = (EXAMPLES / "image-qr.text.md").read_bytes()
        images = {"image-qr.png": None}
        new, errors = run(copy.deepcopy(draft), ex, raw, images)
        self.assertEqual(errors, [])
        old_draft = copy.deepcopy(draft)
        old_draft["schema_version"] = "0.9"
        old, errors = run(old_draft, ex, raw, images)
        self.assertEqual(errors, [])
        self.assertEqual(old["schema_version"], new["schema_version"])
        for key in ("status", "grade", "max_severity", "limitations", "manual_review", "findings"):
            self.assertEqual(old[key], new[key], key)

    def test_v09_report_without_video_still_renders(self):
        report = load_json(EXAMPLES / "image-qr.report.json")
        report["schema_version"] = "0.9"
        self.assertNotIn("영상", summary(report))


class ExampleTests(unittest.TestCase):
    def test_example_report_is_current(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "video-qr.report.json"
            md = Path(d) / "video-qr.report.md"
            result = base.cli("scripts/calculate_status.py", "examples/video-qr.draft.json",
                              "--extract", "examples/video-qr.extract.json", "--content", "examples/video-qr.text.md",
                              "--video-sheets", "examples/video-qr-sheets", "-o", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(base.cli("scripts/generate_report.py", str(out), "-o", str(md)).returncode, 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")),
                             load_json(EXAMPLES / "video-qr.report.json"))
            self.assertEqual(md.read_text(encoding="utf-8"),
                             (EXAMPLES / "video-qr.report.md").read_text(encoding="utf-8"))

    def test_example_is_review_required_with_found(self):
        report = load_json(EXAMPLES / "video-qr.report.json")
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["input"]["media"][0]["qr_check"], found("F001"))
        self.assertEqual(report["input"]["media"][0]["sampling"]["interval_ms"], 200)

    def test_example_does_not_carry_the_code_contents(self):
        for name in ("video-qr.report.json", "video-qr.report.md", "video-qr.draft.json"):
            text = (EXAMPLES / name).read_text(encoding="utf-8")
            self.assertNotIn("example.com/ticket", text, name)

    def test_example_validates_against_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema 없음(CI에서 검사한다)")
        schema = load_json(SKILL / "schemas" / "report.schema.json")
        jsonschema.validate(load_json(EXAMPLES / "video-qr.report.json"), schema)

    def test_skill_explains_the_ffmpeg_command(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for words in ("--video-sheets", "qr_interval", "+bitexact", "ffmpeg-full", "fps=5", "fps=2"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
