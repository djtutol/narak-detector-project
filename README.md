# 나락 감지기 (Narak Detector)

본인이 공개할 텍스트·Markdown 콘텐츠의 사회적 맥락과 평판 리스크를 공개 전에 근거와 함께 검토하는 Agent Skill이다. 최신 이슈를 검색해 공개 타이밍과의 충돌을 찾고, 가능한 해석과 반론, 최소 수정안, 가장 심각한 발견 사항 기준의 등급을 담은 보고서를 JSON과 Markdown으로 만든다. 남의 콘텐츠에서 공격 지점을 찾는 용도로 쓰지 않는다.

- 원본 요구사항: [`docs/PROJECT.md`](docs/PROJECT.md)
- 단계와 남은 일: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- 명세에 없던 결정: [`docs/adr/`](docs/adr/)의 ADR(번호순)

현재 범위는 MVP(M0+M1)의 텍스트 입력이다. 이미지·영상·음성은 M2에서 다룬다. 등급은 실제 논란 확률이 아니며, `no_material_risk_found`도 안전을 보증하지 않는다. 판정 기준은 검증 전 가설이다. 커뮤니티 실시간 여론은 일반 웹 검색으로 잘 잡히지 않는다.

한국어 콘텐츠를 한국에 공개하는 경우를 기준으로 만들었다. 개인정보 후보 감지는 이메일 말고는 한국 형식(국내·+82 전화번호, 주민등록번호, 호칭이 붙은 한국 이름)만 안다. 기준 시간대를 아는 지역은 KR(KST) 하나다. `--market`에 KR이 아닌 값을 주면 두 가지가 달라진다. 시간 처리는 시간대 없는 시각을 받지 않고, KST 대신 공개 시각의 오프셋(공개 시각이 없으면 UTC)을 기준 시간대로 쓴다. 그리고 `calculate_status.py`가 "개인정보 후보 감지와 맥락 조사 기준은 한국 기준"이라는 한 줄을 보고서의 한계(JSON의 `limitations`, Markdown의 "한계" 절)에 적는다. 그 지역의 개인정보 형식이나 맥락 기준으로는 바뀌지 않는다.

## 설치

Python 3.10 이상이 필요하다. 외부 패키지는 없다.

### Claude Code

이 저장소를 스킬 폴더에 `narak-detector`라는 이름으로 둔다.

```sh
# 개인 스킬
git clone https://github.com/djtutol/narak-detector-project ~/.claude/skills/narak-detector
# 또는 프로젝트 스킬
git clone https://github.com/djtutol/narak-detector-project .claude/skills/narak-detector
```

### Codex

Codex도 같은 `SKILL.md` 형식(Agent Skills)을 읽는다. 프로젝트의 `.agents/skills/narak-detector`에 둔다.

```sh
git clone https://github.com/djtutol/narak-detector-project .agents/skills/narak-detector
```

2026-12-09 E2E에서 codex-cli 0.172.0이 이 위치의 스킬을 자연어 요청으로 골라 입력 4개를 끝까지 실행했다. 비대화형 `codex exec`에는 `-c web_search="live"`를 줘 웹 검색을 켰다([기록](docs/eval/e2e-2026-12-09.md)). 개인 범위 설치 경로는 확인하지 않았다.

## 사용

```text
/narak-detector ./blog-post.md
/narak-detector ./youtube-script.txt --publish-at 2026-12-10T19:00:00+09:00 --platform youtube
```

자연어로도 부를 수 있다: "이 글 내일 저녁 7시에 올릴 건데 나락 감지 좀 해 줘: ./blog-post.md"

결과는 현재 디렉터리의 `narak-reports/<확장자를 뺀 파일 이름>/report.json`과 `report.md`에 생긴다. 원문 파일은 바꾸지 않는다. 웹 검색을 쓸 수 없는 환경에서는 상태가 `insufficient_evidence`로 끝난다.

예시 보고서: [`examples/spend-10m.report.md`](examples/spend-10m.report.md) (명세 7장의 가상 사례)

## 스크립트만 쓰기

에이전트 없이 결정적 단계만 돌려 볼 수 있다.

```sh
python scripts/extract_content.py examples/spend-10m.md --publish-at 2026-12-10T19:00:00+09:00 -o work/extract.json --draft-out work/draft.json
python scripts/calculate_status.py examples/spend-10m.draft.json --extract examples/spend-10m.extract.json --content examples/spend-10m.md -o work/report.json
python scripts/generate_report.py work/report.json -o work/report.md
```

