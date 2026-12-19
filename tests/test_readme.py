"""README 첫 화면과 사용자 문서 검사(이슈 #16, #41, ADR 0015).

README(한국어, 영어)는 첫 화면이고 자세한 내용은 docs/의 사용자 문서에 있다. 예시 보고서에서 옮긴 글은 원본과
한 글자도 다르지 않아야 한다. 발췌 표시는 두 가지다.

- `<!-- excerpt: <경로>#L<시작>-L<끝> -->`: 바로 다음 코드 블록이 원본의 이어진 줄과 같다.
- `<!-- excerpt-lines: <경로>#L<행>,L<행> -->`: 바로 다음 줄부터 빈 줄 앞까지가 원본의 그 줄들과 같다(코드 블록 없이
  목록이나 인용문으로 보인다).

예시 보고서를 다시 생성해 내용이 바뀌거나 줄이 밀리면 발췌가 원본과 어긋나므로 실패한다. 그때는 발췌와 본문의
행 번호를 원본에 맞춰 다시 옮긴다. 발췌를 다듬지 않는다. README 그림의 글자도 같은 보고서와 대조한다.
"""

from __future__ import annotations

import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
CASES = ROOT / "docs" / "CASES.md"
INSTALL = ROOT / "docs" / "INSTALL.md"
USAGE = ROOT / "docs" / "USAGE.md"
LIMITS = ROOT / "docs" / "LIMITS.md"
DEVELOPMENT = ROOT / "docs" / "DEVELOPMENT.md"
USER_DOCS = (README, README_EN, CASES, INSTALL, USAGE, LIMITS, DEVELOPMENT)
PICTURES = ("docs/images/readme-example-light.svg", "docs/images/readme-example-dark.svg")
EXCERPT = re.compile(
    r"^<!-- excerpt: (?P<path>\S+)#L(?P<start>[0-9]+)-L(?P<end>[0-9]+) -->\n"
    r"```[a-z]*\n(?P<body>.*?)\n```$",
    re.MULTILINE | re.DOTALL,
)
EXCERPT_LINES = re.compile(
    r"^<!-- excerpt-lines: (?P<path>\S+)#(?P<lines>L[0-9]+(?:,L[0-9]+)*) -->\n(?P<body>(?:[^\n]+\n)+)",
    re.MULTILINE,
)
REPORT = "skills/narak-detector/examples/spend-10m.report.md"
INPUT = "skills/narak-detector/examples/spend-10m.md"
QUICK = "빠른 설치: 스킬 폴더 복사"
DETAILED = "저장소를 받아서 설치"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def source_lines(path: str) -> list[str]:
    return read(ROOT / path).splitlines()


def outside_fences(text: str) -> str:
    """코드 블록을 뺀 글."""
    return re.sub(r"^```.*?^```$", "", text, flags=re.MULTILINE | re.DOTALL)


def headings(text: str) -> list[str]:
    return [line[3:] for line in outside_fences(text).splitlines() if line.startswith("## ")]


def section(text: str, heading: str, level: str = "##") -> str:
    """`<level> <heading>` 절의 본문(같거나 높은 수준의 다음 제목 앞까지)."""
    start = text.index(f"\n{level} {heading}\n")
    end = re.compile(rf"\n#{{2,{len(level)}}} ").search(text, start + 1)
    return text[start:end.start()] if end else text[start:]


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


def report_value(prefix: str) -> str:
    """예시 보고서 F001에서 `- <이름>: ` 줄의 값."""
    body = read(ROOT / REPORT)
    f001 = body[body.index("### F001"):body.index("### F002")]
    found = [line[len(prefix):] for line in f001.splitlines() if line.startswith(prefix)]
    assert len(found) == 1, (prefix, found)
    return found[0]


def disclaimer() -> str:
    found = [line for line in source_lines(REPORT) if line.startswith("> ") and "안전을 보증하지 않으며" in line]
    assert len(found) == 1, "예시 보고서에서 면책 문구 줄을 찾지 못했다"
    return found[0]


