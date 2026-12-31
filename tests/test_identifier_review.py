"""추출본이 확정한 식별자의 수동 검토 사유는 초안이 비워도 남는다(이슈 #65 1번).

재현: 추출본에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있고, 검색과 여섯 항목을 마친 초안에 지적이 없으며
수동 검토 사유를 []로 비우면 no_material_risk_found와 manual_review.required=false가 나왔다. 텍스트·자막·이미지 입력
모두 그랬다. 계산 단계는 이제 추출본의 확정 식별자 자체로 personal_information 사유(출처 "extract")를 복원한다.

- 재현 시험(입력 종류 x 식별자 종류, 이름 뒤의 식별자, 원문 단독 라이브러리 경로, 다른 사유와 함께): ReproductionTests
- 불변 조건(초안을 어떻게 바꿔도 no_material_risk_found가 나오지 않는다. 조사와 검토 범위가 갖춰졌으면 review_required나
  hold_recommended, 아니면 insufficient_evidence도 허용한다. 계산된 출처까지 비교한다): InvariantTests
- 추출본 후보의 형식 오류(모든 입력): CandidateShapeTests
- 지적(F001)·메타데이터(M001)의 기존 출처와 겹치지 않는다: OverlapTests
- 사람 확인 기록(human_check)의 기존 동작, 대표번호, 이름 후보처럼 확정 식별자가 아닌 것: ExistingPathTests

번호·주소·이름은 모두 지어낸 형식이다.
"""

from __future__ import annotations

import copy
import itertools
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
sys.path.insert(0, str(ROOT / "tools"))

from calculate_status import run  # noqa: E402
from extract_content import draft_skeleton, extract  # noqa: E402
from make_image_examples import card_png  # noqa: E402
from test_image import jpeg_with, tiff  # noqa: E402
from narak_lib import load_json  # noqa: E402
from narak_text import IDENTIFIER_KINDS  # noqa: E402

META = {"analyzed_at": "2026-12-10T09:30:00+09:00", "publish_at": "2026-12-10T12:00:00+09:00",
        "publish_at_assumed": False, "timezone_assumed": False, "market": "KR", "platform": "instagram",
        "audience": None}
# 추출기가 확정하는 식별자 종류마다 지어낸 값 하나.
IDENTIFIERS = {
    "kr_phone": "010-0000-0000",
    "email": "someone@example.invalid",
    "kr_resident_registration_number": "000000-3000000",
}
# 첫 후보만 보는 구현을 잡는다: 이름 후보 뒤에 확정 식별자가 온다.
NAME_THEN_EMAIL = "김가상 씨 someone@example.invalid"
IDENTIFIER_SOURCE = "extract"  # 추출본이 확정한 식별자의 사유 출처(calculate_status.IDENTIFIER_SOURCE)
PERSONAS = ("general_reader", "critical_reader", "affected_party", "fact_checker", "clip_editor")


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=SKILL_DIR, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def text_body(value: str) -> str:
    return f"# 동네 빵집 소식\n\n새 빵이 나왔습니다.\n문의: {value}\n"


def subtitle_body(value: str) -> str:
    return (f"1\n00:00:01,000 --> 00:00:04,000\n새 빵이 나왔습니다.\n\n"
            f"2\n00:00:04,500 --> 00:00:08,000\n문의: {value}\n")


def image_body(value: str) -> str:
    return f"# 이미지 속 글자\n\n## M001 card.png\n\nNEW BREAD\nCALL {value}\n"


KINDS = {"text": ("post.md", text_body), "subtitle": ("clip.srt", subtitle_body), "image": ("image-text.md", image_body),
         "transcript": ("transcript.md", text_body)}
# 추출본 없이 원문만 넘기는 라이브러리 경로(run(draft, None, raw))를 받는 입력. 이미지 입력은 추출본의 images가 있어야 한다.
SOURCE_ONLY_KINDS = ("text", "subtitle", "transcript")
DURATION_MS = 60000


