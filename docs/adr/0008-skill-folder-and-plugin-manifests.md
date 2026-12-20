# ADR 0008: 스킬 폴더 `skills/narak-detector/`와 플러그인 매니페스트

- 상태: 제안. 2절의 매니페스트 필드 중 디렉터리 제출에 필요한 것은 [ADR 0016](0016-directory-listing.md)이 더했다.
- 날짜: 2026-12-13
- 관련: 이슈 #3, ADR 0005(버전), 명세 8장(저장소 구조)

## 배경

저장소 루트가 곧 스킬 폴더였다. README대로 `git clone … ~/.claude/skills/narak-detector`로 설치하면 스킬 실행에 필요 없는 `docs/`, `tests/`, CI 설정까지 스킬 폴더에 들어갔다(main `ce3fbf5` 기준 추적 파일 47개, 482,639바이트 중 실행에 필요한 것은 20개, 197,040바이트). 플러그인 매니페스트가 없어 Claude Code나 Codex의 플러그인 명령으로 설치할 수도 없었다.

## 결정

### 1. 스킬 실행에 필요한 파일만 `skills/narak-detector/`에 둔다

- 옮긴 것(20개): `SKILL.md`, `references/`, `scripts/`, `schemas/`, `templates/`, `examples/`. `examples/`는 `SKILL.md`가 4단계에서 완성 예로 가리키므로 함께 옮겼다.
- 스크립트가 실행 중에 읽는 파일은 `scripts/`의 부모 폴더를 기준으로 한 `schemas/report.schema.json`과 `templates/report.md`뿐이다(`narak_lib.ROOT`). 둘 다 스킬 폴더 안에 함께 옮겨지므로 스크립트와 `SKILL.md`의 내용은 바꾸지 않았다. `VERSION` 등 저장소 루트의 파일은 읽지 않는다.
- 루트에 남긴 것: `README.md`, `AGENTS.md`, `CHANGELOG.md`, `LICENSE`, `VERSION`, `docs/`, `tests/`, `.github/`, `.gitattributes`, `.gitignore`, 그리고 아래 매니페스트.
- `tests/test_skill_folder.py`가 스킬 폴더 바로 아래에 허용한 이름(`SKILL.md`, `references/`의 `.md`, `scripts/`의 `.py`, `schemas/`의 `.json`, `templates/`의 `.md`, `examples/`의 `.md`·`.json`)만 있는지, 하위 폴더가 없는지 검사한다(실행하면 생기는 `__pycache__`는 뺀다). 실행에 꼭 필요한 새 종류의 파일이 생기면 허용 목록을 고치고 이 ADR이나 새 ADR에 이유를 적는다. 같은 파일이 스킬 폴더만 저장소 밖에 복사해도 스크립트가 보고서까지 만드는지 확인한다.

### 2. 플러그인 매니페스트 네 개

플러그인 이름과 마켓플레이스 이름은 둘 다 `narak-detector`이고, 플러그인 소스는 저장소 루트(`./`)다. 필드는 2026-12-13에 아래 공식 문서에서 확인한 것만 넣었다.

스킬 폴더만 설치되는 것은 1절의 폴더 복사 방식뿐이다. 플러그인 소스가 저장소 루트이므로 플러그인 설치는 저장소 폴더의 파일을 호스트의 플러그인 캐시에 복사한다. 검증(옛 PR 40 1회차)에서 깨끗한 clone을 등록했을 때 Claude Code 2.1.346의 캐시는 추적 파일 53개(`.git` 없음)를, codex-cli 0.177.3의 캐시는 같은 53개와 clone의 `.git`을 가졌다. 두 캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다. 캐시에 개발 파일이 들어가는 것을 막으려면 플러그인 소스를 저장소 루트가 아닌 별도 폴더로 나눠야 하는데, 이 결정에서는 하지 않았다.

