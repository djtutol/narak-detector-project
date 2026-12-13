"""이슈 #28: 네 스크립트의 종료 코드와 오류 출력(ADR 0007).

0 성공, 1 그 스크립트가 맡은 검사에서 걸림(check-queries 거절, 초안 검증 실패, 보고서 스키마 실패),
2 실행 오류. 2이면 표준 출력은 비어 있고 표준 오류는 "usage:" 또는 "오류: "로 시작하는 한 줄이다.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import extract_content  # noqa: E402
from narak_cli import run_guarded  # noqa: E402

DRAFT = ROOT / "examples" / "spend-10m.draft.json"
EXTRACT = ROOT / "examples" / "spend-10m.extract.json"
CONTENT = ROOT / "examples" / "spend-10m.md"
REPORT = ROOT / "examples" / "spend-10m.report.json"
PUB = ("--publish-at", "2026-12-10T10:00:00+09:00")

READ_ERROR = "오류: 파일을 읽을 수 없다: "
WRITE_ERROR = "오류: 파일을 쓸 수 없다: "
UNHANDLED = "처리하지 못한 오류"


def run(*args: str, raw_env: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if raw_env:  # Windows 기본 인코딩 조건
        env = {k: v for k, v in env.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    else:
        env["PYTHONIOENCODING"] = "utf-8"
    res = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, env=env)
    return subprocess.CompletedProcess(res.args, res.returncode, res.stdout.decode("utf-8"), res.stderr.decode("utf-8"))


class CliCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def write(self, name: str, text: str | None = None, *, data=None, raw: bytes | None = None) -> str:
        p = self.tmp / name
        if raw is not None:
            p.write_bytes(raw)
        else:
            p.write_text(text if text is not None else json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return str(p)

    def draft(self, **changes) -> dict:
        d = json.loads(DRAFT.read_text(encoding="utf-8"))
        d.update(changes)
        return d

    def assert_error(self, res: subprocess.CompletedProcess, prefix: str = "오류: "):
        """종료 코드 2, 표준 출력 없음, 트레이스백 없는 한 줄 오류."""
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertNotIn("Traceback", res.stderr)
        self.assertNotIn(UNHANDLED, res.stderr)  # 경우마다 고유한 오류 문구가 있어야 한다
        lines = res.stderr.splitlines()
        self.assertEqual(len(lines), 1, res.stderr)
        self.assertTrue(lines[0].startswith(prefix), lines[0])

    def assert_check_failed(self, res: subprocess.CompletedProcess, prefix: str):
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertNotIn("Traceback", res.stderr)
        self.assertTrue(all(line.startswith(prefix) for line in res.stderr.splitlines()), res.stderr)


class SearchSupportStructureTests(CliCase):
    """windows·normalize의 초안 구조와 출처 JSON 형식, normalize -o 쓰기 실패."""

    def test_draft_structure_errors_exit_2(self):
        no_market = self.draft()
        no_market.pop("market")
        no_publish = self.draft()
        no_publish["timing"].pop("publish_at")
        cases = {
            "market 없음": (no_market, "오류: 초안(--draft)에 market"),
            "timing.publish_at 없음": (no_publish, "오류: 초안(--draft)에 timing.publish_at"),
            "timing이 배열": (self.draft(timing=[]), "오류: 초안(--draft)에 timing.publish_at"),
            "초안이 null": (None, "오류: 초안(--draft)이 JSON 객체가 아니다"),
            "초안이 배열": ([], "오류: 초안(--draft)이 JSON 객체가 아니다"),
            "market이 null": (self.draft(market=None), "오류: 초안(--draft)에 market"),
        }
        for label, (draft, prefix) in cases.items():
            path = self.write("draft.json", data=draft)
            sources = self.write("sources.json", "[]")
            for args in (("windows", "--draft", path), ("normalize", sources, "--draft", path)):
                with self.subTest(case=label, cmd=args[0]):
                    self.assert_error(run("scripts/search_support.py", *args), prefix)

    def test_sources_must_be_array(self):
        for text in ("null", "{}", '{"a": 42}', '"x"', "3"):
            with self.subTest(sources=text):
                path = self.write("sources.json", text)
                res = run("scripts/search_support.py", "normalize", path, *PUB)
                self.assert_error(res, "오류: 출처 JSON이 배열이 아니다: ")

    def test_non_object_items_are_excluded_not_crash(self):
        path = self.write("sources.json", '[42, null, "x"]')
        res = run("scripts/search_support.py", "normalize", path, *PUB)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(json.loads(res.stdout)["excluded"]), 3)

    def test_normalize_output_to_directory_exit_2(self):
        sources = self.write("sources.json", "[]")
        res = run("scripts/search_support.py", "normalize", sources, *PUB, "-o", str(self.tmp))
        self.assert_error(res, WRITE_ERROR + str(self.tmp))

    def test_output_under_a_file_exit_2(self):
        sources = self.write("sources.json", "[]")
        target = str(Path(sources) / "out.json")  # 상위가 파일이라 만들 수 없다
        res = run("scripts/search_support.py", "normalize", sources, *PUB, "-o", target)
        self.assert_error(res, WRITE_ERROR + target)

    def test_draft_values_in_errors_are_masked(self):
        # 초안 값이 오류 문구에 들어가는 경로(시각 형식 오류)에서도 개인정보 후보는 가린다.
        draft = self.draft()
        draft["timing"]["publish_at"] = "010-1234-5678 sample@example.invalid"
        res = run("scripts/search_support.py", "windows", "--draft", self.write("draft.json", data=draft))
        self.assert_error(res)
        self.assertNotIn("010-1234-5678", res.stderr)
        self.assertNotIn("sample@example.invalid", res.stderr)
        self.assertIn("[전화번호]", res.stderr)


class CalculateStatusErrorTests(CliCase):
    def calc(self, draft=str(DRAFT), extract=str(EXTRACT), *extra: str) -> subprocess.CompletedProcess:
        return run("scripts/calculate_status.py", draft, "--extract", extract, "--content", str(CONTENT), *extra)

    def test_missing_files_exit_2(self):
        missing = str(self.tmp / "none.json")
        self.assert_error(self.calc(missing), READ_ERROR + missing)
        self.assert_error(self.calc(str(DRAFT), missing), READ_ERROR + missing)

    def test_directory_as_input_exit_2(self):
        res = self.calc(str(self.tmp))
        self.assert_error(res, READ_ERROR + str(self.tmp))
        self.assertIn("(폴더다)", res.stderr)

    def test_malformed_json_exit_2(self):
        bad = self.write("bad.json", "{")
        res = self.calc(bad)
        self.assert_error(res, "오류: JSON 형식이 아니다: " + bad)
        res = self.calc(str(DRAFT), bad)
        self.assert_error(res, "오류: JSON 형식이 아니다: " + bad)

    def test_json_error_does_not_echo_content(self):
        bad = self.write("bad.json", '{"excerpt": "010-1234-5678 김가윤님" oops}')
        res = self.calc(bad)
        self.assert_error(res, "오류: JSON 형식이 아니다: ")
        self.assertNotIn("010-1234-5678", res.stderr)
        self.assertNotIn("김가윤", res.stderr)

    def test_non_utf8_exit_2(self):
        bad = self.write("latin1.json", raw="caf\xe9 \xff".encode("latin-1"))
        res = self.calc(bad)
        self.assert_error(res, READ_ERROR + bad)
        self.assertIn("UTF-8", res.stderr)

    def test_output_to_directory_exit_2(self):
        res = self.calc(str(DRAFT), str(EXTRACT), "-o", str(self.tmp))
        self.assert_error(res, WRITE_ERROR + str(self.tmp))

    def test_draft_check_failures_stay_1(self):
        invalid = self.draft()
        invalid["findings"][0]["category"] = "politics"
        self.assert_check_failed(self.calc(self.write("invalid.json", data=invalid)), "draft: ")
        self.assert_check_failed(self.calc(self.write("null.json", "null")), "draft: ")
        self.assert_check_failed(self.calc(str(DRAFT), self.write("list.json", "[]")), "draft: ")

    def test_unreadable_content_still_warns_and_continues(self):
        # ADR 0004: 원문(--content)을 열 수 없는 것은 오류가 아니다.
        res = run("scripts/calculate_status.py", str(DRAFT), "--extract", str(EXTRACT),
                  "--content", str(self.tmp / "none.md"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("경고: 원문(--content)을 읽지 못했다", res.stderr)

    def test_paths_in_errors_are_masked(self):
        missing = str(self.tmp / "김가윤님 sample@example.invalid.json")
        res = self.calc(missing)
        self.assert_error(res, READ_ERROR)
        self.assertNotIn("sample@example.invalid", res.stderr)
        self.assertNotIn("김가윤", res.stderr)


class GenerateReportErrorTests(CliCase):
    def test_read_errors_exit_2(self):
        missing = str(self.tmp / "none.json")
        self.assert_error(run("scripts/generate_report.py", missing), READ_ERROR + missing)
        bad = self.write("bad.json", "{")
        self.assert_error(run("scripts/generate_report.py", bad), "오류: JSON 형식이 아니다: " + bad)
        latin = self.write("latin1.json", raw="caf\xe9 \xff".encode("latin-1"))
        self.assert_error(run("scripts/generate_report.py", latin), READ_ERROR + latin)

    def test_output_to_directory_exit_2_without_summary(self):
        res = run("scripts/generate_report.py", str(REPORT), "-o", str(self.tmp))
        self.assert_error(res, WRITE_ERROR + str(self.tmp))  # 표준 출력(요약)도 비어 있다

    def test_schema_failure_stays_1(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        report["status"] = "unknown"
        self.assert_check_failed(run("scripts/generate_report.py", self.write("r.json", data=report)), "schema: ")
        self.assert_check_failed(run("scripts/generate_report.py", self.write("n.json", "null")), "schema: ")


class ExtractContentErrorTests(CliCase):
    def test_read_errors_exit_2(self):
        missing = str(self.tmp / "none.md")
        self.assert_error(run("scripts/extract_content.py", missing), READ_ERROR + missing)
        latin = self.write("latin1.md", raw="caf\xe9 \xff".encode("latin-1"))
        res = run("scripts/extract_content.py", latin)
        self.assert_error(res, READ_ERROR + latin)
        self.assertIn("UTF-8", res.stderr)
        self.assert_error(run("scripts/extract_content.py", str(self.tmp)), READ_ERROR + str(self.tmp))

    def test_bad_publish_at_and_unsupported_exit_2(self):
        self.assert_error(run("scripts/extract_content.py", str(CONTENT), "--publish-at", "bad"),
                          "오류: 공개 시각(--publish-at)을 읽을 수 없다: ")
        self.assert_error(run("scripts/extract_content.py", self.write("x.png", "x")), "오류: .png 파일은")

    def test_permission_denied_exit_2(self):
        path = Path(self.write("noperm.md", "본문\n"))
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o600)
        try:
            path.read_bytes()
        except PermissionError:
            pass
        else:
            self.skipTest("이 환경에서는 chmod 0으로 읽기를 막을 수 없다(Windows, root)")
        self.assert_error(run("scripts/extract_content.py", str(path)), READ_ERROR + str(path))

    def test_permission_denied_in_process(self):
        # 모든 환경에서: 읽기 단계의 PermissionError가 한 줄 오류와 2가 된다.
        path = self.write("p.md", "본문\n")
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "Permission denied")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = extract_content.main([path])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().splitlines(), [f"{READ_ERROR}{path} (Permission denied)"])

    def test_output_directory_fails_before_any_output(self):
        for args in (("-o", "."), ("--draft-out", "."), ("-o", str(self.tmp / "x.json"), "--draft-out", ".")):
            with self.subTest(args=args):
                res = run("scripts/extract_content.py", str(CONTENT), *args)
                self.assert_error(res, WRITE_ERROR + ". (폴더다)")
                self.assertFalse((self.tmp / "x.json").exists())  # 아무것도 쓰기 전에 끝난다


class ArgumentErrorEncodingTests(unittest.TestCase):
    """한글이 든 인자 오류가 PYTHONUTF8·PYTHONIOENCODING 없이도 UTF-8로 나온다(utf8_stdio를 파싱 전에)."""

    CALLS = {
        "extract_content": ("scripts/extract_content.py", str(CONTENT)),
        "search_support": ("scripts/search_support.py", "check-queries", "--content", str(CONTENT), "x"),
        "calculate_status": ("scripts/calculate_status.py", str(DRAFT), "--extract", str(EXTRACT), "--content", str(CONTENT)),
        "generate_report": ("scripts/generate_report.py", str(REPORT)),
    }

    def test_korean_bad_argument_is_utf8_for_every_script(self):
        for name, call in self.CALLS.items():
            with self.subTest(script=name):
                res = subprocess.run(
                    [sys.executable, *call, "--오타"], cwd=ROOT, capture_output=True,
                    env={k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")},
                )
                self.assertEqual(res.returncode, 2)
                self.assertEqual(res.stdout, b"")
                err = res.stderr.decode("utf-8")  # UTF-8이 아니면 여기서 실패한다
                self.assertTrue(err.startswith("usage:"), err)
                self.assertIn("--오타", err)


class GuardTests(unittest.TestCase):
    def test_unexpected_exception_is_one_line_without_message(self):
        def boom() -> int:
            raise KeyError("010-1234-5678 김가윤님")

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = run_guarded(boom)
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith(f"오류: {UNHANDLED}: KeyError (test_cli_errors.py:"), lines[0])
        self.assertNotIn("010-1234-5678", lines[0])
        self.assertNotIn("김가윤", lines[0])


class ExitCodeDocsTests(unittest.TestCase):
    """README와 SKILL.md가 네 스크립트의 종료 코드 규칙을 한 곳에 적는다."""

    def section(self, path: str, start: str) -> str:
        text = (ROOT / path).read_text(encoding="utf-8")
        i = text.index(start)
        end = text.find("\n\n", i)
        return text[i:] if end < 0 else text[i:end]

    def test_readme_rule_covers_every_script(self):
        rule = self.section("README.md", "스크립트의 종료 코드")
        for word in ("extract_content.py", "search_support.py", "calculate_status.py", "generate_report.py",
                     "`draft: `", "`schema: `", f"`{READ_ERROR}`", f"`{WRITE_ERROR}`", "`usage:`", "ADR 0007"):
            self.assertIn(word, rule)
        self.assertNotIn("이슈 #28", rule)  # "아직 트레이스백으로 끝날 수 있다"는 예외 문구가 남지 않는다

    def test_skill_md_rule(self):
        rule = self.section("SKILL.md", "스크립트의 종료 코드")
        for word in ("0", "1", "2", "check-queries", "calculate_status.py", "`usage:`", "`오류: `"):
            self.assertIn(word, rule)


if __name__ == "__main__":
    unittest.main()