def as_transcript(draft: dict, ex: dict) -> dict:
    """음성 전사(input.kind transcript): 합성 음성 기록에서 도구가 만든 문서로 적는다. 검토 범위는 complete가 채운다."""
    draft["input"].update(kind="transcript", derived_from={
        "media_ids": ["M001"], "document_sha256": ex["sha256"], "tool": "example-asr", "tool_version": "1.0",
        "model": None, "model_version": None, "created_at": META["analyzed_at"]},
        media=[{"id": "M001", "kind": "audio", "path": "media/clip.m4a", "sha256": "0" * 64}])
    draft["coverage"] = {"duration_ms": DURATION_MS, "reviewed_ranges": []}
    return draft


def make_case(folder: Path, kind: str, value: str):
    """(추출본, 초안 뼈대, 원문 바이트, --image 기록)."""
    name, body = KINDS[kind]
    doc = folder / name
    doc.write_text(body(value), encoding="utf-8", newline="\n")
    images = None
    if kind == "image":
        img = folder / "card.png"
        img.write_bytes(card_png())
        ex = extract(doc, [str(img)])
        images = {"card.png": img.read_bytes()}
    else:
        ex = extract(doc)
    draft = draft_skeleton(ex, META)
    if kind == "transcript":
        as_transcript(draft, ex)
    return ex, draft, doc.read_bytes(), images


def complete(draft: dict, *findings: dict) -> dict:
    """검색과 여섯 항목을 마치고 지적을 넣는다. 지적이 없으면 판정은 수동 검토 사유로만 정해진다."""
    draft["freshness"] = {"web_verified": True, "as_of": "2026-12-10T09:20:00+09:00",
                          "windows_checked": ["24h", "72h", "7d"], "queries": ["동네 빵집 소식"]}
    for d in draft["dimensions"].values():
        d.update(level=0, confidence="medium", rationale="해당 없음")
    if draft["input"].get("kind") == "image":  # QR 코드 확인(ADR 0017)도 마친 것으로 둔다. 빠뜨린 경우는 gap "qr"이 본다
        for m in draft["input"]["media"]:
            m["qr_check"] = {"result": "none_seen", "finding_ids": []}
    # 남의 저작물 확인(ADR 0019)도 마친 것으로 둔다. 이 시험의 입력에는 남의 저작물이 없다.
    draft["copyright_check"] = {"result": "none_seen", "finding_ids": []}
    draft["findings"] = list(findings)
    for f in findings:
        dim = draft["dimensions"][f["category"]]
        dim.update(level=1, finding_ids=[*dim["finding_ids"], f["id"]])
    draft["perspectives"] = [{"persona": p, "summary": "요약"} for p in PERSONAS]
    if "coverage" in draft and draft["coverage"].get("duration_ms") is not None:
        draft["coverage"]["reviewed_ranges"] = [{"start_ms": 0, "end_ms": draft["coverage"]["duration_ms"]}]
    return draft


def location(kind: str, line: int) -> dict:
    if kind == "subtitle":
        return {"kind": "time_range", "start_ms": 1000, "end_ms": 4000}
    return {"line_start": line, "line_end": line}


def low_finding(kind: str, fid: str = "F001") -> dict:
    """식별자와 관계없는 줄의 low 지적(중의성)."""
    line, excerpt = (5, "NEW BREAD") if kind == "image" else (3, "새 빵이 나왔습니다")
    return {"id": fid, "excerpt": excerpt, "location": location(kind, line), "category": "misinterpretation",
            "severity": "low", "confidence": "medium",
            "basis": {"type": "textual_ambiguity", "alternative_reading": "광고로 읽힐 수 있다."},
            "interpretation": "새 상품 소개다", "evidence": [], "counterargument": "단순 소식이다",
            "suggested_edit": "그대로 둔다"}


