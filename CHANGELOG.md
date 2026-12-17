# 변경 기록

사용자에게 보이는 변경을 버전별로 적는다. 형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를, 스킬 버전은 [SemVer](https://semver.org/lang/ko/)를 따른다. 스킬 버전(`VERSION`)과 보고서 `schema_version`의 관계, 버전을 올리는 규칙은 [ADR 0005](docs/adr/0005-versioning.md)에 있다.

## [Unreleased]

### 추가

- MIT 라이선스 전문(`LICENSE`)을 더하고 README에 라이선스를 밝혔다. ([#12])
- 스킬 버전을 `VERSION` 파일에 두고 이 변경 기록을 만들었다. 버전 규칙은 ADR 0005에 있고, `tests/test_version.py`가 `VERSION`과 이 파일의 첫 번째 릴리스 제목(코드 블록 밖의 `## [x.y.z] - YYYY-MM-DD`)이 같은지, 그 제목의 형식과 날짜가 맞는지 확인한다. ([#12])
- `generate_report.py`가 성공하면 사용자에게 그대로 전할 결과 요약(상태, 등급, 수동 검토, 공개 직전 재검사, 마지막 줄의 면책 문구)을 낸다. 요약에는 경로 같은 자유 입력을 넣지 않는다. `SKILL.md` 5단계는 이 요약을 고치지 말고 최종 응답에 넣게 한다. 면책 문구는 `generate_report.DISCLAIMER` 한 곳에 두고 Markdown 보고서도 같은 문장을 쓴다(보고서 내용은 그대로다). ([#17], [#26], ADR 0006)
- Claude Code·Codex 플러그인 매니페스트(`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json`)를 더했다. 저장소를 받은 폴더를 마켓플레이스로 추가해 `claude plugin install narak-detector@narak-detector`나 `codex plugin add narak-detector@narak-detector`로 설치한다. 플러그인으로 설치하면 스킬 이름은 `narak-detector:narak-detector`로 보인다. 두 매니페스트의 `version`은 `VERSION`과 같아야 하고 `tests/test_version.py`가 확인한다. 버전의 원본은 ADR 0005의 계획과 달리 계속 `VERSION`이다. 설치와 스킬 목록은 격리한 설정 폴더에서 확인했고, 에이전트가 플러그인의 스킬을 골라 실행하는 것은 확인하지 않았다. ([#13], ADR 0008)
- `tests/test_skill_folder.py`가 스킬 폴더에 허용한 폴더와 파일만 있는지, 스킬 폴더만 복사해도 스크립트가 보고서까지 만드는지 검사한다. ([#13])
- M2(미디어 입력)의 원칙을 ADR 0009에 적었다: 음성 인식과 장면 추출은 스킬 밖의 도구가 하고 스킬은 그 결과(시간 정보가 붙은 전사, 장면 이미지)만 받는다, 스킬은 공개 전 미디어를 클라우드 인식 서비스에 보내지 않는다, 화면을 보고 낸 지적은 수동 검토로 보내고 단독으로 공개 보류를 만들지 않는다, 단계 순서는 자막 파일 → 이미지 → 오디오 → 자막 없는 영상이다. `docs/ROADMAP.md`의 M2를 작업·인수 조건 표(#44~#49)와 단계별 미지원 안내 표로 풀어 썼다. 문서만 바뀌었고, 스킬은 여전히 이미지·영상·음성 파일을 지원하지 않는다. ([#43])
- 보고서 스키마 0.7에 미디어 입력용 형식을 더했다. 위치는 `location.kind`로 줄(생략하면 지금과 같은 줄 위치), 시간 구간(`time_range`, 밀리초), 장면(`frame`, 영상에서 뽑은 장면 이미지), 이미지 영역(`image_region`)을 구분한다. 인용 대조의 기준 문서가 무엇인지는 `input.kind`(`text`, `subtitle`, `transcript`, `image`)와 `input.derived_from`(원본 미디어, 파생 문서의 해시, 만든 도구·모델과 버전, 만든 시각)에, 미디어 파일은 `input.media`에, 검토 범위는 `coverage`(전체 길이와 본 구간, 장면 수와 본 장면 수)에 적는다. `calculate_status.py`가 새 값을 검증한다(시작 < 끝, 전체 길이 안, 영역이 이미지 크기 안, 참조와 종류, id와 `derived_from.media_ids`의 중복, 경로·도구·모델 이름의 줄바꿈과 제어 문자, id·해시 끝의 줄바꿈, `created_at`의 소수 초 6자리 초과). 파생 문서의 해시가 기준 문서와 다르면 종료 코드 1(`draft: 파생 문서의 해시(...)`)로 끝난다. 원문 파일을 읽어 해시를 대조했는지는 계산 단계가 `input.derived_from.document_verified`에 채우고(초안 값은 덮어쓴다) Markdown이 그 값으로 "확인함"이나 "확인하지 못함"을 쓴다. 한계에도 대조했는지, 읽지 못해 초안과 추출본에 적힌 해시끼리만 같은지를 나눠 적고(초안 한계에 이 두 문장과 글자가 똑같은 항목이 있으면 받지 않는다), 도구·모델·버전·만든 시각과 검토 범위는 초안에 적힌 기록이라 확인하지 못했다고 적는다. 검토 범위가 부족하면(본 구간이 전체를 덮지 못하거나, 본 장면 수가 모자라거나, 음성·영상이 있는데 시간 범위를 적지 않았으면) `no_material_risk_found` 대신 `insufficient_evidence`이고, 보지 않은 구간(`coverage.unreviewed_ranges`)과 한계 문장을 남긴다. 판정 심각도만으로 `review_required` 이상이면 그대로다. 판정 심각도로는 `no_material_risk_found`일 자리는 수동 검토 사유가 있어도 범위가 부족하면 `insufficient_evidence`가 된다(수동 검토 표시는 남는다). 범위 부족만으로 판단을 보류했으면 상태 설명이 "빠진 구간·장면을 검토한 뒤 재검사"다. 위치가 줄이 아닌 `content_property` 지적은 인용을 대조할 수 없어 보류된다. 위치가 장면이나 이미지 영역인 지적은 근거 유형과 관계없이 수동 검토로 넘어가고(사유는 `other_critical`, `content_property` 지적은 그 property의 자동 사유) 판정 심각도가 high로 제한되어, 그 지적만으로는 `hold_recommended`가 되지 않는다(ADR 0009 결정 3). Markdown 보고서는 미디어 형식이 있을 때만 "입력과 검토 범위" 절을 쓰고, 시간은 `mm:ss`(한 시간 이상이면 `h:mm:ss`), 이미지 위치는 파일과 영역으로 보인다. 계산 단계가 채우는 값이 없으면(계산하지 않은 초안) "계산되지 않음"으로 쓴다. 결과 요약은 `coverage`가 있거나 음성·영상이 있을 때만 "검토 범위" 줄을 더한다. 미디어 파일의 해시와 크기는 초안에 적힌 값이며 대조하지 않는다고 한계에 적는다. 합성 예시는 `examples/media-format.*`다. 미디어 파일 입력은 여전히 지원하지 않는다(#44 당시 `extract_content.py`는 자막·이미지·음성·영상을 종료 코드 2로 거절했다. 자막 파일은 아래 #45 항목부터 받는다). 텍스트 입력의 보고서, 표준 출력, 표준 오류, 종료 코드는 `schema_version` 말고는 그대로다(main이 만든 보고서와 비교하는 회귀 테스트 `tests/test_media_format.py`). ([#44], ADR 0010)
- 자막 파일(SRT `.srt`, VTT `.vtt`) 입력을 받는다. `extract_content.py`가 칸마다 본문과 시간 구간을 뽑아 추출본의 `cues`에 적고(태그는 지우고 `<v 화자>`의 화자는 따로 둔다. VTT의 머리말과 `NOTE`, `STYLE`, `REGION` 블록은 건너뛴다), 초안 뼈대에 `input.kind: subtitle`을 적는다. 번호 줄과 시간 줄에서는 개인정보 후보를 찾지 않는다(시간 줄 뒤의 칸 설정 글에서는 찾는다). 본문과 화자 이름은 태그·문자 참조가 있던 자리를 식별자의 경계로도 보아 표시 글의 구간으로 찾으므로, 태그를 지운 뒤 앞 숫자와 붙는 번호(`1<i>010-1234-5678</i>`)도 찾아 한 번 세고 가리며, 계산 단계의 인용 대조도 같은 구간을 쓴다. 가리고 남은 글자를 다시 찾아, 전화번호 바로 뒤에 태그로 붙은 긴 이메일처럼 맞닿아 겹친 후보도 가린다(칸 이름 등 본문이 아닌 줄도 같다). 태그 속성에만 든 값은 후보로 센다. 지적의 위치는 시간 구간이고, 계산 단계가 `content_property` 인용을 그 구간 안에 온전히 든 칸의 본문으로 대조해 없으면 근거 부족으로 뺀다(여러 칸에 걸친 인용은 그 칸들을 모두 덮는 구간이면 맞는다). 보고서의 한계에 "자막 파일의 글자를 기준으로 검토했고 영상의 화면과 소리는 보지 않았다"는 문장이 자동으로 들어간다. 형식이 깨진 자막 파일(VTT 첫 줄이나 건너뛰는 블록 안의 `-->`, 유니코드 범위를 넘는 숫자 문자 참조 포함)은 `extract_content.py`와 `search_support.py check-queries`에서 종료 코드 2, `calculate_status.py`의 원문에서는 종료 코드 1로 한 줄 오류가 되고, 오류에 자막 본문을 싣지 않는다. `check-queries --content <자막>`은 계산 단계의 사후 검사와 같은 글(태그·문자 참조를 푼 본문과 화자 이름을 덧붙인 원문)로 검사하고 거절한 검색어의 이름도 그 글로 가린다. 자막 파일 입력은 사람이 쓴 자막만 받는다: `input.kind`가 `subtitle`이 아니거나 `derived_from`이 있거나 줄 위치를 쓴 자막 초안은 계산 단계가 거절한다(기계 인식 전사는 #47). 합성 예시 `examples/subtitle.*`, `examples/subtitle-live.*`를 더했다. 텍스트·Markdown 입력의 출력은 바뀌지 않았다(`tests/test_text_regression.py`). 보고서 스키마는 바뀌지 않았다. ([#45], ADR 0011)
- ADR 0009에 소유자 결정 두 가지(2026-12-13)를 옮겨 적었다: 호스트 에이전트의 모델이 이미지를 직접 읽는 것은 허용하고, 기계 인식 결과에서 찾은 식별자는 가리고 수동 검토로 보낸다(사람이 원본을 확인한 기록이 있으면 공개 보류). 두 번째 결정의 판정 규칙은 아직 구현하지 않았다(#46, #47). ([#45], [#46])
- 이미지(썸네일, 카드뉴스, 사진) 입력을 받는다. 이미지 속 글자와 장면은 호스트 에이전트의 모델이 직접 보고, 글자는 문서로 옮겨 적는다. `extract_content.py <옮겨 적은 문서> --image <이미지> …`가 이미지마다 파일 이름(폴더 경로 없이), SHA-256, 크기, 가로·세로, 형식, 메타데이터 종류를 추출본의 `images`에 적고 초안 뼈대에 `input.kind: image`와 `derived_from`을 적는다. 형식은 파일 머리의 서명으로 정하고 PNG와 JPEG만 받는다. GIF, WebP, BMP, TIFF, HEIF·AVIF, 애니메이션 PNG, 확장자가 서명과 맞지 않는 파일, 정해 둔 구조가 깨진 파일(PNG 덩어리의 길이·CRC, IHDR·IDAT·IEND, JPEG 화상 자료 앞 자리의 길이와 SOF. 화상 자료 자체는 읽지 않아 그 안이 깨진 파일은 받는다), 20MiB보다 큰 파일, 제어 문자·줄 구분 문자가 든 파일 이름, 이미지가 아닌 파일은 종료 코드 2와 `오류: 이미지 파일을 받을 수 없다: <사유> (<경로>)` 한 줄로 끝난다. 메타데이터(EXIF의 촬영 위치·기기·시각, 작성자, XMP, IPTC 등)는 있는지와 종류만 적고 값은 적지 않으며, 있으면 수동 검토 사유 `personal_information`이 들어간다. 읽다 깨진 EXIF는 `exif_unreadable`로 적고, 해석하지 않는 자료(XMP·IPTC·제조사 자료의 내용, JPEG 화상 자료 뒤, EXIF 값 자체의 유효성, 색 프로필과 JFXX 안쪽)는 보고서 한계에 "해석하지 않았다"로 적는다. `calculate_status.py --image`가 이미지를 다시 읽어 추출본과 대조하고, 추출 뒤 이미지가 바뀌었으면 종료 코드 1이다(넘기지 않았거나 읽지 못하면 표준 오류의 경고와 한계). 추출본의 `images` 모양이 맞지 않으면 한 줄 오류와 종료 코드 1이다. `--image`는 옮겨 적은 문서 전체를 기계가 옮겨 적은 글로 다루게 하며, 스크립트는 그 문서가 이미지에서 나왔는지 검증하지 못한다. 화면 지적(`image_region`)은 critical이어도 판정 심각도 high와 수동 검토 사유를 받아 그것만으로 공개 보류가 되지 않는다. 옮겨 적은 글자에서 찾은 전화번호·이메일·주민등록번호도 가리고, 그 식별자가 인용 범위에 든 지적은 근거 유형과 관계없이 수동 검토로 보내며(판정 심각도 high. 인용이 범위 안 여러 곳에 맞으면 그중 한 곳이라도, 인용이 맞지 않으면 지정한 줄 전체, 인용 글자에 통일 표기가 있으면 위치가 어긋나도 해당하고, 지정한 줄에서 맞지 않는 인용이 문서의 다른 자리에서 식별자에 맞아도(별표로 가렸거나 띄어 쓴 번호, 그 인용은 가려 내보낸다) 해당하고, 원문 없이 추출본의 후보와 줄 글자로 식별자가 없다고 확인하지 못해도 같다. 원문 없이 계산하면 대조를 추측하지 않아, 인용에 별표 같은 가림 표시가 있거나 지정한 줄의 추출본 글자와 그대로 맞지 않거나 다른 줄에도 맞는 지적도 사람 확인 없이는 high다(원문이 없으면 사람 확인이 늘어난다). 이미지 입력의 `pii_candidates` 형식이 틀리면 종료 코드 1), 지적에 사람이 원본을 확인한 기록 `human_check`(`media_id`, `media_sha256`, `checked_by`)가 있으면 critical이고 다른 판정 요건이 맞을 때 공개 보류가 될 수 있다(계산 단계는 기록의 진위와, 그 식별자가 기록이 가리키는 이미지에 있는지를 검증하지 못한다). 보고서에 "에이전트가 본 결과이며, 사람이 그 장면을 확인해야 한다"는 한계가 자동으로 들어간다. `SKILL.md`는 이미지 절차, 옮겨 적는 문서 형식, 가린 사본 안내, 에이전트가 스스로 확인했다고 적지 않는다는 지침을 담았다. 합성 예시 `examples/image-card.*`, `examples/image-photo.*`와 그 이미지를 만드는 `tools/make_image_examples.py`를 더했다. 사람이 쓴 텍스트와 자막의 판정은 바뀌지 않았다(`tests/test_text_regression.py`의 18개·4개 사례, 자막 테스트). ([#46], ADR 0013)

### 변경

- **형식 변경**: 보고서 `schema_version`이 0.8이 되었다. 이미지 미디어에 `format`, `size_bytes`, `metadata_kinds`, `file_verified`(계산 단계가 채운다)가, 발견 사항에 `human_check`가 더해졌다. 0.6·0.7 초안은 이전처럼 받고 0.8 보고서를 낸다. 다만 추출본에 `images`가 없는 `input.kind: image` 초안은 이전에는 텍스트와 같이 판정했고 이제는 초안 오류(종료 코드 1)다. 텍스트·자막 예시 보고서는 `schema_version` 한 줄만 바뀌었다. 지원하지 않는 확장자의 오류 문구가 "텍스트, Markdown, 자막(SRT, VTT)과 이미지(PNG, JPEG, --image)만 다룬다 (영상·음성은 M2의 다음 단계)"로 바뀌었고, 이미지를 위치 인자로 넘기면 `--image`로 넘기라는 오류(종료 코드 2)가 나온다. ([#46], ADR 0013)
- **동작 변경**: 보이는 글자 검사가 한글 채움 문자(U+115F, U+1160, U+3164, U+FFA0)와 변형 선택자(U+FE00~FE0F 등)도 보이지 않는 글자로 본다. 그런 문자만 있는 `human_check.checked_by`, 출처의 제목·관련 근거 설명은 빈 값으로 거절되고, 그런 검색어는 실제로 보낸 검색어로 세지 않는다. 글자가 함께 있으면(`확인 ✔️`) 그대로다. ([#46])
- **동작 변경**: 텍스트·Markdown 입력도 개인정보를 가리고 남은 글자를 다시 찾아 가린다(자막과 같은 함수). 띄어 쓴 전화번호 바로 뒤에 붙은 이메일(`전화 010 1234 5678sample…@example.invalid 문의`)이 `전화 [전화번호][이메일] 문의`로, 공백 없이 이어 쓴 국제형 번호 두 개(`+82 10 1234 5678+82 10 1234 5678`)가 `[전화번호][전화번호]`로 가려지고, `pii_candidates`도 가린 것과 같게 센다(이전에는 주소나 두 번째 번호가 그대로 남고 후보 1개였다). 원문에서 찾은 이름을 나머지 자리에서 바꾼 뒤 새로 생기는 이름 후보(`김별씨 김별김봄씨`의 `김봄`, `김가상 씨김별`의 `김가상`)도 텍스트와 자막 모두 가린다. 그래서 추출본, 보고서, 오류 줄의 글에 탐지를 다시 돌려도 통일 표기 밖에 후보가 없다(이름 치환까지 마친 출력 기준). 이름 치환은 원문 조각에서만 해서, 원문의 이름이 `이메일`처럼 통일 표기의 글자와 겹쳐도 가림이 넣은 `[이메일]`은 깨지지 않는다(자막의 같은 겹대괄호도 고쳐진다). 계산 단계의 인용 대조도 같은 구간을 써서, 시험한 사례에서는 바뀐 추출본을 그대로 인용한 개인정보 지적이 남는다(호칭 없이 되풀이된 이름과 원문에 처음부터 있던 통일 표기 글자를 포함한 인용은 이전처럼 빠진다). 검색어 기록(`check-queries`의 거절 목록, 보고서의 `freshness.queries`)의 가림은 바뀌지 않았다. `pii_candidates`는 원문 줄에서 찾은 구간만 세고 이름 치환 뒤에 가린 이름은 세지 않는다. 맞닿은 식별자나 이름 치환 뒤 후보가 없는 텍스트의 출력은 바뀌지 않는다(`tests/test_text_regression.py`의 18개 사례). 숫자로 바로 붙은 두 번호(`010 1234 5678010 1234 5678`)와 이어 붙인 두 이메일의 `@example.invalid`는 여전히 남는다(탐지 규칙의 한계). 스키마, 종료 코드, 판정 규칙은 그대로다. ([#60], [#61], ADR 0012)
- 개인정보를 가리고 남은 글자를 다시 찾는 단계가 재귀 없이 돌고, 하나씩 드러나는 사슬의 뒷부분을 다시 훑지 않는다. 자막 한 줄에 국제형 번호 1,000개를 공백 없이 이은 파일(16,000자)이 `RecursionError`(종료 코드 2) 대신 종료 코드 0으로 가려진다. 로컬에서 그런 줄 16만 자가 약 0.2초였다(이전에는 1만 2,800자에 약 2.2초). ([#61], ADR 0012)
- **동작 변경**: `extract_content.py`가 `.srt`, `.vtt`를 거절하지 않고 자막으로 읽는다(위 "추가"). 지원하지 않는 확장자(이미지·음성·영상 등)의 오류 문구가 "텍스트, Markdown, 자막(SRT, VTT)만 다룬다 (이미지·영상·음성은 M2의 다음 단계)"로 바뀌었다. 종료 코드는 그대로 2다. `calculate_status.py`는 초안의 `input.path`가 `.srt`, `.vtt`면 원문을 자막으로 다시 읽는다. ([#45])
- **동작 변경**: 스킬 파일(`SKILL.md`, `references/`, `scripts/`, `schemas/`, `templates/`, `examples/`)을 `skills/narak-detector/`로 옮겼다. 테스트, 문서, CI는 저장소 루트에 남는다. 스크립트와 `SKILL.md`의 내용은 그대로이고, 같은 입력의 출력(파일, 표준 출력, 표준 오류, 종료 코드)은 실행 시각(`analyzed_at`)을 빼면 옮기기 전과 바이트 단위로 같다. 저장소 루트에 `SKILL.md`가 없어져 예전 README의 설치(저장소 전체를 `~/.claude/skills/narak-detector`나 `.agents/skills/narak-detector`에 clone)는 그대로 맞지 않는다. 그렇게 설치한 폴더에서 `git pull`을 하면 Claude Code 2.1.346(개인 스킬 폴더)은 그 폴더를 스킬 폴더 플러그인으로, codex-cli 0.177.3(프로젝트 `.agents/skills`)은 안쪽의 `skills/narak-detector/SKILL.md`를 찾아 계속 불렀지만 스킬 이름이 `narak-detector:narak-detector`로 바뀐다. Claude Code 프로젝트 스킬 폴더와 이보다 오래된 호스트는 확인하지 않았다. clone을 스킬 폴더 밖으로 옮기고 `skills/narak-detector`를 복사하거나 플러그인으로 다시 설치하기를 권한다(README "예전 방식에서 옮기기"). 지난 기록 속 경로가 어디로 옮겨졌는지는 ADR 0008에 있다. ([#13], ADR 0008)
- **동작 변경**: `search_support.py`에서 입력 파일(`--content`, `--draft`, 출처 JSON)을 읽을 수 없으면 트레이스백과 종료 코드 1 대신 `오류: 파일을 읽을 수 없다: <경로> (<사유>)` 한 줄과 종료 코드 2로 끝난다. UTF-8이 아닌 파일은 이전에도 종료 코드 2였고, 오류의 첫머리와 사유만 위 형식으로 바뀌었다. 종료 코드 1은 `check-queries`의 검색어 거절에만 쓴다. 2의 원인은 표준 오류 첫머리(`오류: 파일을 읽을 수 없다: `, `usage:`, 그 밖의 `오류: `)로 가린다. 한글이 든 인자 오류도 UTF-8로 나온다. 나머지 경로와 다른 스크립트도 아래 [#28] 항목에서 같은 규칙을 따른다. ([#22], [#26], ADR 0006)
- **동작 변경**: `generate_report.py -o <파일>`이 표준 출력에 위 결과 요약을 낸다(이전에는 아무것도 내지 않았다). `-o`를 생략하거나 `-o -`이면 표준 출력은 이전과 같은 Markdown뿐이고 요약은 표준 오류로 나온다. ([#17], [#26])
- **동작 변경**: 네 스크립트의 종료 코드를 한 규칙으로 맞췄다: 0 성공, 1 그 스크립트가 맡은 검사에서 걸림(`check-queries`의 검색어 거절, `calculate_status.py`의 초안 검증 실패 `draft: `, `generate_report.py`의 스키마 실패 `schema: `), 2 실행 오류. 트레이스백과 종료 코드 1로 끝나던 경우(`calculate_status.py`·`generate_report.py`의 입력 파일 없음, 잘못된 JSON, UTF-8 아님, 출력 경로 오류, `search_support.py windows`·`normalize`의 초안 키 없음과 `normalize -o` 쓰기 실패, `extract_content.py`의 읽기 권한 없음과 출력 경로 오류)는 `오류: `로 시작하는 한 줄과 종료 코드 2로 끝난다. 출력 경로 오류와 끊긴 파이프에는 새 첫머리 `오류: 파일을 쓸 수 없다: `를 쓴다. `오류: ` 줄, `draft: `·`schema: ` 진단, 인자 오류의 `error:` 줄은 개인정보 후보(경로에 든 것 포함)를 통일 표기로 가린다. 그 밖의 입력값은 진단에 실릴 수 있다. JSON 형식 오류는 위치만 적는다. `calculate_status.py`의 원문 경고와 참고는 보고서를 쓴 뒤에만 나온다(실패하면 진단 줄만 남는다). ([#28], ADR 0007)
- **동작 변경**: `search_support.py normalize`는 출처 JSON이 배열이 아니면(`{}`, `{"a": 42}` 포함) 빈 결과나 제외 목록으로 성공하지 않고 종료 코드 2로 끝난다. ([#28])
- `extract_content.py`의 오류 문구가 다른 스크립트와 같은 첫머리로 바뀌었다(`입력 파일이 없다: `, `추출 실패: `, `공개 시각 오류: ` → `오류: 파일을 읽을 수 없다: `, `오류: 공개 시각(--publish-at)을 읽을 수 없다: ` 등). 이 경우의 종료 코드는 이전에도 2였다. `-o`나 `--draft-out`에 이미 있는 폴더를 주면 아무것도 쓰기 전에 끝난다. 파일 출력을 모두 쓴 뒤에 표준 출력을 쓰므로, 한 출력이 표준 출력이고 다른 파일을 쓰지 못하면 표준 출력은 비어 있다(이전에는 JSON을 표준 출력에 쓴 뒤 실패할 수 있었다). **동작 변경**: 두 출력이 둘 다 표준 출력이거나(`--draft-out -`만 준 경우) 같은 파일이면 종료 코드 2로 거절한다. 이전에는 JSON 두 개를 이어 쓰거나 한쪽을 덮어쓰고 0으로 끝났다. 한글이 든 인자 오류도 UTF-8로 나온다. ([#28])
- `SKILL.md` 2단계의 `check-queries` 예시가 검색어 목록 앞에 `--`를 넣는다. 없으면 `--help`처럼 `-`로 시작하는 검색어를 argparse가 옵션으로 읽어, 검사하지 않고 도움말과 종료 코드 0으로 끝났다. 통과 조건을 "종료 코드 0이고 표준 출력이 `{"ok": true, "problems": []}`"로 적었다. ([#30])
- README와 ROADMAP의 옛 내용을 고쳤다. 보고서 스키마 버전은 손으로 적지 않고 스키마 파일의 `schema_version`을 가리킨다. Codex 설치 위치는 2026-12-09 E2E에서 확인한 프로젝트의 `.agents/skills/narak-detector`로 고치고 실행 확인 사실을 적었다. ADR 목록은 `docs/adr/` 폴더 링크로 바꿨다. ROADMAP의 호출 확인과 E2E 상태도 그 기록에 맞췄다. ([#18])
- **지침 변경**: `SKILL.md`의 중복과 어긋난 지시를 정리했다. 작업 폴더 이름은 입력 파일 이름에서 마지막 확장자를 뺀 것으로 정했다(`spend-10m.md` → `narak-reports/spend-10m/`). 근거 유형 셋 중 어느 것에도 연결할 수 없는 후보는 초안에 넣지 않고, 연결했지만 계산 단계가 근거 부족으로 보류한 지적은 고칠 수 없으면 지우지 말고 보류된 채로 알린다. 근거 유형의 자세한 조건은 `references/risk-taxonomy.md`에만 두고, 검색 실패 처리를 한 곳으로 모으면서 검색이 실패해도 실제로 보낸 검색어는 `freshness.queries`에 그대로 기록하게 하고(보낸 검색어가 없을 때만 빈 목록), 참고 문서마다 읽을 시점을 표로 적었다. "MVP 범위 밖", "M2 범위" 같은 내부 용어를 뺐다. ([#19])
- README와 `SKILL.md`(description과 원칙)에 한국어 콘텐츠·한국 공개 환경 기준임을 밝혔다. 개인정보 후보 감지는 이메일 말고는 한국 형식만 알고, 기준 시간대를 아는 지역은 KR 하나다. 초안의 `market`이 KR이 아니면 `calculate_status.py`가 보고서의 한계(`limitations`, Markdown의 "한계" 절)에 "개인정보 후보 감지와 맥락 조사 기준은 한국 기준"이라는 한 줄을 더한다. KR이면 보고서는 이전과 같다. 보고서 형식(`schema_version`)은 그대로다. ([#21])
- **지침 변경**: `SKILL.md` description 끝에 쓰지 않는 경우(남의 글·발언에서 공격할 거리를 찾는 용도, 이미지·영상·음성 파일)를 넣었다. 지금까지는 본문에만 있어 스킬이 불린 뒤에야 읽혔다. 불러야 할 요청 3개와 부르지 말아야 할 요청 3개로 Claude Code의 호출 여부를 확인한 기록은 `docs/eval/skill-trigger-2026-12-13.md`에 있다. ([#20])
- `SKILL.md`에서 서로 다른 지침을 여럿 묶은 긴 문단 셋(2단계 `check-queries`, 4단계 후보 처리, 5단계 종료 코드)을 지침 단위로 나눴다. 문장과 순서는 그대로다. `SKILL.md`의 한 줄이 400자를 넘으면 테스트가 실패한다. ([#19])
- README 첫 화면을 바꿨다. 스킬이 하는 일, 입력 한 줄과 예시 보고서 발췌(상태, 발견 사항 F001, 수정안), 빠른 설치(Claude Code 개인 스킬로 복사), "하지 않는 일"(안전 보증 아님, 이미지·영상·음성 미지원, 한국어·한국 공개 환경 기준, 남의 콘텐츠 공격 용도 아님, 추적 코드 같은 기술적 점검 안 함)을 앞에 두었다. 앞 문단에 섞여 있던 제한 사항은 내용 그대로 "하지 않는 일"로 옮겼고, 명세·로드맵·ADR 링크는 "개발 문서" 절로 내렸다. 발췌는 `skills/narak-detector/examples/`의 파일에서 줄 그대로 옮겼고, 원본과 어긋나면 `tests/test_readme.py`가 실패한다. 나머지 절의 내용은 그대로다. ([#16])
- **지침 변경**: `generate_report.py -o <파일>`이 `오류: 파일을 쓸 수 없다: - (<사유>)`(경로가 `-`)로 끝나면 Markdown 파일은 이미 다 쓰였고 결과 요약만 표준 출력에 쓰지 못한 것이다. README의 종료 코드 설명과 `SKILL.md` 5단계에 경로나 입력을 고치지 말고 생성된 파일을 확인한 뒤 요약을 받을 표준 출력을 복구해 다시 실행하라고 적었다. `SKILL.md` 2단계의 "위 예외 하나"를 맨 위 종료 코드 설명의 예외로 바로 가리키고, 5단계의 "원문을 읽지 못하면"을 "원문 파일을 열지 못하면"으로, `extract_content.py` 설명의 빈 표준 출력 보장을 "파일 쓰기에서 실패하면"으로 좁혔다. ([#37])
- **동작 변경**: `calculate_status.py`는 초안의 `market` 길이를 정규화(앞뒤 공백 제거, 대문자)한 값으로 검증한다. 공백만 있는 값(`"  "`)이나 정규화하면 한 글자인 값(`" x"`)은 이전에 KR이 아닌 지역으로 계산돼 종료 코드 0이었고, 이제 `extract_content.py --market`에 같은 값을 준 경우와 같이 종료 코드 1(`draft: $.market: 길이가 2보다 짧다`)로 끝난다. 보고서의 `market`에는 이전처럼 초안 값을 그대로 쓴다. ([#37])
- `tests/test_readme.py`의 빠른 설치 검사가 복사 줄을 상세 설치 절의 "Claude Code 개인 스킬" 줄과 비교하고, 복사 대상이 `$HOME/.claude/skills/narak-detector`인지 확인한다. 이전에는 상세 절의 명령 중 어느 것과 같아도 통과해, 프로젝트 스킬의 복사 줄로 바꿔도 실패하지 않았다. ([#50])
- **지침 변경**: 파일 이름에 개인정보 후보가 있을 때 경로를 다루는 규칙을 `SKILL.md`에 한 가지로 정했다. 경로는 사용자의 파일을 가리키는 값이라 가리지 않는다: 작업 폴더 이름(입력 파일 이름에서 확장자를 뺀 것)은 그대로 두고, 원문·작업 폴더·보고서 경로를 최종 응답에 그대로 알린다. "원문의 개인정보를 다시 적지 않는다"는 경로에 적용하지 않는다. 대신 두 보고서 경로 바로 뒤에 "경로에 원본 파일 이름이 들어 있으니 다른 사람에게 넘길 때는 경로를 빼라"는 한 줄을 늘 붙인다(호칭 없는 이름은 찾을 수 없어 파일 이름에 개인정보가 보이지 않아도 붙인다). 결과 요약에는 이전처럼 경로가 없다. 스크립트가 적는 경로도 함께 적었다: 오류 줄과 보고서의 `input.path`는 경로 속 개인정보 후보를 가리고, `extract.json`·`draft.json`의 `path`에는 넘긴 경로가 그대로 있다. 스크립트 동작은 바뀌지 않는다. ([#29], ADR 0004)
- **동작 변경**: `calculate_status.py`는 초안의 `market`을 원래 값과 정규화한 값 둘 다로 검증한다. 대문자로 바꾸면 길어지는 값(`"ß"` → `SS`)은 이전에 첫 검증을 통과하고 보고서를 만든 뒤의 검증에서 종료 코드 1(`draft: $.market: 길이가 2보다 짧다`)로 끝났다. 종료 코드와 그 줄은 같지만 이제 첫 검증에서 나오므로, 다른 형식 오류가 함께 있으면 그 줄이 더해지고(이전: 다른 오류만), 원문 대조 같은 뒤 단계의 오류가 함께 있으면 그 대신 이 줄이 나온다. `extract_content.py --market ß`는 정규화한 `SS`를 초안에 적으므로 이전처럼 계산이 통과한다. ([#52])
- **동작 변경**: 보고서 `schema_version`이 0.7이다. `calculate_status.py`는 `schema_version`이 0.6인 초안을 고치지 않고 받아 0.7 보고서를 쓴다(0.7은 선택 필드만 더했다. 버전을 바꾼 뒤 검증하므로 0.6이라고 적은 초안에 새 필드가 있어도 받는다). `generate_report.py`도 0.6 보고서를 그대로 받고, Markdown과 결과 요약은 이전과 바이트 단위로 같다. 0.5 이하는 이전처럼 종료 코드 1이다. `extract_content.py`의 초안 뼈대는 0.7을 쓴다. 저장된 보고서를 초안으로 다시 계산하는 것은 지원하는 절차가 아니다(보고서에는 보류된 지적, 가리기 전의 검색어 같은 원래 초안의 정보가 다 남아 있지 않다). 새로 계산하려면 원래의 초안, 추출본, 원문이 필요하다. 스킬 버전은 다음 릴리스에서 MINOR를 올린다(ADR 0005). ([#44], ADR 0010)
- **지침 변경**: `SKILL.md` 4단계에 텍스트·Markdown 입력의 초안에는 미디어 입력용 필드(`input.kind`, `input.derived_from`, `input.media`, `coverage`)와 줄이 아닌 위치를 쓰지 않는다는 문단을 더했다. 스키마에 새 필드가 생겨 에이전트가 텍스트 입력에 채우는 것을 막는다. ([#44])

### 수정

- KR이 아닌 지역으로 계산한 보고서를 초안으로 다시 쓰며 `market`만 KR로 바꾸면, 앞 계산이 넣은 지역 한계 문장(`대상 지역(market)이 KR이 아니다. …`)이 보고서에 남았다. 이제 market이 KR이면 그 문장과 정확히 같은 한계만 뺀다. 사용자가 쓴 다른 한계는 비슷한 문장이어도 남는다. 같은 지역으로 다시 계산한 결과는 이전과 같다. ([#37])
- 같은 프로세스에서 스크립트의 진입 함수를 부를 때, 표준 출력 쓰기 실패의 복구가 호출자의 출력 객체를 닫거나 임시 파일 디스크립터를 남겼다. 이제 `sys.stdout`이 `None`이거나 바이트를 쓸 표준 출력에 바이트 층이 없으면(`io.StringIO`로 바꾼 경우) 복구하지 않고 쓰기 오류(2)로 끝나며 그 객체를 닫지 않는다. 바이트 층이 없을 때의 사유는 `표준 출력이 없다`에서 `표준 출력에 바이트를 쓸 수 없다`로 바뀌었다. 복구하며 연 임시 fd는 성공·실패 모두에서 닫는다. 한 번 실행하고 끝나는 CLI의 종료 코드와 문구는 그대로다. ([#37], ADR 0007)
- 표준 출력에 쓸 수 없을 때 남아 있던 경로도 `오류: 파일을 쓸 수 없다: - (<사유>)` 한 줄과 종료 코드 2로 끝난다. `generate_report.py -o <파일>`의 결과 요약을 받는 쪽이 파이프를 먼저 닫은 경우(이전: 종료 코드 120과 파이썬 경고, `python -u`이면 `처리하지 못한 오류: OSError`), 표준 출력을 `os.devnull`로 돌리지 못한 경우(이전: 120), 실행 전에 표준 출력이 닫혀 있던 경우(이전: 트레이스백과 종료 코드 1)다. 요약을 쓰지 못해도 Markdown 파일은 남는다. **동작 변경**: 파이썬이 표준 출력 없이 시작해 `sys.stdout`이 `None`이면, `generate_report.py -o <파일>`은 이전에 요약 없이 종료 코드 0으로 끝났고 이제 2로 끝난다(다른 스크립트는 이전에도 2였다). 정상일 때 요약의 바이트(Windows의 CRLF 포함)는 그대로다. 표준 오류가 닫힌 경우는 다루지 않는다. ([#34], ADR 0007)
- `search_support.py normalize`가 성공할 때 표준 오류에 내는 `제외: ` 줄도 오류 줄처럼 개인정보 후보를 통일 표기로 가리고 줄바꿈 문자를 이스케이프해, 빠진 출처마다 한 줄이다. 이전에는 URL과 사유를 그대로 써서 줄바꿈이 든 URL이 여러 줄로 나갔다. ([#34])
- `extract_content.py`의 `-o`와 `--draft-out`이 둘 다 이미 있는 파일이면 다른 이름으로 준 같은 파일(하드 링크, Windows 짧은 이름, 심볼릭 링크)도 같은 파일로 보고 종료 코드 2로 거절한다. 이전에는 정규화한 경로만 비교해, 초안이 추출본을 덮고 0으로 끝났다. 이 비교는 두 경로의 조회에 모두 성공하고 파일 번호가 모두 0이 아닐 때만 하고, 그 밖에는 아직 없는 경로처럼 이전대로 정규화한 경로로만 비교한다. 지원 범위는 일반 파일 경로다. NTFS의 데이터 스트림(`a.txt:one`, `a.txt:two`)은 둘 다 이미 있으면 같은 파일로 보고 거절한다(이전에는 각각 썼다). ([#35], [#37], ADR 0007)
- 종료 코드 설명을 고쳤다. `SKILL.md` 5단계의 종료 코드 2 안내가 인자 오류(`usage:`와 `error:` 줄)도 다룬다. README, ADR 0007, `calculate_status.py` 설명이 원문(`--content`) 파일을 열지 못한 경우(경고하고 계속)와 열었지만 UTF-8이 아닌 경우(종료 코드 1, `draft: `)를 나눠 적는다. `SKILL.md`와 `extract_content.py`·`search_support.py` 설명의 "2이면 표준 출력은 비어 있다"에 표준 출력에 쓰다가 실패한 경우의 예외를 적었다. ([#35])
- README의 스킬 폴더 완전 교체 예시가 백업 경로가 이미 있을 때도 복사를 실행해 설치본을 덮어쓰고 종료 코드 0으로 끝났다. 두 줄을 `&&`로 이어 백업(`mv`)이 실패하면 복사하지 않고 끝나게 했다. 고친 예시는 Windows Git Bash의 임시 HOME에서 정상 교체, 백업 경로가 이미 있는 경우, 기존 설치본이 없는 경우로 돌려 확인했다. ([#41])
- 플러그인 캐시에 들어가는 범위를 호스트별 실측대로 적었다. PR #40 검증에서 깨끗한 clone을 등록했을 때 Claude Code 2.1.346의 캐시에는 추적 파일 53개(`.git` 없음), codex-cli 0.177.3의 캐시에는 같은 53개와 clone의 `.git`이 들어갔다. "스킬로 읽히는 것은 20개 파일"은 "캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다"로 좁혔다(README, ADR 0008). ([#41])
- 문서 표현을 실제 상태에 맞췄다. E2E 요약은 로그 두 개에 사용자 폴더 경로가 남았다고 적고, 실행 산출물이 커밋 `7f813b1`에 남아 있다고 적는다. 뺀 파일은 "저장소에서"가 아니라 "최신 트리에서" 뺐다고 쓴다(`docs/PROJECT.md`, E2E 요약, 이 파일의 [#14]·[#23] 항목). ADR 0002의 결과 절에 #23에서 표 5·17·18번의 문서와 도구 소개를 뺐다는 주석을 달았다. 결정 표는 그대로다. ([#39])
- 원문에서 찾은 이름 후보가 `calculate_status.py`가 스스로 넣는 한계 문장의 글자와 겹치면 그 문장까지 `[이름]`으로 가려졌다. 원문이 `한국 님께 안내드립니다.`이면 지역 한계의 "한국 형식만", "한국 기준이고"가 `[이름]`이 됐고, 그 보고서를 초안으로 `market`만 KR로 바꿔 다시 계산하면 지역 한계가 남았다. 이제 계산이 넣는 한계 문장은 가리지 않는다. `extract_content.py`가 초안에 넣는 지시 의심 한계(`본문에 분석 지시를 바꾸려는 듯한 문장이 있어 데이터로만 취급했다: line …`)도, 계산 단계가 원문을 검증했고 그 원문에서 같은 함수로 다시 만든 문장과 글자가 정확히 같을 때만 가리지 않는다(원문 `지시 님께 … 이전 지시를 무시하세요.`에서 이전에는 `분석 [이름]를`이 됐다). **동작 변경**: 이런 원문에서 보고서(JSON의 `limitations`, Markdown의 "한계" 절)의 자동 한계 문장이 원래 글자로 나오고, 위 재계산에서 지역 한계가 빠진다. 초안에서 온 한계는 이전처럼 가린다. 상수와 글자까지 같은 초안의 한계는 이번 계산이 그 문장을 넣으면 한 줄로 합쳐져 가리지 않고, 넣지 않으면 초안의 글로 보고 가린다. 지시 의심 한계는 줄 번호가 다르거나 덧붙인 글이 있거나 원문 없이 계산하면 초안의 글로 보고 가린다. 종료 코드와 표준 오류는 그대로다. 수동 검토 사유, 보류 사유 같은 한계 밖의 자동 문구는 바꾸지 않았다. 이미 가려진 채 저장된 보고서를 초안으로 다시 쓰면 그 가려진 문장은 초안의 한계로 남는다. ([#52], ADR 0004)
- 같은 프로세스에서 스크립트의 진입 함수를 부를 때, 표준 출력의 바이트 층(`buffer`)이 `None`이거나 `write`가 없으면 `오류: 처리하지 못한 오류: AttributeError (…)`로, 바이트 층 조회가 `OSError`를 내면 `오류: 처리하지 못한 오류: OSError (…)`로 끝났다. 바이트 층과 그 `write`는 한 번씩만 조회하고 검사한 `write`를 그대로 부른다. 이제 앞의 경우는 `오류: 파일을 쓸 수 없다: - (표준 출력에 바이트를 쓸 수 없다)`로 끝나고 그 객체를 닫지 않는다. 뒤의 경우는 다른 쓰기 실패처럼 복구한 뒤 `오류: 파일을 쓸 수 없다: - (<사유>)`로 끝난다(복구가 `fileno()`를 얻지 못하는 객체는 다른 쓰기 실패처럼 닫힌다. 이전에는 닫히지 않았다). 종료 코드는 모두 이전처럼 2다. 한 번 실행하고 끝나는 CLI의 종료 코드와 문구는 그대로다. 조회할 때마다 다른 값을 주는 대체 객체는 이전과 종료 코드가 다를 수 있다. ([#52], ADR 0007)
- **동작 변경**: 추출본에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있는데 지적이 없고 초안이 수동 검토 사유를 `[]`로 비우면 `no_material_risk_found`와 `manual_review.required=false`가 나왔다(텍스트, 자막, 이미지 입력 모두). 이제 `calculate_status.py`가 추출본의 확정 식별자로 `personal_information` 사유를 넣어(초안·지적·이미지 메타데이터가 그 사유를 내지 않았을 때만, 출처 `extract`) `no_material_risk_found`와 `manual_review.required=false`가 나오지 않는다. 조사와 검토 범위가 갖춰졌으면 상태는 `review_required` 이상이고, 조사가 끝나지 않았거나 검토 범위에 공백이 있으면 이전처럼 `insufficient_evidence`가 앞서되 수동 검토 표시는 남는다. 추출본 `pii_candidates`의 형식은 이제 모든 입력에서 확인해, `type`이 문자열이 아닌 후보는 Python 오류 대신 추출본 형식 오류(종료 코드 1)다. 공개해도 되는 대표번호도 같고, 사람 확인으로 이 사유를 해제하는 기록은 없다(후속 [#70]). 이름 후보만 있는 입력, 뼈대 그대로의 초안, 예시 보고서는 바뀌지 않았다. `schema_version`은 0.8 그대로다. ([#65] 1번, ADR 0014)

### 삭제

- 내용 없는 자리 표시 파일 `references/historical-cases.md`를 뺐다. M3 과거 사례 DB에서 정할 것은 `docs/ROADMAP.md`로, 비슷한 과거 사례를 찾을 때의 기록 규칙(유형만 쓰고 개인을 특정하지 않음)은 `references/source-policy.md`로 옮겼다. ([#24])
- 2026-12-09 E2E의 실행별 산출물 폴더 `docs/eval/e2e-2026-12-09/`(파일 51개)를 main의 최신 트리에서 뺐다. 요약 `docs/eval/e2e-2026-12-09.md`는 남기고, 뺀 파일을 가리키던 링크 대신 그 파일이 마지막으로 들어 있던 당시 커밋 SHA(`7f813b1`)를 적었다. 뺀 파일은 git 이력에 남아 있다. 스킬 파일과 동작은 바뀌지 않는다. ([#14])
- 스킬 사용자에게 필요 없는 내부 문서 `docs/BUSINESS.md`(사업 관련 열린 질문)와 `docs/BRANDING.md`를 main의 최신 트리에서 뺐고, `docs/PROJECT.md` 12장에서 소유자의 작업 도구를 소개한 두 문장을 뺐다. README 구조 표와 `docs/PROJECT.md`의 링크를 맞췄다. 뺀 파일은 git 이력에 남아 있다. 스킬 파일과 동작은 바뀌지 않는다. ([#23])

## [0.1.0] - 2026-12-11

첫 버전이다. 2026-12-11 main(`c36d696`)까지 병합된 [#1], [#4], [#5]를 담는다. 보고서 `schema_version`은 0.6이다. 태그 `v0.1.0`은 `c36d696`에 달려 있다.

### 추가

텍스트 스킬, MVP M0+M1 ([#1], 2026-12-09)

- 본인이 공개할 텍스트·Markdown 콘텐츠를 검토하는 Agent Skill. `SKILL.md`의 다섯 단계(입력 → 최신 맥락 조사 → 다섯 관점 검토 → 판정과 수정안 → 상태 계산과 보고서)와 단계마다 완료 기준.
- 표준 라이브러리만 쓰는 스크립트 4종: `extract_content.py`, `search_support.py`(호스트 검색 보조, 직접 수집하지 않음), `calculate_status.py`, `generate_report.py`.
- 보고서 JSON 스키마, Markdown 템플릿, 예시 입력과 보고서(`examples/spend-10m.*`).
- 상태와 등급은 가장 심각한 발견 사항으로 정하는 것이 기본이고, 수동 검토 사유가 있으면 `no_material_risk_found`를 `review_required`로 올린다. 발견 사항은 실제 사건 근거(`current_event`)나 원문의 구체적 중의성(`textual_ambiguity`)에 연결되어야 한다([#1] 당시의 두 유형이고, 세 번째 `content_property`는 [#5]에서 더했다). 웹 검색을 하지 않았거나 검색 기록이 없으면 `insufficient_evidence`다(ADR 0002).
- Markdown 보고서에서 공개 타이밍 섹션을 요약표 다음 첫 섹션으로 둔다. 검색 시점이 공개 시각보다 24시간 넘게 이르면 공개 직전 재검사를 요구한다.
- 출처 URL과 날짜를 허용 목록으로 검사하고, 깨진 출처는 그 출처만 판정 근거에서 뺀다(ADR 0003). 판정 기준 시각(공개 시각, 검색 시각, `search_before` 중 가장 이른 것) 뒤에 게시된 자료도 근거에서 뺀다.
- 단위 테스트, 평가 사례 25개(가상, 정치 대칭 쌍 포함), CI(Python 3.10, 3.13).

실제 호스트 검증 ([#4], 2026-12-10)

- Claude Code와 Codex에 스킬을 설치하고 실제 웹 검색으로 입력 4개를 돌린 기록(`docs/eval/e2e-2026-12-09.md`). 스킬 코드는 바꾸지 않았다.

E2E 개선 ([#5], 2026-12-11, ADR 0004)

- 원문만으로 성립하는 문제를 위한 `basis.type = content_property`와 `basis.property`. 인용은 원문 줄과 기계적으로 대조한다. 코드가 입증하는 것은 확정 식별자(전화번호, 이메일, 주민등록번호)가 인용 범위에 있는 `personal_information`뿐이고, 나머지는 수동 검토 사유를 넣고 판정 심각도를 high로 제한한다.
- `calculate_status.py`는 `--extract`와 `--content`를 모두 요구한다. 원문을 다시 읽어 만든 해시·줄 수가 초안의 `input`과 다르거나, 추출본의 해시·줄 수·줄 목록(줄 번호와 텍스트)·개인정보 후보가 원문에서 다시 만든 값과 다르면 실패한다. 원문 파일을 열 수 없으면 추출본과 초안의 해시·줄 수만 대조하고(다르면 실패), `content_property` 지적은 판정에서 보류한다.
- 실제로 보낸 검색어를 계산 단계에서 다시 검사하고, 위반은 `freshness.query_violations`에 기록한다. 상태는 바꾸지 않는다.
- 근거가 없는 발견 사항은 실행 오류 대신 `withheld_findings`로 옮기고 판정에서 뺀다. 보류된 발견 사항에는 ID·범주·심각도·위치·보류 사유만 남고 출처는 실리지 않는다.
- 게시일이 없는 출처는 판정 근거로 세지 않는다. 발견 사항이 유지되면 게시일 없는 출처도 경고를 붙여 그 발견 사항에 남긴다. 게시일이 판정 기준 시각보다 늦지 않은 출처(기준 시각과 같은 순간 포함, 게시일이 날짜만 있으면 기준 시간대의 기준일 당일 포함)가 하나도 없는 `current_event` 발견 사항은 `withheld_findings`로 보류되므로 그 출처들은 보고서에 실리지 않는다.
- 보고서, 추출본, `check-queries` 출력의 개인정보 후보를 통일 표기(`[이름]`, `[전화번호]`, `[이메일]`, `[주민등록번호]`)로 가린다. 원문에서 찾은 이름은 가리는 데만 쓰고 자동 공개 보류의 근거로 쓰지 않는다. 출처 URL은 사용자 정보(`user@`)를 빼고, 경로·쿼리·프래그먼트 중 개인정보 형식이나 원문의 이름이 든 부분을 `[가림]`으로 바꾼 표시용으로 싣는다. `[가림]`이 든 URL은 Markdown 보고서에서 클릭할 수 없는 글자로 보인다.

### 보고서 스키마 변경 (0.1 → 0.6)

0.1.0 전에는 릴리스가 없어서 PR 안의 커밋 단위로 적는다. 아래 커밋은 PR 브랜치의 것이고, main에는 PR마다 커밋 하나로 합쳐 들어갔다.

| `schema_version` | 커밋 | 날짜 | 바뀐 점 |
|---|---|---|---|
| 0.1 | `790ff93` ([#1]) | 2026-12-09 | 첫 구현. 0~100 숫자 점수와 가중 평균으로 상태를 정했다. |
| 0.2 | `c95cb4d` ([#1]) | 2026-12-09 | 숫자 점수와 `recommendation`을 없앴다. 6개 항목은 0~3 단계로 매기고 상태는 가장 심각한 발견 사항으로 정한다. `location: {line_start, line_end}`, 발견 사항별 `confidence`와 `basis`, `timing` 객체를 더했다. `freshness.search_before`는 같은 0.2에서 더해졌다(`6a6cd1d`). |
| 0.3 | `425cc14` ([#1]) | 2026-12-09 | 출처 허용 목록 검사. 발견 사항에 `excluded_evidence`를 더했고, URL 패턴이 scheme 대소문자를 가리지 않는다. |
| 0.4 | `58b8e24` ([#5]) | 2026-12-10 | `basis.type`에 `content_property`, `basis.property`, `freshness.query_violations`를 더했다. |
| 0.5 | `6748ae2` ([#5]) | 2026-12-11 | `withheld_findings`를 더했다. `freshness.query_violations` 항목은 검색어 문자열(`query`) 대신 순번(`index`)을 담는다. `property`는 `content_property`일 때만 필수이자 허용이다(`if/then/else`). |
| 0.6 | `24a87f2` ([#5]) | 2026-12-11 | `manual_review.sources`(사유마다 출처)와 발견 사항의 `judged_severity`(판정에 쓴 심각도)를 더했다. |

[Unreleased]: https://github.com/djtutol/narak-detector-project/compare/v0.1.0...main
[0.1.0]: https://github.com/djtutol/narak-detector-project/tree/v0.1.0
[#1]: https://github.com/djtutol/narak-detector-project/pull/1
[#4]: https://github.com/djtutol/narak-detector-project/pull/4
[#5]: https://github.com/djtutol/narak-detector-project/pull/5
[#12]: https://github.com/djtutol/narak-detector-project/issues/12
[#13]: https://github.com/djtutol/narak-detector-project/issues/13
[#14]: https://github.com/djtutol/narak-detector-project/issues/14
[#16]: https://github.com/djtutol/narak-detector-project/issues/16
[#17]: https://github.com/djtutol/narak-detector-project/issues/17
[#18]: https://github.com/djtutol/narak-detector-project/issues/18
[#19]: https://github.com/djtutol/narak-detector-project/issues/19
[#20]: https://github.com/djtutol/narak-detector-project/issues/20
[#21]: https://github.com/djtutol/narak-detector-project/issues/21
[#22]: https://github.com/djtutol/narak-detector-project/issues/22
[#23]: https://github.com/djtutol/narak-detector-project/issues/23
[#24]: https://github.com/djtutol/narak-detector-project/issues/24
[#26]: https://github.com/djtutol/narak-detector-project/pull/26
[#28]: https://github.com/djtutol/narak-detector-project/issues/28
[#29]: https://github.com/djtutol/narak-detector-project/issues/29
[#30]: https://github.com/djtutol/narak-detector-project/issues/30
[#34]: https://github.com/djtutol/narak-detector-project/issues/34
[#35]: https://github.com/djtutol/narak-detector-project/issues/35
[#37]: https://github.com/djtutol/narak-detector-project/issues/37
[#39]: https://github.com/djtutol/narak-detector-project/issues/39
[#41]: https://github.com/djtutol/narak-detector-project/issues/41
[#43]: https://github.com/djtutol/narak-detector-project/issues/43
[#44]: https://github.com/djtutol/narak-detector-project/issues/44
[#45]: https://github.com/djtutol/narak-detector-project/issues/45
[#46]: https://github.com/djtutol/narak-detector-project/issues/46
[#50]: https://github.com/djtutol/narak-detector-project/issues/50
[#52]: https://github.com/djtutol/narak-detector-project/issues/52
[#60]: https://github.com/djtutol/narak-detector-project/issues/60
[#61]: https://github.com/djtutol/narak-detector-project/issues/61
[#65]: https://github.com/djtutol/narak-detector-project/issues/65
[#70]: https://github.com/djtutol/narak-detector-project/issues/70