class ExcerptTests(unittest.TestCase):
    def test_excerpts_match_source_lines(self):
        for doc in USER_DOCS:
            text = read(doc)
            blocks, lines = list(EXCERPT.finditer(text)), list(EXCERPT_LINES.finditer(text))
            # 형식이 어긋난 표시는 정규식에 걸리지 않아 검사 없이 지나간다. 표시의 수로 막는다.
            self.assertEqual(text.count("<!-- excerpt"), len(blocks) + len(lines), f"{rel(doc)}: 형식이 어긋난 발췌 표시가 있다")
            for m in blocks:
                path, start, end = m["path"], int(m["start"]), int(m["end"])
                with self.subTest(doc=rel(doc), excerpt=f"{path}#L{start}-L{end}"):
                    source = source_lines(path)
                    self.assertTrue(1 <= start <= end <= len(source), "줄 범위가 원본 밖이다")
                    self.assertEqual(m["body"], "\n".join(source[start - 1:end]),
                                     "발췌가 원본 줄과 다르다. 원본에서 다시 옮긴다")
            for m in lines:
                numbers = [int(n[1:]) for n in m["lines"].split(",")]
                with self.subTest(doc=rel(doc), excerpt=f"{m['path']}#{m['lines']}"):
                    source = source_lines(m["path"])
                    self.assertTrue(all(1 <= n <= len(source) for n in numbers), "행 번호가 원본 밖이다")
                    self.assertEqual(m["body"].splitlines(), [source[n - 1] for n in numbers],
                                     "발췌가 원본 줄과 다르다. 원본에서 다시 옮긴다")

    def test_cases_excerpt_shows_input_status_finding_edit_and_disclaimer(self):
        # 검증 1회차 발견 3: 입력 발췌 블록이나 보고서의 면책 문구가 통째로 빠져도 위 검사는 통과한다.
        found = list(EXCERPT.finditer(read(CASES)))
        self.assertTrue([m for m in found if m["path"] == INPUT], f"docs/CASES.md에 입력 파일({INPUT}) 발췌가 없다")
        body = "\n".join(m["body"] for m in found if m["path"] == REPORT)
        for word in ("| 상태 |", "### F001", "- 최소 수정안: "):
            self.assertIn(word, body)
        self.assertIn(disclaimer(), body.splitlines(), "보고서 발췌에 면책 문구가 없다")

    def test_prose_names_the_excerpted_report_lines(self):
        # 본문이 밝힌 행 범위("3–8행")가 발췌 표시의 범위와 같아야 줄인 곳을 믿을 수 있다.
        text = read(CASES)
        for m in EXCERPT.finditer(text):
            if m["path"] == REPORT:
                with self.subTest(lines=f"{m['start']}-{m['end']}"):
                    self.assertIn(f"{m['start']}–{m['end']}행", text)

    def test_readme_shows_example_and_disclaimer_verbatim(self):
        # README의 결과 예와 면책 문구는 표시가 붙은 발췌여야 한다(위 검사가 원본과 대조한다).
        example = section(read(README), "결과 예")
        shown = [line for m in EXCERPT_LINES.finditer(example) if m["path"] == REPORT for line in m["body"].splitlines()]
        for prefix in ("- 원문: ", "- 가능한 해석: ", "- 최소 수정안: "):
            with self.subTest(line=prefix):
                self.assertIn(prefix + report_value(prefix), shown)
        everywhere = [line for m in EXCERPT_LINES.finditer(read(README)) if m["path"] == REPORT for line in m["body"].splitlines()]
        self.assertIn(disclaimer(), everywhere, "README에 보고서의 면책 문구 발췌가 없다")


class PictureTests(unittest.TestCase):
    """README 그림의 글자는 예시 보고서의 글자다(ADR 0015)."""

    NS = "{http://www.w3.org/2000/svg}"

    def texts(self, path: str, group: str) -> list[str]:
        root = ET.fromstring(read(ROOT / path))
        found = [g for g in root.iter(f"{self.NS}g") if g.get("id") == group]
        self.assertEqual(len(found), 1, (path, group))
        return ["".join(t.itertext()) for t in found[0].iter(f"{self.NS}text")]

    def test_words_come_from_the_report(self):
        status = next(line for line in source_lines(REPORT) if line.startswith("| 상태 |"))
        grade = next(line for line in source_lines(REPORT) if line.startswith("| 등급 "))
        for path in PICTURES:
            with self.subTest(picture=path):
                self.assertEqual(" ".join(self.texts(path, "original")[1:]), report_value("- 원문: ").strip('"'))
                shown_grade, shown_status = self.texts(path, "grade")
                self.assertEqual(grade, f"| 등급 (최고 심각도) | {shown_grade} (`high`) |")
                self.assertEqual(status, f"| 상태 | `review_required` {shown_status} |")
                self.assertEqual(" ".join(self.texts(path, "edit")[1:]), report_value("- 최소 수정안: "))

    def test_light_and_dark_differ_only_in_color(self):
        light, dark = (re.sub(r"#[0-9a-f]{6}", "#", read(ROOT / p)) for p in PICTURES)
        self.assertEqual(light, dark)

    def test_readmes_show_both_pictures_with_alt_text(self):
        for doc in (README, README_EN):
            with self.subTest(doc=rel(doc)):
                text = read(doc)
                self.assertIn(f'<source media="(prefers-color-scheme: dark)" srcset="{PICTURES[1]}">', text)
                img = re.search(r'<img src="([^"]+)" width="[0-9]+" alt="([^"]+)">', text)
                self.assertIsNotNone(img)
                self.assertEqual(img[1], PICTURES[0])
                self.assertLess(text.index("<picture>"), text.index("\n## "))
        alt = re.search(r'alt="([^"]+)"', read(README))[1]
        for word in ("가상 사례", report_value("- 원문: ").strip('"'), "나락 주의보", report_value("- 최소 수정안: ")):
            self.assertIn(word, alt)
        self.assertIn("Fictional", re.search(r'alt="([^"]+)"', read(README_EN))[1])


