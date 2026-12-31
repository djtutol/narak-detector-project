# 사용법

[README로 돌아가기](../README.md) · [English](USAGE.en.md)

## 사용

자연어로 부른다: "이 글 내일 저녁 7시에 올릴 건데 나락 감지 좀 해 줘: ./blog-post.md"

이미지도 자연어로 넘긴다: "이 썸네일 올려도 될까? ./thumb.png". 에이전트가 이미지를 보고 글자를 `narak-reports/<이름>/image-text.md`에 옮겨 적은 뒤 그 문서와 이미지(`--image`)로 스크립트를 돌린다.

영상은 QR 코드만 본다: "이 영상에 QR 코드 찍힌 데 없는지 봐 줘: ./vlog.mp4". 에이전트가 운영체제에 맞는 ffmpeg 명령을 보여 주면, 빈 폴더 `narak-reports/<이름>/sheets/`에서 직접 실행해 장면 모음 사진을 만든다(2분 이하는 0.2초, 더 길면 0.5초 간격을 권한다. 명령은 `SKILL.md` 1단계의 "영상 속 QR 코드"에 있다). 에이전트가 그 사진을 보고 `--video`와 `--video-sheets`로 스크립트를 돌린다. 소리와 QR 코드가 아닌 화면은 보지 않는다.

그림이 든 글은 원고와 그림을 나눠 검사한다: "이 글이랑 그림들 올려도 될까? ./post.md ./img1.png ./img2.png". 에이전트가 원고는 텍스트로, 그림은 모아서 이미지로 따로 돌리고 두 결과 요약을 함께 알려 준다. 그림을 `--image`로 원고와 함께 넘기면 원고 전체가 기계가 옮겨 적은 글로 다뤄지기 때문이다.

남의 저작물(앨범·책 표지, 포스터, 캐릭터, 남의 사진, 방송 장면, 가사, 긴 인용)이 보이면 지적하고, 직접 만든 것인지, 허락이나 출처가 있는지 같은 확인할 점과 고칠 방법을 적는다. 침해 여부는 정하지 않는다. 출처 한 줄이면 되는 가벼운 지적은 등급 "눈치 보기"로만 남고 수동 검토로 보내지 않는다.

스킬이 받는 인자는 아래 형식이다. 슬래시 명령으로 부를 때의 이름은 설치 방식에 따라 다르다(폴더 복사는 `narak-detector`, 플러그인은 `narak-detector:narak-detector`로 보인다). 이 변경 뒤의 실제 세션에서 슬래시 호출은 어느 설치 방식으로도 확인하지 않았다.

```text
/narak-detector ./blog-post.md
/narak-detector ./youtube-script.txt --publish-at 2026-12-10T19:00:00+09:00 --platform youtube
/narak-detector ./vlog.srt --platform youtube
```

결과는 현재 디렉터리의 `narak-reports/<확장자를 뺀 파일 이름>/report.json`과 `report.md`에 생긴다. 원문 파일은 바꾸지 않는다. 웹 검색을 쓸 수 없는 환경에서는 상태가 `insufficient_evidence`로 끝난다.

예시 보고서: [`skills/narak-detector/examples/spend-10m.report.md`](../skills/narak-detector/examples/spend-10m.report.md) (명세 7장의 가상 사례). 자막 파일의 합성 예시는 [`subtitle.report.md`](../skills/narak-detector/examples/subtitle.report.md)(SRT)와 [`subtitle-live.report.md`](../skills/narak-detector/examples/subtitle-live.report.md)(VTT)다. 이미지의 합성 예시는 [`image-card.report.md`](../skills/narak-detector/examples/image-card.report.md)(글자 카드)와 [`image-photo.report.md`](../skills/narak-detector/examples/image-photo.report.md)(사진 역할의 그림), [`image-qr.report.md`](../skills/narak-detector/examples/image-qr.report.md)(QR 코드가 보이는 그림)다. 영상 속 QR 코드의 합성 예시는 [`video-qr.report.md`](../skills/narak-detector/examples/video-qr.report.md)다(저장소에는 모음 사진만 있고 영상은 없다). 남의 저작물의 합성 예시는 [`image-cover.report.md`](../skills/narak-detector/examples/image-cover.report.md)(앱 화면 속 앨범 표지)와 [`copyright-text.report.md`](../skills/narak-detector/examples/copyright-text.report.md)(출처 없는 긴 인용과 가사)다.

## 지원하는 입력

