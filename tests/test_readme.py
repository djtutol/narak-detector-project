"""README 첫 화면 검사(이슈 #16, #41).

README의 "결과 예"는 저장소에 커밋된 예시 파일에서 그대로 옮긴 발췌다. 발췌 코드 블록 바로 앞의
`<!-- excerpt: <경로>#L<시작>-L<끝> -->` 표시가 원본 파일과 줄 범위를 가리킨다. 예시 보고서를 다시
생성해 내용이 바뀌거나 줄이 밀리면 README의 발췌가 원본과 어긋나므로 실패한다. 그때는 발췌와 본문의
행 번호를 원본에 맞춰 다시 옮긴다. 발췌를 다듬지 않는다.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
EXCERPT = re.compile(
    r"^<!-- excerpt: (?P<path>\S+)#L(?P<start>[0-9]+)-L(?P<end>[0-9]+) -->\n"
    r"```[a-z]*\n(?P<body>.*?)\n```$",
    re.MULTILINE | re.DOTALL,
)
REPORT = "skills/narak-detector/examples/spend-10m.report.md"
INPUT = "skills/narak-detector/examples/spend-10m.md"


def readme() -> str:
    return README.read_text(encoding="utf-8")


def headings(text: str) -> list[str]:
    return [line[3:] for line in text.splitlines() if line.startswith("## ")]


def section(text: str, heading: str) -> str:
    """`## <heading>` 절의 본문(다음 `## ` 제목 앞까지)."""
    start = text.index(f"\n## {heading}\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end < 0 else text[start:end]


def sh_blocks(text: str) -> list[list[str]]:
    """```sh 코드 블록마다 주석과 빈 줄을 뺀 명령 줄."""
    blocks = re.findall(r"^```sh\n(.*?)\n```$", text, re.MULTILINE | re.DOTALL)
    return [[line for line in b.splitlines() if line.strip() and not line.lstrip().startswith("#")] for b in blocks]


def command_after(text: str, comment: str) -> list[str]:
    """주석 줄(`comment`와 같은 줄) 바로 다음 줄들. 상세 설치 절에서 설치 방식별 명령을 찾을 때 쓴다."""
    lines = text.splitlines()
    return [lines[i + 1] for i, line in enumerate(lines[:-1]) if line.strip() == comment]


def without_and(line: str) -> str:
    """줄 끝의 연결 기호 `&&`만 뗀다(명령끼리 비교할 때)."""
    line = line.rstrip()
    return line[:-2].rstrip() if line.endswith("&&") else line


class ReadmeExcerptTests(unittest.TestCase):
    def excerpts(self):
        found = list(EXCERPT.finditer(readme()))
        self.assertTrue(found, "README에 발췌 표시(<!-- excerpt: ... -->)와 코드 블록이 없다")
        return found

    def test_excerpts_match_source_lines(self):
        for m in self.excerpts():
            path, start, end = m["path"], int(m["start"]), int(m["end"])
            with self.subTest(excerpt=f"{path}#L{start}-L{end}"):
                source = (ROOT / path).read_text(encoding="utf-8").splitlines()
                self.assertTrue(1 <= start <= end <= len(source), "줄 범위가 원본 밖이다")
                self.assertEqual(m["body"], "\n".join(source[start - 1:end]),
                                 "README 발췌가 원본 줄과 다르다. 원본에서 다시 옮긴다")

    def test_report_excerpt_shows_status_finding_and_edit(self):
        report = [m for m in self.excerpts() if m["path"] == REPORT]
        body = "\n".join(m["body"] for m in report)
        for word in ("| 상태 |", "### F001", "- 최소 수정안: "):
            self.assertIn(word, body)

    def test_input_line_and_disclaimer_are_excerpted(self):
        # 검증 1회차 발견 3: 입력 발췌 블록이나 보고서의 면책 문구가 통째로 빠져도 위 검사는 통과한다.
        found = self.excerpts()
        self.assertTrue([m for m in found if m["path"] == INPUT], f"README에 입력 파일({INPUT}) 발췌가 없다")
        source = (ROOT / REPORT).read_text(encoding="utf-8").splitlines()
        disclaimer = [line for line in source if line.startswith("> ") and "안전을 보증하지 않으며" in line]
        self.assertEqual(len(disclaimer), 1, "예시 보고서에서 면책 문구 줄을 찾지 못했다")
        body = "\n".join(m["body"] for m in found if m["path"] == REPORT)
        self.assertIn(disclaimer[0], body.splitlines(), "README 보고서 발췌에 면책 문구가 없다")

    def test_prose_names_the_excerpted_report_lines(self):
        # 본문이 밝힌 행 범위("3–8행")가 발췌 표시의 범위와 같아야 줄인 곳을 믿을 수 있다.
        text = readme()
        for m in self.excerpts():
            if m["path"] == REPORT:
                with self.subTest(lines=f"{m['start']}-{m['end']}"):
                    self.assertIn(f"{m['start']}–{m['end']}행", text)


class ReadmeFirstScreenTests(unittest.TestCase):
    def test_first_screen_sections_come_before_install_details(self):
        order = headings(readme())
        install = order.index("설치")
        for name in ("결과 예", "빠른 설치", "하지 않는 일"):
            with self.subTest(section=name):
                self.assertLess(order.index(name), install)

    def test_internal_doc_links_are_kept_below(self):
        # 이슈 #16: 명세·로드맵·ADR 링크는 지우지 않고 첫 화면(설치 절 앞) 아래로 내린다.
        text = readme()
        install = text.index("\n## 설치\n")
        for link in ("(docs/PROJECT.md)", "(docs/ROADMAP.md)", "(docs/adr/)"):
            with self.subTest(link=link):
                self.assertIn(link, text)
                self.assertGreater(text.index(link), install)


class QuickInstallTests(unittest.TestCase):
    def quick(self) -> list[str]:
        blocks = sh_blocks(section(readme(), "빠른 설치"))
        self.assertEqual(len(blocks), 1, "빠른 설치 절에는 sh 코드 블록이 하나 있어야 한다")
        self.assertEqual(len(blocks[0]), 2, "빠른 설치는 clone 줄과 복사 줄 두 줄이다")
        return blocks[0]

    def test_commands_match_detailed_install(self):
        # 검증 1회차 발견 3: 빠른 설치는 상세 설치 절에서 확인한 명령을 그대로 쓴다(연결 기호 &&만 다르다).
        clone, copy = (without_and(line) for line in self.quick())
        detailed = [without_and(line) for block in sh_blocks(section(readme(), "설치")) for line in block]
        self.assertTrue(clone.startswith("git clone "), clone)
        self.assertIn(clone, detailed, "빠른 설치의 clone 줄이 상세 설치 절에 없다")
        # 이슈 #50: 복사 줄은 상세 절의 다른 설치 방식(프로젝트 스킬 등)이 아니라 "Claude Code 개인 스킬" 줄과 같아야 한다.
        personal = command_after(section(readme(), "설치"), "# Claude Code 개인 스킬")
        self.assertEqual(len(personal), 1, "상세 설치 절에 '# Claude Code 개인 스킬' 주석 다음 명령이 하나 있어야 한다")
        self.assertEqual(copy, without_and(personal[0]), "빠른 설치의 복사 줄이 상세 절의 Claude Code 개인 스킬 줄과 다르다")
        self.assertTrue(copy.endswith(' "$HOME/.claude/skills/narak-detector/"'), copy)

    def test_copy_runs_only_after_clone_succeeds(self):
        # 검증 1회차 발견 1: 이미 clone한 폴더가 있으면 clone이 실패하는데, 줄이 이어져 있지 않으면 예전 clone의
        # 내용으로 설치본을 덮어쓰고 0으로 끝났다.
        clone, copy = self.quick()
        self.assertTrue(clone.startswith("git clone "), clone)
        self.assertTrue(clone.rstrip().endswith("&&"), "clone 줄이 &&로 끝나야 clone이 성공했을 때만 복사한다")
        self.assertIn("cp -R ", copy)


class ReplaceInstallExampleTests(unittest.TestCase):
    def test_backup_failure_stops_the_copy(self):
        # 이슈 #41: 백업(mv)이 실패하면 복사가 실행되지 않도록 명령 줄을 &&로 잇는다.
        text = readme()
        i = text.index("# 예: Claude Code 개인 스킬을 완전히 바꿀 때")
        block = text[i:text.index("```", i)]
        commands = [line for line in block.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(len(commands), 2)
        self.assertTrue(commands[0].rstrip().endswith("&&"), commands[0])
        self.assertIn("mv ", commands[0])
        self.assertIn("cp -R ", commands[1])


if __name__ == "__main__":
    unittest.main()
