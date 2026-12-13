"""스킬 버전 표기 검사(ADR 0005).

`VERSION`은 `MAJOR.MINOR.PATCH` 한 줄이고, `CHANGELOG.md`의 첫 번째 릴리스 제목과 같아야 한다.
릴리스 제목은 `## [x.y.z] - YYYY-MM-DD` 형식이다. 코드 블록 안의 예시는 제목으로 보지 않는다.
버전의 원본은 계속 `VERSION`이고, 플러그인 매니페스트의 `version`은 그와 같아야 한다(ADR 0008).
"""

from __future__ import annotations

import json
import re
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 숫자는 ASCII만 받는다(\d는 전각 숫자도 받는다).
SEMVER_LINE = re.compile(r"\A(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\r?\n?\Z")
# 릴리스 제목 후보: 제목처럼 보이는 줄(앞 공백, #의 수, 괄호 앞 공백을 가리지 않음) 중 Unreleased가 아닌 것.
HEADING_CANDIDATE = re.compile(r"^[ \t]*#+[ \t]*\[(?![ \t]*Unreleased[ \t]*\])", re.IGNORECASE)
RELEASE_HEADING = re.compile(
    r"## \[((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))\] - ([0-9]{4}-[0-9]{2}-[0-9]{2})"
)
FENCE = re.compile(r"^[ \t]*(```|~~~)")


def outside_code_blocks(text: str) -> list[str]:
    """펜스 코드 블록(``` 또는 ~~~) 밖의 줄."""
    lines, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
        elif fence is not None and m and m.group(1) == fence:
            fence = None
        elif fence is None:
            lines.append(line)
    return lines


def latest_release(changelog: str) -> tuple[str, date]:
    """첫 릴리스 제목의 (버전, 날짜). 첫 후보가 형식에 맞지 않으면 그 다음으로 넘어가지 않고 ValueError."""
    for line in outside_code_blocks(changelog):
        if not HEADING_CANDIDATE.match(line):
            continue
        m = RELEASE_HEADING.fullmatch(line)
        if not m:
            raise ValueError(f"첫 릴리스 제목이 '## [x.y.z] - YYYY-MM-DD' 형식이 아니다: {line!r}")
        try:
            day = date.fromisoformat(m.group(2))
        except ValueError:
            raise ValueError(f"릴리스 제목의 날짜가 없는 날이다: {line!r}") from None
        return m.group(1), day
    raise ValueError("CHANGELOG.md에 '## [x.y.z] - YYYY-MM-DD' 형식의 릴리스 제목이 없다")


class VersionTests(unittest.TestCase):
    def version_text(self) -> str:
        return (ROOT / "VERSION").read_text(encoding="utf-8")

    def test_version_file_is_one_semver_line(self):
        text = self.version_text()
        self.assertRegex(text, SEMVER_LINE, f"VERSION은 MAJOR.MINOR.PATCH 한 줄이어야 한다: {text!r}")

    def test_latest_changelog_release_matches_version(self):
        version, _ = latest_release((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertEqual(version, self.version_text().strip(),
                         "CHANGELOG.md의 첫 번째 릴리스 제목과 VERSION이 다르다")


class ManifestVersionTests(unittest.TestCase):
    """플러그인 매니페스트의 버전과 이름이 저장소의 버전 원본(`VERSION`)·서로와 어긋나지 않는다(ADR 0008)."""

    # version을 가진 매니페스트. 마켓플레이스 항목에는 version을 두지 않는다(아래 검사).
    PLUGIN_MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json")
    MARKETPLACES = (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
    NAME = "narak-detector"

    def load(self, rel: str) -> dict:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))

    def test_plugin_manifest_versions_match_version_file(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        for rel in self.PLUGIN_MANIFESTS:
            with self.subTest(manifest=rel):
                self.assertEqual(self.load(rel).get("version"), version,
                                 f"{rel}의 version이 VERSION({version})과 다르다. 릴리스 때 함께 고친다")

    def test_plugin_names(self):
        for rel in self.PLUGIN_MANIFESTS:
            with self.subTest(manifest=rel):
                self.assertEqual(self.load(rel)["name"], self.NAME)

    def test_marketplace_entries_point_to_repo_root_without_version(self):
        # 버전을 플러그인 매니페스트 한 곳에만 두어, 마켓플레이스 항목과 어긋날 자리를 만들지 않는다.
        for rel in self.MARKETPLACES:
            with self.subTest(marketplace=rel):
                plugins = self.load(rel)["plugins"]
                self.assertEqual([p["name"] for p in plugins], [self.NAME])
                self.assertNotIn("version", plugins[0])
                source = plugins[0]["source"]
                path = source["path"] if isinstance(source, dict) else source
                self.assertEqual(path, "./")

    def test_codex_skills_path_holds_the_skill(self):
        skills = self.load(".codex-plugin/plugin.json")["skills"]
        self.assertTrue((ROOT / skills / self.NAME / "SKILL.md").is_file(), skills)


class ReleaseHeadingCheckTests(unittest.TestCase):
    """이슈 #27: 검사가 놓치던 반례에서 실패해야 한다."""

    BASE = "## [Unreleased]\n\n- 변경\n\n{extra}## [0.1.0] - 2026-12-11\n\n- 첫 버전\n"

    def test_valid_changelog(self):
        self.assertEqual(latest_release(self.BASE.format(extra="")), ("0.1.0", date(2026, 12, 11)))

    def test_rejects_malformed_first_heading_instead_of_skipping(self):
        for heading in (
            "##  [0.2.0] - 2026-12-14",  # 공백 두 칸
            " ## [0.2.0] - 2026-12-14",  # 앞 공백
            "### [0.2.0] - 2026-12-14",  # 제목 수준
            "##[0.2.0] - 2026-12-14",
            "## [0.2.0]",  # 날짜 없음
            "## [0.2.0] - 2026-13-01",  # 없는 날
            "## [0.2.0] - 2026/12/14",
            "## [0.1２.0] - 2026-12-14",  # 전각 숫자
            "## [0.2.0] - ２026-12-14",
            "## [v0.2.0] - 2026-12-14",
        ):
            with self.subTest(heading=heading), self.assertRaises(ValueError):
                latest_release(self.BASE.format(extra=heading + "\n\n"))

    def test_ignores_examples_in_code_blocks(self):
        for fence in ("```", "~~~"):
            with self.subTest(fence=fence):
                example = f"{fence}md\n## [9.9.9] - 2026-01-01\n{fence}\n\n"
                self.assertEqual(latest_release(self.BASE.format(extra=example))[0], "0.1.0")

    def test_version_line_rejects_fullwidth_digits(self):
        self.assertNotRegex("0.1２.0\n", SEMVER_LINE)
        self.assertRegex("0.12.0\n", SEMVER_LINE)


if __name__ == "__main__":
    unittest.main()
