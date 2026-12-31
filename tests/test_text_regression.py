"""텍스트·Markdown 입력의 출력이 자막 입력(#45) 전과 같은지 본다(완료 기준 ③).

시험 자료 tests/fixtures/text-main-252a7f7/expected.json은 main 200c0f2(PR #56 병합)의 스크립트로 아래 CASES를 돌린
결과다(종료 코드, 표준 출력, 표준 오류, 출력 파일). 같은 명령을 지금의 스크립트로 돌려 바이트 단위로 비교한다.
실행 시각(analyzed_at)만 고정 값으로 바꾸고, 운영체제 차이(표준 출력·오류의 CRLF, Windows 경로 구분자)를 지워 비교한다.

입력: 예시 원문 spend-10m.md, 개인정보·지시 의심 줄이 있는 pii.md, 그리고 자막처럼 보이는 줄(번호, 시간 줄, 태그,
WEBVTT, NOTE)을 담은 텍스트 sample.txt와 그 사본(확장자 없음, .markdown). 추출·계산·표시와 검색 전 검사(check-queries)를 돌린다. 텍스트 입력은 확장자로만 정하고 자막으로
읽지 않는다는 것도 함께 확인한다.

시험 자료를 다시 만들려면(스크립트를 바꾼 main에서만): python tests/test_text_regression.py --regenerate <스킬 폴더>

맞닿은 식별자와 이름 치환 뒤의 후보(이슈 #60, #61의 2번, ADR 0012)는 텍스트 출력을 바꾼다. 위 CASES의 입력에는 그런 줄이 없어
출력이 200c0f2와 같다. 바뀌는 동작은 CHANGED_CASES(입력 tests/fixtures/text-adjacent/)로 따로 고정한다: expected.json은 이
변경의 출력, main-9586380.json은 바꾸기 전 main 8fb3b27의 출력이다. 두 파일의 차이가 바뀌는 줄과 값뿐인지 함께 본다.
다시 만들려면: python tests/test_text_regression.py --regenerate-changed <스킬 폴더> <출력 파일>

시험 자료 이름의 252a7f7과 9586380은 공개 전에 저장소 이력을 정리하기 전의 해시다. 지금 이력에서는 각각 200c0f2, 8fb3b27다.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
FIXTURE = ROOT / "tests" / "fixtures" / "text-main-252a7f7"
EXPECTED = FIXTURE / "expected.json"
FIXED_TIME = "<analyzed_at>"

# 작업 폴더에 복사할 입력(작업 폴더 기준 이름 -> 원본)
INPUTS = {
    "in/spend-10m.md": "examples/spend-10m.md",
    "in/spend-10m.extract.json": "examples/spend-10m.extract.json",
}
# 예시 초안은 0.11부터 남의 저작물 확인 칸(copyright_check)이 있다(ADR 0019). 이 비교는 그 전 초안을 그대로 받는지 보는 것이라
# 0.10 예시 초안의 사본을 시험 자료로 둔다.
FIXTURE_INPUTS = {
    "in/spend-10m.draft.json": FIXTURE / "spend-10m.draft.json",
    "in/no-search.draft.json": FIXTURE / "no-search.draft.json",
    "in/pii.md": ROOT / "tests" / "fixtures" / "report-v0.6" / "pii.md",
    "in/pii.draft.json": ROOT / "tests" / "fixtures" / "report-v0.6" / "pii.draft.json",
    "in/pii.extract.json": ROOT / "tests" / "fixtures" / "report-v0.6" / "pii.extract.json",
    "in/sample.txt": FIXTURE / "sample.txt",
    "in/sample": FIXTURE / "sample.txt",
    "in/sample.markdown": FIXTURE / "sample.txt",
}
PUB = ["--publish-at", "2026-12-10T19:00:00+09:00"]

CHECK_QUERIES = ["가상 소식", "안녕하세요 김가상님 문의", "i>안녕하세요</i> 김가상님, 문의는 010-1234-5678로 주세요",
                 "동네 빵집 소식 2026년 12월"]

# (이름, 스크립트, 인자, 비교할 출력 파일)
CASES = [
    ("extract-spend", "extract_content.py", ["in/spend-10m.md", *PUB, "-o", "out/spend.extract.json",
                                             "--draft-out", "out/spend.draft.json"],
     ["out/spend.extract.json", "out/spend.draft.json"]),
    ("extract-pii-stdout", "extract_content.py", ["in/pii.md", *PUB, "--market", "KR", "--platform", "blog"], []),
    ("extract-sample-txt", "extract_content.py", ["in/sample.txt", *PUB, "--draft-out", "out/sample.draft.json"],
     ["out/sample.draft.json"]),
    ("extract-sample-noext", "extract_content.py", ["in/sample", *PUB], []),
    ("extract-sample-markdown", "extract_content.py", ["in/sample.markdown", *PUB], []),
    ("extract-missing", "extract_content.py", ["in/none.md"], []),
    ("calc-spend", "calculate_status.py", ["in/spend-10m.draft.json", "--extract", "in/spend-10m.extract.json",
                                           "--content", "in/spend-10m.md", "-o", "out/spend.report.json"],
     ["out/spend.report.json"]),
    ("calc-no-search", "calculate_status.py", ["in/no-search.draft.json", "--extract", "in/spend-10m.extract.json",
                                               "--content", "in/spend-10m.md"], []),
    ("calc-no-content", "calculate_status.py", ["in/spend-10m.draft.json", "--extract", "in/spend-10m.extract.json",
                                                "--content", "in/none.md", "-o", "out/nocontent.report.json"],
     ["out/nocontent.report.json"]),
    ("calc-pii", "calculate_status.py", ["in/pii.draft.json", "--extract", "in/pii.extract.json",
                                         "--content", "in/pii.md", "-o", "out/pii.report.json"],
     ["out/pii.report.json"]),
    ("calc-wrong-content", "calculate_status.py", ["in/spend-10m.draft.json", "--extract", "in/spend-10m.extract.json",
                                                   "--content", "in/pii.md"], []),
    ("report-spend", "generate_report.py", ["out/spend.report.json", "-o", "out/spend.report.md"], ["out/spend.report.md"]),
    ("report-pii-stdout", "generate_report.py", ["out/pii.report.json"], []),
    ("report-nocontent", "generate_report.py", ["out/nocontent.report.json", "-o", "out/nocontent.report.md"],
     ["out/nocontent.report.md"]),
    # 검색 전 검사(check-queries): 자막 파일만 태그를 푼 글로 검사하고, 텍스트 확장자는 원문 그대로다(독립 검증 1회차 1번).
    # 태그까지 원문을 복사한 검색어는 원문 복사로, 호칭 붙은 이름과 전화번호는 개인정보로 거절하고(가린 query) 나머지는 통과한다.
    *[(f"check-{label}", "search_support.py", ["check-queries", "--content", path, "--", *CHECK_QUERIES], [])
      for label, path in (("sample-txt", "in/sample.txt"), ("sample-noext", "in/sample"),
                          ("sample-markdown", "in/sample.markdown"), ("spend", "in/spend-10m.md"))],
]


def _platform(text: str, paths: bool = False) -> str:
    """운영체제 차이만 지운다: 줄바꿈(Windows의 CRLF)과, paths면 오류 줄 속 경로 구분자(표준 오류에만 쓴다)."""
    text = text.replace("\r\n", "\n")
    return text.replace(os.sep, "/") if paths and os.sep != "/" else text


# 이미지 입력(이슈 #46, ADR 0013)이 schema_version을 0.8로, QR 코드 확인(ADR 0017)이 0.9로, 영상 속 QR 코드 확인(ADR 0018)이
# 0.10으로, 남의 저작물 확인(ADR 0019)이 0.11로 올렸다. 시험 자료는 그 전 main의 출력(0.7)이라, 비교 전에 출력의 schema_version
# 0.11만 0.7로 바꾼다. 뼈대(--draft-out)에 생긴 남의 저작물 확인 칸의 기본값(확인하지 않음)도 뺀다. 그 밖의 바이트는 그대로
# 비교한다(바뀐 것이 이 두 가지뿐임을 확인한다).
SCHEMA_RENAMED = {"0.11": "0.7"}
SKELETON_COPYRIGHT = {"result": "not_checked", "finding_ids": []}


def _normalize(name: str, text: str) -> str:
    """실행 시각(analyzed_at)을 고정 값으로, schema_version 0.10을 시험 자료의 0.7로 바꾼다. JSON 출력(표준 출력, 파일)에만 있다."""
    if not name.endswith(".json") and not text.lstrip().startswith("{"):
        return text
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(data, dict):
        if "analyzed_at" in data:
            data["analyzed_at"] = FIXED_TIME
        if isinstance(data.get("meta"), dict) and "analyzed_at" in data["meta"]:
            data["meta"]["analyzed_at"] = FIXED_TIME
        if data.get("schema_version") in SCHEMA_RENAMED:
            data["schema_version"] = SCHEMA_RENAMED[data["schema_version"]]
        if data.get("status") == "insufficient_evidence" and data.get("copyright_check") == SKELETON_COPYRIGHT \
                and "findings" in data and "withheld_findings" not in data:
            del data["copyright_check"]  # 뼈대에만 있다. 계산한 보고서(withheld_findings가 있다)에서는 빼지 않는다
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


CHANGED = ROOT / "tests" / "fixtures" / "text-adjacent"
CHANGED_EXPECTED = CHANGED / "expected.json"
CHANGED_MAIN = CHANGED / "main-9586380.json"
CHANGED_INPUTS = {"in/adjacent.md": CHANGED / "adjacent.md", "in/adjacent.draft.json": CHANGED / "adjacent.draft.json"}
CHANGED_QUERIES = ["동네 빵집 예약 안내", "010 1234 5678sample.long.subtitle@example.invalid",
                   "대표 +82 10 1234 5678+82 10 1234 5678", "김별씨 김별김봄씨"]
# 초안의 세 지적은 이 변경의 추출본을 그대로 인용한다(F001 3번째 줄, F002 6번째 줄, F003 7번째 줄의 새로 가린 이름).
CHANGED_CASES = [
    ("extract-adjacent", "extract_content.py", ["in/adjacent.md", *PUB, "-o", "out/adjacent.extract.json",
                                                "--draft-out", "out/adjacent.skeleton.json"],
     ["out/adjacent.extract.json", "out/adjacent.skeleton.json"]),
    ("calc-adjacent", "calculate_status.py", ["in/adjacent.draft.json", "--extract", "out/adjacent.extract.json",
                                              "--content", "in/adjacent.md", "-o", "out/adjacent.report.json"],
     ["out/adjacent.report.json"]),
    ("report-adjacent", "generate_report.py", ["out/adjacent.report.json", "-o", "out/adjacent.report.md"],
     ["out/adjacent.report.md"]),
    ("check-adjacent", "search_support.py", ["check-queries", "--content", "in/adjacent.md", "--", *CHANGED_QUERIES], []),
]


def run_cases(skill_dir: Path, cases: list = CASES, fixture_inputs: dict = FIXTURE_INPUTS) -> dict:
    """skill_dir의 스크립트로 cases를 차례로 돌린 결과."""
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for dest, src in INPUTS.items():
            (work / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL_DIR / src, work / dest)
        for dest, src in fixture_inputs.items():
            shutil.copyfile(src, work / dest)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        for name, script, args, files in cases:
            res = subprocess.run([sys.executable, str(skill_dir / "scripts" / script), *args], cwd=work,
                                 capture_output=True, env=env)
            stdout = _platform(res.stdout.decode("utf-8"))
            results[name] = {
                "exit": res.returncode,
                "stdout": _normalize("stdout", stdout),
                "stderr": _platform(res.stderr.decode("utf-8"), paths=True),
                "files": {f: _normalize(f, (work / f).read_bytes().decode("utf-8")) for f in files},
            }
    return results


class TextRegressionAgainstMainTests(unittest.TestCase):
    def test_outputs_equal_main(self):
        expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
        actual = run_cases(SKILL_DIR)
        self.assertEqual(sorted(actual), sorted(expected))
        for name in expected:
            with self.subTest(case=name):
                self.assertEqual(actual[name], expected[name])

    def test_fixture_covers_each_exit_code(self):
        # 시험 자료가 성공(0), 초안 검증 실패(1), 실행 오류(2)를 모두 담고 있는지(비교가 성공 경로만 보지 않게).
        expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
        self.assertEqual({r["exit"] for r in expected.values()}, {0, 1, 2})

    def test_text_input_never_parsed_as_subtitle(self):
        # 자막처럼 보이는 줄이 있어도 .txt, 확장자 없음, .markdown은 텍스트로 읽는다(자막 키가 없다).
        expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
        for name in ("extract-sample-txt", "extract-sample-noext", "extract-sample-markdown"):
            with self.subTest(case=name):
                data = json.loads(expected[name]["stdout"])
                self.assertNotIn("cues", data)
                self.assertNotIn("format", data)
                self.assertIn("-->", "".join(line["text"] for line in data["lines"]))

class ChangedTextOutputTests(unittest.TestCase):
    """이 변경(ADR 0012)이 바꾸는 텍스트 출력: 맞닿은 식별자(3, 6번째 줄)와 이름 치환 뒤의 후보(7, 8번째 줄). 검색어 표시는 main과 같다."""

    def test_outputs_equal_expected(self):
        expected = json.loads(CHANGED_EXPECTED.read_text(encoding="utf-8"))
        actual = run_cases(SKILL_DIR, CHANGED_CASES, CHANGED_INPUTS)
        self.assertEqual(sorted(actual), sorted(expected))
        for name in expected:
            with self.subTest(case=name):
                self.assertEqual(actual[name], expected[name])

    def test_difference_from_main_is_only_the_changed_lines(self):
        after = json.loads(CHANGED_EXPECTED.read_text(encoding="utf-8"))
        before = json.loads(CHANGED_MAIN.read_text(encoding="utf-8"))
        self.assertEqual({k: v["exit"] for k, v in before.items()}, {k: v["exit"] for k, v in after.items()})
        ex_before, ex_after = (json.loads(r["extract-adjacent"]["files"]["out/adjacent.extract.json"]) for r in (before, after))
        changed = {a["n"] for a, b in zip(ex_before["lines"], ex_after["lines"]) if a != b}
        self.assertEqual(changed, {3, 6, 7, 8})
        self.assertEqual({k: v for k, v in ex_before.items() if k not in ("lines", "pii_candidates")},
                         {k: v for k, v in ex_after.items() if k not in ("lines", "pii_candidates")})
        def counted(ex):
            return Counter(tuple(sorted(c.items())) for c in ex["pii_candidates"])

        added = counted(ex_after) - counted(ex_before)
        self.assertEqual([dict(c) for c in sorted(added.elements())],
                         [{"line": 3, "type": "email", "match_length": 36}, {"line": 6, "type": "kr_phone", "match_length": 16}])
        self.assertEqual(counted(ex_before) - counted(ex_after), Counter())  # 빠진 후보는 없다
        self.assertEqual(before["extract-adjacent"]["files"]["out/adjacent.skeleton.json"],
                         after["extract-adjacent"]["files"]["out/adjacent.skeleton.json"])
        # 계산: 이 변경의 추출본을 그대로 인용한 세 지적이 main에서는 빠지고(대조할 구간이 없다) 지금은 남는다.
        rep_before, rep_after = (json.loads(r["calc-adjacent"]["files"]["out/adjacent.report.json"]) for r in (before, after))
        self.assertEqual([w["id"] for w in rep_before["withheld_findings"]], ["F001", "F002", "F003"])
        self.assertEqual((rep_after["withheld_findings"], rep_after["status"]), ([], "hold_recommended"))
        # 기록용 검색어의 가림은 main과 같다(PR #62 검증 1회차의 1번): 계산 JSON의 freshness와 check-queries 출력.
        self.assertEqual(rep_before["freshness"], rep_after["freshness"])
        self.assertEqual(before["check-adjacent"], after["check-adjacent"])

    def test_no_candidates_left_in_text_outputs(self):
        after = json.loads(CHANGED_EXPECTED.read_text(encoding="utf-8"))
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        from narak_text import pii_spans
        ex = json.loads(after["extract-adjacent"]["files"]["out/adjacent.extract.json"])
        self.assertEqual([line["text"] for line in ex["lines"] if pii_spans(line["text"])], [])
        self.assertNotIn("example.invalid", json.dumps(after, ensure_ascii=False))
        self.assertNotIn("김봄", json.dumps(after, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--regenerate":
        FIXTURE.mkdir(parents=True, exist_ok=True)
        EXPECTED.write_text(json.dumps(run_cases(Path(sys.argv[2])), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8", newline="\n")
    elif len(sys.argv) == 4 and sys.argv[1] == "--regenerate-changed":
        Path(sys.argv[3]).write_text(json.dumps(run_cases(Path(sys.argv[2]), CHANGED_CASES, CHANGED_INPUTS),
                                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    else:
        unittest.main()