def pii_finding(kind: str, line: int, fid: str = "F001", severity: str = "high") -> dict:
    """식별자가 든 줄의 personal_information 지적."""
    loc = {"kind": "time_range", "start_ms": 4500, "end_ms": 8000} if kind == "subtitle" else location(kind, line)
    excerpt = "CALL [전화번호]" if kind == "image" else "문의: [전화번호]"
    return {"id": fid, "excerpt": excerpt, "location": loc, "category": "legal_ethical", "severity": severity,
            "confidence": "high", "basis": {"type": "content_property", "property": "personal_information"},
            "interpretation": "번호가 보인다", "evidence": [], "counterargument": "가게 대표번호일 수 있다",
            "suggested_edit": "예약 링크로 바꾼다"}


def phone_line(kind: str) -> int:
    return 6 if kind == "image" else 4


def emptied(draft: dict) -> dict:
    """재현: 초안의 수동 검토 사유를 비운다."""
    draft["manual_review"] = {"required": False, "reasons": []}
    return draft


MODES = ("both", "extract", "source")  # 원문과 추출본 모두, 추출본만(원문을 읽지 못함), 원문만(라이브러리)


def compute(ex, draft, raw, images, *, with_raw: bool = True, mode: str | None = None):
    mode = mode or ("both" if with_raw else "extract")
    report, errors = run(draft, None if mode == "source" else ex, None if mode == "extract" else raw, images)
    if errors:
        raise AssertionError(errors)
    return report


class ReproductionTests(unittest.TestCase):
    """이슈 #65 1번의 재현. 고치기 전에는 모두 no_material_risk_found, required=false였다."""

    def assert_review(self, report: dict, *, source: str = IDENTIFIER_SOURCE):
        self.assertEqual(report["status"], "review_required")
        self.assertTrue(report["manual_review"]["required"])
        self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])
        self.assertIn({"reason": "personal_information", "source": source}, report["manual_review"]["sources"])

    def test_every_identifier_kind_is_covered(self):
        self.assertEqual(set(IDENTIFIERS), set(IDENTIFIER_KINDS))

    def test_text_input(self):
        for ident, value in IDENTIFIERS.items():
            with self.subTest(identifier=ident), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), "text", value)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], [ident])
                self.assert_review(compute(ex, emptied(complete(draft)), raw, images))

    def test_subtitle_input(self):
        for ident, value in IDENTIFIERS.items():
            with self.subTest(identifier=ident), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), "subtitle", value)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], [ident])
                self.assert_review(compute(ex, emptied(complete(draft)), raw, images))

    def test_image_input(self):
        for ident, value in IDENTIFIERS.items():
            with self.subTest(identifier=ident), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), "image", value)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], [ident])
                self.assert_review(compute(ex, emptied(complete(draft)), raw, images))

    def test_transcript_input(self):
        for ident, value in IDENTIFIERS.items():
            with self.subTest(identifier=ident), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), "transcript", value)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], [ident])
                self.assert_review(compute(ex, emptied(complete(draft)), raw, images))

    def test_identifier_after_name_candidate(self):
        # 이름 후보가 먼저 나와도 뒤의 확정 식별자로 복원한다(첫 후보만 보면 놓친다).
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, NAME_THEN_EMAIL)
                self.assertEqual([c["type"] for c in ex["pii_candidates"]], ["kr_name", "email"])
                report = compute(ex, emptied(complete(draft)), raw, images)
                self.assert_review(report)
                self.assertEqual(report["manual_review"]["sources"],
                                 [{"reason": "personal_information", "source": IDENTIFIER_SOURCE}])

    def test_source_only_library_path(self):
        # 추출본 없이 원문만 넘기는 라이브러리 호출은 원문에서 후보를 다시 만들어 복원한다.
        for kind, (ident, value) in itertools.product(SOURCE_ONLY_KINDS, IDENTIFIERS.items()):
            with self.subTest(kind=kind, identifier=ident), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, value)
                report = compute(ex, emptied(complete(draft)), raw, images, mode="source")
                self.assert_review(report)
                self.assertEqual(report["manual_review"]["sources"],
                                 [{"reason": "personal_information", "source": IDENTIFIER_SOURCE}])

    def test_other_reason_in_draft(self):
        # 초안에 다른 사유(legal_judgment_needed)만 있어도 식별자의 사유는 출처 extract로 복원한다.
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["kr_phone"])
                draft = complete(draft)
                draft["manual_review"] = {"required": True, "reasons": ["legal_judgment_needed"]}
                report = compute(ex, draft, raw, images)
                self.assertEqual(report["status"], "review_required")
                self.assertEqual(report["manual_review"]["reasons"], ["legal_judgment_needed", "personal_information"])
                self.assertEqual(report["manual_review"]["sources"],
                                 [{"reason": "legal_judgment_needed", "source": "draft"},
                                  {"reason": "personal_information", "source": IDENTIFIER_SOURCE}])

    def test_without_source_file(self):
        # 원문(--content)을 읽지 못해도 추출본의 확정 식별자로 복원한다.
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["kr_phone"])
                self.assert_review(compute(ex, emptied(complete(draft)), raw, images, with_raw=False))

    def test_with_low_finding_elsewhere(self):
        # 식별자와 관계없는 low 지적만 있어도 같다(지적이 있어도 식별자의 사유를 대신하지 않는다).
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["kr_phone"])
                self.assert_review(compute(ex, emptied(complete(draft, low_finding(kind))), raw, images))

    def test_cli_text_input(self):
        # 이슈의 재현 그대로: 명령줄로 계산해도 같다.
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            ex, draft, raw, _ = make_case(folder, "text", IDENTIFIERS["kr_phone"])
            (folder / "extract.json").write_text(json.dumps(ex, ensure_ascii=False), encoding="utf-8")
            (folder / "draft.json").write_text(json.dumps(emptied(complete(draft)), ensure_ascii=False),
                                               encoding="utf-8")
            res = cli("scripts/calculate_status.py", str(folder / "draft.json"), "--extract", str(folder / "extract.json"),
                      "--content", str(folder / "post.md"), "-o", str(folder / "report.json"))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assert_review(load_json(folder / "report.json"))


