# ADR 0010: 미디어 위치 형식, 파생 문서 기록, 검토 범위 (보고서 스키마 0.7)

- 상태: 제안(이슈 #44의 PR에서 검토)
- 날짜: 2026-12-13
- 관련: 이슈 #44, ADR 0009(M2 원칙), ADR 0004(`content_property`와 인용 대조), ADR 0005(버전), ADR 0007(종료 코드), 뒤 단계 #45~#49

## 배경

- 발견 사항의 위치는 줄 번호(`location: {line_start, line_end}`)뿐이었다. 보고서의 `input`은 텍스트 파일 하나(경로, 줄 수, 해시)를 전제로 했다.
- 계산 단계는 원문(`--content`)을 다시 읽어 초안·추출본의 해시, 줄 수, 줄 목록, 개인정보 후보를 대조한다. 지정한 줄에 인용이 있는지는 `content_property` 지적만 확인한다(ADR 0009 배경).
- 검토하지 못한 부분을 적는 자리는 한계 목록뿐이었다.
- ADR 0009는 M2의 원칙을 정하고, 필드 이름, 위치 형식, 검토 범위가 부족할 때의 상태를 #44로 넘겼다. 이 ADR이 그것을 정한다. 이번 단계는 미디어 입력을 받지 않는다. `extract_content.py`는 지금처럼 `.srt`, `.vtt`, 이미지, 음성, 영상 확장자를 종료 코드 2로 거절한다.

## 결정

### 1. 위치 형식: `kind`로 네 가지를 구분하고, `kind`가 없으면 줄 위치다

| `location.kind` | 필드 | 뜻 |
|---|---|---|
| 없음 또는 `lines` | `line_start`, `line_end` | 기준 문서의 줄. 0.6까지의 형식 그대로다 |
| `time_range` | `start_ms`, `end_ms` | 원본 미디어의 시간 구간(밀리초 정수) |
| `frame` | `image_id`, 선택 `region` | 영상에서 뽑은 장면 이미지. 프레임 시각은 그 이미지의 `at_ms`다 |
| `image_region` | `image_id`, `region` | 이미지 안의 영역 |

- 이유: 기존 초안의 줄 위치를 한 글자도 고치지 않고 유효하게 두려면 판별자가 없을 때 줄 위치여야 한다. 시간은 정수 밀리초로 둔다. 자막(SRT, VTT)의 정밀도가 밀리초이고, 계산 단계의 산술은 정수 비교뿐이라는 원칙(ADR 0002)을 지킨다.
- 프레임 시각을 위치가 아니라 장면 이미지(`input.media`의 `at_ms`)에 둔 이유: 같은 장면을 가리키는 지적이 여럿일 때 시각이 서로 달라질 수 없고, ADR 0009 결정 3이 화면 지적의 증거로 요구하는 것(이미지 파일의 해시, 프레임 시각, 영역)이 한 항목에 모인다.
- `region`은 `{x, y, width, height}` 픽셀 정수다(왼쪽 위가 0,0).
- 스키마는 `if/then/else`로 종류마다 허용 필드를 나눈다. `oneOf`·`anyOf`는 `narak_lib`의 검사기가 지원하지 않아 쓰지 않았다.

### 2. 입력 종류와 파생 문서: `input`은 늘 인용 대조의 기준 문서다

- `input`(경로, 줄 수, 해시)은 그대로 인용 대조의 기준 문서, 즉 계산 단계가 `--content`로 다시 읽는 텍스트 파일이다. 보고서에서 "무엇을 기준으로 인용을 대조했는가"는 `input.path`로 읽힌다.
- `input.kind`: `text`(기본), `subtitle`, `transcript`, `image`(이미지 속 글자를 옮긴 문서). 없으면 `text`다.
- `input.derived_from`: 다른 도구가 미디어에서 만든 문서의 출처. `media_ids`(원본 미디어), `document_sha256`(도구가 만들었을 때의 문서 해시), `tool`, `tool_version`, `model`, `model_version`(모르면 `null`), `created_at`. `transcript`와 `image`이면 필수다. 자막은 사람이 만들 수도 있어 선택이다.
- `input.media`: 미디어 파일 목록. `id`(`M001` 형식), `kind`(`audio`, `video`, `image`), `path`, `sha256`. 이미지는 `width`, `height`가 필수이고, 영상에서 뽑은 장면 이미지는 `source_id`(영상의 id)와 `at_ms`를 함께 적는다.
- 계산 단계는 `derived_from.document_sha256`이 기준 문서의 해시(`input.sha256`, 원문을 읽었으면 원문에서 다시 만든 값)와 다르면 종료 코드 1로 실패한다(`draft: 파생 문서의 해시(...)`). 도구가 만든 뒤 고친 전사로 검수하는 것을 막는다. 원문을 읽지 못한 실행에서도 선언값끼리 대조해 실패한다.
- 계산 단계는 미디어 파일을 읽지 않는다. `input.media`의 해시와 크기는 초안에 적힌 값이고, 보고서의 한계와 Markdown에 그렇게 적는다. 이미지 파일의 해시를 대조하는 것은 이미지 입력(#46)에서 한다.

### 3. 검토 범위: `coverage`, 새 상태는 만들지 않는다

- `coverage`(선택): `duration_ms`(전체 길이)와 `reviewed_ranges`(본 시간 구간), `scenes_total`(장면 수)과 `scenes_reviewed`(본 장면 수). 두 쌍 중 하나 이상을 적는다. 계산 단계가 `unreviewed_ranges`(보지 않은 구간)와 `complete`를 채운다(초안의 값은 덮어쓴다).
- "범위가 부족하다"의 판정은 계산 단계가 정수 비교로 한다. 본 구간들의 합이 0부터 `duration_ms`까지를 다 덮지 못하거나(겹치는 구간은 합친다), `scenes_reviewed`가 `scenes_total`보다 작으면 부족하다.
- 범위가 부족하고 상태가 `no_material_risk_found`가 될 자리면 `insufficient_evidence`(등급 없음, 신뢰도 low)로 바꾼다. 범위가 부족하다는 한계 문장(보지 않은 구간과 본 장면 수)은 상태와 관계없이 남는다.
- 새 상태를 만들지 않은 이유: `insufficient_evidence`는 이미 "검토하지 못한 부분이 있어 판단을 보류한다"는 뜻으로 쓰인다(검색 미수행, 필수 조사 구간 누락, `social_context` 미검토). 보지 않은 구간이 있다는 것도 같은 종류의 보류다. 상태를 늘리면 요약, 템플릿, 스키마, 평가 사례의 기대 상태가 함께 늘어나는데, 구분해서 얻는 판단이 없다. 이유는 한계 문장과 Markdown의 "입력과 검토 범위" 절이 알린다.
- 찾은 위험은 가리지 않는다: 본 범위에서 `review_required`나 `hold_recommended`가 나왔으면 그대로 둔다. 보지 않은 부분은 위험을 더할 수만 있기 때문이다. 검색을 못 한 경우는 모든 상태를 `insufficient_evidence`로 덮는데(scoring-rubric 1번), 이 점이 다르다. 순서는 검색 미수행과 같은 자리라, 범위가 부족한데 수동 검토 사유만 있으면 `insufficient_evidence`이고 수동 검토 표시는 남는다.
- `coverage`가 없으면 검사하지 않는다(텍스트 입력은 그대로다). 어느 입력 종류에서 `coverage`를 필수로 할지, 장면 수의 상한과 고르는 기준은 #47·#48에서 정한다.

### 4. 인용 대조는 줄 위치에서만 한다

- `content_property` 지적의 위치가 줄이 아니면(시간, 장면, 이미지) 인용을 대조할 수 없으므로 `withheld_findings`로 옮긴다(사유: `위치가 줄(lines)이 아니어서(...) content_property 인용을 대조할 수 없다`). 원문을 읽지 못했을 때 보류하는 기존 규칙과 같은 방향이다. 보류돼도 그 지적의 자동 수동 검토 사유는 남는다(ADR 0004).
- `current_event`와 `textual_ambiguity` 지적은 지금도 인용을 대조하지 않으므로 위치 종류와 관계없이 판정에 남는다.
- 자막 칸을 기준으로 시간 위치의 인용을 대조하는 것은 #45, 화면 지적의 근거 표현과 판정 규칙(ADR 0009 결정 3)은 #46·#49에서 정한다.

### 5. 위치와 범위의 표시

- 시간은 `mm:ss`다. 한 시간 이상이면 `h:mm:ss`로 쓴다(구간은 올린 끝이 한 시간 이상이면 두 값 모두). 구간의 시작은 초 미만을 버리고 끝은 올려, 보이는 구간이 실제 구간을 늘 덮는다(21.3~24.8초는 `00:21-00:25`). 프레임 시각은 버린다. 정확한 값은 JSON의 밀리초다.
- 이미지 위치는 `장면 00:42 M002 \`scene.png\` 영역 x 880, y 40, 360x120px`, `이미지 M003 \`thumbnail.png\` 영역 …`처럼 파일과 영역으로 보인다.
- Markdown 보고서는 미디어 형식(`input.kind`가 text가 아님, `derived_from`, `media`, `coverage` 중 하나)이 있을 때만 공개 타이밍 다음에 "입력과 검토 범위" 절을 쓴다. 결과 요약은 `coverage`가 있을 때만 "검토 범위: 전체 / 일부만" 줄을 더한다. 텍스트 입력의 보고서와 요약은 바뀌지 않는다.

### 6. 버전: `schema_version` 0.7, 0.6 초안은 고치지 않고 받는다

- 보고서 형식이 바뀌어 `schema_version`을 0.7로 올린다(ADR 0005 2절). 스킬 버전(`VERSION`)은 릴리스 커밋에서 MINOR를 올린다(ADR 0005 3절). 이 변경에서는 바꾸지 않는다.
- ADR 0005에는 이전 버전의 초안을 어떻게 다룰지가 없다. 0.7은 0.6에 선택 필드만 더했으므로 0.6 초안은 내용 그대로 0.7 초안으로 유효하다. 그래서 `calculate_status.py`는 `schema_version`이 0.6인 초안을 고치지 않고 받아 0.7 보고서를 쓴다(`narak_lib.LEGACY_DRAFT_SCHEMA_VERSIONS`). 0.5 이하는 이전처럼 스키마 오류(종료 코드 1)다.
- `generate_report.py`는 현재 버전(0.7) 보고서만 받는다. 0.6 보고서는 `calculate_status.py`에 초안으로 다시 넣으면 0.7 보고서가 된다(보고서를 초안으로 다시 계산해도 결과가 같다는 기존 성질).
- `extract_content.py`의 초안 뼈대는 0.7을 쓰고, 미디어 필드를 넣지 않는다.

## 새 필드의 가림과 검증

보고서의 사람용 문자열은 `calculate_status.mask_tree`가 개인정보 후보를 가린다. 아래에서 "가림"은 그 처리를 그대로 거친다는 뜻이다.

| 필드 | 가림 | 계산 단계의 검증 |
|---|---|---|
| `location.kind`, `input.kind`, `media[].kind` | 거침(고정 열거값이라 바뀌지 않음) | 스키마 열거값 |
| `start_ms`, `end_ms`, `at_ms`, `duration_ms`, `scenes_*`, `region.*`, `width`, `height` | 해당 없음(정수) | 스키마의 최솟값, 시작 < 끝, `coverage.duration_ms` 이하(있을 때), 영역이 이미지 크기 안, 본 장면 ≤ 장면 수 |
| `image_id`, `source_id`, `media[].id`, `derived_from.media_ids` | 거침(`M000` 형식이라 바뀌지 않음) | 형식, 참조 대상이 있는지와 종류(이미지, 영상), id 중복 |
| `media[].path` | 거침 | 비어 있지 않은지만 |
| `media[].sha256`, `derived_from.document_sha256` | 하지 않음(`_NO_MASK_KEYS`. 64자리 16진수 형식만 통과) | 형식. `document_sha256`은 기준 문서의 해시와 대조. 미디어 해시는 대조하지 않음(파일을 읽지 않는다) |
| `derived_from.created_at` | 하지 않음(`_NO_MASK_KEYS`. 시간대 있는 RFC 3339 시각만 통과) | 형식 |
| `derived_from.tool`, `tool_version`, `model`, `model_version` | 거침 | `tool`이 비어 있지 않은지만. 실제로 그 도구와 모델로 만들었는지는 확인하지 못한다 |
| `coverage.unreviewed_ranges`, `coverage.complete` | 해당 없음(계산 값) | 계산 단계가 만든다 |
| 새 자동 한계 문장 3개(범위 부족, 파생 문서, 미디어 미대조) | 하지 않음(`ToolText`. 서식 자리에는 정수 밀리초로 만든 시간 표시와 정수만 들어간다) | 해당 없음 |

검증하지 못하는 것(미디어 해시, 크기, 도구 기록, 본 구간·장면 수의 진위)은 보고서의 한계와 Markdown에 "초안에 적힌 값"으로 적는다.

## 정하지 않은 것

- ADR 0009가 소유자에게 남긴 두 질문(에이전트의 모델이 이미지를 직접 읽는 것, 기계 인식 결과에서 찾은 식별자로 공개 보류까지 올리는 것)은 정하지 않았다. 이 ADR은 그 답이 있어야만 정할 수 있는 필드를 만들지 않았다. `derived_from.tool`은 누가 문서를 만들었는지 기록할 뿐 그 도구가 허용되는지를 말하지 않는다.
- 지금 판정 규칙은 입력 종류를 보지 않는다. 그래서 줄 위치의 `personal_information` 인용 범위에 확정 식별자가 있으면 기준 문서가 기계 전사여도 이전처럼 코드가 입증한 것으로 본다. 이것은 main에서 전사를 텍스트로 넣었을 때와 같은 동작이고, 바꿀지는 위 두 번째 질문의 답에 달려 있다.
- 장면 이미지를 뽑은 도구의 기록(장면 추출 도구, 버전)은 두지 않았다. #48에서 필요하면 더한다.
- 어느 입력 종류에서 `coverage`를 필수로 할지(#47, #48), 자막의 무음 구간을 본 구간으로 칠지(#45).

## 뒤 단계가 이 형식을 쓰는 방법

- #45 자막: `extract_content.py`가 자막을 읽어 칸마다 본문과 시간을 낸다. `input.kind: subtitle`, 지적의 위치는 `time_range`다. 계산 단계가 자막 칸 기준으로 인용을 대조하게 되면 4절의 보류 규칙을 그 대조로 바꾼다. 보고서의 시간 표시는 5절을 그대로 쓴다.
- #46 이미지: 이미지는 `input.media`(`kind: image`, 크기)에, 옮겨 적은 글자 문서는 `input.kind: image`와 `derived_from`에 적는다. 화면 지적은 `image_region` 위치로 적고, 이미지 파일의 해시 대조와 화면 지적의 판정 규칙을 더한다.
- #47 오디오: 외부 도구의 전사를 `input.kind: transcript`, `derived_from`(원본 음성의 `media`, 도구, 모델, 시각)으로 받는다. 완료 기준 ②(해시와 인식 도구가 보고서에 남는다)는 이 필드로 채운다.
- #48 영상: 전사는 #47과 같고, 장면 이미지는 `source_id`와 `at_ms`가 있는 `media`로, 화면 지적은 `frame` 위치로 적는다. 검토 범위는 `coverage`(전체 길이, 본 구간, 장면 수)로 적고, 범위가 부족하면 3절에 따라 "위험 없음"이 나오지 않는다(완료 기준 ②).
- #49: 미디어 위험 유형을 근거 유형에 연결할 때 위치 종류(`frame`, `image_region`)를 쓴다.

## 결과

- `schemas/report.schema.json`(0.7), `calculate_status.py`(검증, 보류, 검토 범위, 0.6 초안), `generate_report.py`와 `templates/report.md`(표시), `narak_lib.py`(버전 상수, 시간 표시)를 바꿨다.
- 합성 예시 `examples/media-format.*`가 네 위치 형식, 파생 문서, 미디어, 검토 범위를 모두 쓴다. 미디어 파일과 해시, 도구 이름은 지어낸 값이다.
- 텍스트 입력의 보고서는 `schema_version` 말고는 main과 같다. `tests/fixtures/report-v0.6/`에 main이 만든 보고서를 두고 `tests/test_media_format.py`가 비교한다.
