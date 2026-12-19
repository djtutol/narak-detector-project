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
| `skills/narak-detector/examples/` | 예시 입력, 초안, 보고서 |
| `.claude-plugin/`, `.codex-plugin/`, `.agents/plugins/` | Claude Code·Codex 플러그인과 마켓플레이스 매니페스트 |
| `VERSION` | 스킬 버전(매니페스트의 `version`과 같아야 한다) |
| `tests/` | 단위 테스트와 평가 사례 25개(가상, 정치 대칭 쌍 포함) |
| `README.md`, `README.en.md` | 첫 화면(한국어, 영어). 자세한 내용은 `docs/`에 둔다([ADR 0015](adr/0015-readme-first-screen.md)) |
| `docs/` | 사용자 문서(사례, 설치, 사용법, 한계), 개발 안내, 명세, 로드맵, ADR |
| `docs/images/` | README 그림(밝은 화면용, 어두운 화면용 SVG) |
| `CONTRIBUTING.md` | 기여 안내(평가 사례와 시험 자료 규칙) |

## 개발 문서

- 원본 요구사항: [`docs/PROJECT.md`](PROJECT.md)
- 단계와 남은 일: [`docs/ROADMAP.md`](ROADMAP.md)
- 명세에 없던 결정: [`docs/adr/`](adr/)의 ADR(번호순)
- 기여 안내: [`CONTRIBUTING.md`](../CONTRIBUTING.md)