class InvariantTests(unittest.TestCase):
    """추출본에 확정 식별자가 있으면 초안을 어떻게 바꿔도 no_material_risk_found와 required=false가 나오지 않는다.

    사람 확인 기록(human_check)이 있어도 예외가 없다(소유자 결정, 이슈 #65). 허용 상태를 직접 비교한다: 조사와 검토 범위가
    갖춰졌으면 review_required나 hold_recommended만, 조사가 끝나지 않았거나 검토 범위나 QR 코드 확인에 공백이 있으면
    insufficient_evidence도 받는다(상태 우선순위는 그대로다, ADR 0014 3절). 계산된 사유와 출처도 순서까지 기대값과 비교한다.
    """

    VALUES = {**IDENTIFIERS, "kr_name+email": NAME_THEN_EMAIL}

    def gaps(self, kind: str) -> tuple[str, ...]:
        return ("none", "no_web", *{"transcript": ("coverage",), "image": ("qr",)}.get(kind, ()))

    def apply_gap(self, draft: dict, gap: str) -> None:
        if gap == "no_web":
            draft["freshness"]["web_verified"] = False
        elif gap == "coverage":
            draft["coverage"]["reviewed_ranges"] = [{"start_ms": 0, "end_ms": DURATION_MS // 2}]
        elif gap == "qr":
            draft["input"]["media"][0]["qr_check"] = {"result": "not_checked", "finding_ids": []}

    def variants(self, kind: str, draft: dict):
        """초안이 바꿀 수 있는 자리(사유, required, sources, 지적)와 조사·검토 범위의 조합. (이름표, 초안, 공백, 사람 확인)."""
        reasons = ([], ["personal_information"], ["legal_judgment_needed"], ["other_critical", "personal_information"])
        findings = ((), (low_finding(kind),), (low_finding(kind), low_finding(kind, fid="F002")))
        if kind == "image":
            # 사람 확인 기록(human_check)이 있어도 예외는 없다(소유자 결정, 이슈 #65).
            m = draft["input"]["media"][0]
            checked = {**pii_finding(kind, phone_line(kind), severity="low"),
                       "human_check": {"media_id": m["id"], "media_sha256": m["sha256"], "checked_by": "작성자 본인"}}
            findings += ((checked,),)
        sources = (None, [], [{"reason": "personal_information", "source": IDENTIFIER_SOURCE}])
        combos = itertools.product(reasons, findings, sources, self.gaps(kind))
        for i, (r, fs, src, gap) in enumerate(combos):
            variant = complete(copy.deepcopy(draft), *copy.deepcopy(fs))
            self.apply_gap(variant, gap)
            variant["manual_review"] = {"required": i % 2 == 0, "reasons": list(r)}
            if src is not None:
                variant["manual_review"]["sources"] = copy.deepcopy(src)
            checked = any("human_check" in f for f in fs)
            yield (r, len(fs), src, gap), variant, gap, r, checked

    @staticmethod
    def expected_sources(reasons: list[str], checked: bool) -> list[dict]:
        """초안 사유(draft), 사람이 확인한 식별자 지적(F001), 그것들이 personal_information을 내지 않았을 때만 extract."""
        out = [{"reason": r, "source": "draft"} for r in reasons]
        if checked:
            out.append({"reason": "personal_information", "source": "F001"})
        if not any(x["reason"] == "personal_information" for x in out):
            out.append({"reason": "personal_information", "source": IDENTIFIER_SOURCE})
        return out

    def test_no_material_risk_never_with_identifier(self):
        for kind, (ident, value) in itertools.product(KINDS, self.VALUES.items()):
            modes = MODES if kind in SOURCE_ONLY_KINDS else MODES[:2]
            with tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, value)
                for label, variant, gap, reasons, checked in self.variants(kind, draft):
                    allowed = {"review_required", "hold_recommended"}
                    if gap != "none":
                        allowed.add("insufficient_evidence")
                    for mode in modes:
                        with self.subTest(kind=kind, identifier=ident, variant=label, mode=mode):
                            report = compute(ex, copy.deepcopy(variant), raw, images, mode=mode)
                            self.assertIn(report["status"], allowed)
                            self.assertTrue(report["manual_review"]["required"])
                            sources = self.expected_sources(reasons, checked)
                            self.assertEqual(report["manual_review"]["sources"], sources)
                            self.assertEqual(report["manual_review"]["reasons"],
                                             list(dict.fromkeys(x["reason"] for x in sources)))

    def test_report_as_draft_keeps_reason(self):
        # 이전 보고서를 초안으로 다시 넣고 사유와 출처를 지워도 다시 복원한다.
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["email"])
                report = compute(ex, emptied(complete(draft)), raw, images)
                again = copy.deepcopy(report)
                again.pop("withheld_findings", None)
                again["manual_review"] = {"required": False, "reasons": [], "sources": []}
                self.assertEqual(compute(ex, again, raw, images)["status"], "review_required")


