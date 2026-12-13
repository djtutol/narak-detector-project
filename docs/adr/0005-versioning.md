# ADR 0005: 스킬 버전과 보고서 스키마 버전

- 상태: 제안. 1절의 계획 일부(버전을 매니페스트로 옮기고 `VERSION`을 지우는 것)는 [ADR 0008](0008-skill-folder-and-plugin-manifests.md) 3절이 바꿨다.
- 날짜: 2026-12-13
- 관련: 이슈 #12, 이슈 #13(매니페스트)

## 배경

보고서 JSON에는 `schema_version`(0.1에서 0.6까지 올라감)이 있지만 스킬 자체의 버전은 어디에도 없었다. 릴리스마다 태그를 달고 바뀐 점을 `CHANGELOG.md`에 적으려면 스킬 버전을 둘 곳과 올리는 규칙이 필요하다. 이슈 #12는 플러그인 매니페스트를 예로 들었지만 매니페스트는 #13에서 만든다.

## 결정

### 1. 스킬 버전은 저장소 루트의 `VERSION` 파일 한 곳에 둔다

- 내용은 버전 한 줄(`0.1.0`)뿐이다. 현재 버전의 원본은 이 파일이다. `CHANGELOG.md`의 버전 제목은 릴리스 기록이고, 첫 번째 릴리스 제목(코드 블록 밖에서 처음 나오는 버전 제목. `## [x.y.z] - YYYY-MM-DD` 형식이어야 한다)이 이 파일과 같은지 `tests/test_version.py`가 확인한다.
- 고른 이유: 지금 있는 파일(`SKILL.md` frontmatter, README, 스키마)에 넣으면 스킬 본문이나 보고서 형식과 섞인다. 별도 파일 하나는 사람도 스크립트도 그대로 읽을 수 있고, #13에서 스킬 파일을 `skills/narak-detector/`로 옮겨도 루트에 남는다.
- #13에서 매니페스트(`.claude-plugin/plugin.json` 등)가 생기면 버전은 매니페스트의 `version`으로 옮기고 `VERSION` 파일은 지운다. 매니페스트가 여럿이면 하나를 원본으로 정하고 나머지가 같은지 테스트로 확인한다. 그때 `tests/test_version.py`의 검사 대상도 매니페스트로 바꾼다.

### 2. 스킬 버전은 SemVer(`MAJOR.MINOR.PATCH`), 스키마 버전은 따로 센다

- 스킬 버전과 `schema_version`은 서로 다른 번호다. 스킬 0.1.0의 보고서는 `schema_version` 0.6을 쓴다. 숫자를 맞추지 않는다.
- `schema_version`은 지금처럼 `MAJOR.MINOR` 두 자리이고, 보고서 형식이 바뀔 때만 올린다(AGENTS.md 규칙).
- 스킬 버전 올리는 규칙(1.0.0 전):
  - MINOR를 올린다:
    - `schema_version`이 바뀔 때.
    - 스크립트가 계산하는 상태·등급 판정 규칙이 바뀌어 같은 입력의 결과가 달라질 때.
    - `SKILL.md`나 `references/`의 지침을 바꿔 호스트의 판단, 검색, 근거 선택을 의도적으로 바꿀 때. 계산 규칙이 그대로여도 같은 입력의 초안과 결과가 달라질 수 있기 때문이다.
    - 그 밖의 기능을 더할 때.
  - PATCH를 올린다: 판정과 보고서 형식이 그대로인 버그 수정, 지침의 뜻을 유지하는 설명 정리, 그 밖의 문서 수정.
  - 한 릴리스가 여러 조건에 걸리면 더 큰 쪽을 따른다.
- 1.0.0 뒤의 기준(무엇을 공개 인터페이스로 보고 무엇이 호환을 깨는지)은 1.0.0으로 갈 때 정한다.
- `CHANGELOG.md`의 각 버전 항목에 그 버전이 내는 `schema_version`을 적는다. 둘의 대응은 CHANGELOG에서 찾는다.

### 3. 릴리스 절차

1. 사용자에게 보이는 변경은 병합할 때 `CHANGELOG.md`의 "Unreleased"에 적는다.
2. 릴리스 커밋에서 다음을 함께 한다.
   1. "Unreleased" 아래의 내용을 새 버전 항목 `## [x.y.z] - YYYY-MM-DD`로 옮기고, 그 버전이 내는 `schema_version`을 적는다.
   2. 새 버전 항목 위에 빈 `## [Unreleased]`를 다시 둔다.
   3. `VERSION`을 `x.y.z`로 고친다.
   4. `CHANGELOG.md` 아래쪽 링크 정의를 고친다. `[Unreleased]`는 `compare/vx.y.z...main`, 새 `[x.y.z]`는 직전 버전이 있으면 `compare/v(직전 버전)...vx.y.z`, 첫 태그면 `tree/vx.y.z`로 둔다.
   5. `python -m unittest discover -s tests`를 돌린다. `tests/test_version.py`가 `VERSION` 형식, 첫 번째 릴리스 제목의 형식과 날짜, 둘의 일치를 확인한다.
3. 그 커밋이 main에 병합되면 병합 커밋에 `vx.y.z` 태그를 단다.

## 결과

- 첫 버전은 0.1.0이다. 2026-12-11 main(`c36d696`, PR #5 병합)까지의 내용이며 `schema_version` 0.6을 쓴다. 공개 전 첫 버전이라 1.0.0이 아니라 0.x로 시작한다.
- `tests/test_version.py`가 `VERSION`의 형식과 `CHANGELOG.md`의 첫 번째 릴리스 제목과의 일치를 확인한다.
- 오너 결정에 따라 0.1.0 태그 `v0.1.0`은 `c36d696`에 달았다. 그 커밋에는 `VERSION`과 `CHANGELOG.md`가 없다. 0.1.0은 소급해 매긴 버전이고, 다음 릴리스부터 3절의 절차를 따른다.
