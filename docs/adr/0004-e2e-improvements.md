# ADR 0004: 원문 자체의 문제, 보낸 검색어 사후 검사, 게시일 없는 출처

- 상태: 채택
- 날짜: 2026-12-10
- 관련: 이슈 #3, [실제 호스트 E2E 검증(2026-12-09)](../eval/e2e-2026-12-09.md)의 개선 제안 1~3
- 보완: ADR 0002의 6번(`basis` 두 유형), ADR 0003
- 개정: 2026-12-11, PR #5 Codex 독립 검증 반영(아래 "개정" 절이 앞의 결정 중 겹치는 부분을 대체한다)

## 배경

Claude Code와 Codex로 스킬을 실제로 돌려 보니 상태는 모두 기대와 맞았지만, 근거 기록이 실제 판단 이유와 어긋나는 사례가 나왔다.

1. 개인정보(R08)와 허위 효능(R06)은 원문만으로 성립하는 문제인데 `basis`가 `current_event`와 `textual_ambiguity` 둘뿐이었다. Claude r08은 관련 없는 타사 유출 기사를, Codex r08은 "번호를 문의처로 오해한다"는 억지 대안 해석을 걸었다.
2. Claude는 `check-queries`를 통과한 주제어에 "2026년 12월"을 붙인 다른 문자열을 보냈다(4/4). 보낸 문자열은 검사되지 않았다.
3. Claude r08의 critical finding은 evidence 4개 중 3개가 `published_at: null`이었다. 평가 모드(`search_before`)가 아니면 게시일 없는 출처도 근거로 셌다.

## 결정

### 1. 세 번째 연결 유형 `content_property`

- `basis.type`에 `content_property`를 더하고 `basis.property`(필수)를 둔다: `personal_information`, `false_or_exaggerated_claim`, `minor_or_victim_identification`, `missing_disclosure`, `other`.
- evidence와 `alternative_reading`은 요구하지 않는다. 대신 근거가 원문 그 자체이므로 **인용을 기계적으로 대조**한다. `calculate_status.py`는 `--extract extract.json`(필수 인자)을 받아, `excerpt`가 `location.line_start~line_end` 줄에 실제로 있는지 본다. 공백·줄바꿈 차이는 무시한다.
- 개인정보 인용은 한 글자를 `*` 하나로 가린다. 대조할 때 `*`는 아무 글자 하나와 맞는다. `[이름 가림]` 같은 설명형 가림은 인용으로 인정하지 않는다(E2E에서 두 호스트가 서로 다르게 가렸다). `*`만 남은 인용은 인용이 아니다.
- critical이면 property에 대응하는 수동 검토 사유가 있어야 한다(`personal_information`→`personal_information`, `false_or_exaggerated_claim`→`material_false_claim`, `minor_or_victim_identification`→같은 이름). 짝이 없는 property(`missing_disclosure`, `other`)는 기존의 "critical이면 사유가 하나 이상" 규칙만 따른다.
- 추출본의 `sha256`·줄 수가 초안의 `input`과 다르면 오류다. 다른 파일의 줄과 대조하지 않게 한다.
- 인용 대조는 `content_property`에만 적용한다. 다른 유형에도 넓히는 것은 기존 예시와 호스트 출력에 미칠 영향을 본 뒤 따로 정한다.

### 2. 실제로 보낸 검색어의 사후 검사

