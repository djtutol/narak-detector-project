"""공식 디렉터리(Anthropic, OpenAI) 제출 준비물 검사(ADR 0016).

두 plugin.json의 소개 정보, 아이콘, 개인정보 안내, 사용 예가 각 디렉터리의 공식 문서가 적은 한도와 저장소의 실제 내용에
맞는지 본다. 한도의 출처는 ADR 0016에 있다. 포털이 하는 검사 전부를 대신하지 않는다.
"""

from __future__ import annotations

import ast
import io
import json
import re
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from narak_text import MAX_COPIED_CHARS, MAX_QUERY_CHARS  # noqa: E402

REPO = "https://github.com/djtutol/narak-detector-project"
BLOB = f"{REPO}/blob/main/"
CATEGORIES = {"Productivity", "Creativity", "Developer Tools", "Business & Operations", "Data & Analytics",
              "Communication", "Education & Research", "Security", "Finance", "Healthcare", "Travel",
              "Entertainment", "Other"}
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
HANGUL = re.compile(r"[ㄱ-ㆎ가-힣]")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def tracked() -> list[str]:
    try:
        return git("ls-files", "-z").decode("utf-8").split("\0")[:-1]
    except (OSError, subprocess.CalledProcessError):
        raise unittest.SkipTest("git 저장소가 아니다") from None


