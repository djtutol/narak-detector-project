# ADR 0002: 기획서 비판 리뷰와 옛 PR 1 코드 리뷰 반영

- 상태: 제안
- 날짜: 2026-12-09
- 대체: ADR 0001의 4~7번(숫자 점수, 상태 구간, recommendation, 신뢰도 규칙)

오너 지시: "비판 리뷰의 타당한 부분을 반영하라." 각 지적을 타당 / 부분 타당 / 기각으로 판단했다.

## 기획서 비판 리뷰

| # | 지적 | 판단 | 이유 | 반영 |
|---|---|---|---|---|
| 1 | 실시간 맥락 수집이 비어 있음(커뮤니티 여론을 웹 검색이 못 잡음) | 타당 | 제품 핵심 가치인데 소스와 한계가 문서화되지 않았다. 다만 유료·키 필요 API 연동은 MVP 범위를 넘는다 | `references/source-policy.md`에 후보 소스(네이버 DataLab, Google Trends KR, 빅카인즈, 커뮤니티, 급상승 지표)와 한계 표. 모든 보고서 한계에 커뮤니티 여론 미포착 문구를 기본 표시. 연동은 M3 이후 검토 |
| 2 | 점수 정밀도 착시, 가중 평균이 치명적 이슈를 희석 | 타당 | LLM이 매긴 0~100 점수는 실행마다 흔들리고, 평균은 critical 하나를 묻을 수 있다 | 0~100 점수와 가중 평균 제거. 항목은 0~3 단계 + 앵커. 상태·등급은 최고 심각도 finding으로 결정. 산술은 정수 비교와 시각 비교만 남아 반올림 버그가 사라졌다 |
| 3 | 평가 데이터에 미래 정보 누출 | 타당 | 과거 논란을 검색하면 논란 기사 자체가 나온다 | 사례 형식에 `publish_at`, `context_snapshot{as_of, items}`, `search_before` 추가. 테스트가 `as_of ≤ publish_at`을 검사. 평가 방법을 ROADMAP에 명시 |
| 4 | 악용(나락 보내기 도구) | 타당 | Red Team 출력이 그대로 공격 문구가 될 수 있다 | SKILL.md와 명세에 "본인 또는 권한 있는 콘텐츠만" 원칙과 거절 조건. 출력은 해석·반론·수정안 형식, 비난 문구·가상 댓글 금지. 과거 발언 일관성 검사(기능 7) MVP 제외, 해당 평가 사례(R07) 삭제 |
| 5 | 비즈니스 관점 없음 | 타당(코드 범위 밖) | 구매자·대체재·오판 책임은 오너 결정 사항이다 | `docs/BUSINESS.md`에 열린 질문으로만 정리 |
| 6 | 억지 비판 제거 기준이 추상적 | 타당 | 근거 없는 finding을 기계적으로 막을 수 있다 | finding에 `basis` 필수: `current_event`(evidence ≥1) 또는 `textual_ambiguity`(`alternative_reading` 필수). `calculate_status.py`가 어기면 실패 |
| 7 | 정치 중립성을 대칭 테스트로 | 타당 | 원칙만으로는 확인할 수 없다 | 진영만 바꾼 사례 쌍 P01/P02(비하), P03/P04(정당한 비판) 추가. 쌍의 기대 판정이 같은지 테스트 |
| 8 | 데이터 흐름 명시(원문이 LLM 제공자에게 감) | 타당 | 엠바고 고객에게 중요한 사실이다 | 명세 8장, `source-policy.md`, README에 데이터 흐름 |
| 9 | 공개 타이밍 분석을 전면에 | 타당 | 가장 차별화되는 기능이다 | 보고서에 `timing` 객체와 "공개 타이밍" 섹션을 맨 앞에. 명세 3장 1번으로 |
| 10 | 스키마 정리(status/recommendation 중복, location 구조, finding별 confidence) | 타당 | 모두 동의 | `recommendation` 제거, `location: {line_start, line_end}`, finding `confidence` 필수. `schema_version` 0.2 |
| 11 | M2 예시(thumbnail.png, video.mp4) 제거 | 타당 | M0 문서에서 오해를 준다 | 명세 예시 호출을 텍스트만으로. 테스트로 재발 방지 |
| 12 | `collect_trends.py`가 "호스트 검색 우선"과 충돌 | 부분 타당 | 스크립트는 직접 수집하지 않고 호스트 검색 결과를 정리·검사만 한다. 충돌은 이름이 만든 오해다 | `search_support.py`로 이름 변경, 설명에 "직접 검색·수집하지 않음" 명시 |
| 13 | `templates/report.html` 불필요 | 타당 | 이미 만들지 않았다 | 명세 구조에서 제거 |
| 14 | 과거 발언 일관성 검사 제외 | 타당 | 4번과 같은 이유 | 4번에서 처리 |
| 15 | `historical-cases.md`의 실존 인물 논란 저장 | 타당 | 명예훼손·개인정보 위험 | M3로 미루고 익명화 기준을 그때 정한다고 명시. 지금은 비어 있음 |
| 16 | 6개 역할은 프롬프트 안의 단계로, Content Editor는 Risk Judge와 합침 | 타당 | MVP는 한 에이전트의 순차 수행이다 | SKILL.md를 5단계로 재구성(판정과 수정안을 한 단계로). 명세 4장 갱신 |
| 17 | 브랜딩·슬로건은 별도 문서로 | 타당 | 개발 명세가 아니다 | `docs/BRANDING.md` |
| 18 | "Orca"가 무엇인지 불명확 | 타당 | 오너 답변: 에이전트 오케스트레이션 데스크톱 앱 | 명세 12장에 명시. 스킬은 Claude Code/Codex 표준 `SKILL.md` 형식 |