| 파일 | 넣은 필드 | 근거 문서 |
|---|---|---|
| `.claude-plugin/plugin.json` | `name`, `version`, `description`, `author.name`, `repository`, `license` | <https://code.claude.com/docs/en/plugins-reference>, <https://code.claude.com/docs/en/plugins/loading> |
| `.claude-plugin/marketplace.json` | `name`, `owner.name`, `description`, `plugins[].name`·`source`(`"./"`)·`description` | <https://code.claude.com/docs/en/plugin-marketplaces>, <https://code.claude.com/docs/en/plugins/marketplace-reference> |
| `.codex-plugin/plugin.json` | `name`, `version`, `description`, `author.name`, `repository`, `license`, `skills`(`"./skills/"`), `interface.displayName`·`shortDescription`·`developerName`·`category` | <https://developers.openai.com/plugins/build/plugins>, <https://developers.openai.com/plugins/deploy/submission> |
| `.agents/plugins/marketplace.json` | `name`, `interface.displayName`, `plugins[].name`·`source`(`{"source": "local", "path": "./"}`)·`policy.installation`(`AVAILABLE`)·`policy.authentication`(`ON_INSTALL`)·`category` | <https://developers.openai.com/plugins/build/plugins> |

- Claude Code는 플러그인 루트의 `skills/<이름>/SKILL.md`를 기본으로 찾는다. `skills` 필드는 기본 탐색에 더하는 것이라 넣지 않았다.
- Codex 문서는 `.codex-plugin/plugin.json`을 호환 위치로, 루트의 `plugin.json`(Agent Plugins 형식)을 새 형식으로 적는다. 이슈 #3이 정한 `.codex-plugin`을 따랐다. Codex 매니페스트는 로컬 설치(`codex plugin marketplace add <폴더>`, `codex plugin add`)에서 확인한 범위다. [제출 문서](https://developers.openai.com/plugins/deploy/submission)의 Listing metadata가 요구하는 `interface.composerIcon`·`interface.logo`(아이콘 파일), `interface.longDescription`, `interface.capabilities`는 넣지 않았다. 디렉터리에 제출하려면 이 네 필드를 함께 준비해야 한다. `claude plugin validate`는 아이콘이 없다는 디렉터리 경고만 내고 통과한다.

### 3. 버전의 원본은 계속 `VERSION`이다

ADR 0005 1절은 "#3에서 매니페스트가 생기면 버전을 매니페스트의 `version`으로 옮기고 `VERSION` 파일은 지운다"고 했다. 이 ADR은 그렇게 하지 않는다.