- 검색어 규칙을 `narak_lib.query_problems` 하나로 모으고, `check-queries`(보내기 전)와 `calculate_status.py`(보낸 뒤 `freshness.queries`)가 같은 함수를 쓴다. 규칙: 80자 이하, 원문을 공백 무시 30자 이상 그대로 담지 않음, **개인정보 형식(전화번호, 이메일, 주민등록번호)을 담지 않음**(이번에 추가).
- 위반은 **실패시키지 않고 기록한다.** 계산 단계가 `freshness.query_violations`(검색어와 이유)를 채우고(초안의 값은 덮어쓴다), 한계 맨 앞에 경고를 넣고, 표준 오류에 경고를 쓴다. Markdown 보고서의 검색 줄에도 위반 수가 나온다. 상태는 바꾸지 않는다.
  - 이유: 계산 단계에 도달했을 때 검색어는 이미 보내졌다. 실패시켜도 유출은 되돌릴 수 없고, 보고서를 얻는 유일한 방법이 `freshness.queries`에서 그 검색어를 지우는 것이 되어 기록을 숨기도록 유도한다. "실제로 보낸 문자열을 기록한다"는 규칙과 맞는 처리는 정직하게 기록된 위반을 사용자에게 드러내는 것이다. 위반 검색어로 찾은 출처도 사실 자체는 유효하므로 판정을 막을 이유가 없다.
- **변경 정책**: SKILL.md 2단계에 "`check-queries`를 통과한 문자열을 그대로 보낸다. 날짜·연산자 추가를 포함해 조금이라도 바꾸면 바꾼 문자열로 다시 검사한다. `freshness.queries`에는 실제로 보낸 문자열을 적는다"를 명시했다. 날짜를 덧붙이는 변경 자체는 허용한다(검색 품질에 도움이 되고, E2E의 Claude 검색어처럼 규칙을 어기지 않는다). 다만 허용 조건은 "다시 검사했다"이고, 빠뜨려도 사후 검사가 같은 규칙으로 잡는다. 날짜 추가만 예외로 검사를 건너뛰게 하지 않는다. 날짜처럼 보이는 문자열을 판별하는 규칙이 하나 더 생기고, 그 틈으로 다른 문자열이 섞일 수 있기 때문이다.

### 3. 게시일 없는 출처는 판정 근거가 아니다

- `published_at`이 없는 출처는 평가 모드 여부와 관계없이 **판정 근거로 세지 않는다.** 출처는 빼지 않고 evidence에 남기며 경고("게시일을 확인할 수 없어 판정 근거에서 제외했다")를 붙인다. `event_date`만 있어도 같다.
- 그 결과 `current_event` finding은 게시일이 있고 기준 시각 이전인 출처가 하나 이상 있어야 하고, 게시일 없는 출처만 있으면 지금처럼 규칙 오류다. critical/high도 같은 규칙을 따른다(별도 분기 없음).
- 고른 이유: 신뢰도를 낮추는 방식은 "몇 개 중 몇 개가 미상이면 몇 단계"라는 규칙이 더 필요하고, 신뢰도는 상태를 바꾸지 않아 critical이 그대로 통과한다. 심각도별로 다르게 다루면(critical/high만 금지) 같은 출처가 finding에 따라 근거가 되기도 하고 안 되기도 해 예측하기 어렵다. "게시일이 없으면 기준 시각 이전 게시인지 알 수 없으므로 근거가 아니다"는 기존 평가 모드 규칙과 같은 한 줄 규칙이다.
- 대가: 게시일을 못 찾은 실제 관련 보도만으로는 `current_event` finding을 만들 수 없다. 원문만으로 성립하는 문제라면 `content_property`로, 아니면 게시일을 찾아 적는다.

## 결과 (최초 결정)

- 보고서 형식이 바뀌어 `schema_version`을 0.4로 올렸다(`basis.type`에 `content_property`, `basis.property`, `freshness.query_violations`).
- `calculate_status.py`는 `--extract`가 필수다. SKILL.md, README, AGENTS.md, CI의 명령을 고쳤고, 예시용 `examples/spend-10m.extract.json`을 커밋했다.
- 회귀 테스트는 `tests/test_e2e_regressions.py`에 E2E 실제 사례(R08·R06 원문, Claude가 보낸 날짜 붙은 검색어, Claude r08의 날짜 없는 evidence 모양, 두 호스트의 가림 방식)로 넣었다.

## 개정: PR #5 독립 검증 반영 (2026-12-11)

