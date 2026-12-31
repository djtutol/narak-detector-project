# 판정 기준 (scoring rubric)

등급은 실제 논란 확률이 아니다. MVP는 숫자 점수와 가중 평균을 쓰지 않는다. LLM이 매긴 0~100 점수는 매번 흔들려 정밀해 보이기만 하고, 평균은 치명적인 문제 하나를 희석하기 때문이다(ADR 0002). 숫자 지표는 M1 평가 데이터로 검증한 뒤 다시 검토한다.

## 상태 결정 (`scripts/calculate_status.py`)

1. 다음 중 하나면 `insufficient_evidence`(등급 없음, 신뢰도 low): 웹 검색 미수행, 검색 시각(`as_of`) 없음, 공백이 아닌 검색어 기록 없음, 필수 조사 구간(`24h`, `72h`, `7d`) 중 빠진 것이 있음, `social_context` 단계가 `null`. 빠진 이유는 한계에 적힌다. 이때도 최고 심각도와 수동 검토 필요 표시는 보고서에 남는다.
2. 그 밖에는 판정에 쓰는 발견 사항(근거 부족으로 보류된 것 제외) 중 가장 심각한 것의 판정 심각도로 등급과 상태를 정한다([`risk-taxonomy.md`](risk-taxonomy.md)의 심각도 표). 판정 심각도(`findings[].judged_severity`)는 `severity`와 같되, 코드가 입증하지 못한 `content_property`와 화면 위치(`location.kind`가 `frame`, `image_region`)의 지적은 high를 넘지 않는다(화면 지적은 근거 유형과 관계없이, ADR 0009 결정 3, ADR 0010). 코드가 입증하는 것은 `personal_information` 인용 범위에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있을 때뿐이다. 호칭으로 찾은 이름 후보는 가림 전용이라 입증 근거가 아니다(ADR 0004). 이미지 입력(`input.kind: image`)에서는 옮겨 적은 글자가 기계 인식 결과라, 그 지적에 사람이 원본을 확인한 기록(`human_check`)이 있을 때만 입증으로 보고, 없으면 수동 검토로 보내고 high를 넘지 않는다. 이 제한은 근거 유형과 관계없이 옮겨 적은 문서의 줄 위치에 있고 인용 범위에 확정 식별자가 든 모든 지적에 적용된다. 위치가 어긋났거나 원문과 후보 정보가 없어 식별자가 없다고 확인하지 못한 지적도 같다(ADR 0013 6절). 텍스트와 사람이 쓴 자막은 그대로다.
   - 검토 범위(`coverage`, 미디어 입력 형식)가 부족하면(본 구간의 합이 0부터 전체 길이까지를 다 덮지 못하거나, 본 장면 수가 장면 수보다 작거나, `input.media`에 음성·영상이 있는데 시간 범위 `duration_ms`·`reviewed_ranges`를 적지 않았다) 여기서 `no_material_risk_found`가 나올 자리는 `insufficient_evidence`(등급 없음, 신뢰도 low)가 된다. 이때는 3의 수동 검토 사유로도 `review_required`로 올라가지 않는다(1과 같다). 판정 심각도만으로 `review_required` 이상이면 그대로 둔다. 범위가 부족하다는 사실과 보지 않은 구간은 한계에 적힌다(ADR 0010).
   - 이미지 입력에서 QR 코드 확인(`input.media[].qr_check`)이 `not_checked`이거나 빠진 이미지가 있어도 같다: `no_material_risk_found`가 나올 자리는 `insufficient_evidence`가 되고, `review_required` 이상이면 그대로 둔다. `schema_version` 0.8까지의 초안은 모든 이미지에 이 칸이 없을 때만 판정을 바꾸지 않고 기록이 없다는 한계를 적는다. 칸이 하나라도 있으면 버전 번호와 관계없이 빠진 칸을 확인하지 않은 것으로 본다(ADR 0017).
   - 남의 저작물 확인(`copyright_check`, 모든 입력)이 `not_checked`이거나 0.11 초안에서 칸이 빠져도 같다: `no_material_risk_found`가 나올 자리는 `insufficient_evidence`가 되고, `review_required` 이상이면 그대로 둔다. `schema_version` 0.10까지의 초안에 칸이 없으면 판정은 바꾸지 않는다. Markdown과 요약은 그대로이고, JSON은 `schema_version`만 다르다(ADR 0019).
