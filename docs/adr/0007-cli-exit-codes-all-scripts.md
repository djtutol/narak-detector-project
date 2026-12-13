# ADR 0007: 네 스크립트의 종료 코드와 오류 출력

- 상태: 채택
- 날짜: 2026-12-13
- 관련: 이슈 #28, ADR 0006(`search_support.py`의 규칙), ADR 0004(원문을 읽지 못할 때 계속 진행)

## 배경

ADR 0006은 `search_support.py check-queries`와 세 하위 명령의 파일 읽기에만 종료 코드 규칙(0 성공, 1 검색어 거절, 2 실행 오류)을 정했다. 나머지는 그대로였다(이슈 #28).

- `calculate_status.py`, `generate_report.py`는 파일 없음, 잘못된 JSON, UTF-8 아님, 출력 폴더 오류가 모두 트레이스백과 종료 코드 1이었다. 초안 검증 실패(`draft: `)와 스키마 실패(`schema: `)도 1이라, 호출자는 1을 보고 "입력을 고친다"와 "스크립트가 죽었다"를 가릴 수 없었다.
- `search_support.py windows`·`normalize`는 초안의 키가 없거나 `null`이면 트레이스백과 1이었다. 출처 JSON이 `{}`이면 빈 결과로 성공했다.
- `extract_content.py`는 읽기 권한이 없거나 `-o`가 폴더면 트레이스백과 1이었다. `--draft-out`만 폴더면 추출 JSON을 표준 출력에 이미 쓴 뒤에 실패했다.
- `extract_content.py`는 `utf8_stdio()`를 인자 파싱 뒤에 불러, Windows에서 한글이 든 인자 오류가 CP949로 나왔다.

## 결정

### 1. 종료 코드는 네 스크립트에 같다

| 코드 | 뜻 | 쓰는 곳 |
|---|---|---|
| 0 | 성공 | 모두 |
| 1 | 그 스크립트가 맡은 검사에서 걸림 | `search_support.py check-queries`의 검색어 거절(표준 출력이 `ok: false` JSON), `calculate_status.py`의 초안 검증 실패(표준 오류 `draft: `), `generate_report.py`의 보고서 스키마 실패(표준 오류 `schema: `) |
| 2 | 실행 오류 | 모두. 인자, 파일 읽기·쓰기, JSON 형식, 입력값 |

- `extract_content.py`와 `search_support.py`의 `windows`·`normalize`는 1을 쓰지 않는다. 판정하는 검사가 없기 때문이다. `windows`·`normalize`에서 초안에 `market`이나 `timing.publish_at`이 없는 것은 입력 오류(2)다. `calculate_status.py`에서 같은 초안이 틀리면 1이다. 그 스크립트는 초안을 검증하는 것이 일이기 때문이다.
- 1과 2의 대응이 다르다. 1이면 검사 대상(검색어, `draft.json`, `report.json`)을 고친다. 2이면 명령, 경로, 입력 파일의 형식을 고친다.
- 2의 원인은 ADR 0006처럼 종료 코드를 더 나누지 않고 표준 오류 첫머리로 가린다.
  - `오류: 파일을 읽을 수 없다: <경로> (<사유>)`: 입력 파일이 없거나, 폴더이거나, 권한이 없거나, UTF-8이 아니다.
  - `오류: 파일을 쓸 수 없다: <경로> (<사유>)`: 출력 경로(`-o`, `--draft-out`)가 폴더이거나 만들 수 없다. ADR 0006에는 없던 첫머리다.
  - `usage:`: 인자 오류(argparse).
  - 그 밖의 `오류: `: 입력값이나 내용의 오류. JSON 형식(`오류: JSON 형식이 아니다: <경로> (<행>행 <열>열)`), `--publish-at` 형식, 초안의 필수 키, 출처 JSON이 배열이 아님, 지원하지 않는 파일 형식.
- 2이면 표준 출력은 비어 있고 `오류: ` 줄은 한 줄이다.
- `calculate_status.py`가 원문(`--content`)을 읽지 못하면 오류가 아니라 경고를 쓰고 계속한다(ADR 0004). 바꾸지 않는다.

### 2. 오류 줄에 입력 내용을 그대로 싣지 않는다

- 모든 `오류: ` 줄과 `draft: `, `schema: ` 줄은 `narak_text.mask_pii`로 개인정보 후보를 통일 표기로 가린다. 경로에 든 이름·이메일·전화번호도 가린다. `calculate_status.py`가 이미 `draft: ` 줄에 하던 일을 모든 오류 줄로 넓힌 것이다.
- JSON 형식 오류는 파이썬 메시지 대신 위치(행, 열)만 적는다.
- 초안 구조 오류는 키 이름만 적고 값은 적지 않는다.
- 예상하지 못한 예외는 메시지에 입력값이 들어 있을 수 있어 `오류: 처리하지 못한 오류: <예외 이름> (<파일>:<행>)`만 적고 2로 끝낸다. 파이썬 기본 동작(트레이스백과 1)으로 두면 1의 뜻이 깨진다. 이 줄이 나오면 스크립트가 다루지 못한 입력이므로 이슈로 남긴다.

### 3. 구현

- 공용 규칙은 `scripts/narak_cli.py` 한 곳에 둔다. 종료 코드 상수, `CliError`(2로 끝나는 실행 오류), 파일 읽기·쓰기(`read_json_file`, `write_json` 등), 한 줄 오류 출력, 예외를 받는 `run_guarded`다.
- 출력이 둘인 `extract_content.py`는 쓰기 전에 두 출력 경로가 이미 있는 폴더인지 확인하고, 파일 출력을 모두 쓴 뒤에 표준 출력을 쓴다. `generate_report.py -o <파일>`은 Markdown을 쓴 뒤에 요약을 낸다. 그래서 2이면 표준 출력이 비어 있다. 폴더 확인을 통과한 뒤 쓰기에서 실패하면(권한 등) 먼저 쓴 파일은 남을 수 있다.
- 모든 스크립트가 인자 파싱 전에 `utf8_stdio()`를 부른다. `utf8_stdio()`는 표준 오류를 `backslashreplace`로 열어 짝 없는 surrogate가 든 경로·인자도 트레이스백 없이 나간다(ADR 0006이 `search_support.py`, `generate_report.py`에 따로 두었던 처리를 공용으로 옮겼다).

## 결과

- 호출자는 네 스크립트 모두에서 종료 코드만으로 "검사 대상을 고친다"(1)와 "명령이나 입력 파일을 고친다"(2)를 가린다.
- `calculate_status.py`, `generate_report.py`의 파일·형식·쓰기 오류와 `extract_content.py`의 권한·쓰기 오류는 종료 코드가 1에서 2로 바뀐다. 호출자가 이 경우를 1로 처리하고 있었다면 바꿔야 한다.
- `search_support.py normalize`는 출처 JSON이 배열이 아니면(`{}` 포함) 성공하지 않고 2로 끝난다.
- `extract_content.py`의 오류 첫머리가 바뀐다: `입력 파일이 없다: `, `추출 실패: `, `공개 시각 오류: `가 위 첫머리로 바뀐다. 종료 코드(2)는 같다.
- 보고서 형식(`schema_version`)과 판정 규칙은 바뀌지 않는다.
- 테스트는 `tests/test_cli_errors.py`에 경우마다 있다. 읽기 권한 없음은 프로세스 안에서 `PermissionError`를 일으켜 모든 환경에서 확인하고, `chmod 0`으로 실제 파일을 막는 테스트는 그것이 통하는 환경(CI의 Linux 비 root)에서만 돈다.