class ReadmeFirstScreenTests(unittest.TestCase):
    def test_order(self):
        text = read(README)
        self.assertEqual(headings(text)[:3], ["결과 예", "설치", "쓰는 말"])
        intro = text[:text.index("\n## ")]
        self.assertIn("올리기 전에, 논란이 될 문장을 먼저 찾아 드려요.", intro)
        self.assertIn("(README.en.md)", intro)
        self.assertIn("(README.md)", read(README_EN))

    def test_readme_stays_short(self):
        # ADR 0015: 자세한 내용과 확인 기록은 docs/에 쓴다. README가 다시 길어지면 첫 화면이 묻힌다.
        self.assertLessEqual(len(read(README)), 4000)

    def test_no_safety_guarantee_next_to_usage(self):
        usage = section(read(README), "쓰는 말")
        self.assertIn("안전을 보증하지는 않아요", usage)
        self.assertIn("올릴지 말지는 직접 정해 주세요", usage)
        self.assertIn("It does not guarantee safety.", read(README_EN))
        self.assertIn("**안전을 보증하지 않는다.**", section(read(LIMITS), "하지 않는 일"))

    def test_example_is_marked_fictional_and_light_is_explained(self):
        example = section(read(README), "결과 예")
        self.assertIn("지어낸 사례", example)
        self.assertIn("보고서에는 나오지 않아요", example)

    def test_video_plan_is_kept(self):
        text = read(README)
        self.assertIn("자막 없는 동영상", text)
        self.assertIn("(docs/CASES.md#앞으로-계획)", text)
        self.assertIn("자막 없는 동영상 입력", section(read(CASES), "앞으로 계획"))

    def test_details_are_linked(self):
        # 이슈 #16: 명세·로드맵·ADR 링크는 지우지 않고 첫 화면 아래로 내린다(지금은 개발 안내에 있다).
        text = read(README)
        for doc in (CASES, INSTALL, USAGE, LIMITS, DEVELOPMENT):
            with self.subTest(doc=rel(doc)):
                self.assertGreater(text.index(f"({rel(doc)})"), text.index("\n## 결과 예\n"))
        for link in ("(PROJECT.md)", "(ROADMAP.md)", "(adr/)"):
            with self.subTest(link=link):
                self.assertIn(link, read(DEVELOPMENT))


class ReadmeCasesTests(unittest.TestCase):
    def test_readme_cases_match_the_full_list(self):
        # README의 대표 사례는 docs/CASES.md 카드의 입력과 등급을 그대로 쓴다.
        cards = {}
        for card in re.split(r"\n### ", section(read(CASES), "무엇을 잡아내나"))[1:]:
            quote = re.search(r"^> \*\*(.+?)\*\*", card, re.MULTILINE)
            grade = re.search(r"^(\S+) \*\*(.+?)\*\*", card[quote.end():], re.MULTILINE)
            cards[quote[1]] = f"{grade[1]} {grade[2]}"
        shown = re.findall(r'^- \S+ \*\*.+?\*\*: "(.+)"<br>\n  (\S+ [^.]+)\.', section(read(README), "이런 것을 찾아요"), re.MULTILINE)
        self.assertEqual(len(shown), 3, "대표 사례는 세 개다")
        for quote, grade in shown:
            with self.subTest(quote=quote):
                self.assertEqual(cards.get(quote), grade)