Codex 검증에서 다섯 가지 병합 차단 사유가 나왔다: 근거 없는 인용으로 hold가 나올 수 있음, 추출본 선언값만 비교함, 개인정보가 보고서·로그에 다시 실림, 변형 표기 검색어를 놓침, finding 하나의 근거 부족이 보고서 전체를 막음. 오너가 승인한 수정안대로 아래처럼 바꾼다. 스키마는 0.5로 올렸다.

### 1. 인용 대조 강화와 입증할 수 없는 속성의 상한 (위 1절의 `*` 규칙과 critical 사유 규칙을 대체)

- 인용은 가림 문자·통일 표기·공백·구두점·기호를 뺀 문자·숫자가 `MIN_QUOTE_CHARS`(6)자 이상이어야 한다. 구두점·기호만인 인용은 근거가 아니다.
- `*`는 원문의 **개인정보 후보 글자**(또는 원문에 실제로 있는 `*`)에만 맞는다. 다른 위치의 `*`는 대조 실패다. 통일 표기(`[이름]` 등)는 같은 종류의 후보 구간 하나 전체에 맞는다.
- `personal_information`은 인용 범위에 개인정보 후보가 실제로 있어야 한다. 코드가 입증할 수 있는 유일한 property라서 critical이면 `hold_recommended`까지 간다.
- 나머지 property(`false_or_exaggerated_claim`, `minor_or_victim_identification`, `missing_disclosure`, `other`)는 코드로 입증할 수 없다. 계산 단계가 대응 수동 검토 사유(각각 `material_false_claim`, `minor_or_victim_identification`, `legal_judgment_needed`, `other_critical`)를 넣고, 판정 심각도를 high로 제한한다. 그 finding만으로는 최대 `review_required`다. 무관한 사유로 critical 규칙을 통과해 hold가 나던 경로(`other`, `missing_disclosure`)도 이로써 막힌다. R06 기대값은 `review_required` + `material_false_claim`으로 바꿨다.
- 스키마가 `content_property`이면 `property` 필수, 아니면 `property` 금지를 `if/then/else`로 선언한다. 내장 검증기도 `allOf`, `if/then/else`, `not`을 지원하게 해 `generate_report.py`의 스키마 검사가 같은 조건을 본다.
- NFC/NFD 차이는 허용하지 않는다(공백 차이만 허용). 원문을 그대로 복사하는 것이 규칙이고, 정규화하면 개인정보 구간 위치 계산이 복잡해진다.

### 2. 추출본 무결성 (위 1절의 "선언값 비교"를 대체)

- `calculate_status.py`는 `--content <원문>`이 필수다. 원문 바이트를 직접 읽어 `extract_content.extract_bytes`로 추출본을 다시 만들고, `extract.json`의 `sha256`·`line_count`·`lines`(번호와 텍스트)·`pii_candidates`, 초안의 `input`과 한 글자라도 다르면 실행 전체를 실패시킨다. 인용 대조와 검색어 사후 검사는 이 검증한 원문으로 한다.
- 원문을 읽을 수 없으면(OSError) 실패하지 않고 `content_property` 지적을 판정에서 빼고(보류), 한계에 "원문 무결성 확인 불가"를 적는다. 검색어 사후 검사는 추출본 텍스트로 한다.
- 필수 JSON 인자(초안, 추출본)의 최상위 값이 `null`·빈 객체·객체가 아니면 실행 전체 오류다. `null`이 "추출본 없음"으로 읽혀 사후 검사를 건너뛰던 경로를 막는다.

### 3. 개인정보 재노출 차단

