"""스킬 폴더(skills/narak-detector/)에는 스킬 실행에 필요한 파일만 둔다(이슈 #13, ADR 0008).

스킬 폴더는 호스트가 통째로 읽거나 복사하는 단위다. 개발 문서(docs/, CHANGELOG, ADR)나 테스트가
섞이면 설치본이 커지고 에이전트가 읽을 필요 없는 파일이 들어간다. 허용한 폴더와 확장자만 있는지
검사한다. 새 종류의 파일이 실행에 꼭 필요하면 ALLOWED에 더하고 ADR에 이유를 적는다.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "narak-detector"

# 스킬 폴더 바로 아래의 이름 -> 그 안에 둘 수 있는 확장자(None이면 파일 하나).
ALLOWED: dict[str, set[str] | None] = {
    "SKILL.md": None,
    "references": {".md"},
    "scripts": {".py"},
    "schemas": {".json"},
    "templates": {".md"},
    "examples": {".md", ".json", ".srt", ".vtt", ".png", ".jpg"},  # 자막 예시 입력(#45, ADR 0011), 이미지 예시 입력(#46, ADR 0013)
}
# 한 단계 더 들어가는 폴더의 예외: 폴더 -> 둘 수 있는 확장자. 영상 속 QR 코드 확인의 예시 입력은 사용자가 넘기는 것과 같은
# 모음 사진 폴더(모음 사진, times.txt, duration.txt)라 폴더째로 둔다(ADR 0018).
ALLOWED_SUBDIRS: dict[str, set[str]] = {"examples/video-qr-sheets": {".jpg", ".txt"}}
# 실행하면 생기는 파이썬 캐시(.gitignore에 있다)는 검사하지 않는다.
IGNORED_DIRS = {"__pycache__"}


def disallowed(skill_dir: Path) -> list[str]:
    """허용 목록 밖의 경로(스킬 폴더 기준, / 구분)."""
    bad = []
    for entry in skill_dir.iterdir():
        rule = ALLOWED.get(entry.name, "missing")
        if rule == "missing" or (rule is None) != entry.is_file():
            bad.append(entry.name + ("/" if entry.is_dir() else ""))
            continue
        if rule is None:
            continue
        for p in entry.rglob("*"):
            rel = p.relative_to(skill_dir)
            if IGNORED_DIRS & set(rel.parts):
                continue
            # 하위 폴더 없이 한 단계, 허용한 확장자만(ALLOWED_SUBDIRS의 폴더는 그 안의 파일 한 단계까지).
            sub = ALLOWED_SUBDIRS.get("/".join(rel.parts[:2]))
            if sub is not None and (p.is_dir() and len(rel.parts) == 2 or len(rel.parts) == 3 and p.is_file()
                                    and p.suffix in sub):
                continue
            if p.is_dir() or len(rel.parts) != 2 or p.suffix not in rule:
                bad.append(rel.as_posix() + ("/" if p.is_dir() else ""))
    return sorted(bad)


class SkillFolderTests(unittest.TestCase):
    def test_only_runtime_files(self):
        self.assertEqual(disallowed(SKILL_DIR), [],
                         "스킬 폴더에 허용 목록 밖의 파일이 있다. 개발 문서·테스트는 저장소 루트에 둔다")

    def test_every_allowed_entry_exists(self):
        for name, rule in ALLOWED.items():
            with self.subTest(name=name):
                path = SKILL_DIR / name
                self.assertTrue(path.is_file() if rule is None else path.is_dir(), name)

    def test_check_catches_dev_files(self):
        # 검사 자체가 개발 문서·테스트·하위 폴더를 잡는지 확인한다.
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "SKILL.md").write_text("x", encoding="utf-8")
            for name in ("references", "scripts", "schemas", "templates", "examples"):
                (d / name).mkdir()
            (d / "scripts" / "__pycache__").mkdir()
            (d / "scripts" / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"")
            self.assertEqual(disallowed(d), [])
            (d / "README.md").write_text("x", encoding="utf-8")
            (d / "docs").mkdir()
            (d / "references" / "notes.txt").write_text("x", encoding="utf-8")
            (d / "scripts" / "tests").mkdir()
            (d / "scripts" / "tests" / "test_x.py").write_text("x", encoding="utf-8")
            self.assertEqual(disallowed(d), ["README.md", "docs/", "references/notes.txt",
                                             "scripts/tests/", "scripts/tests/test_x.py"])
            # 예외 폴더는 그 이름과 확장자, 한 단계만 받는다.
            for rel in ("examples/video-qr-sheets/qrsheet_001.jpg", "examples/video-qr-sheets/times.txt",
                        "examples/other/times.txt", "examples/video-qr-sheets/a.mp4",
                        "examples/video-qr-sheets/deep/times.txt"):
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_text("x", encoding="utf-8")
            self.assertEqual([x for x in disallowed(d) if x.startswith("examples/")],
                             ["examples/other/", "examples/other/times.txt", "examples/video-qr-sheets/a.mp4",
                              "examples/video-qr-sheets/deep/", "examples/video-qr-sheets/deep/times.txt"])

    def test_scripts_do_not_read_outside_skill_folder(self):
        # 스킬 폴더만 복사해도 돈다: 저장소 밖 임시 폴더에 복사한 스크립트로 보고서를 만든다.
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "narak-detector"
            shutil.copytree(SKILL_DIR, copy, ignore=shutil.ignore_patterns(*IGNORED_DIRS))
            ex = copy / "examples"
            out = Path(tmp) / "out"
            cmds = [
                ["scripts/extract_content.py", str(ex / "spend-10m.md"), "--publish-at", "2026-12-10T19:00:00+09:00",
                 "-o", str(out / "extract.json"), "--draft-out", str(out / "draft.json")],
                ["scripts/search_support.py", "windows", "--draft", str(out / "draft.json")],
                ["scripts/calculate_status.py", str(ex / "spend-10m.draft.json"), "--extract", str(out / "extract.json"),
                 "--content", str(ex / "spend-10m.md"), "-o", str(out / "report.json")],
                ["scripts/generate_report.py", str(out / "report.json"), "-o", str(out / "report.md")],
            ]
            for cmd in cmds:
                res = subprocess.run([sys.executable, str(copy / cmd[0]), *cmd[1:]], cwd=tmp, capture_output=True)
                self.assertEqual(res.returncode, 0, (cmd[0], res.stderr.decode("utf-8", "replace")))
            self.assertTrue((out / "report.md").is_file())


if __name__ == "__main__":
    unittest.main()
