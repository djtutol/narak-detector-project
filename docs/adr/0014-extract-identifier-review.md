# ADR 0014: 추출본이 확정한 식별자의 수동 검토 사유는 초안이 지우지 못한다

- 상태: 제안(이슈 #65 1번의 PR에서 검토)
- 날짜: 2026-12-17
- 관련: 이슈 #65 1번, 후속 이슈 #70, #72, ADR 0004(입증과 자동 사유), ADR 0013 6절(이미지 입력의 기계 인식 식별자와 `human_check`)

## 배경

- 추출 단계는 확정 식별자(전화번호, 이메일, 주민등록번호, `IDENTIFIER_KINDS`)를 `pii_candidates`에 적고, 초안 뼈대의 `manual_review.reasons`에 `personal_information`을 넣는다.
- 계산 단계는 그 사유를 초안에서만 받았다. 지적(`content_property` 지적은 F001 같은 출처)과 이미지 메타데이터(M001 같은 출처)가 있으면 그 자동 사유가 남았지만, 지적이 없고 초안이 사유를 `[]`로 비우면 `no_material_risk_found`와 `manual_review.required=false`가 나왔다. 본문에 전화번호가 있는데 "중대 위험 없음"이었다. 텍스트, 자막, 이미지 입력 모두 그랬다.

## 결정

### 1. 확정 식별자로 사유를 복원한다

- 계산 단계는 추출본의 `pii_candidates`에 확정 식별자가 하나라도 있으면 `personal_information` 사유를 남긴다. 추출기가 확정한 위험 신호는 초안이 무엇을 쓰든 약해지지 않는다. 초안은 사유를 더할 수만 있다.
- 원문(`--content`)을 읽었으면 추출본의 후보는 원문에서 다시 만든 값과 같아야 한다(이전과 같은 검사). 원문을 읽지 못해도 추출본의 후보로 복원한다. 추출본 없이 원문만 넘긴 라이브러리 호출은 원문에서 다시 만든다.
- 이름 후보(`kr_name`)는 가림 전용이라 확정 식별자가 아니다. 이름 후보만 있는 입력은 이전과 같다.

### 2. 출처는 `extract`이고, 다른 출처가 있으면 더하지 않는다

- 초안(`draft`), 지적(F001 등, 이미지 입력의 기계 인식 식별자 지적 포함), 이미지 메타데이터(M001 등)가 이미 `personal_information`을 내면 새 출처를 더하지 않는다. 그렇지 않을 때만 `{"reason": "personal_information", "source": "extract"}`를 더한다. 사유 목록에는 `personal_information`이 한 번만 나온다.
- 그래서 뼈대 그대로의 초안과 예시 보고서는 바뀌지 않는다. 출처 `extract`는 초안이 사유를 지웠을 때만 보인다.
- `extract` 출처는 critical 지적의 사유로 인정하지 않는다(그 지적의 자동 사유나 초안 사유만 인정하는 규칙은 그대로다).
- 스키마는 `manual_review.sources[].source`를 문자열로만 제한하므로 형식은 바뀌지 않는다. `schema_version`은 0.8 그대로이고 설명에 `extract`를 적었다.

### 3. 사람 확인으로 해제하는 길은 만들지 않는다(소유자 결정)

- 확정 식별자가 있으면 예외 없이 `no_material_risk_found`와 `manual_review.required=false`가 나오지 않는다. 조사와 검토 범위가 갖춰졌으면 상태는 `review_required`나 `hold_recommended`다. 조사가 끝나지 않았거나(웹 검색 미수행, 검색 시각·검색어·조사 구간 누락, `social_context` 미검토) 검토 범위에 공백이 있으면 기존 우선순위대로 `insufficient_evidence`가 앞서고(ADR 0010, `references/scoring-rubric.md` 1~2), 이때도 `manual_review.required=true`와 `personal_information` 사유는 남는다. 판단 보류와 사람 확인이 함께 표시되므로 거짓 안전이 아니다. 상태 우선순위는 바꾸지 않았다(소유자 결정).
- 공개해도 되는 가게 대표번호도 사람에게 가고, 공개 여부는 사람이 정한다.
- 이미지 입력의 `findings[].human_check`는 이전과 같다. 기계 인식 식별자 지적의 high 제한을 풀 뿐(critical이면 `hold_recommended`가 될 수 있다), 사유를 해제하지 않는다.
- 사람 확인으로 사유를 해제하는 기록은 공개 뒤 후속 이슈 #70에서 정한다.

## 결과

- `tests/test_identifier_review.py`가 입력 종류(텍스트, 자막, 이미지, 전사)와 식별자 종류(전화번호, 이메일, 주민등록번호, 이름 뒤의 이메일)마다 재현을 확인한다. 초안의 사유·출처·지적·`human_check`, 원문·추출본을 넘기는 방식, 조사·검토 범위의 완료 여부를 바꾼 조합에서 허용 상태(조사와 범위가 갖춰졌으면 `review_required`·`hold_recommended`, 아니면 `insufficient_evidence`도)와 계산된 출처를 직접 비교한다.
- 추출본 `pii_candidates`의 형식(항목이 객체, `line`이 정수, `type`이 문자열)은 이제 모든 입력에서 확인한다. 틀리면 Python 오류가 아니라 추출본 형식 오류(종료 코드 1)다.
- 원문 없이 추출본의 후보 목록까지 훼손된 경우는 이 결정의 범위 밖이다(후속 이슈 #72).