class CandidateShapeTests(unittest.TestCase):
    """추출본 pii_candidates의 형식은 모든 입력에서 확인한다. 틀리면 Python 오류가 아니라 추출본 형식 오류다."""

    BAD = ({"line": 1, "type": []}, {"line": 1, "type": {"kind": "email"}}, {"line": "1", "type": "email"}, "email")

    def test_malformed_candidate_is_extract_error(self):
        for kind, bad in itertools.product(KINDS, self.BAD):
            for mode in ("extract", "both"):
                with self.subTest(kind=kind, candidate=bad, mode=mode), tempfile.TemporaryDirectory() as d:
                    ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["email"])
                    ex["pii_candidates"] = [bad, *ex["pii_candidates"]]
                    raw_in = raw if mode == "both" else None
                    report, errors = run(emptied(complete(draft)), ex, raw_in, images)
                    self.assertIsNone(report)
                    self.assertEqual(len(errors), 1, errors)
                    self.assertIn("추출본(--extract)의 pii_candidates가", errors[0])

    def test_malformed_candidate_cli_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            ex, draft, _, _ = make_case(folder, "text", IDENTIFIERS["email"])
            ex["pii_candidates"] = [{"line": 1, "type": []}, *ex["pii_candidates"]]
            (folder / "extract.json").write_text(json.dumps(ex, ensure_ascii=False), encoding="utf-8")
            (folder / "draft.json").write_text(json.dumps(emptied(complete(draft)), ensure_ascii=False),
                                               encoding="utf-8")
            res = cli("scripts/calculate_status.py", str(folder / "draft.json"), "--extract", str(folder / "extract.json"),
                      "--content", str(folder / "missing.md"), "-o", str(folder / "report.json"))
            self.assertEqual(res.returncode, 1, res.stderr)
            self.assertEqual(res.stderr.splitlines(), [
                "draft: 추출본(--extract)의 pii_candidates가 extract_content.py의 출력 형식이 아니다(type이 문자열이 아니다)."
                " 원문으로 1단계(extract_content.py)를 다시 한다"])
            self.assertFalse((folder / "report.json").exists())


