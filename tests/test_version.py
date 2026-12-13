"""스킬 버전 표기 검사(ADR 0005).

`VERSION`은 `MAJOR.MINOR.PATCH` 한 줄이고, `CHANGELOG.md`의 첫 번째 숫자 버전 제목과 같아야 한다.
#13에서 버전 원본을 매니페스트로 옮기면 이 검사의 대상도 바꾼다.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER_LINE = re.compile(r"\A(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\r?\n?\Z")
RELEASE_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\]", re.MULTILINE)


class VersionTests(unittest.TestCase):
    def version_text(self) -> str:
        return (ROOT / "VERSION").read_text(encoding="utf-8")

    def test_version_file_is_one_semver_line(self):
        text = self.version_text()
        self.assertRegex(text, SEMVER_LINE, f"VERSION은 MAJOR.MINOR.PATCH 한 줄이어야 한다: {text!r}")

    def test_latest_changelog_release_matches_version(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        match = RELEASE_HEADING.search(changelog)
        self.assertIsNotNone(match, "CHANGELOG.md에 '## [x.y.z]' 형식의 버전 제목이 없다")
        self.assertEqual(match.group(1), self.version_text().strip(),
                         "CHANGELOG.md의 첫 번째 숫자 버전 제목과 VERSION이 다르다")


if __name__ == "__main__":
    unittest.main()
