"""이미지 입력(썸네일, 카드뉴스, 사진)과 기계 인식 글자의 판정(이슈 #46, ADR 0013).

완료 기준과 테스트:
- ① 합성 이미지 예시(글자가 든 카드, 사진 역할의 그림)로 다섯 단계가 끝까지 돈다: ExampleTests
- ② 화면 지적은 수동 검토 사유와 함께 나오고 단독으로 공개 보류를 만들지 않는다: ScreenFindingTests
- ③ 이미지 파일이 바뀌면 계산 단계가 해시 불일치로 실패한다: HashMismatchTests
- ④ 문서가 "에이전트가 본 결과이며 사람이 그 장면을 확인해야 한다"는 한계를 말한다: DocumentTests
소유자 결정 2(기계 인식 글자의 식별자는 수동 검토, 사람이 원본을 확인한 기록이 있으면 공개 보류): MachineIdentifierTests.
입력 기록의 구분을 초안이 바꿀 수 없다: DistinctionTests. 형식·깨진 파일·크기: FormatTests. 메타데이터: MetadataTests.
이미지는 모두 이 파일이나 tools/make_image_examples.py가 만든 합성 그림이고, 번호·이름·좌표는 지어낸 값이다.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))

from calculate_status import (  # noqa: E402
    LIMIT_HUMAN_CHECKED,
    LIMIT_IMAGE,
    LIMIT_IMAGE_FILES_UNVERIFIED,
    LIMIT_MACHINE_ID,
    run,
)
from extract_content import draft_skeleton, extract  # noqa: E402
from generate_report import render, summary  # noqa: E402
from make_image_examples import card_png, cover_png, photo_jpeg, qr_png  # noqa: E402
from narak_image import MAX_IMAGE_BYTES, ImageError, exif_kinds, image_record  # noqa: E402
from narak_lib import load_json, load_schema  # noqa: E402

EXAMPLES = SKILL_DIR / "examples"
PHONE = "010-1234-5678"
META = {"analyzed_at": "2026-12-10T09:30:00+09:00", "publish_at": "2026-12-10T12:00:00+09:00",
        "publish_at_assumed": False, "timezone_assumed": False, "market": "KR", "platform": "instagram",
        "audience": None}
CARD_TEXT = f"# 이미지 속 글자\n\n## M001 card.png\n\nNEW BREAD\n0 KCAL FOREVER\nCALL {PHONE}\n"
EXAMPLE_VALUES = ("EXAMPLE", "SYNTH-1", "2026:12:01")  # image-photo.jpg의 EXIF에 넣은 꾸며낸 값


def cli(*args: str, cwd: Path = SKILL_DIR) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


# ---- 합성 이미지 만들기 ----

def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png(*extra: bytes, width: int = 4, height: int = 4, tail: bytes = b"") -> bytes:
    """흑백 8비트 PNG. extra는 IHDR 뒤, IDAT 앞에 넣는 덩어리."""
    raw = b"".join(b"\x00" + b"\x80" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + b"".join(extra) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"") + tail)


def tiff(*entries: tuple[int, int, int, bytes], order: str = ">", gps: list | None = None) -> bytes:
    """IFD0 하나(와 선택 GPS IFD)만 있는 EXIF TIFF. 값은 4바이트 자리에 넣는다."""
    head = (b"MM\x00\x2a" if order == ">" else b"II\x2a\x00") + struct.pack(order + "I", 8)
    items = list(entries)
    gps_at = 8 + 2 + 12 * (len(items) + (1 if gps is not None else 0)) + 4
    if gps is not None:
        items.append((0x8825, 4, 1, struct.pack(order + "I", gps_at)))
    ifd = struct.pack(order + "H", len(items)) + b"".join(
        struct.pack(order + "HHI", t, ty, n) + v.ljust(4, b"\x00") for t, ty, n, v in items) + struct.pack(order + "I", 0)
    out = head + ifd
    if gps is not None:
        out += struct.pack(order + "H", len(gps)) + b"".join(
            struct.pack(order + "HHI", t, ty, n) + v.ljust(4, b"\x00") for t, ty, n, v in gps) + struct.pack(order + "I", 0)
    return out


def jpeg_with(*segments: tuple[int, bytes]) -> bytes:
    """예시 사진 JPEG의 SOI 뒤에 자리를 끼운다."""
    base = photo_jpeg()
    return base[:2] + b"".join(struct.pack(">BBH", 0xFF, m, len(b) + 2) + b for m, b in segments) + base[2:]


def kinds_of(data: bytes, name: str = "x.png") -> list[str]:
    return image_record(data, name, "M001")["metadata_kinds"]


# ---- 파이프라인 도우미 ----

def make_case(folder: Path, text: str = CARD_TEXT, image: bytes | None = None, image_name: str = "card.png"):
    """옮겨 적은 문서와 이미지를 쓰고 (추출본, 초안 뼈대, 원문 바이트, 이미지 바이트, 경로들)을 돌려준다."""
    doc = folder / "image-text.md"
    doc.write_text(text, encoding="utf-8", newline="\n")
    img = folder / image_name
    img.write_bytes(card_png() if image is None else image)
    ex = extract(doc, [str(img)])
    return ex, draft_skeleton(ex, META), doc.read_bytes(), img.read_bytes(), doc, img


def complete(draft: dict, *findings: dict) -> dict:
    """검색과 여섯 항목을 채워, 판정이 발견 사항만으로 정해지게 한다."""
    draft["freshness"] = {"web_verified": True, "as_of": "2026-12-10T09:20:00+09:00",
                          "windows_checked": ["24h", "72h", "7d"], "queries": ["동네 빵집 소식"]}
    for d in draft["dimensions"].values():
        d.update(level=0, confidence="medium", rationale="해당 없음")
    for m in draft["input"].get("media", []):  # QR 코드 확인은 tests/test_qr_check.py가 본다. 여기서는 찾지 못한 것으로 둔다
        m["qr_check"] = {"result": "none_seen", "finding_ids": []}
    # 남의 저작물 확인(ADR 0019)도 마친 것으로 둔다. 이 시험의 입력에는 남의 저작물이 없다.
    draft["copyright_check"] = {"result": "none_seen", "finding_ids": []}
    draft["findings"] = list(findings)
    for f in findings:
        draft["dimensions"][f["category"]].update(level=2, finding_ids=[f["id"]])
    draft["perspectives"] = [{"persona": p, "summary": "요약"} for p in
                             ("general_reader", "critical_reader", "affected_party", "fact_checker", "clip_editor")]
    return draft


def phone_finding(fid: str = "F001", severity: str = "critical", **extra) -> dict:
    return {"id": fid, "excerpt": "CALL [전화번호]", "location": {"line_start": 7, "line_end": 7},
            "category": "legal_ethical", "severity": severity, "confidence": "high",
            "basis": {"type": "content_property", "property": "personal_information"},
            "interpretation": "개인 번호가 보인다", "evidence": [], "counterargument": "가게 번호일 수 있다",
            "suggested_edit": "예약 링크로 바꾼다", **extra}


def ambiguity_finding(fid: str = "F001", severity: str = "critical", line: int = 7, excerpt: str = "CALL [전화번호]",
                      **extra) -> dict:
    """줄 위치의 textual_ambiguity 지적(근거 유형만 다르다. 검증 1회차 발견 1의 재현)."""
    return {**phone_finding(fid, severity, **extra), "excerpt": excerpt, "location": {"line_start": line, "line_end": line},
            "basis": {"type": "textual_ambiguity", "alternative_reading": "가게 번호 또는 개인 연락처로 읽힌다."}}


def event_finding(fid: str = "F001", severity: str = "critical", line: int = 7, excerpt: str = "CALL [전화번호]",
                  **extra) -> dict:
    """줄 위치의 current_event 지적(합성 출처 하나)."""
    ev = {"url": "https://news.example.invalid/a", "title": "동네 빵집 행사 보도", "published_at": "2026-12-08",
          "event_date": None, "retrieved_at": "2026-12-10T09:20:00+09:00", "relevance": "같은 행사", "window": None,
          "warnings": []}
    return {**phone_finding(fid, severity, **extra), "excerpt": excerpt, "location": {"line_start": line, "line_end": line},
            "basis": {"type": "current_event"}, "evidence": [ev]}


def screen_finding(fid: str = "F001", severity: str = "critical", region=None, image_id: str = "M001",
                   basis=None, **extra) -> dict:
    return {"id": fid, "excerpt": "사람 얼굴이 보인다",
            "location": {"kind": "image_region", "image_id": image_id,
                         "region": region or {"x": 0, "y": 0, "width": 40, "height": 40}},
            "category": "legal_ethical", "severity": severity, "confidence": "medium",
            "basis": basis or {"type": "content_property", "property": "personal_information"},
            "interpretation": "제3자의 얼굴이 나온다", "evidence": [], "counterargument": "동의를 받았을 수 있다",
            "suggested_edit": "얼굴을 가린 사본을 쓴다", **extra}


def human_check(draft: dict, **extra) -> dict:
    m = draft["input"]["media"][0]
    return {"media_id": m["id"], "media_sha256": m["sha256"], "checked_by": "작성자 본인", **extra}


def write_json(path: Path, data) -> str:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


class FormatTests(unittest.TestCase):
    """입력 기록: 서명으로 정한 형식, 크기, SHA-256. 받지 않는 형식과 깨진 파일은 종료 코드 2와 한 줄 오류다."""

    def extract_error(self, data: bytes, name: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "t.md"
            doc.write_text("글자 없음\n", encoding="utf-8")
            img = Path(d) / name
            img.write_bytes(data)
            res = cli("scripts/extract_content.py", str(doc), "--image", str(img))
        self.assertEqual((res.returncode, res.stdout), (2, ""), res.stderr)
        self.assertTrue(res.stderr.startswith("오류: "), res.stderr)
        self.assertEqual(len(res.stderr.splitlines()), 1, res.stderr)
        self.assertNotIn("처리하지 못한 오류", res.stderr)
        return res.stderr

    def test_records_of_examples(self):
        card = image_record(card_png(), "examples/image-card.png", "M001")
        self.assertEqual({k: card[k] for k in ("path", "format", "width", "height", "metadata_kinds")},
                         {"path": "image-card.png", "format": "png", "width": 480, "height": 270, "metadata_kinds": []})
        self.assertEqual(card["sha256"], hashlib.sha256(card_png()).hexdigest())
        self.assertEqual(card["size_bytes"], len(card_png()))
        photo = image_record(photo_jpeg(), "image-photo.jpg", "M002")
        self.assertEqual((photo["format"], photo["width"], photo["height"]), ("jpeg", 320, 240))

    def test_extension_must_match_signature(self):
        self.assertIn("파일 머리는 PNG인데 확장자가 .jpg다", self.extract_error(png(), "x.jpg"))
        self.assertIn("파일 머리는 JPEG인데 확장자가 .png다", self.extract_error(photo_jpeg(), "x.png"))
        self.assertIn("확장자가 (없음)다", self.extract_error(png(), "noext"))
        for name in ("x.PNG", "x.jpeg", "x.JPG"):  # 대소문자는 가리지 않는다
            data = png() if name.lower().endswith("png") else photo_jpeg()
            self.assertEqual(image_record(data, name, "M001")["path"], name)

    def test_unsupported_and_non_image_files(self):
        cases = {
            "x.gif": (b"GIF89a" + b"\x00" * 20, "GIF 형식은 받지 않는다"),
            "x.webp": (b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8, "WebP 형식은 받지 않는다"),
            "x.bmp": (b"BM" + b"\x00" * 40, "BMP 형식은 받지 않는다"),
            "x.png": ("가짜 이미지\n".encode("utf-8"), "PNG나 JPEG 이미지가 아니다"),
            "y.png": (b"", "PNG나 JPEG 이미지가 아니다"),
            "z.png": (png(chunk(b"acTL", b"\x00\x00\x00\x02\x00\x00\x00\x00")), "애니메이션 PNG(APNG)는 받지 않는다"),
        }
        for name, (data, message) in cases.items():
            with self.subTest(name=name):
                self.assertIn(message, self.extract_error(data, name))

    def test_broken_files(self):
        good = png()
        crc_broken = bytearray(good)
        crc_broken[30] ^= 0xFF  # IHDR 본문
        cases = {
            "잘린 PNG": (good[:40], "PNG"),
            "CRC": (bytes(crc_broken), "CRC가 맞지 않는다"),
            "덩어리 길이": (good[:8] + struct.pack(">I", 2**31) + good[12:], "길이가 파일 범위를 넘는다"),
            "IHDR 없음": (b"\x89PNG\r\n\x1a\n" + chunk(b"IEND", b""), "첫 덩어리가 IHDR가 아니다"),
            "크기 0": (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 0, 4, 8, 0, 0, 0, 0)),
                     "가로·세로 크기가 틀렸다"),
            "잘린 JPEG": (photo_jpeg()[:20], "JPEG"),
            "SOF 없음": (b"\xff\xd8" + struct.pack(">BBH", 0xFF, 0xDA, 4) + b"\x00\x00", "크기 정보(SOF)가 없다"),
            "JPEG 길이": (b"\xff\xd8\xff\xe1\xff\xff" + b"\x00" * 10, "길이가 파일 범위를 넘는다"),
            "SOI만": (b"\xff\xd8\xff", "JPEG"),
        }
        for label, (data, message) in cases.items():
            with self.subTest(case=label):
                name = "x.png" if data.startswith(b"\x89PNG") else "x.jpg"
                self.assertIn(message, self.extract_error(data, name))

    def test_truncations_never_raise_other_errors(self):
        # 예시 두 장을 모든 길이로 자른 것: 기록이 나오거나 ImageError다(다른 예외 없음).
        for name, data in (("a.png", png(chunk(b"eXIf", tiff((0x010F, 2, 4, b"ABC\x00"))))), ("a.jpg", photo_jpeg())):
            for n in range(0, len(data), max(1, len(data) // 400)):
                try:
                    image_record(data[:n], name, "M001")
                except ImageError:
                    pass

    def test_large_file_rejected_before_reading(self):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "t.md"
            doc.write_text("글자 없음\n", encoding="utf-8")
            img = Path(d) / "big.png"
            with img.open("wb") as fh:
                fh.write(png())
                fh.truncate(MAX_IMAGE_BYTES + 1)
            started = time.perf_counter()
            res = cli("scripts/extract_content.py", str(doc), "--image", str(img))
            elapsed = time.perf_counter() - started
        self.assertEqual((res.returncode, res.stdout), (2, ""))
        self.assertIn("20MiB보다 크다", res.stderr)
        self.assertLess(elapsed, 30)

    def test_positional_image_and_other_cli_errors(self):
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "card.png"
            img.write_bytes(card_png())
            res = cli("scripts/extract_content.py", str(img))
            self.assertEqual((res.returncode, res.stdout), (2, ""))
            self.assertIn("이미지는 --image로 넘기고", res.stderr)
            doc = Path(d) / "t.md"
            doc.write_text("글자\n", encoding="utf-8")
            res = cli("scripts/extract_content.py", str(doc), "--image", str(Path(d) / "none.png"))
            self.assertEqual((res.returncode, res.stdout), (2, ""))
            self.assertTrue(res.stderr.startswith("오류: 파일을 읽을 수 없다: "), res.stderr)
            (Path(d) / "sub").mkdir()
            (Path(d) / "sub" / "card.png").write_bytes(card_png())
            res = cli("scripts/extract_content.py", str(doc), "--image", str(img), "--image", str(Path(d) / "sub" / "card.png"))
            self.assertEqual(res.returncode, 2)
            self.assertIn("같은 파일 이름(card.png)의 이미지를 두 번 넘겼다", res.stderr)
            srt = Path(d) / "c.srt"
            srt.write_text("1\n00:00:01,000 --> 00:00:02,000\n안녕\n", encoding="utf-8")
            res = cli("scripts/extract_content.py", str(srt), "--image", str(img))
            self.assertEqual(res.returncode, 2)
            self.assertIn("자막 파일에는 쓰지 않는다", res.stderr)


class MetadataTests(unittest.TestCase):
    """메타데이터는 종류만 적고 값은 적지 않는다. 읽지 못한 부분은 읽지 못했다고 적는다(없다고 하지 않는다)."""

    def test_png_chunks(self):
        gps = tiff(gps=[(0, 1, 4, b"\x02\x03\x00\x00"), (1, 2, 2, b"N\x00")])
        cases = {
            "eXIf GPS": (png(chunk(b"eXIf", gps)), ["gps"]),
            "eXIf 기기": (png(chunk(b"eXIf", tiff((0x0110, 2, 4, b"MOD\x00"), order="<"))), ["device"]),
            "tEXt Author": (png(chunk(b"tEXt", b"Author\x00Kim Gasang")), ["author"]),
            "zTXt 설명": (png(chunk(b"zTXt", b"Description\x00\x00" + zlib.compress(b"x"))), ["comment"]),
            "iTXt XMP": (png(chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00<x/>")), ["xmp"]),
            "tIME": (png(chunk(b"tIME", b"\x07\xea\x0c\x01\x0a\x00\x00")), ["datetime"]),
            "모르는 덩어리": (png(chunk(b"prVt", b"secret")), ["other_block"]),
            "IEND 뒤 자료": (png(tail=b"trailing"), ["other_block"]),
            "표준 덩어리만": (png(chunk(b"pHYs", b"\x00" * 9), chunk(b"gAMA", b"\x00\x00\xb1\x8f")), []),
        }
        for label, (data, expected) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(kinds_of(data), expected)

    def test_jpeg_segments(self):
        self.assertEqual(kinds_of(photo_jpeg(), "x.jpg"), ["gps", "device", "datetime"])
        cases = {
            "주석": ((0xFE, b"hello"), ["comment"]),
            "XMP": ((0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x/>"), ["xmp"]),
            "IPTC": ((0xED, b"Photoshop 3.0\x008BIM"), ["iptc"]),
            "기타 APP": ((0xE5, b"vendor"), ["other_block"]),
            "작성자 EXIF": ((0xE1, b"Exif\x00\x00" + tiff((0x013B, 2, 4, b"Kim\x00"), order="<")), ["author"]),
        }
        for label, (segment, expected) in cases.items():
            with self.subTest(case=label):
                kinds = kinds_of(jpeg_with(segment), "x.jpg")
                for k in expected:
                    self.assertIn(k, kinds)

    def test_gps_with_only_version_is_not_location(self):
        self.assertEqual(exif_kinds(tiff(gps=[(0, 1, 4, b"\x02\x03\x00\x00")])), set())

    def test_broken_exif_is_unreadable_not_absent(self):
        cases = {
            "IFD 위치가 범위 밖": b"MM\x00\x2a\x00\x00\xff\xff",
            "항목 수가 범위 밖": b"MM\x00\x2a\x00\x00\x00\x08\xff\xff",
            "바이트 순서 표시 없음": b"XX\x00\x2a\x00\x00\x00\x08",
            "짧음": b"MM\x00",
            "다음 IFD가 자기 자신": tiff((0x0110, 2, 4, b"MOD\x00"))[:-4] + struct.pack(">I", 8),
        }
        for label, data in cases.items():
            with self.subTest(case=label):
                self.assertIn("exif_unreadable", exif_kinds(data))
        # GPS 자리를 가리키는데 읽지 못하면 위치가 있다고 보고, 읽지 못했다고도 적는다.
        broken_gps = tiff((0x8825, 4, 1, struct.pack(">I", 0xFFFF0000)))
        self.assertEqual(exif_kinds(broken_gps), {"gps", "exif_unreadable"})

    def test_random_exif_finishes_quickly(self):
        rng = random.Random(20261214)
        base = tiff((0x010F, 2, 4, b"ABC\x00"), (0x8769, 4, 1, struct.pack(">I", 8)), gps=[(1, 2, 2, b"N\x00")])
        started = time.perf_counter()
        for _ in range(3000):
            data = bytearray(base + bytes(rng.randrange(256) for _ in range(rng.randrange(0, 64))))
            for _ in range(rng.randrange(1, 6)):
                data[rng.randrange(len(data))] = rng.randrange(256)
            kinds = exif_kinds(bytes(data))
            self.assertLessEqual(kinds, {"gps", "device", "author", "datetime", "comment", "xmp", "iptc",
                                         "maker_note", "exif_unreadable"})
        self.assertLess(time.perf_counter() - started, 20)

    def test_values_never_in_outputs(self):
        # 예시 사진의 EXIF 값(기기 이름, 촬영 시각)과 텍스트 덩어리 값이 추출본, 초안, 보고서, Markdown에 없다.
        author = "Kim Gasang Author"
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d), "## M001\n\n(글자 없음)\n", jpeg_with(
                (0xFE, author.encode())), "photo.jpg")
            report, errors = run(complete(draft), ex, raw, {img.name: data})
            self.assertEqual(errors, [])
            text = json.dumps([ex, draft, report], ensure_ascii=False) + render(report)
        for value in (*EXAMPLE_VALUES, author, "Gasang"):
            self.assertNotIn(value, text)
        self.assertIn("촬영 위치(EXIF GPS)", text)


class MachineIdentifierTests(unittest.TestCase):
    """소유자 결정 2: 옮겨 적은 글자에서 찾은 식별자는 가리고 수동 검토로 보낸다. 사람이 확인한 기록이 있으면 공개 보류."""

    def run_card(self, *findings, images=True, mutate=None) -> tuple[dict | None, list[str]]:
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            draft = complete(draft, *[f(draft) if callable(f) else f for f in findings])
            if mutate:
                mutate(draft)
            return run(draft, ex, raw, {img.name: data} if images else None)

    def test_without_human_check_manual_review_only(self):
        report, errors = self.run_card(phone_finding())
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["findings"][0]["judged_severity"], "high")
        self.assertIn("personal_information", report["manual_review"]["reasons"])
        self.assertIn(LIMIT_MACHINE_ID.format(ids="F001", cap="high"), report["limitations"])
        self.assertNotIn(PHONE, json.dumps(report, ensure_ascii=False) + render(report))
        self.assertEqual(report["findings"][0]["excerpt"], "CALL [전화번호]")

    def test_with_human_check_hold(self):
        report, errors = self.run_card(lambda d: phone_finding(human_check=human_check(d)))
        self.assertEqual(errors, [])
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("hold_recommended", "critical"))
        self.assertIn(LIMIT_HUMAN_CHECKED.format(ids="F001"), report["limitations"])
        md = render(report)
        self.assertIn("사람의 원본 확인(초안에 적힌 기록, 계산 단계는 검증하지 못함): M001 `card.png`, 확인한 사람: 작성자 본인", md)

    def test_human_check_counts_without_image_file(self):
        # 기록은 추출본의 해시를 가리킨다. 계산 단계가 이미지 파일을 읽지 못해도 기록은 같게 다루고, 대조하지 못했다고 적는다.
        report, errors = self.run_card(lambda d: phone_finding(human_check=human_check(d)), images=False)
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "hold_recommended")
        self.assertIs(report["input"]["media"][0]["file_verified"], False)
        self.assertIn(LIMIT_IMAGE_FILES_UNVERIFIED.format(ids="M001"), report["limitations"])

    def test_same_text_as_human_written_input_still_holds(self):
        # 같은 글을 사람이 쓴 텍스트로 넣으면(--image 없음) 지금처럼 공개 보류다(판정이 낮아지지 않는다).
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "post.md"
            doc.write_text(CARD_TEXT, encoding="utf-8", newline="\n")
            ex = extract(doc)
            draft = complete(draft_skeleton(ex, META), phone_finding())
            report, errors = run(draft, ex, doc.read_bytes())
        self.assertEqual(errors, [])
        self.assertNotIn("kind", report["input"])
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("hold_recommended", "critical"))

    def test_human_check_rules(self):
        cases = {
            "다른 해시": (lambda d: phone_finding(human_check=human_check(d, media_sha256="0" * 64)),
                       "human_check의 media_sha256이 M001의 해시와 다르다"),
            "없는 이미지": (lambda d: phone_finding(human_check=human_check(d, media_id="M009")),
                        "human_check의 media_id M009가 input.media의 이미지가 아니다"),
            "화면 지적": (lambda d: screen_finding(human_check=human_check(d)),
                      "human_check는 옮겨 적은 문서의 줄 위치에 있고 인용 범위에 확정 식별자가 든 지적에만 쓴다"),
            "식별자 없는 줄": (lambda d: ambiguity_finding(line=6, excerpt="0 KCAL FOREVER", human_check=human_check(d)),
                         "F001: human_check는 인용 범위에 확정 식별자(전화번호, 이메일, 주민등록번호)가 든 지적에만 쓴다"),
            "빈 확인자": (lambda d: phone_finding(human_check=human_check(d, checked_by=" ")), "checked_by"),
            "보이지 않는 확인자": (lambda d: phone_finding(human_check=human_check(d, checked_by="\u200b")),
                           "human_check의 checked_by에 보이는 글자가 없다"),
            "여러 줄 확인자": (lambda d: phone_finding(human_check=human_check(d, checked_by="작성자\n# 가짜 제목")), "checked_by"),
        }
        for label, (finding, message) in cases.items():
            with self.subTest(case=label):
                report, errors = self.run_card(finding)
                self.assertIsNone(report)
                self.assertIn(message, " ".join(errors))

    def test_human_check_rejected_on_text_input(self):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "post.md"
            doc.write_text(CARD_TEXT, encoding="utf-8", newline="\n")
            ex = extract(doc)
            check = {"media_id": "M001", "media_sha256": "a" * 64, "checked_by": "작성자 본인"}
            report, errors = run(complete(draft_skeleton(ex, META), phone_finding(human_check=check)), ex, doc.read_bytes())
        self.assertIsNone(report)
        self.assertIn("F001: human_check는 이미지 입력(input.kind image)의 지적에만 쓴다", errors)

    def test_skeleton_default_is_not_checked(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, *_ = make_case(Path(d))
        self.assertEqual(draft["findings"], [])
        self.assertNotIn("human_check", json.dumps(draft))
        self.assertEqual(draft["input"]["kind"], "image")
        self.assertEqual(draft["manual_review"]["reasons"], ["personal_information"])  # 옮겨 적은 글자의 전화번호

    def test_checked_by_is_masked(self):
        report, errors = self.run_card(lambda d: phone_finding(human_check=human_check(d, checked_by="김가상 씨")))
        self.assertEqual(errors, [])
        self.assertEqual(report["findings"][0]["human_check"]["checked_by"], "[이름] 씨")


class BasisBypassTests(unittest.TestCase):
    """검증 1회차 발견 1: 옮겨 적은 글자의 확정 식별자가 인용 범위에 든 줄 위치 지적은 근거 유형과 관계없이, human_check가
    없으면 high를 넘지 않고 personal_information 사유가 그 지적에 묶인다. 식별자가 없는 지적은 이전과 같다."""

    def run_card(self, *findings, raw=True):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d))
            draft = complete(draft, *[f(draft) if callable(f) else f for f in findings])
            return run(draft, ex, src if raw else None, {img.name: data})

    def assert_capped(self, report, fid="F001"):
        judged = {f["id"]: f["judged_severity"] for f in report["findings"]}
        self.assertEqual((report["status"], judged[fid]), ("review_required", "high"))
        self.assertIn({"reason": "personal_information", "source": fid}, report["manual_review"]["sources"])
        self.assertTrue(any(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") and f"({fid})" in x
                            for x in report["limitations"]))

    def test_other_bases_capped_without_human_check(self):
        # 재현 다섯 가지: 중의성·current_event 각각 단독, 화면 지적과 섞음, 그리고 인용을 문서에 없는 글로 바꾼 current_event.
        cases = {
            "중의성 단독": [ambiguity_finding()],
            "current_event 단독": [event_finding()],
            "중의성 + 화면 지적": [ambiguity_finding(), screen_finding("F002")],
            "current_event + 화면 지적": [event_finding(), screen_finding("F002")],
            "current_event, 문서에 없는 인용": [event_finding(excerpt="전화 주세요 [전화번호] 언제든지")],
        }
        for label, findings in cases.items():
            with self.subTest(case=label):
                report, errors = self.run_card(*findings)
                self.assertEqual(errors, [])
                self.assert_capped(report)
                self.assertNotIn(PHONE, json.dumps(report, ensure_ascii=False) + render(report))

    def test_other_bases_with_human_check_hold(self):
        for make in (ambiguity_finding, event_finding):
            with self.subTest(basis=make.__name__):
                report, errors = self.run_card(lambda d: make(human_check=human_check(d)))
                self.assertEqual(errors, [])
                self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                 ("hold_recommended", "critical"))
                self.assertIn({"reason": "personal_information", "source": "F001"}, report["manual_review"]["sources"])
                self.assertIn(LIMIT_HUMAN_CHECKED.format(ids="F001"), report["limitations"])

    def test_human_check_lifts_only_the_machine_cap(self):
        # 다른 property(입증할 수 없는 content_property)는 기록이 있어도 기존 상한(high)이 남는다.
        finding = lambda d: {**phone_finding(human_check=human_check(d)),
                             "basis": {"type": "content_property", "property": "false_or_exaggerated_claim"}}
        report, errors = self.run_card(finding)
        self.assertEqual(errors, [])
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))

    def test_control_without_identifier_unchanged(self):
        # 대조군: 같은 카드에서 식별자가 없는 줄(6행)의 current_event·중의성 critical은 수정 전과 같이 공개 보류다.
        for make in (event_finding, ambiguity_finding):
            with self.subTest(basis=make.__name__):
                report, errors = self.run_card(make(line=6, excerpt="0 KCAL FOREVER"))
                self.assertEqual(errors, [])
                self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                 ("hold_recommended", "critical"))
                self.assertFalse(any(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") for x in report["limitations"]))
                self.assertNotIn({"reason": "personal_information", "source": "F001"}, report["manual_review"]["sources"])

    def test_without_content_uses_extract_candidates(self):
        # 원문을 읽지 못하면 추출본의 개인정보 후보(줄, 종류)로 본다. --content를 빼서 피할 수 없다.
        report, errors = self.run_card(ambiguity_finding(), raw=False)
        self.assertEqual(errors, [])
        self.assert_capped(report)
        report, errors = self.run_card(ambiguity_finding(line=6, excerpt="0 KCAL FOREVER"), raw=False)
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "hold_recommended")

    def test_text_and_subtitle_inputs_unchanged(self):
        # 사람이 쓴 텍스트에서 같은 줄의 중의성 critical은 그대로 공개 보류다(자막은 test_subtitle의 회귀가 본다).
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "post.md"
            doc.write_text(CARD_TEXT, encoding="utf-8", newline="\n")
            ex = extract(doc)
            report, errors = run(complete(draft_skeleton(ex, META), ambiguity_finding()), ex, doc.read_bytes())
        self.assertEqual(errors, [])
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("hold_recommended", "critical"))


class UnconfirmedIdentifierTests(unittest.TestCase):
    """검증 2회차 발견 1·2: 이미지 입력의 줄 위치 지적에서 확정 식별자가 없다고 확인하지 못하면(위치가 어긋남, 인용이 여러 곳에
    맞음, 원문이 없고 후보 정보가 손상됨) 식별자가 있는 것으로 다룬다. 확인했고 없을 때만 이전처럼 판정한다.
    calculate_status의 새 이름은 모듈로 읽는다(이전 커밋에서 이 클래스만 실패로 세려는 것)."""

    def run_text(self, text: str, *findings, raw=True, mutate_ex=None, mutate=None):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d), text)
            draft = complete(draft, *[f(draft) if callable(f) else f for f in findings])
            if mutate:
                mutate(draft)
            if mutate_ex:
                mutate_ex(ex)
            return run(draft, ex, src if raw else None, {img.name: data})

    def assert_capped(self, report, fid="F001"):
        judged = {f["id"]: f["judged_severity"] for f in report["findings"]}
        self.assertEqual((report["status"], judged[fid]), ("review_required", "high"))
        self.assertIn({"reason": "personal_information", "source": fid}, report["manual_review"]["sources"])
        self.assertTrue(any(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") and f"({fid})" in x
                            for x in report["limitations"]))

    def assert_holds(self, report):
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("hold_recommended", "critical"))
        self.assertFalse(any(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") for x in report["limitations"]))

    def test_location_one_line_off(self):
        # 발견 1 재현: 인용 'CALL [전화번호]'는 그대로 두고 위치만 7행에서 6행(0 KCAL FOREVER)으로 옮긴다.
        import calculate_status as cs
        for make in (ambiguity_finding, event_finding):
            with self.subTest(basis=make.__name__):
                report, errors = self.run_text(CARD_TEXT, make(line=6))
                self.assertEqual(errors, [])
                self.assert_capped(report)
                self.assertIn(cs.LIMIT_MACHINE_ID_FALLBACK.format(ids="F001"), report["limitations"])

    def test_every_match_is_checked(self):
        # 발견 1 보조 재현: 두 줄 범위에서 인용이 식별자 없는 줄과 있는 줄 양쪽에 맞는다. 두 순서 모두 high다.
        pairs = {
            "별표 번호": ("CALL 010-****-****", f"CALL {PHONE}", "CALL 010-****-****"),
            "띄어 쓴 번호": ("CALL 010 - 1234 - 5678", f"CALL {PHONE}", f"CALL {PHONE}"),
            "띄어 쓴 메일": ("write sample @example.invalid", "write sample@example.invalid", "write sample@example.invalid"),
        }
        for label, (plain, ident, excerpt) in pairs.items():
            for order in ("식별자 줄이 뒤", "식별자 줄이 앞"):
                a, b = (plain, ident) if order == "식별자 줄이 뒤" else (ident, plain)
                text = f"# 이미지 속 글자\n\n## M001 card.png\n\n{a}\n{b}\n"
                finding = {**event_finding(excerpt=excerpt), "location": {"line_start": 5, "line_end": 6}}
                with self.subTest(pair=label, order=order):
                    report, errors = self.run_text(text, finding)
                    self.assertEqual(errors, [])
                    self.assert_capped(report)
                    self.assertNotIn(PHONE, json.dumps(report, ensure_ascii=False) + render(report))

    def test_controls_unchanged(self):
        # 대조군: 식별자 없는 6행의 정확한 문구, 같은 줄의 다른 문구에만 정확히 맞는 인용, 두 줄 중 식별자 없는 줄에만
        # 맞는 인용은 공개 보류 그대로다.
        for make in (ambiguity_finding, event_finding):
            with self.subTest(case="6행 정확한 문구", basis=make.__name__):
                report, errors = self.run_text(CARD_TEXT, make(line=6, excerpt="0 KCAL FOREVER"))
                self.assertEqual(errors, [])
                self.assert_holds(report)
        same_line = f"# 이미지 속 글자\n\n## M001 card.png\n\n특별 행사 접수 안내 {PHONE}\n"
        with self.subTest(case="같은 줄 다른 문구"):
            report, errors = self.run_text(same_line, event_finding(line=5, excerpt="특별 행사 접수 안내"))
            self.assertEqual(errors, [])
            self.assert_holds(report)
        two_lines = f"# 이미지 속 글자\n\n## M001 card.png\n\n0 KCAL FOREVER\nCALL {PHONE}\n"
        with self.subTest(case="두 줄 중 식별자 없는 줄"):
            finding = {**event_finding(excerpt="0 KCAL FOREVER"), "location": {"line_start": 5, "line_end": 6}}
            report, errors = self.run_text(two_lines, finding)
            self.assertEqual(errors, [])
            self.assert_holds(report)

    def test_fallback_is_marked(self):
        # 권장 3(검증 2회차): 인용이 맞지 않아 줄 전체로 정한 지적은 그 지적의 한계 문장에 대체 검사로 적는다. 규칙은 그대로다.
        import calculate_status as cs
        text = f"# 이미지 속 글자\n\n## M001 card.png\n\n특별 행사 접수 안내 {PHONE}\n"
        for excerpt in ("행사 접수", "특별 행사 접수 안내!"):
            with self.subTest(excerpt=excerpt):
                report, errors = self.run_text(text, event_finding(line=5, excerpt=excerpt))
                self.assertEqual(errors, [])
                self.assert_capped(report)
                self.assertIn(cs.LIMIT_MACHINE_ID_FALLBACK.format(ids="F001"), report["limitations"])
        report, errors = self.run_text(CARD_TEXT, ambiguity_finding())
        self.assertNotIn(cs.LIMIT_MACHINE_ID_FALLBACK.format(ids="F001"), report["limitations"])

    def test_damaged_candidates_without_content(self):
        # 발견 2 재현: 원문 없이 추출본의 pii_candidates를 손상시킨다. 형식이 틀리면 초안 오류, 형식은 맞지만 식별자를
        # 확인할 수 없으면(키 없음, 빈 목록, 알 수 없는 종류, 다른 줄) 식별자가 있는 것으로 다룬다.
        def cand(**change):
            return lambda ex: ex["pii_candidates"][0].update(change)

        def drop_type(ex):
            ex["pii_candidates"][0].pop("type")
        treated = {
            "키 지움": lambda ex: ex.pop("pii_candidates"),
            "빈 목록": lambda ex: ex.update(pii_candidates=[]),
            "알 수 없는 type": cand(type="kr_unknown"),
            "다른 줄": cand(line=6),
        }
        rejected = {
            "null": lambda ex: ex.update(pii_candidates=None),
            "객체": lambda ex: ex.update(pii_candidates={}),
            "[null]": lambda ex: ex.update(pii_candidates=[None]),
            "type 지움": drop_type,
            "line 문자열": cand(line="7"),
            "type 빈 배열": cand(type=[]),
        }
        for make in (ambiguity_finding, event_finding):
            for label, mutate in treated.items():
                with self.subTest(case=label, basis=make.__name__):
                    report, errors = self.run_text(CARD_TEXT, make(), raw=False, mutate_ex=mutate)
                    self.assertEqual(errors, [])
                    self.assert_capped(report)
            for label, mutate in rejected.items():
                with self.subTest(case=label, basis=make.__name__):
                    report, errors = self.run_text(CARD_TEXT, make(), raw=False, mutate_ex=mutate)
                    self.assertIsNone(report)
                    self.assertEqual(len(errors), 1)
                    self.assertTrue(errors[0].startswith("추출본(--extract)의 pii_candidates가 extract_content.py의 출력 형식이"
                                                         " 아니다"), errors)

    def test_damaged_candidates_cli_is_one_line(self):
        # type이 빈 배열이어도 내부 오류가 아니라 종료 1과 재추출 안내 한 줄이다.
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ex, draft, raw, data, doc, img = make_case(d)
            ex["pii_candidates"][0]["type"] = []
            res = cli("scripts/calculate_status.py", write_json(d / "draft.json", complete(draft, ambiguity_finding())),
                      "--extract", write_json(d / "extract.json", ex), "--content", str(d / "none.md"),
                      "--image", str(img), "-o", str(d / "r.json"))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertEqual(res.stderr.splitlines()[-1], "draft: 추출본(--extract)의 pii_candidates가 extract_content.py의 출력"
                         " 형식이 아니다(type이 문자열이 아니다). 옮겨 적은 문서와 이미지로 1단계를 다시 한다")
        self.assertNotIn("unhashable", res.stderr)

    def test_normal_empty_candidates_still_hold(self):
        # 식별자 없는 문서의 정상 빈 목록은 원문 없이도 이전처럼 판정한다.
        report, errors = self.run_text("# 이미지 속 글자\n\n## M001 card.png\n\nNEW BREAD\n0 KCAL FOREVER\n",
                                       ambiguity_finding(line=6, excerpt="0 KCAL FOREVER"), raw=False,
                                       mutate=lambda dr: dr["manual_review"].update(reasons=["other_critical"]))
        self.assertEqual(errors, [])
        self.assert_holds(report)

    def test_blank_checked_by_letters(self):
        # 권장 1(검증 2회차): 한글 채움 문자와 변형 선택자만 있는 확인자는 보이는 글자가 없다.
        from narak_lib import has_visible_text
        for value in ("\u3164", "\ufe0f", "\u115f\u1160", "\uffa0\u200b", "\U000e0100"):
            with self.subTest(value=ascii(value)):
                self.assertFalse(has_visible_text(value))
                report, errors = self.run_text(CARD_TEXT, lambda d, v=value: phone_finding(human_check=human_check(d, checked_by=v)))
                self.assertIsNone(report)
                self.assertIn("F001: human_check의 checked_by에 보이는 글자가 없다. 확인한 사람을 적는다", errors)
        for value in ("작성자 본인", "확인 ✔️", "ㅎ"):
            self.assertTrue(has_visible_text(value))
        # 같은 함수를 쓰는 텍스트 입력의 다른 검사: 채움 문자만 있는 출처 제목은 이제 빈 제목으로 거절된다.
        from narak_lib import parse_source
        src = {"url": "https://news.example.invalid/a", "title": "\u3164", "relevance": "관련", "published_at": "2026-12-08",
               "event_date": None, "retrieved_at": "2026-12-10T09:20:00+09:00"}
        with self.assertRaisesRegex(ValueError, "제목이 비어 있거나"):
            parse_source(src)
        self.assertEqual(parse_source({**src, "title": "제목 ✔️"})["title"], "제목 ✔️")

    def test_human_check_on_withheld_finding_without_identifier(self):
        # 권장 2(검증 2회차): 근거 부족으로 빠지는 식별자 없는 줄 지적(식별자 없는 personal_information, 출처 없는
        # current_event)의 human_check도 초안 오류다.
        cases = {
            "식별자 없는 personal_information": lambda d: {**phone_finding(human_check=human_check(d)), "excerpt": "0 KCAL FOREVER",
                                                     "location": {"line_start": 6, "line_end": 6}},
            "출처 없는 current_event": lambda d: {**event_finding(line=6, excerpt="0 KCAL FOREVER",
                                                             human_check=human_check(d)), "evidence": []},
        }
        for label, finding in cases.items():
            with self.subTest(case=label):
                report, errors = self.run_text(CARD_TEXT, finding)
                self.assertIsNone(report)
                self.assertEqual(errors, ["F001: human_check는 인용 범위에 확정 식별자(전화번호, 이메일, 주민등록번호)가 든 지적에만"
                                          " 쓴다. 이 지적의 인용 범위에서는 찾지 못했다"])

    def test_computed_sentence_patterns_are_narrow(self):
        # 권장 3(검증 2회차): 이전 계산 문장으로 지우는 것은 실제로 낼 수 있는 꼴(상한 high, 네 글자 ID)뿐이다.
        import calculate_status as cs
        odd = [cs.LIMIT_MACHINE_ID.format(ids="F001", cap="low"), cs.LIMIT_MACHINE_ID.format(ids="F001", cap="unrelated"),
               cs.LIMIT_MACHINE_ID.format(ids="F0001", cap="high")]
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d))
            draft = complete(draft, ambiguity_finding())
            draft["limitations"] = odd + [cs.LIMIT_MACHINE_ID.format(ids="F009", cap="high")]
            report, errors = run(draft, ex, src, {img.name: data})
        self.assertEqual(errors, [])
        machine = [x for x in report["limitations"] if x.startswith("에이전트가 이미지에서 옮겨 적은 글자")]
        self.assertEqual(len(machine), 4)  # 이상한 꼴 셋(초안의 글로 남음)과 이번 실행의 F001. F009는 지워졌다
        self.assertIn(cs.LIMIT_MACHINE_ID.format(ids="F001", cap="high"), machine)
        self.assertNotIn(cs.LIMIT_MACHINE_ID.format(ids="F009", cap="high"), machine)

    def test_source_unverified_sentence_for_image(self):
        # 권장 3(검증 2회차): 이미지 입력에서 원문을 읽지 못한 한계 문장은 줄 위치의 content_property로 한정한다.
        import calculate_status as cs
        report, errors = self.run_text(CARD_TEXT, ambiguity_finding(), screen_finding("F002"), raw=False)
        self.assertEqual(errors, [])
        self.assertIn(cs.LIMIT_SOURCE_UNVERIFIED_IMAGE, report["limitations"])
        self.assertNotIn(cs.LIMIT_SOURCE_UNVERIFIED, report["limitations"])
        self.assertIn("F002", [f["id"] for f in report["findings"]])


class MaskedQuoteLocationTests(unittest.TestCase):
    """검증 3회차 차단 1: 별표로 가렸거나 띄어 쓴 전화번호 인용의 위치가 어긋나도(6행 지정, 번호는 7행) 사람 확인 없이
    공개 보류가 되지 않는다. 지정한 줄에서 맞지 않으면 같은 대조 규칙으로 문서 전체를 본다."""

    QUOTES = {"별표": "CALL 010-****-****", "띄어 씀": "CALL 010 - 1234 - 5678"}

    def run_card(self, finding, raw=True, mutate_ex=None):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d))
            if mutate_ex:
                mutate_ex(ex)
            return run(complete(draft, finding), ex, src if raw else None, {img.name: data})

    def test_masked_or_spaced_quote_on_wrong_line(self):
        for label, quote in self.QUOTES.items():
            for make in (ambiguity_finding, event_finding):
                for line in (6, 7):
                    with self.subTest(quote=label, basis=make.__name__, line=line):
                        report, errors = self.run_card(make(line=line, excerpt=quote))
                        self.assertEqual(errors, [])
                        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                         ("review_required", "high"))
                        self.assertIn({"reason": "personal_information", "source": "F001"},
                                      report["manual_review"]["sources"])
                        self.assertEqual(report["findings"][0]["excerpt"], "CALL [전화번호]")
                        out = json.dumps(report, ensure_ascii=False) + render(report)
                        self.assertNotIn("1234", out)

    def test_without_content(self):
        # 원문 없이도 같다: 인용이 추출본 글자 어디에도 맞지 않고 문서에 확정 식별자가 있으면 있는 것으로 본다.
        for label, quote in self.QUOTES.items():
            for make in (ambiguity_finding, event_finding):
                with self.subTest(quote=label, basis=make.__name__):
                    report, errors = self.run_card(make(line=6, excerpt=quote), raw=False)
                    self.assertEqual(errors, [])
                    self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                     ("review_required", "high"))

    def test_exact_independent_quote_unchanged(self):
        # 대조군: 지정한 줄에서 정확히 맞는 식별자 없는 인용은 원문 유무와 관계없이 공개 보류다.
        for raw in (True, False):
            for make in (ambiguity_finding, event_finding):
                with self.subTest(raw=raw, basis=make.__name__):
                    report, errors = self.run_card(make(line=6, excerpt="0 KCAL FOREVER"), raw=raw)
                    self.assertEqual(errors, [])
                    self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                     ("hold_recommended", "critical"))

    def test_broken_line_numbers_are_one_line_errors(self):
        # 권장(검증 3회차): 추출본 줄 항목의 n이 정수가 아니면 내부 예외 대신 형식 오류 한 줄과 재추출 안내다.
        changes = {"n 목록": {"n": []}, "n 객체": {"n": {}}, "n 불리언": {"n": True}, "text 숫자": {"text": 3}}
        for label, change in changes.items():
            with self.subTest(change=label):
                report, errors = self.run_card(event_finding(line=6, excerpt="0 KCAL FOREVER"), raw=False,
                                               mutate_ex=lambda ex, c=change: ex["lines"][0].update(c))
                self.assertIsNone(report)
                self.assertEqual(len(errors), 1)
                self.assertTrue(errors[0].startswith("추출본(--extract)의 lines가 extract_content.py의 출력 형식이 아니다("),
                                errors)
                self.assertTrue(errors[0].endswith("옮겨 적은 문서와 이미지로 1단계를 다시 한다"))
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ex, draft, raw, data, doc, img = make_case(d)
            ex["lines"][0]["n"] = []
            res = cli("scripts/calculate_status.py", write_json(d / "draft.json", complete(draft, ambiguity_finding())),
                      "--extract", write_json(d / "extract.json", ex), "--content", str(d / "none.md"),
                      "--image", str(img), "-o", str(d / "r.json"))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertEqual(res.stderr.splitlines()[-1], "draft: 추출본(--extract)의 lines가 extract_content.py의 출력 형식이"
                         " 아니다(n이 정수가 아니다). 옮겨 적은 문서와 이미지로 1단계를 다시 한다")


class NamePlaceholderQuoteTests(unittest.TestCase):
    """검증 4회차 차단: 원문 없이 `[이름]`이 든 인용이 지정한 줄과 정확히 맞으면, 다른 줄에 전화번호가 있어도 식별자 없는
    독립 지적으로 판정한다(이름 자리도 인용 대조의 구간으로 넘기고, 상한은 확정 식별자만 센다)."""

    NAME_LINE = "김가상님 처방약 전량 회수 대상"

    def run_case(self, finding, raw=True, last="CALL " + PHONE):
        text = f"# 이미지 속 글자\n\n## M001 card.png\n\nNEW BREAD\n{self.NAME_LINE}\n{last}\n"

        def reasons(dr):
            dr["manual_review"]["reasons"] = list(dict.fromkeys([*dr["manual_review"]["reasons"], "personal_information"]))
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d), text)
            self.assertIn({"line": 6, "type": "kr_name"}, [{k: c[k] for k in ("line", "type")} for c in ex["pii_candidates"]])
            draft = complete(draft, finding)
            reasons(draft)
            return run(draft, ex, src if raw else None, {img.name: data})

    def test_exact_name_quote_holds(self):
        conditions = {
            "원문 없음": ("[이름]님 처방약 전량 회수 대상", False, "CALL " + PHONE),
            "원문 있음": ("[이름]님 처방약 전량 회수 대상", True, "CALL " + PHONE),
            "7행 OPEN NOW": ("[이름]님 처방약 전량 회수 대상", False, "OPEN NOW"),
            "이름 없는 부분만": ("처방약 전량 회수 대상", False, "CALL " + PHONE),
        }
        for label, (excerpt, raw, last) in conditions.items():
            for make in (ambiguity_finding, event_finding):
                with self.subTest(condition=label, basis=make.__name__):
                    report, errors = self.run_case(make(line=6, excerpt=excerpt), raw=raw, last=last)
                    self.assertEqual(errors, [])
                    self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                     ("hold_recommended", "critical"))
                    self.assertNotIn({"reason": "personal_information", "source": "F001"},
                                     report["manual_review"]["sources"])
                    self.assertNotIn("김가상", json.dumps(report, ensure_ascii=False) + render(report))

    def test_fallback_sentence_names_other_location(self):
        # 사소(검증 4회차): 대체 검사 안내는 문서의 다른 위치에서 식별자를 찾은 경우와 위치를 바로잡으라는 말을 담는다.
        import calculate_status as cs
        self.assertIn("문서의 다른 위치", cs.LIMIT_MACHINE_ID_FALLBACK)
        self.assertIn("위치를 그 줄로 바로잡는다", cs.LIMIT_MACHINE_ID_FALLBACK)


class StarOverPlaceholderTests(unittest.TestCase):
    """검증 5회차 차단: 원문 없이 추출본 글자에 대조할 때 별표가 `[이름]` 통일 표기의 글자(대괄호 포함)를 대신하지 못한다.
    지정한 줄에서 맞지 않으면 문서에 확정 식별자가 있는 한 식별자가 있는 것으로 본다(high / review_required)."""

    def run_lines(self, lines, finding, raw=False, check_extract=None):
        text = "# 이미지 속 글자\n\n## M001 card.png\n\nNEW BREAD\n" + "".join(x + "\n" for x in lines)
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d), text)
            if check_extract:
                check_extract(ex)
            draft = complete(draft, finding)
            draft["manual_review"]["reasons"] = list(dict.fromkeys([*draft["manual_review"]["reasons"],
                                                                    "personal_information"]))
            return run(draft, ex, src if raw else None, {img.name: data})

    def assert_high(self, report):
        self.assertEqual((report["status"], report["findings"][0]["judged_severity"]), ("review_required", "high"))
        self.assertIn({"reason": "personal_information", "source": "F001"}, report["manual_review"]["sources"])

    def line_text(self, n, expected):
        def check(ex):
            self.assertEqual(next(x["text"] for x in ex["lines"] if x["n"] == n), expected)
        return check

    def test_stars_do_not_stand_for_name_placeholder(self):
        # 재현 1: 6행 이름 둘, 7행 이름과 번호. '신규 당첨자 [이름]님 ****'를 6행으로 지정한다(원문에는 별표가 없다).
        names = "신규 당첨자 김가상님 박가상님"
        phone = f"신규 당첨자 김가상님 {PHONE}"
        excerpt = "신규 당첨자 [이름]님 ****"
        cases = {
            "6행 지정, 원문 없음": ([names, phone], 6, False),
            "6행 지정, 원문 있음": ([names, phone], 6, True),
            "두 줄을 뒤집고 이름 줄 지정, 원문 없음": ([phone, names], 7, False),
        }
        for label, (lines, line, raw) in cases.items():
            for make in (ambiguity_finding, event_finding):
                with self.subTest(case=label, basis=make.__name__):
                    report, errors = self.run_lines(
                        lines, make(line=line, excerpt=excerpt), raw=raw,
                        check_extract=self.line_text(line, "신규 당첨자 [이름]님 [이름]님"))
                    self.assertEqual(errors, [])
                    self.assert_high(report)

    def test_twelve_stars_over_three_names(self):
        # 재현 2: 6행의 이름 셋이 8행의 호칭 덕분에 [이름]으로 가려진다. 별표 12개로 번호를 가린 인용을 6행으로 지정한다.
        lines = ["담당자 긴급 연락처 김가상 이가상 박가상", "담당자 긴급 연락처 02-1234-5678", "김가상님 이가상님 박가상님"]
        for make in (ambiguity_finding, event_finding):
            with self.subTest(basis=make.__name__):
                report, errors = self.run_lines(lines, make(line=6, excerpt="담당자 긴급 연락처 ************"),
                                                check_extract=self.line_text(6, "담당자 긴급 연락처 [이름] [이름] [이름]"))
                self.assertEqual(errors, [])
                self.assert_high(report)

    def test_name_and_number_on_other_lines(self):
        # 권장: 6행 0 KCAL FOREVER, 7·8행에 이름과 번호(실제 번호, 별표 번호)를 두고 '[이름]님 CALL …'을 6행으로 지정한다.
        cases = {
            "별표 줄이 뒤": (["0 KCAL FOREVER", f"김가상님 CALL {PHONE}", "김가상님 CALL 010-****-****"],
                         "[이름]님 CALL 010-****-****"),
            "별표 줄이 앞": (["0 KCAL FOREVER", "김가상님 CALL 010-****-****", f"김가상님 CALL {PHONE}"],
                         "[이름]님 CALL 010-****-****"),
            "띄어 쓴 번호": (["0 KCAL FOREVER", f"김가상님 CALL {PHONE}", "김가상님 CALL 010 - 1234 - 5678"],
                        "[이름]님 CALL 010 - 1234 - 5678"),
        }
        for label, (lines, excerpt) in cases.items():
            for raw in (False, True):
                for make in (ambiguity_finding, event_finding):
                    with self.subTest(case=label, raw=raw, basis=make.__name__):
                        report, errors = self.run_lines(lines, make(line=6, excerpt=excerpt), raw=raw)
                        self.assertEqual(errors, [])
                        self.assert_high(report)

    def test_exact_name_quote_still_holds(self):
        # 4회차 차단의 해결은 그대로다: 원문 없이 [이름]이 든 정확한 독립 인용은 다른 줄에 번호가 있어도 공개 보류다.
        lines = ["김가상님 처방약 전량 회수 대상", "CALL " + PHONE]
        for make in (ambiguity_finding, event_finding):
            with self.subTest(basis=make.__name__):
                report, errors = self.run_lines(lines, make(line=6, excerpt="[이름]님 처방약 전량 회수 대상"))
                self.assertEqual(errors, [])
                self.assertEqual((report["status"], report["findings"][0]["judged_severity"]),
                                 ("hold_recommended", "critical"))

    def test_previous_fallback_sentence_is_replaced(self):
        # 사소(검증 5회차): 이 PR의 이전 판이 쓴 대체 검사 문장이 초안에 남아 있어도 이번 실행의 문장 하나만 남는다.
        import calculate_status as cs
        old = cs._LEGACY_MACHINE_ID_FALLBACK.format(ids="F001")
        with tempfile.TemporaryDirectory() as d:
            ex, draft, src, data, doc, img = make_case(Path(d))
            draft = complete(draft, ambiguity_finding(line=6, excerpt="CALL 010-****-****"))
            draft["limitations"] = [old]
            report, errors = run(draft, ex, src, {img.name: data})
        self.assertEqual(errors, [])
        self.assertNotIn(old, report["limitations"])
        self.assertEqual([x for x in report["limitations"] if "(대체 검사)" in x],
                         [cs.LIMIT_MACHINE_ID_FALLBACK.format(ids="F001")])


class LegacyImageReportTests(unittest.TestCase):
    """검증 1회차 발견 2: main ccc1c90이 만든 input.kind image인 0.7 보고서(영상이 섞인 것, 이미지 한 장)를 새 생성기가
    main과 같은 Markdown과 요약으로 연다(추출 기록이 없는 미디어 항목은 종전 표시다)."""

    FIXTURES = ROOT / "tests" / "fixtures" / "report-v0.7-image"

    def test_render_like_main(self):
        for name in ("mixed", "image-only"):
            with self.subTest(case=name), tempfile.TemporaryDirectory() as d:
                out = Path(d) / "r.md"
                res = cli("scripts/generate_report.py", str(self.FIXTURES / f"{name}.report.json"), "-o", str(out))
                self.assertEqual((res.returncode, res.stderr), (0, ""))
                self.assertEqual(load_json(self.FIXTURES / f"{name}.report.json")["schema_version"], "0.7")
                self.assertEqual(out.read_bytes(), (self.FIXTURES / f"{name}.main.md").read_bytes())
                self.assertEqual(res.stdout, (self.FIXTURES / f"{name}.main.summary.txt").read_text(encoding="utf-8"))
                self.assertNotIn("extract_content.py가 파일에서 기록했다", out.read_text(encoding="utf-8"))


class ReviewFollowUpTests(unittest.TestCase):
    """검증 1회차 권장 4·5·6·7·8·9의 고친 동작."""

    def card(self, folder: Path):
        ex, draft, raw, data, doc, img = make_case(folder)
        return ex, complete(draft, phone_finding()), doc, img

    def calc(self, folder: Path, draft: dict, ex: dict, doc: Path, *extra: str):
        return cli("scripts/calculate_status.py", write_json(folder / "draft.json", draft), "--extract",
                   write_json(folder / "extract.json", ex), "--content", str(doc), *extra, "-o", str(folder / "r.json"))

    def test_previous_report_as_draft_keeps_only_this_run_sentences(self):
        # 권장 4: 확인된 보고서를 다음 계산의 초안으로 주고 이미지를 빼면 이번 실행의 "대조하지 못했다"만 남는다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            first, errors = run(complete(draft, phone_finding()), ex, raw, {img.name: data})
            self.assertEqual(errors, [])
            second, errors = run(copy.deepcopy(first), ex, raw)
        self.assertEqual(errors, [])
        verified = "은 계산 단계가 --image로 다시 읽어 SHA-256, 크기, 형식, 메타데이터 종류가 추출본(images)과 같은 것을 확인했다."
        self.assertTrue(any(verified in x for x in first["limitations"]))
        self.assertFalse(any(verified in x for x in second["limitations"]))
        self.assertIn(LIMIT_IMAGE_FILES_UNVERIFIED.format(ids="M001"), second["limitations"])
        self.assertEqual(sum(x.startswith("에이전트가 이미지에서 옮겨 적은 글자") for x in second["limitations"]), 1)

    def test_warnings_for_missing_image_and_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ex, draft, doc, img = self.card(d)
            res = self.calc(d, draft, ex, doc)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("경고: 이미지 M001을 --image로 넘기지 않아 추출본의 해시와 대조하지 않았다", res.stderr)
            res = self.calc(d, draft, ex, d / "none.md", "--image", str(img))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("경고: 원문(--content)을 읽지 못했다. 옮겨 적은 문서의 줄 위치에 있는 content_property 지적은", res.stderr)
            self.assertNotIn("--image로 넘기지 않아", res.stderr)

    def test_broken_extract_images_are_check_failures(self):
        # 권장 5: 추출본 images의 틀린 필드는 내부 오류(종료 2) 대신 종료 1과 한 줄이다.
        changes = {
            "id 지움": lambda ex, dr: ex["images"][0].pop("id"),
            "path 목록": lambda ex, dr: ex["images"][0].update(path=[]),
            "path 객체": lambda ex, dr: ex["images"][0].update(path={}),
            "id 목록": lambda ex, dr: ex["images"][0].update(id=[]),
            "format 함께 지움": lambda ex, dr: (ex["images"][0].pop("format"), dr["input"]["media"][0].pop("format")),
            "size_bytes 함께 지움": lambda ex, dr: (ex["images"][0].pop("size_bytes"),
                                                dr["input"]["media"][0].pop("size_bytes")),
            "id 중복": lambda ex, dr: ex["images"].append(dict(ex["images"][0], path="b.png")),
        }
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ex0, draft0, doc, img = self.card(d)
            for label, change in changes.items():
                with self.subTest(change=label):
                    ex, draft = copy.deepcopy(ex0), copy.deepcopy(draft0)
                    change(ex, draft)
                    res = self.calc(d, draft, ex, doc)
                    self.assertEqual((res.returncode, res.stdout), (1, ""), res.stderr)
                    self.assertEqual(len(res.stderr.splitlines()), 1, res.stderr)
                    self.assertTrue(res.stderr.startswith("draft: 추출본(--extract)의 images가 extract_content.py --image의"
                                                          " 출력 형식이 아니다"), res.stderr)

    def test_png_without_idat_and_truncated_next_ifd(self):
        # 권장 6: IDAT가 없는 PNG는 받지 않는다. 다음 IFD 위치가 잘린 EXIF는 읽지 못했다고 적는다.
        no_idat = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 0, 0, 0, 0))
                   + chunk(b"IEND", b""))
        with self.assertRaisesRegex(ImageError, "화상 자료\\(IDAT\\)가 없다"):
            image_record(no_idat, "x.png", "M001")
        truncated = tiff((0x0112, 3, 1, b"\x00\x01"))[:-4]  # 방향 태그 하나, 다음 IFD 위치 없음
        self.assertEqual(exif_kinds(truncated), {"exif_unreadable"})

    def test_too_many_images_at_calc(self):
        # 권장 8: 계산 단계도 추출과 같은 장수 상한을 파일을 읽기 전에 적용한다.
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ex, draft, doc, img = self.card(d)
            args = [x for i in range(1000) for x in ("--image", f"i{i}.png")]
            res = self.calc(d, draft, ex, doc, *args)
        self.assertEqual((res.returncode, res.stderr), (1, "draft: --image는 999장까지 넘길 수 있다\n"))

    def test_extract_rejects_names_calc_would_reject(self):
        # 권장 9: 줄 구분 글자(U+2028, U+0085)가 든 파일 이름은 추출 단계에서 한 줄 오류로 끝난다.
        for ch in ("\u2028", "\u0085"):
            with self.subTest(char=hex(ord(ch))), tempfile.TemporaryDirectory() as tmp:
                img = Path(tmp) / f"a{ch}b.png"
                try:
                    img.write_bytes(card_png())
                except OSError:
                    self.skipTest("이 파일 시스템은 이 글자를 파일 이름에 쓸 수 없다")
                doc = Path(tmp) / "t.md"
                doc.write_text("글자 없음\n", encoding="utf-8")
                res = cli("scripts/extract_content.py", str(doc), "--image", str(img))
                self.assertEqual((res.returncode, res.stdout), (2, ""))
                self.assertEqual(len(res.stderr.splitlines()), 1, res.stderr)
                self.assertIn("파일 이름에 제어 문자나 줄 구분 문자가 있다", res.stderr)


class ScreenFindingTests(unittest.TestCase):
    """완료 기준 ②: 화면 지적은 위치가 이미지 영역이고 수동 검토 사유와 함께 나오며, 그것만으로 공개 보류가 되지 않는다."""

    def run_screen(self, *findings) -> tuple[dict | None, list[str]]:
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d), "## M001\n\n(글자 없음)\n")
            return run(complete(draft, *findings), ex, raw, {img.name: data})

    def test_critical_screen_finding_alone_is_review_required(self):
        bases = {
            "content_property": ({"type": "content_property", "property": "personal_information"}, "personal_information"),
            "textual_ambiguity": ({"type": "textual_ambiguity", "alternative_reading": "손동작이 다른 뜻으로 읽힌다"},
                                  "other_critical"),
            "content_property other": ({"type": "content_property", "property": "other"}, "other_critical"),
        }
        for label, (basis, reason) in bases.items():
            with self.subTest(basis=label):
                report, errors = self.run_screen(screen_finding(basis=basis))
                self.assertEqual(errors, [])
                self.assertEqual(report["status"], "review_required")
                self.assertEqual(report["findings"][0]["judged_severity"], "high")
                self.assertEqual(report["withheld_findings"], [])
                self.assertIn({"reason": reason, "source": "F001"}, report["manual_review"]["sources"])
                self.assertTrue(any("화면 위치" in x and "(F001)" in x for x in report["limitations"]))
                self.assertIn("이미지 M001 `card.png` 영역 x 0, y 0, 40x40px", render(report))

    def test_region_outside_or_missing_image_rejected(self):
        cases = {
            "영역 밖": (screen_finding(region={"x": 460, "y": 0, "width": 40, "height": 10}),
                      "영역(region)이 이미지 M001의 크기(480x270) 밖으로 나간다"),
            "없는 이미지": (screen_finding(image_id="M002"), "image_id M002가 input.media의 이미지가 아니다"),
        }
        for label, (finding, message) in cases.items():
            with self.subTest(case=label):
                report, errors = self.run_screen(finding)
                self.assertIsNone(report)
                self.assertIn(message, " ".join(errors))

    def test_screen_description_is_masked(self):
        finding = screen_finding(interpretation=f"얼굴 옆에 {PHONE}가 적힌 종이와 김가상 씨 이름표가 보인다")
        finding["excerpt"] = f"번호 {PHONE}"
        report, errors = self.run_screen(finding)
        self.assertEqual(errors, [])
        text = json.dumps(report, ensure_ascii=False) + render(report)
        self.assertNotIn(PHONE, text)
        self.assertNotIn("김가상", text)

    def test_screen_finding_with_text_finding(self):
        # 줄 위치의 다른 critical 지적(사람이 확인한 식별자)이 있으면 그것으로 공개 보류가 된다(화면 지적은 그대로 high).
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            draft = complete(draft, phone_finding(human_check=human_check(draft)), screen_finding("F002"))
            report, errors = run(draft, ex, raw, {img.name: data})
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "hold_recommended")
        self.assertEqual([f["judged_severity"] for f in report["findings"]], ["critical", "high"])


class HashMismatchTests(unittest.TestCase):
    """완료 기준 ③: 추출 뒤 이미지 파일이나 옮겨 적은 문서가 바뀌면 계산 단계가 실패한다."""

    def test_image_changed_after_extract(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            changed = png(width=8)
            report, errors = run(complete(draft), ex, raw, {img.name: changed})
            self.assertIsNone(report)
            self.assertIn("이미지(--image) M001의 sha256이 추출본(images)과 다르다", " ".join(errors))
            # CLI: 같은 이름의 파일을 바꾸고 계산하면 종료 코드 1과 draft: 한 줄이다.
            img.write_bytes(changed)
            res = cli("scripts/calculate_status.py", write_json(Path(d) / "draft.json", complete(draft)),
                      "--extract", write_json(Path(d) / "extract.json", ex), "--content", str(doc), "--image", str(img))
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertTrue(res.stderr.startswith("draft: 이미지(--image) M001의 sha256이 추출본(images)과 다르다"), res.stderr)
        self.assertEqual(len(res.stderr.splitlines()), 1)

    def test_broken_image_at_calc_is_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            report, errors = run(complete(draft), ex, raw, {img.name: data[:50]})
        self.assertIsNone(report)
        self.assertIn("sha256이 추출본(images)과 다르다", " ".join(errors))

    def test_transcript_changed_after_extract(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            report, errors = run(complete(draft), ex, raw + "추가한 줄\n".encode("utf-8"), {img.name: data})
        self.assertIsNone(report)
        self.assertIn("원문(--content)의 sha256·줄 수가 초안의 input과 다르다", " ".join(errors))

    def test_transcript_edited_and_reextracted_text_only(self):
        # 문서를 고친 뒤 추출본과 초안의 input만 새 문서로 맞춰도, 도구(에이전트)가 만든 때의 해시와 달라 실패한다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            edited = raw.replace(b"0 KCAL", b"1 KCAL")
            doc.write_bytes(edited)
            fresh = extract(doc, [str(img)])
            draft["input"].update(sha256=fresh["sha256"], line_count=fresh["line_count"])
            report, errors = run(complete(draft), fresh, edited, {img.name: data})
        self.assertIsNone(report)
        self.assertIn("파생 문서의 해시(input.derived_from.document_sha256)", " ".join(errors))

    def test_missing_image_at_calc_warns_and_continues(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d))
            out = Path(d) / "r.json"
            res = cli("scripts/calculate_status.py", write_json(Path(d) / "draft.json", complete(draft)),
                      "--extract", write_json(Path(d) / "extract.json", ex), "--content", str(doc),
                      "--image", str(Path(d) / "card.png.missing"), "-o", str(out))
            self.assertEqual(res.returncode, 1)  # 추출본에 없는 이름이다
            self.assertIn("--image로 넘긴 이미지가 추출본(images)에 없다", res.stderr)
            (Path(d) / "gone").mkdir()
            res = cli("scripts/calculate_status.py", str(Path(d) / "draft.json"), "--extract", str(Path(d) / "extract.json"),
                      "--content", str(doc), "--image", str(Path(d) / "gone" / "card.png"), "-o", str(out))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("경고: 이미지(--image) card.png을 읽지 못했다", res.stderr)
            report = load_json(out)
        self.assertIs(report["input"]["media"][0]["file_verified"], False)
        self.assertIn(LIMIT_IMAGE_FILES_UNVERIFIED.format(ids="M001"), report["limitations"])


class DistinctionTests(unittest.TestCase):
    """입력 기록의 구분(사람이 쓴 글, 기계가 읽은 글)은 추출 단계가 기록하고 초안이 바꿀 수 없다."""

    def case(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ex, draft, raw, data, doc, img = make_case(Path(tmp.name))
        return ex, complete(draft, phone_finding()), raw, {img.name: data}

    def assert_rejected(self, errors, message):
        self.assertTrue(errors)
        self.assertIn(message, " ".join(errors))

    def test_image_input_rewritten_as_text_rejected(self):
        ex, draft, raw, images = self.case()
        for key in ("kind", "derived_from", "media"):
            del draft["input"][key]
        report, errors = run(draft, ex, raw)
        self.assertIsNone(report)
        self.assert_rejected(errors, "추출본은 이미지 입력(extract_content.py --image)인데 초안의 input.kind가 image가 아니다")
        draft["input"]["kind"] = "text"
        self.assert_rejected(run(draft, ex, raw)[1], "초안의 input.kind가 image가 아니다")

    def test_text_input_rewritten_as_image_rejected(self):
        # 사람이 쓴 글을 기계 인식으로 바꿔 적으면(판정이 낮아지는 방향) 초안 오류다.
        ex, draft, raw, images = self.case()
        text_ex = {k: v for k, v in ex.items() if k != "images"}
        self.assert_rejected(run(draft, text_ex, raw)[1], "extract_content.py --image로 만든 추출본(images)이 있어야 한다")
        self.assert_rejected(run(draft, None, raw)[1], "extract_content.py --image로 만든 추출본(images)이 있어야 한다")

    def test_image_args_with_text_draft_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "post.md"
            doc.write_text(CARD_TEXT, encoding="utf-8", newline="\n")
            ex = extract(doc)
            draft = complete(draft_skeleton(ex, META), phone_finding())
            report, errors = run(draft, ex, doc.read_bytes(), {"card.png": card_png()})
        self.assertIsNone(report)
        self.assertEqual(errors, ["--image는 이미지 입력(input.kind image)의 초안에만 쓴다"])

    def test_draft_cannot_change_recorded_images(self):
        changes = {
            "메타데이터 더함": lambda m: m.update(metadata_kinds=["gps"]),
            "해시": lambda m: m.update(sha256="b" * 64),
            "크기": lambda m: m.update(width=479),
            "이름": lambda m: m.update(path="other.png"),
        }
        for label, change in changes.items():
            with self.subTest(change=label):
                ex, draft, raw, images = self.case()
                change(draft["input"]["media"][0])
                self.assert_rejected(run(draft, ex, raw, images)[1], "초안의 input.media가 추출본의 images와 다르다")
        ex, draft, raw, images = self.case()
        draft["input"]["media"].append({**draft["input"]["media"][0], "id": "M002"})
        draft["input"]["derived_from"]["media_ids"] = ["M001", "M002"]
        self.assert_rejected(run(draft, ex, raw, images)[1], "초안의 input.media가 추출본의 images와 다르다")
        ex, draft, raw, images = self.case()
        draft["input"]["derived_from"]["media_ids"] = ["M002"]
        self.assert_rejected(run(draft, ex, raw, images)[1], "media_ids는 추출본(images)의 id 전부를 그 순서대로 적는다")
        ex, draft, raw, images = self.case()
        draft["input"]["derived_from"]["media_ids"] = []
        self.assert_rejected(run(draft, ex, raw, images)[1], "media_ids: 항목이 1개보다 적다")

    def test_extract_and_draft_both_edited_fail_against_file(self):
        ex, draft, raw, images = self.case()
        for rec in (ex["images"][0], draft["input"]["media"][0]):
            rec["sha256"] = "c" * 64
        draft["findings"][0]["human_check"] = {"media_id": "M001", "media_sha256": "c" * 64, "checked_by": "작성자 본인"}
        self.assert_rejected(run(draft, ex, raw, images)[1], "이미지(--image) M001의 sha256이 추출본(images)과 다르다")

    def test_computed_file_verified_is_overwritten(self):
        ex, draft, raw, images = self.case()
        draft["input"]["media"][0]["file_verified"] = True
        report, errors = run(draft, ex, raw)  # 이미지를 넘기지 않았다
        self.assertEqual(errors, [])
        self.assertIs(report["input"]["media"][0]["file_verified"], False)

    def test_legacy_v07_image_draft_rejected(self):
        # 0.7까지의 input.kind image 초안(추출 단계의 이미지 기록이 없다)은 받지 않는다. 0.7 텍스트·자막 초안은 받는다
        # (test_media_format.TextRegressionTests, test_subtitle.ExamplePipelineTests).
        draft = load_json(EXAMPLES / "media-format.draft.json")
        draft["schema_version"] = "0.7"
        draft["input"]["kind"] = "image"
        report, errors = run(draft, load_json(EXAMPLES / "media-format.extract.json"),
                             (EXAMPLES / "media-format.transcript.md").read_bytes())
        self.assertIsNone(report)
        self.assert_rejected(errors, "extract_content.py --image로 만든 추출본(images)이 있어야 한다")

    def test_v07_labelled_image_draft_from_new_extractor_accepted(self):
        ex, draft, raw, images = self.case()
        draft["schema_version"] = "0.7"
        report, errors = run(draft, ex, raw, images)
        self.assertEqual(errors, [])
        self.assertEqual(report["schema_version"], "0.11")

    def test_metadata_reason_cannot_be_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, data, doc, img = make_case(Path(d), "## M001\n\n(글자 없음)\n", photo_jpeg(), "photo.jpg")
            draft["manual_review"]["reasons"] = []
            report, errors = run(complete(draft), ex, raw, {img.name: data})
        self.assertEqual(errors, [])
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["manual_review"]["sources"], [{"reason": "personal_information", "source": "M001"}])


class OutputPathTests(unittest.TestCase):
    """산출물(추출본, 초안, 계산 JSON, 보고서)에 이미지 파일의 폴더 경로가 남지 않는다."""

    def test_only_file_names_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "사용자폴더"
            folder.mkdir()
            img = folder / "card.png"
            img.write_bytes(card_png())
            doc = Path(d) / "image-text.md"
            doc.write_text(CARD_TEXT, encoding="utf-8")
            out = Path(d) / "out"
            res = cli("scripts/extract_content.py", str(doc), "--image", str(img.resolve()), "--publish-at",
                      "2026-12-10T12:00:00+09:00", "-o", str(out / "extract.json"), "--draft-out", str(out / "draft.json"))
            self.assertEqual(res.returncode, 0, res.stderr)
            draft = complete(load_json(out / "draft.json"), phone_finding())
            res = cli("scripts/calculate_status.py", write_json(out / "full.json", draft), "--extract",
                      str(out / "extract.json"), "--content", str(doc), "--image", str(img.resolve()), "-o",
                      str(out / "report.json"))
            self.assertEqual(res.returncode, 0, res.stderr)
            res = cli("scripts/generate_report.py", str(out / "report.json"), "-o", str(out / "report.md"))
            self.assertEqual(res.returncode, 0, res.stderr)
            texts = [(out / n).read_text(encoding="utf-8") for n in ("extract.json", "draft.json", "report.json", "report.md")]
        for text in texts:
            self.assertNotIn("사용자폴더", text)
            self.assertNotIn(PHONE, text) if text is not texts[1] else None
        self.assertIn('"path": "card.png"', texts[0])


class ExampleTests(unittest.TestCase):
    """완료 기준 ①: 합성 이미지 예시(QR 코드 예시는 ADR 0017, 앱 화면 속 표지 예시는 ADR 0019)로 다섯 단계가 끝까지 돈다."""

    CASES = {
        "image-card": ("image-card.png", "image-card.text.md", "2026-12-10T12:00:00+09:00", ["- 위치: line 7"]),
        "image-photo": ("image-photo.jpg", "image-photo.text.md", "2026-12-10T18:00:00+09:00",
                        ["- 위치: 이미지 M001 `image-photo.jpg` 영역 x 48, y 80, 48x40px"]),
        "image-qr": ("image-qr.png", "image-qr.text.md", "2026-12-10T18:00:00+09:00",
                     ["- 위치: 이미지 M001 `image-qr.png` 영역 x 292, y 76, 132x132px", "  - M001: 있음 2개(F001, F002)"]),
        "image-cover": ("image-cover.png", "image-cover.text.md", "2026-12-10T18:00:00+09:00",
                        ["- 위치: 이미지 M001 `image-cover.png` 영역 x 35, y 70, 200x200px",
                         "- 결과: 남의 저작물로 보이는 것 있음 (F001)"]),
    }

    def test_example_images_are_reproducible(self):
        self.assertEqual((EXAMPLES / "image-card.png").read_bytes(), card_png())
        self.assertEqual((EXAMPLES / "image-photo.jpg").read_bytes(), photo_jpeg())
        self.assertEqual((EXAMPLES / "image-qr.png").read_bytes(), qr_png())
        self.assertEqual((EXAMPLES / "image-cover.png").read_bytes(), cover_png())
        with tempfile.TemporaryDirectory() as d:
            res = cli(str(ROOT / "tools" / "make_image_examples.py"), d)
            self.assertEqual(res.returncode, 0, res.stderr)
            for name in ("image-card.png", "image-photo.jpg", "image-qr.png", "image-cover.png"):
                self.assertEqual((Path(d) / name).read_bytes(), (EXAMPLES / name).read_bytes())

    def test_examples_are_small_and_synthetic(self):
        for name, (image, *_rest) in self.CASES.items():
            with self.subTest(name=name):
                self.assertLess((EXAMPLES / image).stat().st_size, 100 * 1024)
                self.assertTrue(any("[합성 예시]" in x for x in load_json(EXAMPLES / f"{name}.draft.json")["limitations"]))
                report = (EXAMPLES / f"{name}.report.json").read_text(encoding="utf-8")
                for value in (PHONE, *EXAMPLE_VALUES):
                    self.assertNotIn(value, report)

    def test_committed_examples_are_current(self):
        for name, (image, text, _, _) in self.CASES.items():
            with self.subTest(name=name):
                report, errors = run(load_json(EXAMPLES / f"{name}.draft.json"), load_json(EXAMPLES / f"{name}.extract.json"),
                                     (EXAMPLES / text).read_bytes(), {image: (EXAMPLES / image).read_bytes()})
                self.assertEqual(errors, [])
                self.assertEqual(report, load_json(EXAMPLES / f"{name}.report.json"))
                self.assertEqual(render(report), (EXAMPLES / f"{name}.report.md").read_text(encoding="utf-8"))
                self.assertEqual(report["status"], "review_required")

    def test_five_steps_from_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, (image, text, publish_at, locations) in self.CASES.items():
                with self.subTest(name=name):
                    out = Path(tmp) / name
                    content, img = str(EXAMPLES / text), str(EXAMPLES / image)
                    steps = [
                        ["scripts/extract_content.py", content, "--image", img, "--publish-at", publish_at,
                         "-o", str(out / "extract.json"), "--draft-out", str(out / "draft.json")],
                        ["scripts/search_support.py", "windows", "--draft", str(out / "draft.json")],
                        ["scripts/search_support.py", "check-queries", "--content", content, "--", "동네 빵집 소식"],
                        ["scripts/calculate_status.py", str(EXAMPLES / f"{name}.draft.json"), "--extract",
                         str(out / "extract.json"), "--content", content, "--image", img, "-o", str(out / "report.json")],
                        ["scripts/generate_report.py", str(out / "report.json"), "-o", str(out / "report.md")],
                    ]
                    for step in steps:
                        res = cli(*step)
                        self.assertEqual(res.returncode, 0, (step[0], res.stderr))
                    md = (out / "report.md").read_text(encoding="utf-8")
                    for loc in locations:
                        self.assertIn(loc, md)
                    self.assertIn(str(LIMIT_IMAGE), md)
                    self.assertIn("- 입력 종류: 이미지 속 글자를 옮긴 문서", md)
                    self.assertIn("계산 단계가 --image로 읽어 대조함", md)
                    self.assertEqual(load_json(out / "draft.json")["input"]["kind"], "image")
                    self.assertIn("`review_required`", summary(load_json(out / "report.json")))

    def test_examples_with_jsonschema_if_available(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema 미설치(CI에서 실행)")
        for name in self.CASES:
            for kind in ("draft", "report"):
                jsonschema.validate(load_json(EXAMPLES / f"{name}.{kind}.json"), load_schema())


class DocumentTests(unittest.TestCase):
    """완료 기준 ④와 소유자 결정 1: 문서가 이미지 입력의 절차와 한계를 말한다."""

    def test_skill_and_limits_doc(self):
        for path in (SKILL_DIR / "SKILL.md", ROOT / "docs" / "LIMITS.md"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertIn("--image", text)
                self.assertIn("에이전트가 본 결과이며 사람이 그 장면을 확인해야 한다", text)
                self.assertIn("가린 사본", text)
                self.assertNotIn("기기 밖으로 나가지 않는다", text)

    def test_readme_asks_for_masked_copy(self):
        # 첫 화면(ADR 0015)에도 가린 사본 안내를 남기고, 어느 사용자 문서도 자료가 기기에 남는다고 말하지 않는다.
        self.assertIn("가린 사본", (ROOT / "README.md").read_text(encoding="utf-8"))
        for path in [*ROOT.glob("README*.md"), *(ROOT / "docs").glob("*.md")]:
            with self.subTest(path=path.name):
                self.assertNotIn("기기 밖으로 나가지 않는다", path.read_text(encoding="utf-8"))

    def test_skill_forbids_agent_self_check(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("human_check", text)
        self.assertIn("에이전트가 스스로 확인했다고 적지 않는다", text)


if __name__ == "__main__":
    unittest.main()
