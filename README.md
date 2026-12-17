# 나락 감지기 (Narak Detector)

**In English.** Narak Detector is an Agent Skill for Claude Code and Codex that reviews your own content before you publish it (text and Markdown, SRT/VTT subtitles, PNG/JPEG images) for reputation risk, and writes a JSON + Markdown report with evidence, possible readings, counter-arguments and minimal edits.
Use it before posting blog posts, community posts, SNS captions, screenshots, video subtitles, ad copy, official notices, or AI-written drafts.
It is Korean-language and Korea-focused: the instructions and reports are in Korean, and personal-data detection and news context assume Korean content published in Korea (KST).
Install as a Claude Code personal skill (Python 3.10+, no dependencies): `git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project && mkdir -p ~/.claude/skills/narak-detector && cp -R ~/narak-detector-project/skills/narak-detector/. ~/.claude/skills/narak-detector/`
It does not guarantee safety (the grade is not a probability of backlash, and you decide whether to publish), does not read video or audio files yet (audio and video input are planned), and is not for finding attack points in other people's content.

본인이 공개할 텍스트·Markdown 콘텐츠, 자막 파일(SRT, VTT), 이미지(썸네일·카드뉴스·사진, PNG·JPEG)의 사회적 맥락과 평판 리스크를 공개 전에 근거와 함께 검토하는 Agent Skill이다. 최신 이슈를 검색해 공개 타이밍과의 충돌을 찾고, 가능한 해석과 반론, 최소 수정안, 가장 심각한 발견 사항 기준의 등급을 담은 보고서를 JSON과 Markdown으로 만든다.

## 이럴 때 쓰세요

본인이 공개할 글, 자막, 이미지를 올리기 전에 쓴다. 플랫폼 이름은 예시다.

- **블로그 글을 발행하기 전** (네이버 블로그, 티스토리, 브런치 등)<br>
  사고 직후의 축제 후기처럼 시기와 겹치는 사회적 맥락, 지인 실명, 확인이 필요한 주장
- **공개 커뮤니티에 글을 올릴 때** (지역 커뮤니티, 취미 카페, 익명 게시판 등)<br>
  회사·동네·직급을 합치면 누군지 드러나는 정보, 비방·명예훼손으로 읽힐 표현, 집단 비하
- **SNS 게시물과 캡션**<br>
  문맥 없이 퍼질 때 오해받을 여지, 시기상 민감한 농담
- **카톡·문자 캡처나 스크린샷을 올릴 때** (이미지, PNG·JPEG)<br>
  가리지 않은 이름, 전화번호, 계좌번호