- 개인정보 후보는 전화번호(국내 휴대전화·지역번호, +82/0082 국제 표기), 이메일, 주민등록번호, 호칭(님·씨)이 붙은 한국 이름(성씨 목록과 호칭어 제외 목록을 쓰는 휴리스틱)이다. 원문에서 찾은 이름은 호칭 없이 나와도 출력·검색어에서 이름으로 본다.
- 인용은 원래 글자로 대조한 **뒤** 출력용으로 후보 구간을 통일 표기(`[이름]`, `[전화번호]`, `[이메일]`, `[주민등록번호]`)로 바꾼다. 보고서의 사람용 문자열 전체(해석, 수정안, 근거 요약, 한계 등)도 같은 표기로 가린다. URL·시각·해시는 두지 않는다.
- `extract.json`의 본문·제목도 같은 표기로 가린다. 원래 글자는 원문 파일에만 있다.
- 위반 검색어는 보고서(`freshness.query_violations`)와 표준 오류에 **순번·사유·건수만** 남긴다. `freshness.queries`에 남는 검색어도 개인정보를 통일 표기로 가리고, 가린 뒤에도 정규화본에 개인정보가 남으면 통째로 `[개인정보가 있는 검색어]`로 남긴다. `check-queries`의 출력도 가린 값이다. 원문 감사 기록은 이번에 만들지 않는다.

### 4. 검색어 검사 정규화 (위 2절의 규칙 정의를 확장)

- 검사 전용 `normalize_for_check`: 퍼센트 디코딩과 NFKC를 값이 안정될 때까지(최대 3번), 서식 문자(Cf) 제거, 제어 문자·공백 통일, 여러 대시를 `-`로. 원래 문자열은 보존하고 판정만 정규화본으로 한다.
- 전화번호는 정규화본의 숫자 덩어리에서 숫자만 뽑아 국내(`01x`, 지역번호)·국제(`+82`/`0082`/`82` 뒤 `0` 생략) 형식으로 판정한다. 원문 복사 비교도 양쪽을 같은 정규화로 맞춘 뒤 한다. 사전 `check-queries`와 사후 검사가 같은 함수(`narak_text.query_problems`)를 쓴다.
- 길이 검사는 원래 문자열(양끝 공백 포함) 기준이다. 공백뿐인 항목은 검사 전에 빼고, 기록할 때만 양끝 공백을 지운다.

### 5. finding 단위 격리 (위 3절과 ADR 0002 6번의 "규칙 오류"를 대체)

- 판정에 쓸 근거가 없는 finding(게시일 있는 기준 시각 이전 출처가 없는 `current_event`, `alternative_reading` 없는 `textual_ambiguity`, 대조에 실패했거나 원문을 확인할 수 없는 `content_property`)은 실행 오류 대신 `withheld_findings`(ID, 범주, 심각도, 위치, 이유)로 옮기고 판정에서 뺀다. 나머지 계산은 계속한다.
- 그 finding을 가리키던 항목(`dimensions.*.finding_ids`), 관점, 타이밍 참조를 지운다. 근거가 모두 빠진 단계 2 이상 항목은 1로 낮추고 근거 요약에 그 사실을 덧붙인다.
- 보류된 finding이 critical이었어도 판정에는 쓰지 않는다. 초안의 수동 검토 사유는 유지되어 상태는 최소 `review_required`다.
- 실행 전체를 실패시키는 것은 초안 수준의 값, 구조 규칙(중복 ID, 없는 ID 참조, 위치 범위, 사유 없는 critical, 근거 없는 단계 2 이상), 원문 무결성뿐이다.

### 그 밖

- CLI의 표준 출력·오류를 UTF-8로 고정한다(`narak_lib.utf8_stdio`). subprocess 테스트도 `encoding="utf-8"`을 명시한다. Windows 기본 인코딩(cp949)과 UTF-8 모드 모두에서 전체 테스트가 통과한다.
- 원문 텍스트 규칙(개인정보 구간, 가림, 인용 대조, 검색어 정규화)은 `scripts/narak_text.py`로 분리했다.

## 개정 2: PR #5 최종 검증 반영 — 규칙 줄이기 (2026-12-11)

최종 Codex 검증에서 병합 차단 6건이 재현됐다: 일반 호칭('이용자님')만으로 hold, 통일 표기 인용의 근거 유실, 호칭 없는 이름 반복·띄어 쓴 호칭의 재노출, 출처 URL 쿼리의 이메일 노출, 연도나 다른 번호와 나란히 쓴 전화번호 검색어 통과, 다른 finding의 자동 사유로 critical 검사 통과. 오너 결정에 따라 휴리스틱을 더 쌓지 않고 규칙을 줄이는 방향으로 고친다. 스키마는 0.6으로 올렸다.

