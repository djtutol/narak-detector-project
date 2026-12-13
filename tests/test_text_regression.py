"""텍스트·Markdown 입력의 출력이 자막 입력(#45) 전과 같은지 본다(완료 기준 ③).

시험 자료 tests/fixtures/text-main-252a7f7/expected.json은 main 252a7f7(PR #56 병합)의 스크립트로 아래 CASES를 돌린
결과다(종료 코드, 표준 출력, 표준 오류, 출력 파일). 같은 명령을 지금의 스크립트로 돌려 바이트 단위로 비교한다.
실행 시각(analyzed_at)만 고정 값으로 바꾸고, 운영체제 차이(표준 출력·오류의 CRLF, Windows 경로 구분자)를 지워 비교한다.

입력: 예시 원문 spend-10m.md, 개인정보·지시 의심 줄이 있는 pii.md, 그리고 자막처럼 보이는 줄(번호, 시간 줄, 태그,
WEBVTT, NOTE)을 담은 텍스트 sample.txt와 그 사본(확장자 없음, .markdown). 추출·계산·표시와 검색 전 검사(check-queries)를 돌린다. 텍스트 입력은 확장자로만 정하고 자막으로
읽지 않는다는 것도 함께 확인한다.

시험 자료를 다시 만들려면(스크립트를 바꾼 main에서만): python tests/test_text_regression.py --regenerate <스킬 폴더>
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
FIXTURE = ROOT / "tests" / "fixtures" / "text-main-252a7f7"
EXPECTED = FIXTURE / "expected.json"
FIXED_TIME = "<analyzed_at>"

# 작업 폴더에 복사할 입력(작업 폴더 기준 이름 -> 원본)
INPUTS = {
    "in/spend-10m.md": "examples/spend-10m.md",
    "in/spend-10m.draft.json": "examples/spend-10m.draft.json",
    "in/no-search.draft.json": "examples/no-search.draft.json",
    "in/spend-10m.extract.json": "examples/spend-10m.extract.json",
}
FIXTURE_INPUTS = {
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


def _normalize(name: str, text: str) -> str:
    """실행 시각(analyzed_at)을 고정 값으로 바꾼다. extract_content.py의 JSON(표준 출력, 파일)에만 있다."""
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
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def run_cases(skill_dir: Path) -> dict:
    """skill_dir의 스크립트로 CASES를 차례로 돌린 결과."""
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for dest, src in INPUTS.items():
            (work / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL_DIR / src, work / dest)
        for dest, src in FIXTURE_INPUTS.items():
            shutil.copyfile(src, work / dest)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        for name, script, args, files in CASES:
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

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--regenerate":
        FIXTURE.mkdir(parents=True, exist_ok=True)
        EXPECTED.write_text(json.dumps(run_cases(Path(sys.argv[2])), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8", newline="\n")
    else:
        unittest.main()