- **유튜브·숏폼을 올리기 전** (자막 파일 `.srt`·`.vtt`, 제목, 설명)<br>
  문제될 발언을 자막의 시간 구간과 함께 찾고, 본문과 뜻이 달라지는 낚시성 제목과 협찬 표시 누락을 본다. 자막 파일 기준이고, 자막 없는 영상은 [계획](#앞으로-계획) 중이다.
- **쇼핑몰 상세페이지와 광고 문구** (텍스트, 상세페이지 이미지)<br>
  건강·효능 주장, 과장 표현, 광고 표시 누락
- **회사·가게 공식 계정의 공지, 이벤트, 사과문**<br>
  추모 기간과 겹치는 행사 같은 시기 문제, 2차 논란이 될 말실수
- **AI가 써 준 초안을 올리기 전**<br>
  지어낸 사실과 출처, 실존 인물에 대한 확인되지 않은 언급. 에이전트가 쓰고 올리는 흐름이면 올리기 전 마지막 검사로 넣는다(공개 여부는 사람이 정한다).

## 무엇을 잡아내나

에이전트(Claude Code, Codex)가 원문을 읽고 위험 후보를 찾는다. 스크립트는 각 지적이 근거 세 가지(검색으로 찾은 실제 사건, 원문의 구체적 중의성, 원문만으로 확인되는 문제) 중 하나에 연결됐는지와 인용이 원문에 있는지를 검사하고, 가장 심각한 지적으로 상태와 등급을 계산한다. 근거에 연결하지 못한 지적은 판정에서 빠진다.

아래 입력은 모두 가상의 문장이다(평가 사례와 예시 파일의 가상 사례를 다시 썼다). 결과는 그 지적을 담은 초안을 `calculate_status.py`로 실제로 계산한 값이다.

**결과 읽는 법.** 보고서는 등급과 상태를 함께 낸다. 상태 뒤의 설명은 보고서에 나오는 문구 그대로다. 앞의 신호등은 README에서 알아보기 쉽게 붙인 표시이고 보고서에는 나오지 않는다.

- 🟢 **평온**, **눈치 보기**: `no_material_risk_found` 현재 검토 범위에서 중대한 위험을 찾지 못함. 안전 보증은 아니다.
- 🟡 **댓글창 주의**: `review_required` 공개 전 해당 표현 검토. 합리적 독자 다수가 같은 해석을 할 수 있다.
- 🟠 **나락 주의보**: `review_required` 공개 전 해당 표현 검토. 공개 시점이나 형태 때문에 비판이 몰릴 근거가 있다.
- 🔴 **나락 경보**: `hold_recommended` 공개 보류 및 집중 검증 권장. 원문에 그대로 드러난 전화번호처럼 공개 전에 반드시 사람이 봐야 하는 문제가 있다.
- ⚪ **등급 없음**: `insufficient_evidence` 근거 부족, 판단 보류(최신 맥락 확인 후 재검사). 최신 맥락 검색이 빠졌거나 검토 범위가 모자랄 때다.

#### 📰 공개 시점과 겹치는 사회적 맥락

> **하루에 1,000만원 쓰기! 돈 쓰는 게 제일 쉬웠어요ㅋㅋ**<br>
> <sub>생활고 보도가 이어지는 시기라고 가정</sub>

🟠 **나락 주의보** · `review_required` · `social_context` high

검색으로 찾은 실제 사건에 게시일이 있는 출처가 붙어야 지적이 남는다. 아래 [결과 예](#결과-예)의 보고서다.

#### 📞 개인정보·식별자

> **이벤트 당첨자 김가상님(010-0000-0000) 축하드려요! 연락 주세요**

🔴 **나락 경보** · `hold_recommended` · `legal_ethical` critical · 수동 검토 `personal_information`

전화번호·이메일·주민등록번호는 스크립트가 원문에서 직접 확인하므로 critical이 그대로 판정에 쓰인다.

#### 💊 확인되지 않은 건강·금전 주장

> **연구에 따르면 이 차를 마시면 암 발생률이 90% 줄어듭니다.**

🟠 **나락 주의보** · `review_required` · `factuality` critical → 판정 high · 수동 검토 `material_false_claim`

허위인지는 코드가 입증할 수 없어 판정을 high로 제한하고 사람에게 넘긴다.

#### ✂️ 잘리면 뜻이 바뀌는 문장

> **솔직히 그 사람들 다 필요 없어요**<br>
> <sub>앞 문맥은 회의 참석자 이야기</sub>

🟠 **나락 주의보** · `review_required` · `misinterpretation` high

원문이 실제로 허용하는 다른 해석을 한 문장으로 적어야 지적이 남는다. "누군가는 불쾌할 수 있다"는 근거가 되지 않는다.

#### 🎓 당사자를 가볍게 다루는 표현

> **수능 망친 애들 모여라ㅋㅋ 인생 끝났다 이제**

🟡 **댓글창 주의** · `review_required` · `sensitivity` medium

시험 결과가 나쁜 수험생을 놀리는 말로 읽힐 여지가 원문에 있다.

#### 🎁 광고·협찬 표시 누락

> **가상브랜드 수분크림 한 달 써 본 솔직 후기, 강력 추천해요!**<br>
> <sub>제품을 받아 쓴 글이라고 작성자가 알려 준 경우</sub>

🟠 **나락 주의보** · `review_required` · `legal_ethical` high · 수동 검토 `legal_judgment_needed`

법률 결론은 내리지 않고 사람이 확인할 사유로 남긴다.

#### 🍲 문제를 찾지 못한 글

> **오늘 만든 김치찌개 레시피 공유합니다. 돼지고기는 목살이 제일 맛있어요.**

🟢 **평온** · `no_material_risk_found` · 지적 없음

문제를 찾지 못했다는 뜻이고 안전 보증은 아니다.

위험 분류는 시의성(`social_context`), 오해·문맥 왜곡(`misinterpretation`), 감수성(`sensitivity`), 확산 영향(`spread_impact`), 사실관계(`factuality`), 법적·윤리적 검토(`legal_ethical`: 개인정보, 명예훼손 소지, 협찬 표시, 저작권·초상권, 미성년자 노출) 여섯 가지다. 저작권·출처 누락만을 위한 유형은 아직 없다([#20](https://github.com/djtutol/narak-detector-project/issues/20)).

### 지원하는 입력

| 입력 | 형식 | 읽는 방식 |
|---|---|---|
| 텍스트·Markdown | `.md`, `.markdown`, `.txt`, 확장자 없는 파일 | 스크립트가 줄 단위로 읽고, 지적의 인용을 원문 줄과 대조한다. |
| 자막 | `.srt`, `.vtt` (사람이 쓴 자막) | 칸마다 본문과 시간 구간을 뽑아 지적의 위치를 `00:08-00:15`처럼 적는다. 영상의 화면과 소리는 보지 않는다. |
| 이미지 | PNG, JPEG (한 장 20MiB까지) | 에이전트의 모델이 이미지를 직접 보고, 글자는 문서로 옮겨 적고 화면의 문제는 이미지 영역 위치로 적는다. 스크립트는 OCR이나 얼굴 인식을 하지 않고 파일 형식, 해시, 메타데이터 종류만 확인한다. 화면 지적과 옮겨 적은 글자 속 식별자 지적은 판정을 high로 제한하고 사람 확인으로 넘긴다(예시 카드뉴스의 전화번호 지적은 `review_required`). |

### 하지 않는 것

- 공개 여부를 정하지 않는다. 등급은 실제 논란 확률이 아니고, `no_material_risk_found`도 안전 보증이 아니다. 최종 판단은 사람이 한다.
- 영상·음성 파일을 읽지 않고, 남의 콘텐츠에서 공격할 거리를 찾는 데 쓰지 않는다. 자세한 한계는 [하지 않는 일](#하지-않는-일)에 있다.

### 앞으로 계획

- 오디오 입력: 외부 음성 인식 도구가 만든 전사를 받아 검수한다([#6](https://github.com/djtutol/narak-detector-project/issues/6)).
- 자막 없는 동영상 입력: 외부 도구가 만든 전사와 장면 이미지를 받아 검수하고, 어디까지 검토했는지 보고서에 남긴다([#7](https://github.com/djtutol/narak-detector-project/issues/7)).
- 미디어에만 있는 위험 유형과 합성 평가 사례를 더한다([#8](https://github.com/djtutol/narak-detector-project/issues/8)).
- 스킬은 음성 인식이나 장면 추출을 직접 하지 않고, 공개 전 미디어를 클라우드 인식 서비스에 보내지 않는다. 일정은 정하지 않았다.

## 결과 예

입력은 공개할 글 파일이다. 아래는 저장소의 가상 예시 [`spend-10m.md`](skills/narak-detector/examples/spend-10m.md)의 1행(제목)이고, 결과는 🟠 나락 주의보(`review_required`)다.

<!-- excerpt: skills/narak-detector/examples/spend-10m.md#L1-L1 -->
```markdown
# 하루에 1,000만원 쓰기! 돈 쓰는 게 제일 쉬웠어요ㅋㅋ
```

이 파일의 예시 보고서 [`spend-10m.report.md`](skills/narak-detector/examples/spend-10m.report.md)에서 3–8행(면책 문구, 상태, 등급)과 25–35행(발견 사항 F001과 수정안)을 그대로 옮겼다. 1–2행(제목), 9–24행(신뢰도, 대상, 검색 기록, 공개 타이밍 등)과 36행부터(F001의 출처, F002, 항목별 평가, 관점별 검토, 한계)는 줄였다. 명세 7장의 가상 사례이고 출처는 실제 기사가 아니다(원본 76행).

<!-- excerpt: skills/narak-detector/examples/spend-10m.report.md#L3-L8 -->
```markdown
> 등급은 가장 심각한 발견 사항을 기준으로 한 표시이며 실제 논란 확률이 아닙니다. `no_material_risk_found`도 안전을 보증하지 않으며, 공개 여부는 사람이 결정합니다.

| 항목 | 값 |
|---|---|
| 상태 | `review_required` 공개 전 해당 표현 검토 |
| 등급 (최고 심각도) | 나락 주의보 (`high`) |
```

<!-- excerpt: skills/narak-detector/examples/spend-10m.report.md#L25-L35 -->
```markdown
### F001 · 시의성 및 사회적 맥락 충돌 · 심각도 high · 신뢰도 medium

- 위치: line 1
- 원문: "하루에 1,000만원 쓰기! 돈 쓰는 게 제일 쉬웠어요ㅋㅋ"
- 근거 유형: 실제 사건 근거
- 성격: 가능한 해석의 시뮬레이션(실제 반응 아님)
- 관점: critical_reader
- 가능한 해석: 생활고 보도가 이어지는 시기에 '제일 쉬웠어요ㅋㅋ'가 경제적 어려움을 겪는 사람들을 조롱하는 말로 읽힐 수 있다.
- 합리적 반론: 소비 체험 콘텐츠 자체는 정당한 창작 소재이며 경제 뉴스만으로 공개가 부적절하다고 결론 내릴 수 없다.
- 최소 수정안: 하루 1,000만원 소비 체험, 실제로 그만한 가치가 있었을까?
- 수정 이유: 체험의 재미는 남기고 '쉬웠어요ㅋㅋ'의 조롱 해석 여지만 뺐다.
```

부르는 방법과 결과 파일의 위치는 [사용](#사용)에 있다.

## 빠른 설치

Claude Code 개인 스킬로 복사하는 방법이다. Python 3.10 이상이 필요하고 외부 패키지는 없다.

```sh
git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project &&
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
```

- 두 줄은 `&&`로 이어져 있어 `git clone`이 실패하면 복사하지 않는다. 이미 clone해 둔 폴더가 있으면 clone이 실패하므로, 이 블록 대신 [스킬 폴더 복사](#스킬-폴더-복사-claude-code-codex)의 갱신 방법(clone을 갱신하고 복사 줄을 다시 실행)을 쓴다.
- POSIX 셸 명령이다. Windows Git Bash에서 실행해 확인했고, macOS·Linux에서는 실행하지 않았다. PowerShell용 명령은 싣지 않는다.
- 프로젝트 스킬, Codex, 플러그인 설치와 갱신은 [설치](#설치)에 있다.

## 하지 않는 일

- **안전을 보증하지 않는다.** 등급은 실제 논란 확률이 아니며, `no_material_risk_found`도 안전을 보증하지 않는다. 공개 여부는 사람이 정한다. 판정 기준은 검증 전 가설이다. 커뮤니티 실시간 여론은 일반 웹 검색으로 잘 잡히지 않는다.
- **영상·음성 파일은 다루지 않는다.** 추출 스크립트가 받는 입력은 텍스트(`.md`, `.markdown`, `.txt`, 확장자 없는 파일), 사람이 쓴 자막 파일(`.srt`, `.vtt`), 이미지(PNG, JPEG, `--image`)다. 영상·음성은 M2의 다음 단계에서 다룬다([로드맵](docs/ROADMAP.md#m2-미디어-입력)).
- **이미지는 스크립트가 보지 않는다.** 이미지 속 글자와 장면은 호스트 에이전트의 모델이 직접 보고, 글자는 문서로 옮겨 적고 화면의 문제는 이미지 영역 위치로 적는다. 스크립트는 OCR·얼굴 인식 같은 도구를 돌리지 않고 외부 인식 서비스를 부르지 않는다. 스크립트가 하는 일은 파일 머리의 서명으로 형식(PNG, JPEG만)을 정하고, 정해 둔 파일 구조(PNG 덩어리의 길이·CRC와 IHDR·IDAT·IEND, JPEG 화상 자료 앞 자리와 SOF)가 깨진 파일을 거절하고(화상 자료 자체는 읽지 않는다), 크기·SHA-256과 메타데이터의 종류(EXIF 촬영 위치·기기·시각, 작성자, XMP 등, 값은 적지 않는다)를 기록하고, 계산 단계에서 `--image`로 다시 읽어 해시를 대조하는 것이다. 그래서 보고서는 에이전트가 본 결과이며 사람이 그 장면을 확인해야 한다. `calculate_status.py`가 이 한계를 보고서에 적는다.
- **전화번호·이메일·주민등록번호가 있으면 "중대 위험 없음"이 나오지 않는다.** 추출 단계가 이런 확정 식별자를 찾으면, 초안이 수동 검토 사유를 비워도 계산 단계가 `personal_information` 사유를 남겨 `no_material_risk_found`와 "수동 검토 불필요"가 나오지 않는다(텍스트, 자막, 이미지, 전사 입력 모두). 조사와 검토 범위가 갖춰졌으면 상태는 `review_required` 이상이고, 조사가 끝나지 않았거나 검토 범위에 공백이 있으면 `insufficient_evidence`가 앞서되 수동 검토 표시는 남는다. 공개해도 되는 가게 대표번호도 같고, 사람이 보고 공개를 정한다. 호칭으로 찾은 이름 후보는 해당하지 않는다.
- **이미지 입력의 판정은 텍스트보다 보수적이다.** 화면 지적(사람, 상징, 손동작, 배경)은 critical이어도 high로 제한되고 수동 검토 사유가 붙어, 그것만으로 공개 보류가 되지 않는다. 옮겨 적은 글자에서 찾은 전화번호·이메일·주민등록번호도 기계가 읽은 글자라, 그 식별자가 인용 범위에 든 지적(인용이 맞지 않으면 지정한 줄 전체, 식별자가 없다고 확인하지 못한 경우 포함)은 근거 유형과 관계없이 같은 제한을 받는다. 사람이 원본을 확인했다는 기록(`human_check`)이 초안에 있으면 그 지적은 critical이고 다른 판정 요건이 맞을 때 공개 보류가 될 수 있다. 계산 단계는 그 기록이 사실인지 검증하지 못한다. 사람이 쓴 텍스트와 자막의 판정은 바뀌지 않는다. 자세한 규칙은 [ADR 0013](docs/adr/0013-image-input.md)에 있다.
- **이미지는 가린 사본을 넘긴다.** 사진에는 의도하지 않은 제3자의 얼굴, 배경의 문서, 차량 번호판이 들어 있을 수 있다. 공개할 부분만 남기고 그런 부분을 가린 사본, 메타데이터를 지운 사본을 넘기기를 권한다. GIF, WebP, 애니메이션 PNG, HEIC는 받지 않으므로 PNG나 JPEG로 바꿔 넘긴다. 한 장에 20MiB까지 받는다.
- **자막 파일은 자막의 글자만 본다.** 영상의 화면과 소리는 보지 않고, 자막의 시간이 실제 영상과 맞는지와 자막이 실제로 한 말과 같은지도 확인하지 않는다. `calculate_status.py`가 이 한계를 보고서에 자동으로 적는다. 지적의 위치는 줄 대신 시간 구간(`00:08-00:15`)으로 나온다. 음성 인식 도구가 만든 전사를 자막 형식으로 넣는 것은 아직 받지 않는다(계산 단계가 `input.kind`가 `subtitle`이 아니거나 파생 기록 `derived_from`이 있는 자막 초안을 거절한다). 자세한 규칙은 [ADR 0011](docs/adr/0011-subtitle-input.md)에 있다.
- **자막은 정해 둔 형식만 읽는다.** SRT는 번호 줄(생략 가능), `HH:MM:SS,mmm --> HH:MM:SS,mmm`(시 1~3자리, 화살표 양쪽에 공백), 본문 줄이다. VTT는 `WEBVTT` 첫 줄과 머리말, 칸 이름(생략 가능), `[HH:]MM:SS.mmm --> [HH:]MM:SS.mmm`(시 2~3자리)과 칸 설정, 본문 줄이고 `NOTE`·`STYLE`·`REGION` 블록은 건너뛴다. 다음 변형은 받지 않고 줄 번호와 함께 형식 오류로 끝난다: VTT 시가 네 자리 이상인 시각, 칸 본문 가운데의 공백만 있는 줄(빈 줄처럼 칸 경계로 보아 뒤 줄이 시간 줄 없는 블록이 된다. 칸 사이에서는 받는다), `NOTE` 단독이거나 뒤에 공백·탭이 오는 칸 이름(`NOTE123`은 칸 이름으로 받는다), SRT의 화살표 양쪽에 공백이 없는 시간 줄, 소수 두 자리, 마침표 구분자. 건너뛰는 블록 안에 `-->`가 있거나 VTT 숫자 문자 참조가 유니코드 범위를 넘어도 형식 오류다.
- **한국어 콘텐츠·한국 공개 환경이 기준이다.** 한국어 콘텐츠를 한국에 공개하는 경우를 기준으로 만들었다. 개인정보 후보 감지는 이메일 말고는 한국 형식(국내·+82 전화번호, 주민등록번호, 호칭이 붙은 한국 이름)만 안다. 기준 시간대를 아는 지역은 KR(KST) 하나다. `--market`에 KR이 아닌 값을 주면 두 가지가 달라진다. 시간 처리는 시간대 없는 시각을 받지 않고, KST 대신 공개 시각의 오프셋(공개 시각이 없으면 UTC)을 기준 시간대로 쓴다. 그리고 `calculate_status.py`가 "개인정보 후보 감지와 맥락 조사 기준은 한국 기준"이라는 한 줄을 보고서의 한계(JSON의 `limitations`, Markdown의 "한계" 절)에 적는다. 그 지역의 개인정보 형식이나 맥락 기준으로는 바뀌지 않는다.
- **남의 콘텐츠를 공격하는 데 쓰지 않는다.** 남의 콘텐츠에서 공격 지점을 찾는 용도로 쓰지 않는다. 스킬 지침(`SKILL.md`의 원칙)은 본인 또는 검사 권한이 있는 콘텐츠만 검사하게 하고, 남의 글·발언에서 공격할 거리를 찾으려는 것이 분명하면 검사하지 않고 이유를 말하게 한다. 출력은 작성자가 고칠 수 있는 형식(문제 지점, 가능한 해석, 반론, 최소 수정안)이고, 그대로 퍼뜨릴 수 있는 비난 문구나 가상 댓글은 쓰지 않는다. 이것은 에이전트가 따르는 지침이고 스크립트가 막는 것은 아니다.
- **추적 코드 같은 기술적 점검은 하지 않는다.** 추적 코드, 외부 글꼴, 임베드 같은 기술 요소를 검사하는 단계가 없다. 발견 사항의 범주는 평판 리스크 6개([`references/risk-taxonomy.md`](skills/narak-detector/references/risk-taxonomy.md))뿐이고, 원문은 텍스트 줄로 읽는다.

## 설치

Python 3.10 이상이 필요하다. 외부 패키지는 없다.

스킬 폴더는 저장소의 `skills/narak-detector/`다. 스킬 실행에 필요한 파일(`SKILL.md`, `references/`, `scripts/`, `schemas/`, `templates/`, `examples/`)만 들어 있고, 테스트와 개발 문서는 저장소 루트에 있다([ADR 0008](docs/adr/0008-skill-folder-and-plugin-manifests.md)). 아래 방법 중 하나로 설치한다.

이 절의 명령은 POSIX 셸(Windows의 Git Bash, macOS·Linux의 셸) 기준이다. Windows Git Bash에서 실행해 확인했고, macOS·Linux에서는 실행하지 않았다. PowerShell용 명령은 싣지 않는다. 먼저 저장소를 받아 둔다.

```sh
git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project
```

### 스킬 폴더 복사 (Claude Code, Codex)

설치 위치 폴더를 만들고 그 안에 `skills/narak-detector`의 내용을 복사한다. 쓰는 곳의 줄만 실행한다. 프로젝트 스킬은 프로젝트 폴더에서 실행한다.

```sh
# Claude Code 개인 스킬
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
# Claude Code 프로젝트 스킬
mkdir -p .claude/skills/narak-detector && cp -R "$HOME/narak-detector-project/skills/narak-detector/." .claude/skills/narak-detector/
# Codex 프로젝트 스킬
mkdir -p .agents/skills/narak-detector && cp -R "$HOME/narak-detector-project/skills/narak-detector/." .agents/skills/narak-detector/
```

설치 위치의 상위 폴더(`.claude/skills` 등)가 없어도 된다. 같은 줄을 다시 실행하면 같은 자리의 파일을 새 내용으로 덮어쓴다. 빈 임시 HOME과 빈 프로젝트 폴더에서 세 줄을 그대로 실행해, 첫 실행이 성공하는 것과, 원본 `SKILL.md`를 바꾼 뒤 다시 실행하면 설치 위치 바로 아래의 `SKILL.md`가 바뀌고 안쪽에 중첩된 `SKILL.md`가 생기지 않는 것을 확인했다(공백이 든 HOME·프로젝트 경로 포함).

새 버전을 받은 뒤(`git -C ~/narak-detector-project pull`) 같은 줄을 다시 실행하면 반영된다. 덮어쓰기는 새 버전에서 없어진 파일을 지우지 않고 남긴다. 그런 파일까지 맞추려면 기존 사본을 스킬 탐색 경로 밖의 아직 없는 경로로 옮긴 뒤 새로 복사한다. 아래 두 줄은 `&&`로 이어져 있어, 앞 단계가 실패하면 뒤 단계를 실행하지 않는다. 백업 경로가 이미 있으면 교체를 중단한다. 다른 백업 이름을 정한 뒤 다시 실행한다. 옮길 기존 설치본이 없을 때도 `mv`가 실패해 복사하지 않는다(처음 설치는 위의 줄을 쓴다).

```sh
# 예: Claude Code 개인 스킬을 완전히 바꿀 때
test ! -e "$HOME/narak-detector-skill-old" && mv "$HOME/.claude/skills/narak-detector" "$HOME/narak-detector-skill-old" &&
mkdir -p "$HOME/.claude/skills/narak-detector" && cp -R "$HOME/narak-detector-project/skills/narak-detector/." "$HOME/.claude/skills/narak-detector/"
```

스킬 폴더만 저장소 밖에 복사해도 다섯 단계의 스크립트가 끝까지 돌고 출력이 같다는 것을 확인했다(`tests/test_skill_folder.py`도 검사한다). 복사한 폴더의 구조(폴더 바로 아래 `SKILL.md`)는 예전 설치와 같다. 예전 설치로 한 2026-12-09 E2E에서 codex-cli 0.172.0이 프로젝트의 `.agents/skills/narak-detector`에 있는 스킬을 자연어 요청으로 골라 입력 4개를 끝까지 실행했다. 비대화형 `codex exec`에는 `-c web_search="live"`를 줘 웹 검색을 켰다([기록](docs/eval/e2e-2026-12-09.md)). 이 변경 뒤에 호스트가 복사한 폴더를 골라 실행하는 것은 다시 확인하지 않았다. Codex 개인 범위 설치 경로도 확인하지 않았다.

### Claude Code 플러그인

```sh
claude plugin marketplace add ~/narak-detector-project
claude plugin install narak-detector@narak-detector
```

설치한 뒤 Claude Code를 새로 시작한다. 플러그인으로 설치하면 스킬 이름이 `narak-detector:narak-detector`로 보인다. Claude Code 2.1.346에서 임시 설정 폴더(`CLAUDE_CONFIG_DIR`)로 위 두 명령을 실행해 설치, `claude plugin details`의 스킬 목록, 설치된 사본의 스크립트 다섯 단계 실행을 확인했다. 에이전트가 플러그인의 스킬을 골라 실행하는 것과 슬래시 호출, GitHub 저장소를 바로 마켓플레이스로 추가하는 방법은 확인하지 않았다.

갱신: 이렇게 로컬 폴더를 마켓플레이스로 추가한 설치는 그 clone을 직접 읽는다(`claude plugin list`의 `Read from`이 clone 경로다). clone을 갱신하고(`git -C ~/narak-detector-project pull`) Claude Code를 새로 시작하거나 `/reload-plugins`를 실행하면 반영된다. Claude Code 2.1.346에서 clone에만 파일을 더하고 `version`을 그대로 둔 채 `claude plugin details`를 다시 실행해 반영되는 것을 확인했다. `version`이 바뀌어야 갱신된다는 것은 플러그인을 캐시 사본으로 설치하는 방식(GitHub 등 원격 소스)에 대한 문서의 설명이다([플러그인 로딩 문서](https://code.claude.com/docs/en/plugins/loading)). 이 저장소의 `version`은 `VERSION`과 같고 릴리스 때만 오른다.

플러그인 방식은 저장소 루트를 플러그인 소스로 쓴다. Claude Code 2.1.346은 위처럼 clone을 읽으면서도, 설치할 때 저장소 폴더의 파일을 설정 폴더(기본 `~/.claude`)의 `plugins/cache/narak-detector/narak-detector/0.1.0/`에 복사해 두었다. 옛 PR 40 검증에서 깨끗한 clone을 등록했을 때 이 캐시에는 추적 파일 53개(테스트와 개발 문서 포함)가 들어갔고 `.git`은 들어가지 않았다. 이 캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다.

### Codex 플러그인

```sh
codex plugin marketplace add ~/narak-detector-project
codex plugin add narak-detector@narak-detector
```

codex-cli 0.177.3에서 임시 `CODEX_HOME`으로 위 두 명령을 실행해 설치와, 모델에 넘기는 스킬 목록(`codex debug prompt-input`, 모델은 부르지 않음)에 `narak-detector:narak-detector`가 설치된 사본의 경로로 들어가는 것, 그 사본의 스크립트 다섯 단계 실행을 확인했다. 에이전트가 플러그인의 스킬을 골라 실행하는 것은 확인하지 않았다.

설치하면 저장소 폴더가 Codex 홈(기본 `~/.codex`, `CODEX_HOME`으로 바꿀 수 있다)의 `plugins/cache/narak-detector/narak-detector/0.1.0/`에 복사된다. 옛 PR 40 검증에서 깨끗한 clone을 등록했을 때 codex-cli 0.177.3의 캐시에는 추적 파일 53개와 clone의 `.git`이 들어갔다. 이 캐시의 `skills/narak-detector/`에는 스킬 파일 20개가 있다. clone을 갱신했을 때 Codex가 이 사본을 언제 다시 만드는지는 확인하지 않았다.

### 예전 방식(저장소 루트를 스킬 폴더로 clone)에서 옮기기

예전 README는 저장소 전체를 `~/.claude/skills/narak-detector`, `.claude/skills/narak-detector`, `.agents/skills/narak-detector`에 clone하게 했다. 이 변경 뒤에 그 폴더에서 `git pull`을 하면 루트에 `SKILL.md`가 없고 스킬은 `skills/narak-detector/SKILL.md`에 있다. 격리한 설정 폴더에서 확인한 결과는 다음과 같다.

- Claude Code 2.1.346, 개인 스킬 폴더: 루트의 `.claude-plugin/plugin.json` 때문에 스킬 폴더 플러그인 `narak-detector@skills-dir`로 불려 스킬을 찾는다. 스킬 이름은 `narak-detector:narak-detector`로 바뀐다.
- codex-cli 0.177.3, 프로젝트의 `.agents/skills`: 스킬을 `narak-detector:narak-detector`로 찾는다.
- Claude Code 프로젝트 스킬 폴더(`.claude/skills`): 작업 폴더를 신뢰하기 전에는 건너뛰어 확인하지 못했다. 이보다 오래된 호스트 버전도 확인하지 않았다.

계속 쓸 수는 있어도 스킬 이름이 바뀌고 저장소 전체가 스킬 폴더에 남으므로, clone을 스킬 폴더 밖으로 옮기고 위의 복사나 플러그인 설치 중 하나로 다시 설치하기를 권한다. 옛 clone을 둔 채 같은 호스트에 플러그인도 설치하면 호스트마다 다르게 보인다. Claude Code 2.1.346은 설치한 플러그인을 쓰고 옛 clone(`narak-detector@skills-dir`)을 `Not loaded`로 표시한다. codex-cli 0.177.3은 `narak-detector:narak-detector`를 두 번(옛 clone과 설치 사본) 목록에 올린다.

옮길 곳은 아직 없는 경로여야 한다. 이미 있는 폴더를 주면 `mv`가 clone을 그 안으로 넣는다. 아래 명령은 옮길 곳이 이미 있으면 아무것도 하지 않고 끝난다. 그때는 다른 경로를 쓰고, 위 명령의 `~/narak-detector-project`를 그 경로로 바꿔 쓴다.

```sh
# 예: Claude Code 개인 스킬로 clone해 둔 경우
test ! -e ~/narak-detector-project && mv ~/.claude/skills/narak-detector ~/narak-detector-project
```

## 사용

자연어로 부른다: "이 글 내일 저녁 7시에 올릴 건데 나락 감지 좀 해 줘: ./blog-post.md"

이미지도 자연어로 넘긴다: "이 썸네일 올려도 될까? ./thumb.png". 에이전트가 이미지를 보고 글자를 `narak-reports/<이름>/image-text.md`에 옮겨 적은 뒤 그 문서와 이미지(`--image`)로 스크립트를 돌린다.

스킬이 받는 인자는 아래 형식이다. 슬래시 명령으로 부를 때의 이름은 설치 방식에 따라 다르다(폴더 복사는 `narak-detector`, 플러그인은 `narak-detector:narak-detector`로 보인다). 이 변경 뒤의 실제 세션에서 슬래시 호출은 어느 설치 방식으로도 확인하지 않았다.

```text
/narak-detector ./blog-post.md
/narak-detector ./youtube-script.txt --publish-at 2026-12-10T19:00:00+09:00 --platform youtube
/narak-detector ./vlog.srt --platform youtube
```

결과는 현재 디렉터리의 `narak-reports/<확장자를 뺀 파일 이름>/report.json`과 `report.md`에 생긴다. 원문 파일은 바꾸지 않는다. 웹 검색을 쓸 수 없는 환경에서는 상태가 `insufficient_evidence`로 끝난다.

예시 보고서: [`skills/narak-detector/examples/spend-10m.report.md`](skills/narak-detector/examples/spend-10m.report.md) (명세 7장의 가상 사례). 자막 파일의 합성 예시는 [`subtitle.report.md`](skills/narak-detector/examples/subtitle.report.md)(SRT)와 [`subtitle-live.report.md`](skills/narak-detector/examples/subtitle-live.report.md)(VTT)다. 이미지의 합성 예시는 [`image-card.report.md`](skills/narak-detector/examples/image-card.report.md)(글자 카드)와 [`image-photo.report.md`](skills/narak-detector/examples/image-photo.report.md)(사진 역할의 그림)다.

## 스크립트만 쓰기

에이전트 없이 결정적 단계만 돌려 볼 수 있다. 저장소 루트에서 실행한다(출력은 루트의 `work/`에 생긴다).

```sh
python skills/narak-detector/scripts/extract_content.py skills/narak-detector/examples/spend-10m.md --publish-at 2026-12-10T19:00:00+09:00 -o work/extract.json --draft-out work/draft.json
python skills/narak-detector/scripts/calculate_status.py skills/narak-detector/examples/spend-10m.draft.json --extract skills/narak-detector/examples/spend-10m.extract.json --content skills/narak-detector/examples/spend-10m.md -o work/report.json
python skills/narak-detector/scripts/generate_report.py work/report.json -o work/report.md
```

스크립트의 종료 코드는 네 스크립트(`extract_content.py`, `search_support.py`, `calculate_status.py`, `generate_report.py`)에 같다([ADR 0007](docs/adr/0007-cli-exit-codes-all-scripts.md)). 0은 성공이다. 1은 그 스크립트가 맡은 검사에서 걸린 경우뿐이다: `search_support.py check-queries`의 검색어 거절(표준 출력이 `ok: false`와 `problems`를 가진 JSON), `calculate_status.py`의 초안 검증 실패(표준 오류의 `draft: ` 줄), `generate_report.py`의 보고서 스키마 실패(`schema: ` 줄). `extract_content.py`와 `search_support.py`의 `windows`·`normalize`는 1로 끝나지 않는다. 2는 실행 오류이고 표준 출력에는 아무것도 쓰지 않는다(표준 출력에 쓰다가 파이프가 끊기면 이미 넘어간 바이트는 되돌릴 수 없다). 인자 오류는 `usage:`로 시작하는 사용법과 `error:` 줄로 여러 줄이다. 그 밖의 2는 표준 오류 전체가 `오류: `로 시작하는 한 줄이고, 첫머리로 종류를 가린다: `오류: 파일을 읽을 수 없다: `는 입력 파일 없음·폴더·권한·UTF-8 아님, `오류: 파일을 쓸 수 없다: `는 출력 경로(`-o`, `--draft-out`, 끊긴 파이프는 `-`)에 쓸 수 없음, 그 밖의 `오류: `는 입력값이나 내용의 오류(JSON 형식, `--publish-at` 형식, 초안에 필요한 키가 없음, 출처 JSON이 배열이 아님, `extract_content.py`의 두 출력이 둘 다 표준 출력이거나 같은 파일 등)다. `generate_report.py -o <파일>`이 `오류: 파일을 쓸 수 없다: - (<사유>)`로 끝나면(경로가 `-`) Markdown 파일은 이미 다 쓰였고 결과 요약만 표준 출력에 쓰지 못한 것이다. 경로나 입력을 고치지 말고, 생성된 파일을 확인한 뒤 요약을 받을 표준 출력을 복구해 같은 명령을 다시 실행한다. `오류: ` 줄, `draft: `·`schema: ` 진단, 인자 오류의 `error:` 줄은 개인정보 후보(이메일, 전화번호, 주민등록번호, 호칭이 붙은 이름. 경로에 든 것 포함)를 통일 표기로 가린다. 그 밖의 입력값(잘못된 시각 문자열, 허용값 밖의 값 등)은 진단에 실릴 수 있다. JSON 형식 오류는 위치(행, 열)만 적는다. `calculate_status.py`가 원문(`--content`) 파일을 열지 못하는 것(없음, 폴더, 권한)은 오류가 아니라 경고이고, 이 경고는 보고서를 쓴 뒤에만 나온다(ADR 0004). 원문을 열었지만 UTF-8이 아니면 초안 검증 실패(종료 코드 1, `draft: ` 줄)다.

## 데이터 흐름

- 원문 전체는 스킬을 실행하는 호스트 에이전트의 LLM 제공자(예: Anthropic, OpenAI)에게 전달된다. 엠바고 콘텐츠라면 해당 제공자의 데이터 처리 조건을 먼저 확인한다.
- 이미지도 에이전트가 직접 보므로, 호스트가 모델을 어디서 돌리느냐에 따라 그 제공자에게 전달될 수 있다. 이 스킬은 호스트가 모델을 어디서 돌리는지 정하지 않는다. 가린 사본을 넘기는 것을 권한다.
- 검색 엔진에는 원문이 아닌 주제어만 전달된다(`search_support.py check-queries`로 확인).
- 스크립트는 로컬에서만 실행되고 네트워크에 접속하지 않는다. JSON과 Markdown 산출물은 표준 출력이나 `-o`·`--draft-out`으로 받은 경로에만 쓴다. 오류·경고와, `generate_report.py`가 Markdown을 표준 출력으로 낼 때의 결과 요약은 표준 오류로 나온다(ADR 0006). 스킬로 실행할 때는 에이전트가 `narak-reports/` 아래 경로를 지정한다.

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
| `docs/` | 명세, 로드맵, ADR |
| `CONTRIBUTING.md` | 기여 안내(평가 사례와 시험 자료 규칙) |

## 개발 문서

- 원본 요구사항: [`docs/PROJECT.md`](docs/PROJECT.md)
- 단계와 남은 일: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- 명세에 없던 결정: [`docs/adr/`](docs/adr/)의 ADR(번호순)
- 기여 안내: [`CONTRIBUTING.md`](CONTRIBUTING.md)

## 라이선스

MIT 라이선스로 배포한다. 전문은 [`LICENSE`](LICENSE)에 있다.