### 결정: 이름 휴리스틱은 가림 전용, 자동 hold는 확정 식별자만 (개정 1의 1절 "personal_information은 코드가 입증"을 대체)

- 호칭(님·씨)으로 찾은 이름 후보는 **출력 가림에만** 쓴다. 성씨 목록과 호칭으로 이름을 가려내는 규칙은 일반 호칭('이용자님')과 이름을 구별하지 못하므로, 공개 보류처럼 되돌리기 어려운 판정의 근거가 될 수 없다.
- `personal_information`을 코드가 입증한 것으로 보는 것은 인용 범위에 형식으로 확정되는 식별자(`IDENTIFIER_KINDS`: 전화번호, 이메일, 주민등록번호)가 있을 때뿐이다. 그때만 critical이 `hold_recommended`가 된다.
- 인용 범위에 이름 후보만 있으면 finding은 남기되 수동 검토(`personal_information`)로 보내고 판정 심각도를 high로 제한한다. 그 finding만으로는 최대 `review_required`다.
- 계산한 판정 심각도를 `findings[].judged_severity`에 남긴다. 초안 값은 무시한다. Markdown 제목은 판정 심각도를 보이고, 초안 값과 다르면 함께 적는다.

### 나머지 수정

- **이름 가림 범위.** 원문 전체에서 한 번 찾은 이름은 원문의 모든 위치(호칭 없는 반복 포함)와 모든 출력(`extract.json`, 보고서, 검색어 기록)에서 가린다. 호칭 앞 공백 하나('김가상 씨')도 허용하되, 뒤에 한글이 없거나 조사가 올 때만 본다('이번 씨앗' 제외). 원문을 읽을 수 없으면 이름 목록을 만들 수 없으므로 `freshness.queries`는 내용 대신 `[원문 미확인 검색어]`로 개수만 남긴다.
- **인용 최소 길이.** 6자는 인용 문자열이 아니라 **인용이 맞은 원문 구간**의 문자·숫자로 센다. 통일 표기가 원문의 식별자 구간 전체에 맞으면 그 글자 수가 그대로 들어가므로, 가린 인용과 가리지 않은 인용이 같은 판정을 받는다('연락처: [전화번호]').
- **전화번호 경계.** 검색어의 숫자를 한 덩어리로 합치지 않는다. 구분자(공백, 대시, 점, 괄호, 슬래시, `+`)로 이어진 숫자 덩어리 열에서 연속한 덩어리 묶음마다 형식을 맞춰 본다. 앞뒤의 연도나 두 번째 번호가 있어도 각 번호를 잡는다. 사전·사후 검사가 같은 함수를 쓴다.
- **출처 링크.** 출처 유효성 판정은 원래 URL로 한다. 보고서(JSON·Markdown)에는 사용자 정보(`user@`)를 빼고, 경로·쿼리·프래그먼트 중 개인정보 형식이나 원문의 이름이 든 부분을 `[가림]`으로 바꾼 표시용 URL을 싣는다(개정 1의 3절 "URL은 두지 않는다"를 대체). 가린 URL은 Markdown에서 링크가 아닌 글자로 보인다.
- **critical 사유의 출처.** 사유마다 출처를 `manual_review.sources`에 남긴다(초안이 쓴 사유는 `draft`, `content_property` 자동 사유는 그 finding ID). critical finding은 초안 사유나 **자기** 자동 사유가 있어야 한다. 다른 finding(보류된 것 포함)의 자동 사유로는 통과하지 못하고 초안 오류다. 자동 사유 자체는 finding이 보류돼도 남는다.
- **보류된 시점 제안.** `timing.related_finding_ids`가 모두 보류되어 비면 자유문 `timing.suggestion`도 빼고 한계에 적는다.
