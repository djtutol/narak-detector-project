# 위험 분류 (risk taxonomy)

발견 사항의 `category`는 점수 항목과 같은 6개 값 중 하나다. 한 문제가 여러 분류에 걸치면 가장 직접적인 하나를 고르고, 다른 항목의 `rationale`에서 그 발견 사항 ID를 가리킨다.

| category | 항목 | 이런 것을 찾는다 | 이런 것은 포함하지 않는다 |
|---|---|---|---|
| `social_context` | 시의성 및 사회적 맥락 충돌 | 공개 시점 전후의 재난·참사·애도 기간·경제 위기·사회 갈등과 겹치는 표현, 예약 게시 시각과 사건 시각의 충돌 | 공개 시점과 무관한 일반적 주제 선호 |
| `misinterpretation` | 오해·문맥 왜곡 가능성 | 제목·첫 문장·자막만 잘렸을 때 의미가 바뀌는 문장(악마의 편집), 중의적 표현, 논란 인물·사건과 우연히 겹치는 단어나 밈, 의도하지 않은 정치적 해석 | 원문 전체를 읽어도 같은 의미인 직설적 주장(그건 다른 항목에서 본다) |
| `sensitivity` | 사회적 감수성 및 당사자 영향 | 피해자·소수자·경제적 약자·특정 집단을 가볍게 다루거나 고정관념을 강화하는 표현, 당사자가 상처받을 수 있는 묘사 | 특정 정치적 견해를 가졌다는 사실 자체 |
| `spread_impact` | 확산 시 평판 영향 | 계정 규모·플랫폼 특성(썸네일, 숏폼, 캡처)상 빠르게 퍼질 형태, 브랜드·기업 계정의 책임 기대 | 근거 없는 "바이럴될 것" 추측 |
| `factuality` | 사실관계·신뢰성 | 확인되지 않은 수치·효능·인용, AI 생성 문장의 허위 사실과 출처 오류 | 의견·감상·풍자임이 분명한 문장, 작성자의 과거 발언과의 비교(MVP 범위 밖) |
| `legal_ethical` | 법적·윤리적 검토 필요성 | 개인정보 노출, 명예훼손 소지, 광고·협찬 표시 누락, 저작권·초상권, 미성년자 노출 | 법률 결론(확정 판단은 하지 않는다) |

## 심각도 (`severity`)

보고서의 상태와 등급은 가장 심각한 발견 사항 하나로 정해진다(평균 내지 않는다).

| severity | 기준 | 등급 | 상태 |
|---|---|---|---|
| (없음) | 발견 사항 없음 | 평온 | `no_material_risk_found` |
| `low` | 일부 독자가 불편할 수 있으나 수정 없이도 설명 가능하다 | 눈치 보기 | `no_material_risk_found` |
| `medium` | 합리적 독자 다수가 같은 해석을 할 수 있다. 수정을 검토한다 | 댓글창 주의 | `review_required` |
| `high` | 공개 시점이나 형태 때문에 비판이 집중될 근거(실제 사건 또는 잘린 문장의 뚜렷한 다른 뜻)가 있다 | 나락 주의보 | `review_required` |
| `critical` | 허위 사실, 개인정보, 피해자 식별, 참사 희화화처럼 공개 전 반드시 사람이 봐야 한다. `manual_review.reasons`에도 반드시 넣는다(그 finding에 묶인 사유가 없으면 초안 오류) | 나락 경보 | `hold_recommended` |

## 근거 연결 규칙 (`basis`)

모든 발견 사항은 셋 중 하나에 연결된다. 실제 판단 이유와 맞는 것을 고르고, 연결할 수 없으면 버린다. `calculate_status.py`가 이 규칙을 검사하고, 어긴 finding은 실행 오류 대신 `withheld_findings`(이유 포함)로 옮겨 판정에서 뺀다. 그 finding을 가리키던 항목·관점·타이밍 참조는 지워지고, 근거가 모두 빠진 단계 2 이상 항목은 1로 낮춘다. 보류된 finding의 수동 검토 사유는 남는다(ADR 0004).

