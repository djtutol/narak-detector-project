# 개발 안내

[README로 돌아가기](../README.md)

## 테스트

PR 전에 로컬에서 전체 시험을 돌린다. CI(GitHub Actions)는 PR과 main push에서 같은 시험을 돌린다. 수동 실행도 된다.

```sh
pip install "jsonschema>=4.18" rfc3339-validator
python -m unittest discover -s tests -v
```

`jsonschema`가 설치되어 있으면 스키마 자체의 유효성도 검사한다. 설치하지 않으면 `jsonschema`를 쓰는 시험만 건너뛴다.

## 구조

| 경로 | 내용 |
|---|---|
| `skills/narak-detector/` | 스킬 폴더. 폴더 복사 설치는 이 폴더만 복사한다(플러그인 설치는 저장소 루트를 소스로 쓰며 테스트와 개발 문서도 캐시에 들어간다) |
| `skills/narak-detector/SKILL.md` | 스킬 본문(단계와 완료 기준) |
| `skills/narak-detector/references/` | 위험 분류, 판정 기준, 검토 관점, 출처 정책과 맥락 소스 한계 |
| `skills/narak-detector/scripts/` | 추출, 호스트 검색 보조(직접 수집하지 않음), 상태 계산, 보고서 생성 |
| `skills/narak-detector/schemas/report.schema.json` | 보고서 JSON 스키마(현재 버전은 파일의 `schema_version`) |
| `skills/narak-detector/templates/report.md` | Markdown 보고서 틀 |
| `skills/narak-detector/examples/` | 예시 입력, 초안, 보고서. `video-qr-sheets/`는 영상 속 QR 코드 예시의 모음 사진이다(영상은 넣지 않는다) |
| `tools/` | 예시 이미지(`make_image_examples.py`)와 영상 모음 사진(`make_video_example.py`)을 다시 만드는 개발용 도구. 스킬의 의존성이 아니다 |
| `.claude-plugin/`, `.codex-plugin/`, `.agents/plugins/` | Claude Code·Codex 플러그인과 마켓플레이스 매니페스트 |
| `VERSION` | 스킬 버전(매니페스트의 `version`과 같아야 한다) |
| `tests/` | 단위 테스트와 평가 사례 25개(가상, 정치 대칭 쌍 포함) |
| `README.md`, `README.en.md` | 첫 화면(한국어, 영어). 자세한 내용은 `docs/`에 둔다([ADR 0015](adr/0015-readme-first-screen.md)) |
| `docs/` | 사용자 문서(사례, 설치, 사용법, 한계), 개발 안내, 명세, 로드맵, ADR |
| `assets/` | 플러그인 아이콘(원본 SVG와 디렉터리 제출용 PNG) |
| `docs/PRIVACY.md`, `docs/PRIVACY.en.md`, `docs/USAGE.en.md` | 디렉터리 소개에서 연결하는 개인정보 안내와 영어 사용 예([ADR 0016](adr/0016-directory-listing.md)) |
| `docs/images/` | README 그림(밝은 화면용, 어두운 화면용 SVG) |
| `CONTRIBUTING.md` | 기여 안내(평가 사례와 시험 자료 규칙) |

## 영상 예시 다시 만들기

`tools/make_video_example.py`는 표준 라이브러리로 6초짜리 합성 영상을 그리고, `SKILL.md`와 같은 필터로 ffmpeg를 돌려 `examples/video-qr-sheets/`와 추출본을 다시 만든다. ffmpeg(drawtext 포함)와 글꼴 파일이 필요하다. 만든 뒤 `AGENTS.md`의 명령으로 예시 보고서를 다시 만든다. ffmpeg 버전에 따라 JPEG 바이트가 달라질 수 있어 시험은 저장소의 모음 사진을 그대로 쓴다.

```sh
python tools/make_video_example.py skills/narak-detector/examples <ffmpeg 폴더> <글꼴 파일>
```

## 공식 디렉터리 제출 준비

근거 문서와 결정은 [ADR 0016](adr/0016-directory-listing.md)에 있다. 로그인과 제출은 저장소 소유자가 포털에서 직접 한다.

Anthropic은 GitHub 저장소를 읽는다. 플러그인 폴더는 저장소 루트라서 추적하는 파일 전부(테스트와 문서 포함)가 검사 대상이다. 제출 전에 빈 설정 폴더로 검증한다. Claude Code 2.1.351의 `--profile directory`는 디렉터리 검사의 일부를 함께 돌린다.

```sh
CLAUDE_CONFIG_DIR="$(mktemp -d)" claude plugin validate . --strict --profile directory
```

OpenAI에는 ZIP을 올린다. 커밋한 내용으로 아래처럼 만들고, ZIP은 커밋하지 않는다. 훅, 앱, MCP 서버는 넣지 않는다.

```sh
git archive --format=zip -o ../narak-detector-openai.zip HEAD .codex-plugin assets/icon.png skills LICENSE
```

아이콘을 바꾸면 원본 SVG를 고친 뒤 Chrome으로 PNG를 다시 만든다(Chrome 실행 파일 이름은 환경마다 다르다).

```sh
chrome --headless=new --hide-scrollbars --force-device-scale-factor=1 --window-size=1024,1024 --screenshot="$PWD/assets/icon.png" "file://$PWD/assets/icon.svg"
```

`tests/test_directory_listing.py`가 소개 글의 길이, 아이콘 규격, 파일 한도, ZIP의 내용, 사용 예의 결과를 확인한다. 포털은 그 밖의 검사와 보안 검사를 더 한다.

## 개발 문서

- 원본 요구사항: [`docs/PROJECT.md`](PROJECT.md)
- 단계와 남은 일: [`docs/ROADMAP.md`](ROADMAP.md)
- 명세에 없던 결정: [`docs/adr/`](adr/)의 ADR(번호순)
- 기여 안내: [`CONTRIBUTING.md`](../CONTRIBUTING.md)
