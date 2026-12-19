# 설치

[README로 돌아가기](../README.md)

| 방법 | 이런 때 쓴다 |
|---|---|
| [GitHub에서 바로 플러그인 설치](#github에서-바로-플러그인-설치) | 처음 설치할 때. 명령 두 줄이면 된다 |
| [스킬 폴더 복사](#빠른-설치-스킬-폴더-복사) | 플러그인을 쓰지 않거나, 프로젝트 폴더에만 두고 싶을 때 |
| [받아 둔 저장소를 플러그인으로 설치](#claude-code-플러그인) | 저장소를 고쳐 가며 쓸 때 |

어느 방법이든 Python 3.10 이상이 필요하고, 외부 패키지는 없다.

## GitHub에서 바로 플러그인 설치

저장소를 따로 받지 않아도 된다. 쓰는 도구의 두 줄만 실행한 뒤 그 도구를 새로 시작한다. 스킬 이름은 `narak-detector:narak-detector`로 보인다.

### Claude Code (GitHub)

```sh
claude plugin marketplace add djtutol/narak-detector-project
claude plugin install narak-detector@narak-detector
```

새 버전은 아래 두 줄로 받는다.

```sh
claude plugin marketplace update narak-detector
claude plugin update narak-detector@narak-detector
```

### Codex (GitHub)

```sh
codex plugin marketplace add djtutol/narak-detector-project
codex plugin add narak-detector@narak-detector
```

### 확인한 것과 확인하지 않은 것

2026-12-19에 Windows의 Git Bash에서, 빈 임시 설정 폴더(`CLAUDE_CONFIG_DIR`, `CODEX_HOME`)로 위 설치 명령을 그대로 실행했다. 커밋은 `b7d0839`(버전 0.2.0)이다.

- Claude Code 2.1.351: 두 명령이 종료 코드 0으로 끝났다. SSH 키가 없으면 HTTPS로 받는다. `claude plugin details`의 스킬 목록에 `narak-detector`가 있다. 새 버전을 받는 두 줄도 종료 코드 0으로 끝났고, 이미 최신(0.2.0)이라고 나왔다.
- codex-cli 0.178.0: 두 명령이 종료 코드 0으로 끝났다. `codex plugin list`에 `installed, enabled`로 나오고, 모델에 넘기는 스킬 목록(`codex debug prompt-input`, 모델은 부르지 않음)에 `narak-detector:narak-detector`가 있다.
- 두 설치본에서 스크립트 다섯 단계를 돌려 예시 보고서와 같은 Markdown을 얻었다.
- 확인하지 않은 것: 에이전트가 이렇게 설치한 스킬을 골라 끝까지 실행하는 것, 슬래시 호출, 버전이 오른 뒤의 갱신, macOS·Linux에서의 설치.

## 빠른 설치: 스킬 폴더 복사

Claude Code 개인 스킬로 복사하는 방법이다. Python 3.10 이상이 필요하고 외부 패키지는 없다.

```sh
git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project &&
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
```

- 두 줄은 `&&`로 이어져 있어 `git clone`이 실패하면 복사하지 않는다. 이미 clone해 둔 폴더가 있으면 clone이 실패하므로, 이 블록 대신 [스킬 폴더 복사](#스킬-폴더-복사-claude-code-codex)의 갱신 방법(clone을 갱신하고 복사 줄을 다시 실행)을 쓴다.
- POSIX 셸 명령이다. Windows Git Bash에서 실행해 확인했고, macOS·Linux에서는 실행하지 않았다. PowerShell용 명령은 싣지 않는다.
- 프로젝트 스킬, Codex, 받아 둔 저장소를 쓰는 플러그인 설치와 갱신은 [저장소를 받아서 설치](#저장소를-받아서-설치)에 있다.

## 저장소를 받아서 설치

Python 3.10 이상이 필요하다. 외부 패키지는 없다.

스킬 폴더는 저장소의 `skills/narak-detector/`다. 스킬 실행에 필요한 파일(`SKILL.md`, `references/`, `scripts/`, `schemas/`, `templates/`, `examples/`)만 들어 있고, 테스트와 개발 문서는 저장소 루트에 있다([ADR 0008](adr/0008-skill-folder-and-plugin-manifests.md)). 아래 방법 중 하나로 설치한다.

이 절의 명령은 POSIX 셸(Windows의 Git Bash, macOS·Linux의 셸) 기준이다. Windows Git Bash에서 실행해 확인했고, macOS·Linux에서는 실행하지 않았다. PowerShell용 명령은 싣지 않는다. 먼저 저장소를 받아 둔다.

```sh
git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project
```

### 스킬 폴더 복사 (Claude Code, Codex)

설치 위치 폴더를 만들고 그 안에 `skills/narak-detector`의 내용을 복사한다. 쓰는 곳의 줄만 실행한다. 프로젝트 스킬은 프로젝트 폴더에서 실행한다.

```sh
# Claude Code 개인 스킬
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
# Claude Code 프로젝트 스킬
mkdir -p .claude/skills/narak-detector && cp -R "$HOME/narak-detector-project/skills/narak-detector/." .claude/skills/narak-detector/
# Codex 프로젝트 스킬
mkdir -p .agents/skills/narak-detector && cp -R "$HOME/narak-detector-project/skills/narak-detector/." .agents/skills/narak-detector/
```

설치 위치의 상위 폴더(`.claude/skills` 등)가 없어도 된다. 같은 줄을 다시 실행하면 같은 자리의 파일을 새 내용으로 덮어쓴다. 빈 임시 HOME과 빈 프로젝트 폴더에서 세 줄을 그대로 실행해, 첫 실행이 성공하는 것과, 원본 `SKILL.md`를 바꾼 뒤 다시 실행하면 설치 위치 바로 아래의 `SKILL.md`가 바뀌고 안쪽에 중첩된 `SKILL.md`가 생기지 않는 것을 확인했다(공백이 든 HOME·프로젝트 경로 포함).

새 버전을 받은 뒤(`git -C ~/narak-detector-project pull`) 같은 줄을 다시 실행하면 반영된다. 덮어쓰기는 새 버전에서 없어진 파일을 지우지 않고 남긴다. 그런 파일까지 맞추려면 기존 사본을 스킬 탐색 경로 밖의 아직 없는 경로로 옮긴 뒤 새로 복사한다. 아래 두 줄은 `&&`로 이어져 있어, 앞 단계가 실패하면 뒤 단계를 실행하지 않는다. 백업 경로가 이미 있으면 교체를 중단한다. 다른 백업 이름을 정한 뒤 다시 실행한다. 옮길 기존 설치본이 없을 때도 `mv`가 실패해 복사하지 않는다(처음 설치는 위의 줄을 쓴다).

```sh
# 예: Claude Code 개인 스킬을 완전히 바꿀 때
test ! -e "$HOME/narak-detector-skill-old" && mv "$HOME/.claude/skills/narak-detector" "$HOME/narak-detector-skill-old" &&
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
```

스킬 폴더만 저장소 밖에 복사해도 다섯 단계의 스크립트가 끝까지 돌고 출력이 같다는 것을 확인했다(`tests/test_skill_folder.py`도 검사한다). 복사한 폴더의 구조(폴더 바로 아래 `SKILL.md`)는 예전 설치와 같다. 예전 설치로 한 2026-12-09 E2E에서 codex-cli 0.172.0이 프로젝트의 `.agents/skills/narak-detector`에 있는 스킬을 자연어 요청으로 골라 입력 4개를 끝까지 실행했다. 비대화형 `codex exec`에는 `-c web_search="live"`를 줘 웹 검색을 켰다([기록](eval/e2e-2026-12-09.md)). 이 변경 뒤에 호스트가 복사한 폴더를 골라 실행하는 것은 다시 확인하지 않았다. Codex 개인 범위 설치 경로도 확인하지 않았다.

### Claude Code 플러그인

```sh
claude plugin marketplace add ~/narak-detector-project
claude plugin install narak-detector@narak-detector
```

설치한 뒤 Claude Code를 새로 시작한다. 플러그인으로 설치하면 스킬 이름이 `narak-detector:narak-detector`로 보인다. Claude Code 2.1.346에서 임시 설정 폴더(`CLAUDE_CONFIG_DIR`)로 위 두 명령을 실행해 설치, `claude plugin details`의 스킬 목록, 설치된 사본의 스크립트 다섯 단계 실행을 확인했다. 에이전트가 플러그인의 스킬을 골라 실행하는 것과 슬래시 호출은 확인하지 않았다. GitHub 저장소를 바로 마켓플레이스로 추가하는 방법은 [위](#github에서-바로-플러그인-설치)에 있다.

갱신: 이렇게 로컬 폴더를 마켓플레이스로 추가한 설치는 그 clone을 직접 읽는다(`claude plugin list`의 `Read from`이 clone 경로다). clone을 갱신하고(`git -C ~/narak-detector-project pull`) Claude Code를 새로 시작하거나 `/reload-plugins`를 실행하면 반영된다. Claude Code 2.1.346에서 clone에만 파일을 더하고 `version`을 그대로 둔 채 `claude plugin details`를 다시 실행해 반영되는 것을 확인했다. `version`이 바뀌어야 갱신된다는 것은 플러그인을 캐시 사본으로 설치하는 방식(GitHub 등 원격 소스)에 대한 문서의 설명이다([플러그인 로딩 문서](https://code.claude.com/docs/en/plugins/loading)). 이 저장소의 `version`은 `VERSION`과 같고 릴리스 때만 오른다.

플러그인 방식은 저장소 루트를 플러그인 소스로 쓴다. Claude Code 2.1.346은 위처럼 clone을 읽으면서도, 설치할 때 저장소 폴더의 파일을 설정 폴더(기본 `~/.claude`)의 `plugins/cache/narak-detector/narak-detector/0.1.0/`에 복사해 두었다. 옛 PR 40 검증에서 깨끗한 clone을 등록했을 때 이 캐시에는 추적 파일 53개(테스트와 개발 문서 포함)가 들어갔고 `.git`은 들어가지 않았다. 이 캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다.

### Codex 플러그인

```sh
codex plugin marketplace add ~/narak-detector-project
codex plugin add narak-detector@narak-detector
```

codex-cli 0.177.3에서 임시 `CODEX_HOME`으로 위 두 명령을 실행해 설치와, 모델에 넘기는 스킬 목록(`codex debug prompt-input`, 모델은 부르지 않음)에 `narak-detector:narak-detector`가 설치된 사본의 경로로 들어가는 것, 그 사본의 스크립트 다섯 단계 실행을 확인했다. 에이전트가 플러그인의 스킬을 골라 실행하는 것은 확인하지 않았다.

설치하면 저장소 폴더가 Codex 홈(기본 `~/.codex`, `CODEX_HOME`으로 바꿀 수 있다)의 `plugins/cache/narak-detector/narak-detector/0.1.0/`에 복사된다. 옛 PR 40 검증에서 깨끗한 clone을 등록했을 때 codex-cli 0.177.3의 캐시에는 추적 파일 53개와 clone의 `.git`이 들어갔다. 이 캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다. clone을 갱신했을 때 Codex가 이 사본을 언제 다시 만드는지는 확인하지 않았다.

### 예전 방식(저장소 루트를 스킬 폴더로 clone)에서 옮기기

예전 README는 저장소 전체를 `~/.claude/skills/narak-detector`, `.claude/skills/narak-detector`, `.agents/skills/narak-detector`에 clone하게 했다. 이 변경 뒤에 그 폴더에서 `git pull`을 하면 루트에 `SKILL.md`가 없고 스킬은 `skills/narak-detector/SKILL.md`에 있다. 격리한 설정 폴더에서 확인한 결과는 다음과 같다.

- Claude Code 2.1.346, 개인 스킬 폴더: 루트의 `.claude-plugin/plugin.json` 때문에 스킬 폴더 플러그인 `narak-detector@skills-dir`로 불려 스킬을 찾는다. 스킬 이름은 `narak-detector:narak-detector`로 바뀐다.
- codex-cli 0.177.3, 프로젝트의 `.agents/skills`: 스킬을 `narak-detector:narak-detector`로 찾는다.
- Claude Code 프로젝트 스킬 폴더(`.claude/skills`): 작업 폴더를 신뢰하기 전에는 건너뛰어 확인하지 못했다. 이보다 오래된 호스트 버전도 확인하지 않았다.

계속 쓸 수는 있어도 스킬 이름이 바뀌고 저장소 전체가 스킬 폴더에 남으므로, clone을 스킬 폴더 밖으로 옮기고 위의 복사나 플러그인 설치 중 하나로 다시 설치하기를 권한다. 옛 clone을 둔 채 같은 호스트에 플러그인도 설치하면 호스트마다 다르게 보인다. Claude Code 2.1.346은 설치한 플러그인을 쓰고 옛 clone(`narak-detector@skills-dir`)을 `Not loaded`로 표시한다. codex-cli 0.177.3은 `narak-detector:narak-detector`를 두 번(옛 clone과 설치 사본) 목록에 올린다.

옮길 곳은 아직 없는 경로여야 한다. 이미 있는 폴더를 주면 `mv`가 clone을 그 안으로 넣는다. 아래 명령은 옮길 곳이 이미 있으면 아무것도 하지 않고 끝난다. 그때는 다른 경로를 쓰고, 위 명령의 `~/narak-detector-project`를 그 경로로 바꿔 쓴다.

```sh
# 예: Claude Code 개인 스킬로 clone해 둔 경우
test ! -e ~/narak-detector-project && mv ~/.claude/skills/narak-detector ~/narak-detector-project
```