3. `manual_review.reasons`가 있으면 상태는 최소 `review_required`다. 남의 저작물 지적(`third_party_work`)은 severity가 low이면 자동 사유를 받지 않아, 그것만으로는 `review_required`가 되지 않는다(ADR 0019). critical 발견 사항마다 그 finding에 묶인 사유(초안이 쓴 사유, 또는 그 finding 자신의 자동 사유. `content_property`면 그 property의 사유, 그 밖의 화면 위치 지적이면 `other_critical`)가 있어야 하고, 없으면 초안 오류다. 다른 finding의 자동 사유는 인정하지 않는다. 사유마다 출처를 `manual_review.sources`에 남긴다. 추출본(`pii_candidates`)에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있으면 초안이 무엇을 쓰든 `personal_information` 사유가 남는다: 초안·지적·이미지 메타데이터가 그 사유를 내지 않았으면 계산 단계가 출처 `extract`로 넣는다(텍스트, 자막, 이미지 입력 모두. 이름 후보는 확정 식별자가 아니다). 그래서 확정 식별자가 있는 입력은 `no_material_risk_found`가 되지 않고 `manual_review.required`는 true다. 1이나 2의 범위 부족에 걸리면 `insufficient_evidence`가 앞선다(사유는 남는다). 사람 확인 기록(`human_check` 포함)으로 이 사유를 해제하는 길은 없다. 공개해도 되는 대표번호도 사람이 보고 정한다(이슈 #14).
4. 실제로 보낸 검색어(`freshness.queries`)를 `check-queries`와 같은 규칙(원래 문자열 80자 이하, 정규화본이 원문 30자 이상 복사 금지, 개인정보 형식 금지)으로 다시 검사해 어긴 것의 순번과 사유를 `freshness.query_violations`와 한계 맨 앞에 남긴다(검색어 원문은 싣지 않고, 기록된 검색어의 개인정보는 통일 표기로 가린다). 이미 보낸 검색어라 상태는 바꾸지 않는다(ADR 0004). 원문을 읽을 수 없으면 검색어에 든 이름을 확인할 수 없어 `freshness.queries`는 개수만 남기고 내용을 가린다.
5. 검색 시각이 공개 예정 시각보다 24시간 넘게 이르면 `timing.recheck_before_publish`가 true가 되고, 공개 직전 재검사를 요구한다.
6. 신뢰도는 최고 심각도 발견 사항들 중 가장 낮은 `confidence`다. 발견 사항이 없으면 검토한 항목 중 가장 낮은 신뢰도다.

## 항목별 단계 (0~3)

항목 단계는 보고서의 요약 표에 쓰이고 상태 계산에는 들어가지 않는다. 단계 2 이상이면 근거 발견 사항 ID가 있어야 한다. 검토하지 못했으면 `null`이다. 0은 "검토했고 해당 없음"이다.

| 항목 | 0 없음 | 1 낮음 | 2 중간 | 3 높음 |
|---|---|---|---|---|
| `social_context` | 관련 이슈 없음 | 간접적으로 겹치는 이슈(7일 밖, 또는 주제만 비슷) | 7일 안의 관련 이슈와 직접 겹침 | 72시간 안의 재난·참사·애도와 정면으로 충돌 |
| `misinterpretation` | 잘라도 의미 유지 | 일부 문장이 모호하지만 앞뒤로 풀림 | 제목·자막만 퍼지면 다른 뜻 | 잘린 문장이 그대로 공격 문구가 됨 |
| `sensitivity` | 당사자 영향 없음 | 가벼운 고정관념 | 당사자를 희화화 | 피해자·약자를 조롱으로 읽힐 표현 |
| `spread_impact` | 확산될 형태가 아님 | 보통 | 썸네일·숏폼·캡처로 퍼지기 쉬움 | 대형 계정·브랜드의 대표 메시지 |
| `factuality` | 사실 주장 없음 또는 모두 확인 | 사소한 미확인 | 핵심 주장 미확인 | 핵심 주장이 출처와 상충 |
| `legal_ethical` | 해당 없음 | 표시·출처 누락 등 경미 | 권리 침해 소지(남의 저작물이 눈에 띄게 쓰였고 허락을 모름 등) | 개인정보·명예훼손 소지(수동 검토 병행) |

## 신뢰도 (`confidence`)

- `high`: 게시일 있는 출처 2개 이상이 일치하거나, 원문만으로 판단이 충분하다(`content_property`).
- `medium`: 출처 1개이거나 해석이 갈린다.
- `low`: 추정에 의존한다.

정치적 입장·정당·후보를 평가하거나 순위를 매기지 않는다.