| 입력 | 형식 | 읽는 방식 |
|---|---|---|
| 텍스트·Markdown | `.md`, `.markdown`, `.txt`, 확장자 없는 파일 | 스크립트가 줄 단위로 읽고, 지적의 인용을 원문 줄과 대조한다. |
| 자막 | `.srt`, `.vtt` (사람이 쓴 자막) | 칸마다 본문과 시간 구간을 뽑아 지적의 위치를 `00:08-00:15`처럼 적는다. 영상의 화면과 소리는 보지 않는다. |
| 이미지 | PNG, JPEG (한 장 20MiB까지) | 에이전트의 모델이 이미지를 직접 보고, 글자는 문서로 옮겨 적고 화면의 문제는 이미지 영역 위치로 적는다. 스크립트는 OCR이나 얼굴 인식을 하지 않고 파일 형식, 해시, 메타데이터 종류만 확인한다. 화면 지적과 옮겨 적은 글자 속 식별자 지적은 판정을 high로 제한하고 사람 확인으로 넘긴다(예시 카드뉴스의 전화번호 지적은 `review_required`). 이미지마다 QR 코드가 보이는지도 확인한다. 내용은 해독하지 않으므로 사람이 직접 스캔해 봐야 한다. |
| 영상 속 QR 코드 | 사용자가 ffmpeg로 만든 모음 사진 폴더(`--video-sheets`)와 영상 파일(`--video`) | 스크립트는 영상을 풀지 않고 해시와 크기만 잰다. 에이전트의 모델이 시각이 찍힌 4x4 모음 사진에서 QR 코드만 찾고, 찾은 QR 코드는 찍힌 시각의 구간(`00:00:02.000~00:00:03.200`)으로 적는다. 장면 사이, 간격보다 짧게 나온 QR 코드, 소리, QR 코드가 아닌 화면은 보지 않아 `no_material_risk_found`가 나오지 않는다. 모음 사진을 `--image`로 넘기면 받지 않는다. |

## 스크립트만 쓰기

에이전트 없이 결정적 단계만 돌려 볼 수 있다. 저장소 루트에서 실행한다(출력은 루트의 `work/`에 생긴다).

```sh
python skills/narak-detector/scripts/extract_content.py skills/narak-detector/examples/spend-10m.md --publish-at 2026-12-10T19:00:00+09:00 -o work/extract.json --draft-out work/draft.json
python skills/narak-detector/scripts/calculate_status.py skills/narak-detector/examples/spend-10m.draft.json --extract skills/narak-detector/examples/spend-10m.extract.json --content skills/narak-detector/examples/spend-10m.md -o work/report.json
python skills/narak-detector/scripts/generate_report.py work/report.json -o work/report.md
```

### 종료 코드

스크립트의 종료 코드는 네 스크립트(`extract_content.py`, `search_support.py`, `calculate_status.py`, `generate_report.py`)에 같다([ADR 0007](adr/0007-cli-exit-codes-all-scripts.md)). 0은 성공이다. 1은 그 스크립트가 맡은 검사에서 걸린 경우뿐이다: `search_support.py check-queries`의 검색어 거절(표준 출력이 `ok: false`와 `problems`를 가진 JSON), `calculate_status.py`의 초안 검증 실패(표준 오류의 `draft: ` 줄), `generate_report.py`의 보고서 스키마 실패(`schema: ` 줄). `extract_content.py`와 `search_support.py`의 `windows`·`normalize`는 1로 끝나지 않는다. 2는 실행 오류이고 표준 출력에는 아무것도 쓰지 않는다(표준 출력에 쓰다가 파이프가 끊기면 이미 넘어간 바이트는 되돌릴 수 없다). 인자 오류는 `usage:`로 시작하는 사용법과 `error:` 줄로 여러 줄이다. 그 밖의 2는 표준 오류 전체가 `오류: `로 시작하는 한 줄이고, 첫머리로 종류를 가린다: `오류: 파일을 읽을 수 없다: `는 입력 파일 없음·폴더·권한·UTF-8 아님, `오류: 파일을 쓸 수 없다: `는 출력 경로(`-o`, `--draft-out`, 끊긴 파이프는 `-`)에 쓸 수 없음, 그 밖의 `오류: `는 입력값이나 내용의 오류(JSON 형식, `--publish-at` 형식, 초안에 필요한 키가 없음, 출처 JSON이 배열이 아님, `extract_content.py`의 두 출력이 둘 다 표준 출력이거나 같은 파일 등)다. `generate_report.py -o <파일>`이 `오류: 파일을 쓸 수 없다: - (<사유>)`로 끝나면(경로가 `-`) Markdown 파일은 이미 다 쓰였고 결과 요약만 표준 출력에 쓰지 못한 것이다. 경로나 입력을 고치지 말고, 생성된 파일을 확인한 뒤 요약을 받을 표준 출력을 복구해 같은 명령을 다시 실행한다. `오류: ` 줄, `draft: `·`schema: ` 진단, 인자 오류의 `error:` 줄은 개인정보 후보(이메일, 전화번호, 주민등록번호, 호칭이 붙은 이름. 경로에 든 것 포함)를 통일 표기로 가린다. 그 밖의 입력값(잘못된 시각 문자열, 허용값 밖의 값 등)은 진단에 실릴 수 있다. JSON 형식 오류는 위치(행, 열)만 적는다. `calculate_status.py`가 원문(`--content`) 파일을 열지 못하는 것(없음, 폴더, 권한)은 오류가 아니라 경고이고, 이 경고는 보고서를 쓴 뒤에만 나온다(ADR 0004). 원문을 열었지만 UTF-8이 아니면 초안 검증 실패(종료 코드 1, `draft: ` 줄)다.