class OverlapTests(unittest.TestCase):
    """지적(F001)과 메타데이터(M001)가 이미 사유를 내면 추출본 출처를 더하지 않는다. 사유는 한 번만 나온다."""

    def pi_sources(self, report: dict) -> list[str]:
        return [s["source"] for s in report["manual_review"]["sources"] if s["reason"] == "personal_information"]

    def test_finding_source_is_not_duplicated(self):
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["kr_phone"])
                report = compute(ex, emptied(complete(draft, pii_finding(kind, phone_line(kind)))), raw, images)
                self.assertEqual(report["status"], "review_required")
                self.assertEqual(report["manual_review"]["reasons"], ["personal_information"])
                self.assertEqual(self.pi_sources(report), ["F001"])

    def test_draft_reason_is_not_duplicated(self):
        # 뼈대가 넣은 초안 사유가 있으면 이전과 같다(예시 보고서가 바뀌지 않는다).
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, IDENTIFIERS["kr_phone"])
                self.assertEqual(draft["manual_review"]["reasons"], ["personal_information"])
                report = compute(ex, complete(draft), raw, images)
                self.assertEqual(self.pi_sources(report), ["draft"])

    def test_machine_identifier_source_is_not_duplicated(self):
        # 이미지 입력: 근거 유형이 중의성이어도 식별자 줄의 지적이 출처가 된다(ADR 0013 6절). 추출본 출처는 더하지 않는다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "image", IDENTIFIERS["kr_phone"])
            f = {**pii_finding("image", 6), "basis": {"type": "textual_ambiguity", "alternative_reading": "가게 번호."}}
            report = compute(ex, emptied(complete(draft, f)), raw, images)
            self.assertEqual(self.pi_sources(report), ["F001"])

    def test_metadata_source_is_not_duplicated(self):
        # 이미지 메타데이터(M001)가 이미 사유를 낸다.
        jpeg = jpeg_with((0xE1, b"Exif\x00\x00" + tiff((0x010F, 2, 4, b"SYN\x00"))))
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            doc = folder / "image-text.md"
            doc.write_text(image_body(IDENTIFIERS["kr_phone"]).replace("card.png", "photo.jpg"), encoding="utf-8",
                           newline="\n")
            img = folder / "photo.jpg"
            img.write_bytes(jpeg)
            ex = extract(doc, [str(img)])
            self.assertTrue(ex["images"][0]["metadata_kinds"])
            draft = emptied(complete(draft_skeleton(ex, META)))
            report = compute(ex, draft, doc.read_bytes(), {"photo.jpg": jpeg})
            self.assertEqual(report["status"], "review_required")
            self.assertEqual(self.pi_sources(report), ["M001"])