class PluginInstallTests(unittest.TestCase):
    """README의 두 줄은 docs/INSTALL.md에 확인 기록이 있는 명령이고, 매니페스트의 이름과 맞는다."""

    def commands(self, tool: str) -> list[str]:
        repo = json.loads(read(ROOT / ".claude-plugin/plugin.json"))["repository"].removeprefix("https://github.com/")
        market = {"claude": ".claude-plugin/marketplace.json", "codex": ".agents/plugins/marketplace.json"}[tool]
        data = json.loads(read(ROOT / market))
        verb = {"claude": "install", "codex": "add"}[tool]
        return [f"{tool} plugin marketplace add {repo}",
                f"{tool} plugin {verb} {data['plugins'][0]['name']}@{data['name']}"]

    def test_install_doc(self):
        for tool, heading in (("claude", "Claude Code (GitHub)"), ("codex", "Codex (GitHub)")):
            with self.subTest(tool=tool):
                self.assertEqual(sh_blocks(section(read(INSTALL), heading, "###"))[0], self.commands(tool))

    def test_readmes(self):
        self.assertEqual(sh_blocks(section(read(README), "설치")), [self.commands("claude")])
        self.assertEqual(sh_blocks(section(read(README_EN), "Install")), [self.commands("claude"), self.commands("codex")])


class QuickInstallTests(unittest.TestCase):
    def quick(self) -> list[str]:
        blocks = sh_blocks(section(read(INSTALL), QUICK))
        self.assertEqual(len(blocks), 1, "빠른 설치 절에는 sh 코드 블록이 하나 있어야 한다")
        self.assertEqual(len(blocks[0]), 2, "빠른 설치는 clone 줄과 복사 줄 두 줄이다")
        return blocks[0]

    def test_commands_match_detailed_install(self):
        # 검증 1회차 발견 3: 빠른 설치는 상세 설치 절에서 확인한 명령을 그대로 쓴다(연결 기호 &&만 다르다).
        clone, copy = (without_and(line) for line in self.quick())
        detailed = [without_and(line) for block in sh_blocks(section(read(INSTALL), DETAILED)) for line in block]
        self.assertTrue(clone.startswith("git clone "), clone)
        self.assertIn(clone, detailed, "빠른 설치의 clone 줄이 상세 설치 절에 없다")
        # 이슈 #50: 복사 줄은 상세 절의 다른 설치 방식(프로젝트 스킬 등)이 아니라 "Claude Code 개인 스킬" 줄과 같아야 한다.
        personal = command_after(section(read(INSTALL), DETAILED), "# Claude Code 개인 스킬")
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

    def test_english_readme_uses_the_same_commands(self):
        # 영어 README의 한 줄 설치도 같은 명령이다(~와 "$HOME" 표기만 다르다).
        line = re.search(r"`(git clone [^`]+)`", read(README_EN))[1]
        self.assertEqual(line, " ".join(self.quick()).replace('"', "").replace("$HOME/", "~/"))


class ReplaceInstallExampleTests(unittest.TestCase):
    def test_backup_failure_stops_the_copy(self):
        # 이슈 #41: 백업(mv)이 실패하면 복사가 실행되지 않도록 명령 줄을 &&로 잇는다.
        text = read(INSTALL)
        i = text.index("# 예: Claude Code 개인 스킬을 완전히 바꿀 때")
        block = text[i:text.index("```", i)]
        commands = [line for line in block.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(len(commands), 2)
        self.assertTrue(commands[0].rstrip().endswith("&&"), commands[0])
        self.assertIn("mv ", commands[0])
        self.assertIn("cp -R ", commands[1])


class LinkTests(unittest.TestCase):
    """저장소 문서의 상대 링크가 있는 파일과 있는 절을 가리킨다."""

    def documents(self) -> list[Path]:
        return sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "skills").rglob("*.md")])

    @staticmethod
    def anchors(text: str) -> set[str]:
        """GitHub가 제목에 붙이는 id. 글자·숫자·_·-·공백만 남기고 소문자로 바꾼 뒤 공백을 -로 바꾼다."""
        found: dict[str, int] = {}
        out = set()
        for title in re.findall(r"^#{1,6} +(.+?) *$", outside_fences(text), re.MULTILINE):
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            n = found.get(slug, 0)
            found[slug] = n + 1
            out.add(f"{slug}-{n}" if n else slug)
        return out

    def test_relative_links(self):
        checked = 0
        for doc in self.documents():
            text = re.sub(r"`[^`\n]*`", "", outside_fences(read(doc)))
            links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset)="([^"]+)"', text)
            for link in links:
                if re.match(r"[a-z]+:", link):
                    continue
                with self.subTest(doc=rel(doc), link=link):
                    path, _, anchor = unquote(link).partition("#")
                    target = (doc.parent / path).resolve() if path else doc
                    self.assertTrue(target.exists(), "가리키는 파일이 없다")
                    if anchor:
                        self.assertIn(anchor, self.anchors(read(target)), "가리키는 절이 없다")
                    checked += 1
        self.assertGreater(checked, 50)


if __name__ == "__main__":
    unittest.main()
