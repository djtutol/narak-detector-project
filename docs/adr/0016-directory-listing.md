# ADR 0016: 공식 디렉터리 제출 준비

- 상태: 제안(공식 디렉터리 등록 준비 PR에서 검토)
- 날짜: 2026-12-21
- 관련: ADR 0005(버전), ADR 0008(플러그인 매니페스트), ADR 0015(README 첫 화면)

## 배경

Anthropic과 OpenAI의 공식 플러그인 디렉터리에 등록하려면 소개 글, 아이콘, 개인정보 안내, 문의처, 사용 예가 필요하다. 지금까지 매니페스트는 직접 설치에 필요한 필드만 가졌고 소개는 한국어였다.

## 확인한 문서 (2026-12-21)

| 디렉터리 | 문서 | 여기서 쓴 요구 |
|---|---|---|
| Anthropic | [제출](https://claude.com/docs/plugins/submit), [점검표](https://claude.com/docs/plugins/pre-submission-checklist) | GitHub 저장소의 플러그인 폴더를 읽는다. 40단어 이상의 README, 라이선스, 512개 이하의 파일, 이미지가 아닌 파일은 256KiB 미만, 심볼릭 링크 없음, 내용을 바꾸는 `.gitattributes` 속성 없음 |
| Anthropic | [매니페스트 필드](https://code.claude.com/docs/en/plugins/manifest-reference#directory-listing-fields) | `icon`, `documentationUrl`, `supportUrl`, `privacyPolicyUrl` |
| Anthropic | [정책](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy) | 작동하는 사용 예 3개 이상, 문의 방법, 동작과 문제 해결 설명 |
| OpenAI | [제출](https://developers.openai.com/plugins/deploy/submission), [제출 오류](https://developers.openai.com/plugins/deploy/submission-errors) | ZIP. 표시 이름과 짧은 소개는 30자, 긴 소개는 4,000자, 시작 문장은 3개와 128자까지. 정사각형 `logo`와 `composerIcon`. 기본 소개는 영어. 훅과 앱 참조는 받지 않음 |
| OpenAI | [지침](https://developers.openai.com/plugins/plugin-guidelines) | 개인정보 처리방침과 문의처(모든 플러그인) |

문서끼리 다른 곳은 좁은 쪽을 따랐다.

- OpenAI 매니페스트의 `description`은 제출 문서가 4,000자, 오류 문서가 1,024자라고 적는다. 1,024자를 넘기지 않는다.
- OpenAI 제출 문서는 스킬만 든 플러그인의 개인정보 링크와 문의처를 선택이라고 하지만 지침은 모든 플러그인에 요구한다. 둘 다 넣는다.
- 아이콘의 크기는 OpenAI가 48~4,096px이고, Anthropic은 `claude plugin validate`(2.1.351)의 안내가 512~2,048px, 2MB 미만의 PNG라고 한다. 1,024px PNG 하나를 함께 쓴다.

## 결정

1. 두 `plugin.json`의 기본 소개는 같은 영어 글이다. 한국어 콘텐츠를 한국에 공개할 때가 대상이라는 점과 안전을 보증하지 않는다는 점을 넣는다. 표시 이름은 `Narak Detector`다. Anthropic은 표시 이름에 문자 체계 하나만 받는다. 한국어 이름과 소개는 OpenAI의 `ko-KR` 번역과 검색어(`keywords`)에 둔다. OpenAI 문서에 따르면 번역은 저장만 되고 아직 화면에 나오지 않는다. 이름 `narak-detector`와 설치 명령은 바꾸지 않는다.
2. OpenAI용은 새 형식(루트 `plugin.json`)으로 옮기지 않고 지금의 `.codex-plugin/plugin.json`을 쓴다. 제출 문서가 두 형식을 모두 받고, 매니페스트를 하나 더 만들면 맞춰야 할 곳이 늘어난다.
3. OpenAI용 ZIP은 `git archive`로 만든다. 커밋한 파일만 들어가고 따로 만들 도구가 없어도 된다. 스킬 폴더, Codex 매니페스트, 아이콘, 라이선스만 담는다. 명령은 [개발 안내](../DEVELOPMENT.md#공식-디렉터리-제출-준비)에 있다.
4. Anthropic에는 저장소 루트를 플러그인 폴더로 낸다. 테스트와 개발 문서도 검사와 설치에 포함된다. 플러그인만 별도 폴더로 나누면 줄일 수 있지만, 이미 나간 설치 방식과 문서를 함께 바꿔야 해서 이번에는 하지 않는다. 제출한 뒤에는 폴더를 바꿀 수 없고 새로 제출해야 한다.
5. `.gitattributes`의 `* text=auto eol=lf`를 `* -text`로 바꾼다. 점검표는 파일 내용을 바꾸는 속성이 루트에 있으면 검증이 멈춘다고 적는다. `text`와 `eol`이 여기에 드는지는 문서에 없어 변환하지 않는 쪽으로 맞췄다. Windows에서 받아도 LF 그대로인 것은 같다. CRLF로 저장한 파일을 Git이 고쳐 주지 않으므로 테스트가 대신 막는다.
6. 문의는 GitHub Issues로 받고 이메일은 공개하지 않는다. 별도의 이용 약관은 만들지 않고 매니페스트에도 넣지 않는다. 사용 조건은 MIT 라이선스다.
7. 개인정보 안내는 코드와 [한계와 데이터 흐름](../LIMITS.md#데이터-흐름)에서 확인한 사실만 적는다. 스크립트가 쓰는 모듈을 테스트로 고정해 "네트워크 접속 코드가 없다"는 문장이 어긋나면 실패하게 한다.
8. 아이콘은 말풍선 속 한 줄이 기울어 떨어지는 그림이다. 이 저장소를 위해 직접 그렸다. 배경을 채운 정사각형이라 밝은 화면과 어두운 화면에 같은 파일을 쓴다.

## 결과

- 소개 글, 링크, 아이콘, 파일 한도, ZIP의 내용, 사용 예의 결과가 어긋나면 `tests/test_directory_listing.py`가 실패한다. 포털의 보안 검사와 사람의 심사는 대신하지 못한다.
- Claude Code 2.1.281보다 오래된 버전의 `claude plugin validate`는 디렉터리용 필드를 모르는 필드라고 경고한다. 설치에는 영향이 없다고 문서에 적혀 있다.
- 스킬의 판정 규칙과 스크립트, 보고서 형식은 바뀌지 않는다.
