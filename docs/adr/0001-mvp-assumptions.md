# ADR 0001: MVP 구현의 가정

- 상태: 일부 대체됨(4~7번은 ADR 0002로 대체, 8번은 ADR 0002에서 보완)
- 날짜: 2026-12-09

명세(`docs/PROJECT.md`)에 없는 결정을 가장 단순한 쪽으로 정했다. 오너 검토 후 바꿀 수 있다.

1. **저장소 루트가 스킬 폴더다.** 명세 8장의 `narak-detector/` 트리를 저장소 루트에 둔다. 저장소를 스킬 폴더에 `narak-detector` 이름으로 클론하면 바로 설치된다.
2. **명세 원본은 `docs/PROJECT.md`로 옮겼다.** 명세 13장 2번("docs/PROJECT.md에 본 명세를 보존")을 따르며 내용은 바꾸지 않았다.
3. **점수 항목 키와 발견 사항 `category`를 같은 6개 값으로 맞췄다**(`social_context`, `misinterpretation`, `sensitivity`, `spread_impact`, `factuality`, `legal_ethical`). 명세 JSON 예시의 `social_context`를 그대로 쓴다. 과거 발언 일관성은 `factuality`, 개인정보는 `legal_ethical`에 넣는다.
4. ~~(ADR 0002로 대체)~~ **"중요한 정보가 없음"의 정의**: 웹 검색 미수행, `social_context` 점수 없음, 점수 있는 항목 가중치 합 70% 미만 중 하나면 `insufficient_evidence`. 일부 항목만 없으면 0점 대신 가중치를 다시 나눈다.
5. ~~(ADR 0002로 대체)~~ **상태 구간**: 0–19 `no_material_risk_found`, 20–79 `review_required`, 80–100 `hold_recommended`. 명세 예시(65점 → `review_required`)와 맞는다.
6. ~~(ADR 0002로 대체, 필드 제거)~~ **`recommendation` 값**: 명세 예시의 `human_review` 외에 `none`, `review_expressions`, `revise`, `hold`, `gather_evidence`를 정의했다. 자동 게시 승인으로 읽힐 수 있는 값(`publish_ok` 등)은 두지 않았다.
7. ~~(ADR 0002로 대체)~~ **종합 신뢰도**는 점수 있는 항목 중 가장 낮은 신뢰도. 빠진 항목이 있으면 최대 `medium`.
8. **시간대가 없는 시각은 KST(+09:00)로 본다.** 한국을 기본 공개 환경으로 둔 명세 2장에 맞췄다. (ADR 0002: KR에서만, 보고서에 가정을 표시)
9. **결과 위치**는 사용자 현재 디렉터리의 `narak-reports/<파일 이름>/`.
10. **HTML 보고서는 만들지 않았다.** 명세 6장이 선택적 후속 출력으로 둔다.
11. **스키마 검사는 표준 라이브러리로 직접 구현**한 부분집합 검사기를 쓴다. CI에서는 `jsonschema`로 스키마 자체와 예시를 교차 검사한다.
12. **평가 사례 22건은 모두 가상**이다. 실제 사건을 쓰려면 출처·시점·사용 권한 기록이 필요해 M3로 미룬다.