기각한 항목은 없다. 12번만 원인 진단이 달라 부분 타당으로 보았다.

## 옛 PR 1 코드 리뷰

| 등급 | 지적 | 처리 | 회귀 테스트 |
|---|---|---|---|
| mid | `.5` 부동소수점 반올림으로 등급 경계가 바뀜 | 숫자 점수와 가중 평균을 없애 해당 코드가 사라졌다. 남은 산술 없음 | `MaxSeverityTests` |
| mid | 날짜만 있는 게시일을 KST 00:00으로 보아 더 오래된 구간으로 분류 | 날짜만 있으면 그날 23:59:59(공개일이면 공개 시각)로 분류하고 "게시 시각 미상" 경고 | `test_date_only_uses_latest_moment_of_day` |
| mid | `freshness.as_of`/`queries` 미검사 | `as_of` 없음 또는 `queries` 비어 있음 → `insufficient_evidence`. `as_of`가 공개 시각보다 24h 넘게 이르면 `timing.recheck_before_publish`와 한계 문구 | `InsufficientEvidenceTests`, `TimingTests` |
| low | 시간대 없는 시각의 KST 가정 미표시, KR 외 market, 느슨한 date-time | `timing.timezone_assumed`와 한계 문구. KR 외 market은 시간대 없으면 오류. date-time은 시간대 필수 정규식 | `test_cli_naive_publish_at_marks_timezone_assumed`, `test_cli_non_kr_requires_timezone`, `test_strict_datetime_format` |
| low | SKILL.md 예시가 `--publish-at`을 항상 넣음 | 모르면 옵션을 빼라고 명시 | - |
| low | 타입·finding_ids 사전 검증 없음, 비 http(s) URL 포함 | 계산 전에 스키마 검사, 없는 ID 참조·중복 ID·위치 범위 검사. `normalize`는 비 http(s)를 `excluded`로 분리 | `EvidenceRuleTests`, `test_normalize` |
| nit | CI의 `git diff --exit-code examples/`가 아무것도 비교 안 함 | CI가 예시 보고서를 `examples/`에 다시 생성한 뒤 비교 | CI |

## 결과

- 보고서 형식이 바뀌어 v0.1 보고서와 호환되지 않는다.
- 숫자 지표가 없어 "65점" 같은 표현을 쓸 수 없다. 숫자 지표의 재도입 여부는 M1 평가 후 다시 정한다.
- 15번에서 둔 빈 자리 표시 파일 `references/historical-cases.md`는 옛 이슈 24에서 지웠다. `references/`에는 실행 중에 읽을 내용이 있는 문서만 둔다. M3에서 정할 것(익명화 기준, 보존 기간, 사례별 기록 항목)은 `docs/ROADMAP.md`의 M3 항목으로 옮겼다.
- 옛 이슈 23에서 5·17번의 별도 문서(`docs/BUSINESS.md`, `docs/BRANDING.md`)와 18번의 도구 소개를 main에서 뺐다. 표준 스킬 형식 요건은 명세 12장에 남겼다. 표는 결정 당시의 기록이라 그대로 둔다. 표 안의 스킬 파일 경로(`SKILL.md`, `references/…` 등)는 ADR 0008 4절의 표대로 지금 경로로 읽는다.