class ExistingPathTests(unittest.TestCase):
    """확정 식별자가 아닌 것과 사람 확인 기록(human_check)의 기존 경로.

    사람 확인으로 식별자 사유를 해제하는 기록은 없다(소유자 결정, 이슈 #65). 공개해도 되는 대표번호도 최소 review_required로
    사람에게 간다. human_check는 이미지 입력에서 high 제한을 푸는 기존 동작 그대로다.
    """

    def human_check(self, draft: dict) -> dict:
        m = draft["input"]["media"][0]
        return {"media_id": m["id"], "media_sha256": m["sha256"], "checked_by": "작성자 본인"}

    def test_human_check_lifts_cap_as_before(self):
        # 사람이 원본을 확인한 critical 식별자 지적은 공개 보류다. 사유의 출처는 그 지적이고 추출본 출처는 더하지 않는다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "image", IDENTIFIERS["kr_phone"])
            f = pii_finding("image", phone_line("image"), severity="critical")
            f["human_check"] = self.human_check(draft)
            report = compute(ex, emptied(complete(draft, f)), raw, images)
            self.assertEqual(report["status"], "hold_recommended")
            self.assertEqual(report["findings"][0]["judged_severity"], "critical")
            self.assertEqual(report["manual_review"]["sources"], [{"reason": "personal_information", "source": "F001"}])

    def test_without_human_check_is_capped_as_before(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "image", IDENTIFIERS["kr_phone"])
            f = pii_finding("image", phone_line("image"), severity="critical")
            report = compute(ex, emptied(complete(draft, f)), raw, images)
            self.assertEqual(report["status"], "review_required")
            self.assertEqual(report["findings"][0]["judged_severity"], "high")
            self.assertEqual(report["manual_review"]["sources"], [{"reason": "personal_information", "source": "F001"}])

    def test_human_check_low_finding_does_not_clear_reason(self):
        # 사람이 확인한 low 지적(공개해도 되는 대표번호라는 판단)도 사유를 해제하지 않는다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "image", "02-0000-0000")
            f = pii_finding("image", phone_line("image"), severity="low")
            f["human_check"] = self.human_check(draft)
            report = compute(ex, emptied(complete(draft, f)), raw, images)
            self.assertEqual(report["status"], "review_required")
            self.assertTrue(report["manual_review"]["required"])

    def test_public_business_number_goes_to_review(self):
        # 공개해도 되는 대표번호라도 초안에서 사유를 지워 통과시킬 수 없다. 공개 여부는 사람이 정한다.
        for kind in KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                ex, draft, raw, images = make_case(Path(d), kind, "대표번호 02-0000-0000")
                report = compute(ex, emptied(complete(draft)), raw, images)
                self.assertEqual(report["status"], "review_required")
                self.assertEqual(report["manual_review"]["sources"],
                                 [{"reason": "personal_information", "source": IDENTIFIER_SOURCE}])

    def test_name_candidate_only_is_unchanged(self):
        # 이름 후보는 가림 전용이라 추출기가 확정하지 않는다. 초안이 사유를 비우면 이전과 같다.
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "text", "김가상 씨")
            self.assertEqual([c["type"] for c in ex["pii_candidates"]], ["kr_name"])
            report = compute(ex, emptied(complete(draft)), raw, images)
            self.assertEqual(report["status"], "no_material_risk_found")
            self.assertFalse(report["manual_review"]["required"])

    def test_no_identifier_is_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            ex, draft, raw, images = make_case(Path(d), "text", "가게로 오세요")
            self.assertEqual(ex["pii_candidates"], [])
            report = compute(ex, complete(draft), raw, images)
            self.assertEqual(report["status"], "no_material_risk_found")
            self.assertEqual(report["manual_review"]["sources"], [])


if __name__ == "__main__":
    unittest.main()
