# AGENTS.md

이 저장소는 `narak-detector` Agent Skill이다. 스킬 폴더는 `skills/narak-detector/`이고, 테스트·문서·CI·플러그인 매니페스트는 그 밖(저장소 루트)에 둔다(ADR 0008). 아래에서 `SKILL.md`, `references/`, `scripts/`, `schemas/`, `templates/`, `examples/`는 스킬 폴더 안의 경로다. 요구사항의 원본은 `docs/PROJECT.md`이고, 명세에 없는 결정은 `docs/adr/`에 ADR로 남긴다.

## 작업 규칙

- Python 표준 라이브러리만 쓴다. 의존성을 더하려면 ADR에 이유를 적는다(테스트용 `jsonschema`는 CI에서만 쓴다).
- 등급·상태 규칙을 바꾸면 `scripts/narak_lib.py`, `scripts/calculate_status.py`, `references/scoring-rubric.md`, `references/risk-taxonomy.md`, `tests/test_status.py`를 함께 고친다.
- 보고서 형식을 바꾸면 `schemas/report.schema.json`의 `schema_version`을 올리고, `examples/*.report.*`를 스킬 폴더에서 다시 생성한다:
  `cd skills/narak-detector && python scripts/calculate_status.py examples/spend-10m.draft.json --extract examples/spend-10m.extract.json --content examples/spend-10m.md -o examples/spend-10m.report.json && python scripts/generate_report.py examples/spend-10m.report.json -o examples/spend-10m.report.md`
  미디어 형식의 합성 예시도 같은 방법으로 다시 만든다: `python scripts/calculate_status.py examples/media-format.draft.json --extract examples/media-format.extract.json --content examples/media-format.transcript.md -o examples/media-format.report.json && python scripts/generate_report.py examples/media-format.report.json -o examples/media-format.report.md`
  자막 파일의 합성 예시(`subtitle`은 `.srt`, `subtitle-live`는 `.vtt`)도 같다: `python scripts/calculate_status.py examples/subtitle.draft.json --extract examples/subtitle.extract.json --content examples/subtitle.srt -o examples/subtitle.report.json && python scripts/generate_report.py examples/subtitle.report.json -o examples/subtitle.report.md`
  이미지의 합성 예시(`image-card`와 `image-qr`은 `.png`, `image-photo`는 `.jpg`)는 계산 단계에 이미지를 `--image`로 함께 넘긴다: `python scripts/calculate_status.py examples/image-card.draft.json --extract examples/image-card.extract.json --content examples/image-card.text.md --image examples/image-card.png -o examples/image-card.report.json && python scripts/generate_report.py examples/image-card.report.json -o examples/image-card.report.md` (`image-qr`은 `image-qr.text.md`와 `image-qr.png`로, `image-photo`는 `image-photo.text.md`와 `image-photo.jpg`로 같게 한다). 예시 이미지는 저장소 루트에서 `python tools/make_image_examples.py skills/narak-detector/examples`로 같은 바이트로 다시 만든다(`tests/test_image.py`가 비교한다).
  영상 속 QR 코드의 합성 예시(`video-qr`)는 계산 단계에 모음 사진 폴더를 `--video-sheets`로 넘긴다: `python scripts/calculate_status.py examples/video-qr.draft.json --extract examples/video-qr.extract.json --content examples/video-qr.text.md --video-sheets examples/video-qr-sheets -o examples/video-qr.report.json && python scripts/generate_report.py examples/video-qr.report.json -o examples/video-qr.report.md`. 모음 사진은 ffmpeg가 필요한 `tools/make_video_example.py`로 만든다(`docs/DEVELOPMENT.md`). 저장소에는 영상을 넣지 않는다.
- `README.md`는 첫 화면이다(4,000자 이하, 쉬운 말). 자세한 설명, 전체 사례, 확인 기록은 `docs/`의 `CASES.md`, `INSTALL.md`, `USAGE.md`, `LIMITS.md`, `DEVELOPMENT.md`에 쓴다(ADR 0015). 지원 범위, 설치 명령, 대표 사례를 바꾸면 `README.md`, `README.en.md`, `docs/`를 함께 고친다. `spend-10m` 예시 보고서의 F001 문구나 등급이 바뀌면 README 발췌와 그림 `docs/images/readme-example-*.svg`(밝은 화면용, 어두운 화면용)의 글자도 고친다(`tests/test_readme.py`가 비교한다).
- 데이터 흐름이나 남는 파일이 바뀌면 `docs/PRIVACY.md`, `docs/PRIVACY.en.md`, `docs/LIMITS.md`를 함께 고친다. 지원 범위가 바뀌면 두 `plugin.json`의 소개 글(영어, `ko-KR` 번역)과 `docs/USAGE.en.md`도 고친다. 공식 디렉터리의 한도와 제출 준비는 `docs/adr/0016-directory-listing.md`에 있고 `tests/test_directory_listing.py`가 검사한다.
- 텍스트 파일은 LF로 저장한다. `.gitattributes`가 줄 끝을 바꾸지 않는다(ADR 0016).
- 사용자에게 보이는 변경은 `CHANGELOG.md`의 "Unreleased"에 적는다. 스킬 버전(`VERSION`)과 `schema_version`의 관계, 버전을 올리는 규칙은 `docs/adr/0005-versioning.md`에 있다. 플러그인 매니페스트(`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`)의 `version`은 `VERSION`과 같아야 한다(`tests/test_version.py`, ADR 0008).
- 평가 사례(`tests/*_cases.jsonl`)는 실제 인물·사건을 쓰지 않는 가상 사례(`source: fictional`)이거나, 출처·시점·사용 권한을 기록한 검증 사례(`source: verified`)여야 한다. 모든 사례는 `publish_at`과 그 이전 시점의 `context_snapshot`을 가진다(미래 정보 누출 방지). 정치 관련 사례는 진영만 바꾼 쌍(`symmetric_with`)으로 넣는다.
- `SKILL.md`의 한 줄(문단)은 400자 이하다(`tests/test_pipeline.py`의 `SkillFileTests`, 근거는 그 테스트의 주석). 넘으면 지침 단위로 문단을 나눈다.
- 스킬 폴더에는 스킬 실행에 필요한 파일만 둔다. 허용 목록은 `tests/test_skill_folder.py`에 있다. 개발 문서와 테스트는 루트에 둔다.
- 커밋 전에 `python -m unittest discover -s tests`가 통과해야 한다.