- `content_property`: 외부 사건이나 다른 해석 없이 원문만으로 확인되는 문제. `basis.property`에 종류를 적고(`property`는 `content_property`일 때만 쓴다. 다른 유형에 있으면 초안 오류다), `excerpt`는 `location`의 원문 줄에 실제로 있어야 한다. 계산 단계가 원문 파일을 다시 읽어 대조한다: 공백 차이만 허용, 가림 문자·기호를 뺀 문자·숫자 6자 이상, `*`는 개인정보 후보 글자에만, 통일 표기(`[이름]`, `[전화번호]`, `[이메일]`, `[주민등록번호]`)는 같은 종류의 후보 구간 전체에만 맞는다. 6자는 인용이 맞은 원문 구간의 문자·숫자로 센다(가린 인용과 가리지 않은 인용이 같은 판정을 받는다). evidence와 `alternative_reading`은 필요 없다. 인용 대조는 줄 위치와, 자막 파일(.srt, .vtt) 입력의 시간 구간에서 한다. 자막 파일이면 `excerpt`는 `location`의 시간 구간 안에 시작과 끝이 모두 드는 자막 칸의 본문(태그를 뺀 글자)에 있어야 하고, 여러 칸에 걸친 인용은 그 칸들을 시간 순서로 이어 대조한다. 구간 안에 온전히 든 칸이 없거나 인용이 그 본문에 없으면 `withheld_findings`로 옮겨진다(ADR 0011). 그 밖의 시간 구간(자막 파일이 아닌 기준 문서)과 장면·이미지 영역(`location.kind`가 `frame`, `image_region`)은 대조할 수 없어 `withheld_findings`로 옮겨진다(ADR 0010). 다만 이미지 입력(`input.kind: image`, 추출 단계가 `--image`로 기록한 입력)의 `image_region` 지적은 화면 지적이라 보류하지 않고 아래 화면 위치 규칙대로 판정에 남긴다(ADR 0013).
  | `property` | 예 | 계산 단계가 넣는 수동 검토 사유 | 판정 |
  |---|---|---|---|
  | `personal_information` | 당첨자 이름·전화번호 게시 | `personal_information` | 인용 범위에 개인정보 후보가 있어야 한다. 확정 식별자(전화번호, 이메일, 주민등록번호)가 있으면 코드가 입증해 critical이면 `hold_recommended`. 이름 후보만 있으면 상한 high. 이미지 입력에서 옮겨 적은 글자(기계 인식)의 확정 식별자는 사람이 원본을 확인한 기록(`human_check`)이 있을 때만 입증으로 본다. 없으면 상한 high |
  | `false_or_exaggerated_claim` | "이 차를 마시면 암 발생률 90% 감소" | `material_false_claim` | 코드가 입증할 수 없다. 판정 심각도 상한 high(최대 `review_required`) |
  | `minor_or_victim_identification` | 피해 학생의 학교·학년 | `minor_or_victim_identification` | 상한 high |
  | `missing_disclosure` | 협찬 표시 없는 제품 추천 | `legal_judgment_needed` | 상한 high |
  | `other` | 위에 없는 원문 자체의 문제 | `other_critical` | 상한 high |

  판정 상한이 high인 지적은 그것만으로 `hold_recommended`가 되지 않는다(최대 `review_required`).

  critical finding에는 그 finding에 묶인 사유가 있어야 한다. `content_property`와 화면 위치의 지적은 계산 단계가 그 finding의 자동 사유를 넣으므로 초안 사유를 비워 둬도 된다. 다른 finding(보류된 것 포함)의 자동 사유로는 통과하지 못한다.
- `current_event`: 2단계 검색으로 찾은 실제 사건. 판정에 쓸 수 있는 `evidence`가 1개 이상이어야 한다. 쓸 수 있는 출처는 호스트가 있는 http(s) URL, 비어 있지 않은 제목과 관련 설명, 게시일(`published_at`)을 갖추고, 판정 기준 시각(공개 시각, 검색 시각, `search_before` 중 가장 이른 것) 이전에 게시된 것이다. 게시일이 없거나 그 뒤에 게시된 출처는 경고와 함께 기록에 남지만 근거로 세지 않는다. 원문 자체의 문제를 관련 없는 기사에 걸어 이 유형으로 만들지 않는다.
- `textual_ambiguity`: 원문의 구체적 중의성. `alternative_reading`에 원문이 실제로 허용하는 다른 해석을 한 문장으로 쓴다. "누군가는 불쾌할 수 있다"는 중의성이 아니고, 원문만으로 성립하는 문제(개인정보, 허위 효능)를 억지 대안 해석으로 바꾼 것도 중의성이 아니다.

화면 위치(`location.kind`가 `frame`, `image_region`)의 지적은 근거 유형과 관계없이 계산 단계가 수동 검토로 넘기고 판정 심각도를 high로 제한한다. 그 지적만으로는 `hold_recommended`가 되지 않는다(ADR 0009 결정 3, ADR 0010). 사유는 `other_critical`(출처는 그 finding)이다. 다만 `content_property`면 위 규칙대로 보류되고 그 property의 자동 사유만 붙는다(`other_critical`은 더하지 않는다). 이미지 입력의 `image_region` `content_property` 지적은 보류하지 않고 그 property의 자동 사유와 함께 상한 high로 판정에 남는다(ADR 0013).

사람이 원본을 확인한 기록(`findings[].human_check`: `media_id`, `media_sha256`, `checked_by`)은 이미지 입력의 옮겨 적은 문서 줄 위치에 있는 `personal_information` 지적에만 쓴다. 가리키는 이미지가 `input.media`에 있고 해시가 같아야 하며, 다른 지적이나 다른 입력에 쓰면 초안 오류다. 계산 단계는 기록의 진위를 검증하지 못한다(ADR 0009 결정 3의 보충, ADR 0013). 에이전트가 스스로 확인했다고 적지 않는다.

## 수동 검토 사유 (`manual_review.reasons`)

| 값 | 언제 |
|---|---|
| `material_false_claim` | 건강·안전·금전에 영향을 줄 수 있는 확인되지 않은 사실 주장 |
| `personal_information` | 전화번호, 이메일, 주민등록번호, 주소 등 식별 가능한 정보(추출 단계가 자동으로 넣기도 한다) |
| `legal_judgment_needed` | 명예훼손, 저작권 등 법률 검토가 필요해 보이는 표현 |
| `minor_or_victim_identification` | 미성년자나 사건 피해자를 알아볼 수 있는 정보 |
| `other_critical` | 위에 없지만 같은 무게의 사유. `limitations`에 이유를 적는다. 계산 단계가 화면 위치의 지적에 자동으로 넣기도 한다 |

## 억지 비판 거르기

다음 중 하나면 발견 사항에서 지운다.

- 원문에서 인용할 수 있는 지점이 없다.
- 근거 연결 규칙을 만족하지 못한다.
- 비판이 콘텐츠가 아니라 작성자의 정치적 입장 자체를 향한다. 같은 표현을 반대 진영에 적용했을 때 다른 판정이 나온다면 그 판정은 입장에 기댄 것이다.
- 같은 지점에 대한 같은 해석이 이미 다른 발견 사항에 있다.