def png_size(data: bytes) -> tuple[int, int]:
    """PNG의 덩어리를 끝까지 읽고 (가로, 세로)를 돌려준다. 깨졌으면 ValueError."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("PNG 서명이 없다")
    at, size = 8, None
    while at < len(data):
        (length,), kind = struct.unpack(">I", data[at:at + 4]), data[at + 4:at + 8]
        body = data[at + 8:at + 8 + length]
        if struct.unpack(">I", data[at + 8 + length:at + 12 + length])[0] != zlib.crc32(kind + body):
            raise ValueError("CRC가 맞지 않는다")
        if kind == b"IHDR":
            size = struct.unpack(">II", body[:8])
        at += 12 + length
        if kind == b"IEND" and size and at == len(data):
            return size
    raise ValueError("IEND로 끝나지 않는다")


def contrast(a: str, b: str) -> float:
    def luminance(color: str) -> float:
        parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class ManifestListingTests(unittest.TestCase):
    def setUp(self):
        self.claude = json.loads(read(".claude-plugin/plugin.json"))
        self.codex = json.loads(read(".codex-plugin/plugin.json"))
        self.interface = self.codex["interface"]
        self.korean = self.codex["extensions"]["com.openai"]["publication"]["translations"]["ko-KR"]

    def assertOneLine(self, text: str, limit: int):
        self.assertTrue(text.strip())
        self.assertNotRegex(text, r"[\x00-\x1f\x7f\u2028\u2029]")
        self.assertLessEqual(len(text), limit, text)

    def test_both_manifests_tell_the_same_story(self):
        for key in ("name", "version", "description", "author", "homepage", "repository", "license", "keywords"):
            with self.subTest(key=key):
                self.assertEqual(self.claude[key], self.codex[key])
        self.assertEqual(self.claude["displayName"], self.interface["displayName"])
        self.assertEqual(self.claude["supportUrl"], self.interface["supportURL"])
        self.assertEqual(self.claude["privacyPolicyUrl"], self.interface["privacyPolicyURL"])
        self.assertEqual(self.claude["icon"], self.interface["logo"])

    def test_openai_limits(self):
        i = self.interface
        self.assertLessEqual(len(self.codex["description"]), 1024)
        self.assertLessEqual(len(self.codex["keywords"]), 25)
        self.assertOneLine(i["displayName"], 30)
        self.assertOneLine(i["shortDescription"], 30)
        self.assertOneLine(i["developerName"], 80)
        self.assertLessEqual(len(i["longDescription"]), 4000)
        self.assertIn(i["category"], CATEGORIES)
        self.assertLessEqual(len(i["capabilities"]), 20)
        for text in i["capabilities"]:
            self.assertOneLine(text, 120)
        self.assertEqual(len(set(i["defaultPrompt"])), len(i["defaultPrompt"]))
        self.assertLessEqual(len(i["defaultPrompt"]), 3)
        for text in i["defaultPrompt"]:
            self.assertOneLine(text, 128)
            self.assertNotIn("@", text)
        for key in ("brandColor", "brandColorDark"):
            self.assertRegex(i[key], r"\A#[0-9A-Fa-f]{6}\Z")
        self.assertGreaterEqual(contrast(i["brandColor"], "#ffffff"), 2)
        self.assertGreaterEqual(contrast(i["brandColorDark"], "#212121"), 2)
        self.assertOneLine(self.korean["subtitle"], 30)
        self.assertLessEqual(len(self.korean["description"]), 4000)

    def test_base_text_is_english_and_korean_is_in_the_translation(self):
        i = self.interface
        for text in (self.codex["description"], i["displayName"], i["shortDescription"], i["longDescription"],
                     *i["capabilities"], *i["defaultPrompt"]):
            self.assertNotRegex(text, HANGUL)
        for text in self.korean.values():
            self.assertRegex(text, HANGUL)
        self.assertIn("나락 감지기", self.korean["description"])

    def test_scope_and_no_guarantee_are_stated(self):
        for text in (self.codex["description"], self.interface["longDescription"]):
            for word in ("Korean-language", "in Korea", "does not guarantee safety"):
                self.assertIn(word, text)
        for word in ("한국에 공개", "안전을 보증하지 않습니다"):
            self.assertIn(word, self.korean["description"])

    def test_no_hooks_apps_or_mcp(self):
        # OpenAI는 훅과 앱 참조가 든 ZIP을 받지 않는다. 이 플러그인은 스킬만 담는다.
        for manifest in (self.claude, self.codex):
            self.assertFalse({"hooks", "apps", "mcpServers", "lspServers", "commands", "agents"} & set(manifest))
        for name in ("hooks", "commands", "agents", "bin", ".mcp.json", "mcp.json", ".app.json", ".lsp.json"):
            self.assertFalse((ROOT / name).exists(), name)

    def test_urls_point_to_this_repository(self):
        urls = [self.claude[k] for k in ("homepage", "repository", "documentationUrl", "supportUrl", "privacyPolicyUrl")]
        for url in [*urls, self.interface["websiteURL"]]:
            with self.subTest(url=url):
                if url.startswith(BLOB):
                    self.assertTrue((ROOT / url.removeprefix(BLOB)).is_file())
                else:
                    self.assertIn(url, (REPO, f"{REPO}/issues"))


class IconTests(unittest.TestCase):
    def test_png_fits_both_directories(self):
        # Anthropic: 정사각형 PNG, 한 변 512~2048px, 2MB 미만. OpenAI: 정사각형, 48~4096px, 5MiB 이하.
        manifest = json.loads(read(".codex-plugin/plugin.json"))["interface"]
        for key in ("logo", "composerIcon"):
            with self.subTest(field=key):
                self.assertTrue(manifest[key].startswith("./"))
                data = (ROOT / manifest[key]).read_bytes()
                width, height = png_size(data)
                self.assertEqual(width, height)
                self.assertTrue(512 <= width <= 2048)
                self.assertLess(len(data), 2_000_000)

    def test_svg_source_is_self_contained(self):
        svg = read("assets/icon.svg")
        self.assertIn('viewBox="0 0 1024 1024"', svg)
        self.assertNotRegex(svg, r"<(text|image|script|style|use)\b|href=")
        self.assertIn(json.loads(read(".codex-plugin/plugin.json"))["interface"]["brandColor"].lower(), svg)


class RepositoryFileTests(unittest.TestCase):
    """플러그인 폴더가 저장소 루트라서 추적하는 파일 모두가 Anthropic 검사 대상이다."""

    def test_files(self):
        files = tracked()
        self.assertLessEqual(len(files), 512)
        self.assertEqual(len({f.casefold() for f in files}), len(files), "대소문자만 다른 이름이 있다")
        modes = {line.split()[0] for line in git("ls-files", "-s").decode("utf-8").splitlines()}
        self.assertLessEqual(modes, {"100644", "100755"}, "심볼릭 링크나 서브모듈이 있다")
        for rel in files:
            with self.subTest(file=rel):
                self.assertNotRegex(rel, r'[:<>"|?*\\]|[. ](/|$)')
                for part in PurePosixPath(rel).parts:
                    self.assertNotRegex(part, r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)")
                    self.assertNotIn(part, (".DS_Store", "Thumbs.db", "desktop.ini", "__MACOSX"))
                path = ROOT / rel
                if not path.exists() or path.suffix.lower() in IMAGES:
                    continue
                data = path.read_bytes()
                self.assertLess(len(data), 256 * 1024)
                self.assertNotIn(b"\0", data)
                data.decode("utf-8")
                # .gitattributes가 줄 끝을 바꾸지 않으므로 CRLF로 저장한 파일이 그대로 커밋된다.
                self.assertNotIn(b"\r\n", data, "줄 끝을 LF로 저장한다")

    def test_gitattributes_do_not_rewrite_contents(self):
        rules = [line.split()[1:] for line in read(".gitattributes").splitlines() if line.strip() and line[0] != "#"]
        self.assertEqual({a for rule in rules for a in rule}, {"-text", "binary"})
        # 규칙이 일부 확장자가 아니라 모든 파일에 적용되는지 Git에 묻는다(새로 생길 확장자도 본다).
        files = [*tracked(), "new-file", "docs/new.unknown"]
        fields = git("check-attr", "-z", "text", "--", *files).decode("utf-8").split("\0")[:-1]
        self.assertEqual(dict(zip(fields[::3], fields[2::3])), dict.fromkeys(files, "unset"))

    def test_readme_length_and_license(self):
        prose = re.sub(r"^```.*?^```$", "", read("README.md"), flags=re.MULTILINE | re.DOTALL)
        self.assertGreaterEqual(len(prose.split()), 40)
        self.assertTrue((ROOT / "LICENSE").is_file())


class OpenAIZipTests(unittest.TestCase):
    """개발 안내에 적은 명령으로 만든 ZIP을 검사한다(커밋 전에는 스테이징한 내용으로 만든다)."""

    def build(self) -> zipfile.ZipFile:
        line = next(x for x in read("docs/DEVELOPMENT.md").splitlines() if x.startswith("git archive "))
        args = shlex.split(line)
        self.assertEqual(args[2], "--format=zip")
        paths = args[args.index("HEAD") + 1:]
        tracked()
        return zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", git("write-tree").decode().strip(), *paths)))

    def test_contents(self):
        with self.build() as z:
            self.assertIsNone(z.testzip())
            names = [i.filename for i in z.infolist() if not i.is_dir()]
            self.assertLessEqual(len(names), 512)
            for info in z.infolist():
                with self.subTest(file=info.filename):
                    self.assertNotRegex(info.filename, r"\\|^/|(^|/)\.\.(/|$)|//")
                    self.assertLess(info.file_size, 5 * 1024 * 1024)
            allowed = {".codex-plugin/plugin.json", "assets/icon.png", "LICENSE"}
            self.assertEqual({n for n in names if not n.startswith("skills/narak-detector/")}, allowed)
            self.assertIn("skills/narak-detector/SKILL.md", names)
            self.assertFalse([n for n in names if "__pycache__" in n])
            manifest = json.loads(z.read(".codex-plugin/plugin.json"))
            for key in ("logo", "composerIcon"):
                self.assertIn(manifest["interface"][key].removeprefix("./"), names)


class SkillFrontmatterTests(unittest.TestCase):
    def test_openai_skill_limits(self):
        head = read("skills/narak-detector/SKILL.md").split("---\n")[1]
        name = re.search(r"^name: (.+)$", head, re.MULTILINE)[1]
        self.assertLessEqual(len(f"narak-detector:{name}"), 64)
        self.assertLessEqual(len(re.search(r"^description: (.+)$", head, re.MULTILINE)[1]), 1024)


class PrivacyNoticeTests(unittest.TestCase):
    def test_scripts_have_no_network_or_process_modules(self):
        # 개인정보 안내가 "네트워크 접속 코드가 없다"고 말한다. 허용한 표준 라이브러리 모듈만 쓰는지 본다.
        allowed = {"__future__", "argparse", "bisect", "copy", "dataclasses", "datetime", "encodings.idna", "hashlib",
                   "html", "ipaddress", "json", "os", "pathlib", "re", "string", "struct", "sys", "traceback", "typing",
                   "unicodedata", "urllib.parse", "zlib"}
        own = {p.stem for p in (SKILL_DIR / "scripts").glob("*.py")}
        for path in sorted((SKILL_DIR / "scripts").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            found |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            with self.subTest(script=path.name):
                self.assertLessEqual(found, allowed | own)
                self.assertFalse(calls & {"eval", "exec", "__import__"})

    def test_both_languages_say_the_same_things(self):
        english, korean = read("docs/PRIVACY.en.md"), read("docs/PRIVACY.md")
        self.assertEqual(re.search(r"Last updated: (\S+)\.", english)[1], re.search(r"마지막 수정: (\S+)\.", korean)[1])
        for pattern in (r"^## ", r"^- ", r"^\| ", r"`[^`\n]+`", r"\]\(https://[^)]+\)"):
            with self.subTest(pattern=pattern):
                self.assertEqual(len(re.findall(pattern, english, re.MULTILINE)),
                                 len(re.findall(pattern, korean, re.MULTILINE)))
        self.assertIn("not a legal guarantee", english)
        self.assertIn("법적 보증이 아니다", korean)

    @staticmethod
    def masking_problem(name: str, cell: str) -> str | None:
        """가림 칸의 설명이 실제 범위와 어긋나면 이유를 돌려준다. 문구는 고정하지 않고 파일마다 핵심 낱말만 본다."""
        parts = [p for p in re.split(r"[.,;]\s*", cell.lower()) if p]
        denied = [p for p in parts if re.search(r"\b(not|never|no|isn't|aren't)\b|않|없", p)]
        claimed = " ".join(p for p in parts if p not in denied)
        if name in ("image-text.md", "draft.json", "sources.json", "evidence.json"):
            if not any(re.search(r"mask|가리|가림", p) for p in denied):
                return "스크립트가 가리지 않는다는 말이 없다"
            return None
        if not re.search(r"recogni[sz]ed|알아본", claimed):
            return "알아본 것만 가린다는 말이 없다"
        if name == "extract.json":
            if not re.search(r"\btext\b|본문", claimed) or not re.search(r"\btitle\b|제목", claimed):
                return "본문과 제목이라는 범위가 없다"
            if re.search(r"platform|audience|path|플랫폼|독자|경로", claimed):
                return "가리지 않는 칸까지 가린다고 적었다"
        return None

    def test_masking_is_stated_for_each_file(self):
        files = {"extract.json", "image-text.md", "draft.json", "sources.json", "evidence.json", "report.json",
                 "report.md"}
        for rel in ("docs/PRIVACY.md", "docs/PRIVACY.en.md"):
            cells = {}
            for line in read(rel).splitlines():
                if line.startswith("| `"):
                    first, *_, last = [c.strip() for c in line.strip("|").split("|")]
                    cells |= dict.fromkeys(re.findall(r"`([^`]+)`", first), last)
            self.assertEqual(set(cells), files, rel)
            for name, cell in cells.items():
                with self.subTest(file=rel, name=name, cell=cell):
                    self.assertIsNone(self.masking_problem(name, cell))

    def test_masking_check_accepts_rewording_and_rejects_wrong_scope(self):
        good = (("image-text.md", "Not masked automatically"), ("image-text.md", "자동으로 가리지 않음"),
                ("extract.json", "Recognized items in the title and text. The platform and audience are not masked"),
                ("extract.json", "제목과 본문에서 알아본 것. 플랫폼과 독자는 가리지 않음"))
        bad = (("image-text.md", "Fully masked"), ("draft.json", "모두 가림"), ("report.md", "Everything is masked"),
               ("extract.json", "Only what is recognized in the text, title, platform and audience"),
               ("extract.json", "본문, 제목, 플랫폼, 독자에서 알아본 것만"), ("extract.json", "알아본 것만"))
        for cases, check in ((good, self.assertIsNone), (bad, self.assertIsNotNone)):
            for name, cell in cases:
                with self.subTest(name=name, cell=cell):
                    check(self.masking_problem(name, cell))

    def test_query_check_limits_and_who_keeps_data_are_stated(self):
        # 숫자는 스크립트의 값에서 가져온다. 뜻이 맞는지는 사람이 읽고 확인한다.
        phrases = {
            "docs/PRIVACY.md": ("스크립트가 알아보는 형식의", f"연속 {MAX_COPIED_CHARS}자 이상", f"{MAX_QUERY_CHARS}자를 넘는",
                                f"{MAX_COPIED_CHARS}자보다 짧은 원문 문장", "070 번호", "호칭 없는 이름",
                                "자동으로 지우는 기능은 없어 직접 지울 때까지 남는다", "각자의 조건에 따라 데이터를 보관한다",
                                "그대로 공유하지 않는다"),
            "docs/PRIVACY.en.md": ("in a format the script recognizes", f"{MAX_COPIED_CHARS} or more consecutive characters",
                                   f"longer than {MAX_QUERY_CHARS} characters",
                                   f"shorter than {MAX_COPIED_CHARS} characters", "a name without a Korean honorific",
                                   "070 number",
                                   "Nothing deletes the files automatically, so they stay until you delete them",
                                   "keep data under their own terms", "Do not share the working files"),
            "docs/LIMITS.md": (f"연속 {MAX_COPIED_CHARS}자(공백 제외)보다 짧은 원문 문장",),
            "skills/narak-detector/references/source-policy.md":
                (f"연속 {MAX_COPIED_CHARS}자(공백 제외)보다 짧은 원문 문장",),
        }
        for rel, texts in phrases.items():
            for text in texts:
                with self.subTest(file=rel, text=text):
                    self.assertIn(text, read(rel))

    def test_notice_is_linked(self):
        self.assertIn("(docs/PRIVACY.md)", read("README.md"))
        self.assertIn("(docs/PRIVACY.en.md)", read("README.en.md"))
        self.assertIn("(PRIVACY.md)", read("docs/LIMITS.md"))


class UsageExampleTests(unittest.TestCase):
    ROW = re.compile(r"^\| \d \| `[^`]+: ?\./|^\| \d \| `[^`]+ \./", re.MULTILINE)

    def test_examples_give_the_documented_results(self):
        text = read("docs/USAGE.en.md")
        rows = [line for line in text.splitlines() if self.ROW.match(line)]
        self.assertGreaterEqual(len(rows), 3, "Anthropic 정책은 작동하는 사용 예를 3개 이상 요구한다")
        for row in rows:
            asked = re.search(r"\./(\S+?)`", row)[1]
            source = re.search(r"\(\.\./(skills/\S+?)\)", row)[1]
            status, severity, count = re.search(r"`(\w+)`, `(\w+)`, (\d+) finding", row).groups()
            report = ROOT / re.search(r"\(\[report\]\(\.\./(\S+?)\)\)", row)[1]
            with self.subTest(example=asked), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(Path(source).name, asked)
                base = "examples/" + Path(source).stem
                content = [f"examples/{asked}"]
                if Path(source).suffix == ".png":
                    content = [f"{base}.text.md", "--image", f"examples/{asked}"]
                out, md = Path(tmp) / "report.json", Path(tmp) / "report.md"
                for args in (["scripts/calculate_status.py", f"{base}.draft.json", "--extract", f"{base}.extract.json",
                              "--content", *content, "-o", str(out)],
                             ["scripts/generate_report.py", str(out), "-o", str(md)]):
                    run = subprocess.run([sys.executable, *args], cwd=SKILL_DIR, capture_output=True)
                    self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
                result = json.loads(out.read_text(encoding="utf-8"))
                self.assertEqual((result["status"], result["max_severity"], len(result["findings"])),
                                 (status, severity, int(count)))
                self.assertEqual(md.read_bytes(), report.read_bytes())


if __name__ == "__main__":
    unittest.main()