- 버전을 가진 매니페스트가 둘(Claude Code, Codex)이다. 하나를 원본으로 정하면 다른 호스트의 매니페스트가 그 파일을 따르게 되는데, 두 파일은 서로 다른 호스트의 형식이라 어느 쪽이 원본이어야 할 이유가 없다. 어느 매니페스트에도 속하지 않는 `VERSION`을 원본으로 두면 ADR 0005의 릴리스 절차와 `tests/test_version.py`의 검사(`VERSION` ↔ `CHANGELOG.md`)를 그대로 쓸 수 있다.
- 두 `plugin.json`의 `version`은 `VERSION`과 같아야 하고, 다르면 `tests/test_version.py`가 실패한다. 마켓플레이스 항목에는 `version`을 두지 않는다(Claude Code 문서: 둘 다 있으면 `plugin.json`이 이기고 검증 명령이 경고한다).
- 그래서 ADR 0005 3절의 릴리스 절차에서 `VERSION`을 고칠 때(2.3) 두 `plugin.json`의 `version`도 함께 고친다. 빠뜨리면 테스트가 막는다.
- 이 변경에서는 `VERSION`(0.1.0)을 올리지 않았다.
- Claude Code 문서([plugins/loading](https://code.claude.com/docs/en/plugins/loading))에 따르면 플러그인을 캐시 사본으로 설치하는 방식(GitHub 등 원격 소스)에서는 매니페스트에 `version`이 있으면 사용자는 그 값이 바뀔 때까지 캐시된 사본에 머문다. 이 방식의 사용자는 릴리스(`VERSION`을 올리는 커밋)가 main에 들어간 뒤에만 업데이트를 받고, 처음 설치한 시점의 main 내용이 `0.1.0`이라는 이름으로 캐시되므로 태그 `v0.1.0`의 내용과 다를 수 있다.
- README가 안내하는 로컬 폴더 마켓플레이스 설치는 예외다. 같은 문서에 따르면 로컬 경로로 추가한 마켓플레이스의 상대 경로 플러그인은 원본 폴더에서 바로 읽고, 원본을 고치면 다음 세션이나 `/reload-plugins`에서 반영되며 `version`을 올릴 필요가 없다. Claude Code 2.1.346에서 clone에만 스킬 하나를 더하고 `claude plugin details`를 다시 실행해 반영되는 것을 확인했다. Codex는 설치할 때 저장소 폴더를 `plugins/cache/narak-detector/narak-detector/0.1.0/`에 복사한다. 원본이 바뀌었을 때 Codex가 이 사본을 언제 다시 만드는지는 확인하지 않았다.

### 4. 지난 기록의 경로

이미 나간 `CHANGELOG.md` 항목, ADR 0001~0007, `docs/eval/`의 실행 기록은 고쳐 쓰지 않는다. 그 안의 경로는 다음처럼 읽는다.

| 지난 기록의 경로 | 지금 경로 |
|---|---|
| `SKILL.md` | `skills/narak-detector/SKILL.md` |
| `references/…` | `skills/narak-detector/references/…` |
| `scripts/…` | `skills/narak-detector/scripts/…` |
| `schemas/report.schema.json` | `skills/narak-detector/schemas/report.schema.json` |
| `templates/report.md` | `skills/narak-detector/templates/report.md` |
| `examples/…` | `skills/narak-detector/examples/…` |
| `README.md`, `AGENTS.md`, `CHANGELOG.md`, `LICENSE`, `VERSION`, `docs/…`, `tests/…`, `.github/…` | 그대로(저장소 루트) |

`docs/eval/e2e-2026-12-09.md`처럼 저장소 루트를 스킬 폴더로 설치하던 때의 설치 위치와 명령은 그때의 기록이다.

## 결과

- 스킬 폴더만 복사하거나 플러그인으로 설치해도 스크립트가 같은 출력을 낸다. 옮기기 전후, 스킬 폴더만 저장소 밖에 복사한 것, 두 호스트의 플러그인 캐시에 설치된 것에서 같은 입력으로 다섯 단계 스크립트(오류 경로 3개 포함 10개 명령)를 돌려 출력 파일·표준 출력·표준 오류·종료 코드가 바이트 단위로 같았다. 다른 것은 실행 시각인 `analyzed_at`뿐이다. 보고서에 들어가는 경로는 사용자가 넘긴 입력 파일 경로(`input.path`)뿐이고 스킬 폴더의 위치는 들어가지 않는다.
- 플러그인으로 설치하면 스킬 이름이 플러그인 이름을 앞에 붙인 `narak-detector:narak-detector`로 보인다(Claude Code 2.1.346의 `claude plugin validate`·`details`, codex-cli 0.177.3의 `codex debug prompt-input`에서 확인).
- 저장소 루트를 스킬 폴더로 clone해 둔 기존 설치는 `git pull` 뒤 루트에 `SKILL.md`가 없다. 격리한 설정 폴더에서 확인한 결과, Claude Code 2.1.346은 개인 스킬 폴더(`~/.claude/skills/narak-detector`)의 clone을 루트의 `.claude-plugin/plugin.json` 때문에 스킬 폴더 플러그인(`narak-detector@skills-dir`)으로 불러 스킬 하나를 찾았고, codex-cli 0.177.3은 프로젝트의 `.agents/skills/narak-detector` clone에서 `skills/narak-detector/SKILL.md`를 `narak-detector:narak-detector`로 찾았다. 두 경우 모두 스킬 이름이 바뀐다. 프로젝트 스킬 폴더(`.claude/skills/narak-detector`)의 clone은 Claude Code가 작업 폴더를 신뢰하기 전에는 건너뛰어 확인하지 못했다. 이 버전보다 오래된 호스트에서의 동작도 확인하지 않았다. 옛 `scripts/` 폴더에 무시된 `__pycache__`가 있었다면 그 폴더는 pull 뒤에도 남는다(동작에는 영향이 없다). README에 옮겨 가는 방법을 적었다.
- ADR 0005의 규칙으로는 플러그인 설치라는 기능을 더한 변경이므로 다음 릴리스는 MINOR 이상이다.
