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


def readme() -> str:
    return README.read_text(encoding="utf-8")


def headings(text: str) -> list[str]:
    return [line[3:] for line in text.splitlines() if line.startswith("## ")]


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