스크립트의 종료 코드는 네 스크립트(`extract_content.py`, `search_support.py`, `calculate_status.py`, `generate_report.py`)에 같다([ADR 0007](docs/adr/0007-cli-exit-codes-all-scripts.md)). 0은 성공이다. 1은 그 스크립트가 맡은 검사에서 걸린 경우뿐이다: `search_support.py check-queries`의 검색어 거절(표준 출력이 `ok: false`와 `problems`를 가진 JSON), `calculate_status.py`의 초안 검증 실패(표준 오류의 `draft: ` 줄), `generate_report.py`의 보고서 스키마 실패(`schema: ` 줄). `extract_content.py`와 `search_support.py`의 `windows`·`normalize`는 1로 끝나지 않는다. 2는 실행 오류이고 표준 출력에는 아무것도 쓰지 않는다(표준 출력에 쓰다가 파이프가 끊기면 이미 넘어간 바이트는 되돌릴 수 없다). 인자 오류는 `usage:`로 시작하는 사용법과 `error:` 줄로 여러 줄이다. 그 밖의 2는 표준 오류 전체가 `오류: `로 시작하는 한 줄이고, 첫머리로 종류를 가린다: `오류: 파일을 읽을 수 없다: `는 입력 파일 없음·폴더·권한·UTF-8 아님, `오류: 파일을 쓸 수 없다: `는 출력 경로(`-o`, `--draft-out`, 끊긴 파이프는 `-`)에 쓸 수 없음, 그 밖의 `오류: `는 입력값이나 내용의 오류(JSON 형식, `--publish-at` 형식, 초안에 필요한 키가 없음, 출처 JSON이 배열이 아님, `extract_content.py`의 두 출력이 둘 다 표준 출력이거나 같은 파일 등)다. `오류: ` 줄, `draft: `·`schema: ` 진단, 인자 오류의 `error:` 줄은 개인정보 후보(이메일, 전화번호, 주민등록번호, 호칭이 붙은 이름. 경로에 든 것 포함)를 통일 표기로 가린다. 그 밖의 입력값(잘못된 시각 문자열, 허용값 밖의 값 등)은 진단에 실릴 수 있다. JSON 형식 오류는 위치(행, 열)만 적는다. `calculate_status.py`가 원문(`--content`) 파일을 열지 못하는 것(없음, 폴더, 권한)은 오류가 아니라 경고이고, 이 경고는 보고서를 쓴 뒤에만 나온다(ADR 0004). 원문을 열었지만 UTF-8이 아니면 초안 검증 실패(종료 코드 1, `draft: ` 줄)다.

## 데이터 흐름

- 원문 전체는 스킬을 실행하는 호스트 에이전트의 LLM 제공자(예: Anthropic, OpenAI)에게 전달된다. 엠바고 콘텐츠라면 해당 제공자의 데이터 처리 조건을 먼저 확인한다.
- 검색 엔진에는 원문이 아닌 주제어만 전달된다(`search_support.py check-queries`로 확인).
- 스크립트는 로컬에서만 실행되고 네트워크에 접속하지 않는다. JSON과 Markdown 산출물은 표준 출력이나 `-o`·`--draft-out`으로 받은 경로에만 쓴다. 오류·경고와, `generate_report.py`가 Markdown을 표준 출력으로 낼 때의 결과 요약은 표준 오류로 나온다(ADR 0006). 스킬로 실행할 때는 에이전트가 `narak-reports/` 아래 경로를 지정한다.

## 테스트

```sh
python -m unittest discover -s tests -v
```

`jsonschema`가 설치되어 있으면 스키마 자체의 유효성도 검사한다(CI는 설치해서 돌린다).

## 구조

| 경로 | 내용 |
|---|---|
| `SKILL.md` | 스킬 본문(단계와 완료 기준) |
| `references/` | 위험 분류, 판정 기준, 검토 관점, 출처 정책과 맥락 소스 한계 |
| `scripts/` | 추출, 호스트 검색 보조(직접 수집하지 않음), 상태 계산, 보고서 생성 |
| `schemas/report.schema.json` | 보고서 JSON 스키마(현재 버전은 파일의 `schema_version`) |
| `templates/report.md` | Markdown 보고서 틀 |
| `tests/` | 단위 테스트와 평가 사례 25개(가상, 정치 대칭 쌍 포함) |
| `examples/` | 예시 입력, 초안, 보고서 |
| `docs/` | 명세, 로드맵, ADR, 비즈니스 열린 질문, 브랜딩 |

## 라이선스

MIT 라이선스로 배포한다. 전문은 [`LICENSE`](LICENSE)에 있다.
