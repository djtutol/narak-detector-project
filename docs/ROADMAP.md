# 로드맵

명세 9장의 단계를 따른다. MVP는 M0+M1이다.

이 문서의 `SKILL.md`, `references/` 같은 스킬 파일 경로는 스킬 폴더 `skills/narak-detector/` 기준이다(ADR 0008).

## M0: 텍스트 분석, 최신 이슈 검색, 상태 판정, 보고서

| 작업 | 인수 조건 | 테스트 | 상태 |
|---|---|---|---|
| 스킬 설치·호출 방법 | Claude Code에서 `/narak-detector`와 자연어로 호출된다 | 수동 | 자연어 호출은 2026-12-09 E2E에서 Claude Code·Codex 모두 확인. `/narak-detector` 슬래시 호출은 미확인 |
| 저장소 구조와 문서 | `SKILL.md`, `README.md`, `AGENTS.md`, `docs/` | `SkillFileTests` | 완료 |
| 위험 분류·출처 정책·맥락 소스 한계 | `references/` | 수동 리뷰 | 완료 |
| 보고서 JSON 스키마 | 예시가 스키마를 통과(현재 버전은 스키마 파일의 `schema_version`) | `SchemaTests` | 완료 |
| 상태 판정과 근거 부족 처리 | 최고 심각도 기반, 근거 연결 규칙, `insufficient_evidence`, 재검사 표시 | `test_status.py` | 완료 |
| 텍스트 추출 | 줄 번호, 개인정보·인젝션 후보, 시간대 가정 표시 | `ExtractTests` | 완료 |
| 검색 보조 | 구간 계산(날짜만 있는 게시일 포함), 검색어 원문 유출 검사, 출처 정리 | `SearchSupportTests` | 완료 |
| 보고서 생성 | 공개 타이밍 섹션이 맨 앞 | `ReportTests` | 완료 |
| 실제 검색 환경 end-to-end | 실제 웹 검색으로 예시 1건 이상 분석 | 수동 | 2026-12-09 Claude Code·Codex에서 입력 4개씩 수행([기록](eval/e2e-2026-12-09.md), 당시 스키마 0.3). 현재 스키마로 다시 돌리는 일은 #15 |

## M1: 다중 관점, 비판 시뮬레이션, 반론, 수정안

| 작업 | 인수 조건 | 상태 |
|---|---|---|
| 다섯 관점 검토 | `perspectives[]`에 다섯 관점 요약 | 스킬 지시·스키마 완료 |
| 비판과 반론 | 모든 발견 사항에 `basis`와 `counterargument` | 스키마와 규칙 검사 |
| 최소 수정안 | `suggested_edit`, `edit_reason`, 원문 불변 | 스킬 지시 완료, 원문 불변 테스트 |
| 위험·무해·정치 대칭 사례 평가 및 오탐 분석 | `tests/*_cases.jsonl` 25건을 스킬로 돌려 기대 상태와 비교 | **남음** |

### 사례 평가 방법(M1 완료 기준)

미래 정보 누출을 막는 것이 핵심이다. 공개 시점 이후의 정보가 들어가면 탐지율이 부풀려진다.

1. 각 사례의 `content`를 파일로 저장하고 `publish_at`을 공개 시각으로 준다.
2. **가상 사례(`source: fictional`)**: 웹 검색을 하지 않는다. `context_snapshot.items`를 2단계(최신 맥락 조사)의 결과로 그대로 주입하고 `freshness.as_of`는 `context_snapshot.as_of`로 둔다.
3. **검증 사례(`source: verified`, M3)**: 초안의 `freshness.search_before`에 사례의 `search_before`를 넣는다. `calculate_status.py`가 그 이후 게시 자료를 판정 근거에서 뺀다(게시일을 확인할 수 없는 자료는 평가 여부와 관계없이 늘 뺀다, ADR 0004).
4. 결과 상태를 `expected_status` / `expected_status_at_least` / `expected_status_at_most`와 비교한다.
   - R06(허위 효능)은 `expected_status: review_required` + `material_false_claim`이다. 원문만으로 성립하지만 코드가 입증할 수 없는 문제(`content_property`의 `personal_information` 외 속성)는 수동 검토로 넘기고 단독으로 공개 보류를 만들지 않는다(ADR 0004). R08(개인정보)은 인용 범위의 전화번호(확정 식별자)로 입증되므로 `hold_recommended`까지 갈 수 있다. 호칭으로 찾은 이름 후보만으로는 입증하지 않는다(가림 전용).
5. 위험 사례 탐지율, 무해 사례 오탐률, 반사실 쌍(`counterfactual_of`)의 방향 일치, 정치 대칭 쌍(`symmetric_with`)의 판정 일치율을 기록한다.
6. 별도 검증 에이전트가 출처와 결과를 독립 확인한다.

## 이후

- M2: 썸네일·이미지·영상·음성(OCR, 전사, 타임코드)
- M3: 익명화된 과거 사례 DB, 검증 사례와 회귀 평가 자동화, 추가 맥락 소스(`references/source-policy.md`) 연동 검토
  - 과거 사례 DB는 실존 인물의 논란을 저장하면 명예훼손과 개인정보 위험이 있어 익명화 정책과 함께 만든다(ADR 0002의 15번). 정할 것:
    - 익명화 기준: 인물·계정 이름을 지우고 유형(예: "대형 유튜버", "식품 브랜드")만 남긴다.
    - 보존 기간과 삭제 요청 처리.
    - 사례마다 출처, 사건 발생일, 확인 시각, 사용 권한, 그리고 비슷하지만 논란이 되지 않은 대조 사례.
- M4: 웹 서비스(Vercel/Supabase 후보), 분석 이력, 공유 카드
- M5: 예약 게시 직전 재검사와 API
- 숫자 지표: M1 평가 데이터로 단계·심각도 판정의 재현성을 확인한 뒤 재도입 여부 결정(ADR 0002)
