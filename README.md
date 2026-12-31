# 나락 감지기 (Narak Detector)

**올리기 전에, 논란이 될 문장을 먼저 찾아 드려요.**<br>
[English](README.en.md)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme-example-dark.svg">
  <img src="docs/images/readme-example-light.svg" width="520" alt="가상 사례 그림. 올리려던 글 '하루에 1,000만원 쓰기! 돈 쓰는 게 제일 쉬웠어요ㅋㅋ'가 나락 주의보를 받고, 수정안 '하루 1,000만원 소비 체험, 실제로 그만한 가치가 있었을까?'로 바뀐다.">
</picture>
</p>

Claude Code와 Codex에 설치해 쓰는 스킬이에요. 내가 올릴 글을 읽고, 논란이 될 수 있는 부분과 이유, 고친 문장을 보고서로 만들어요.

## 결과 예

<!-- excerpt-lines: skills/narak-detector/examples/spend-10m.report.md#L28,L32,L34 -->
- 원문: "하루에 1,000만원 쓰기! 돈 쓰는 게 제일 쉬웠어요ㅋㅋ"
- 가능한 해석: 생활고 보도가 이어지는 시기에 '제일 쉬웠어요ㅋㅋ'가 경제적 어려움을 겪는 사람들을 조롱하는 말로 읽힐 수 있다.
- 최소 수정안: 하루 1,000만원 소비 체험, 실제로 그만한 가치가 있었을까?

지어낸 사례이고, 생활고 보도도 가정이에요. [예시 보고서](skills/narak-detector/examples/spend-10m.report.md)에서 세 줄을 그대로 옮겼어요. 🟠 같은 신호등 색은 알아보기 쉽게 README에서 붙인 것이고, 보고서에는 나오지 않아요.

## 설치

Claude Code를 쓴다면 터미널에서 두 줄을 실행하고 Claude Code를 새로 시작하세요. Python 3.10 이상이 필요해요.

```sh
claude plugin marketplace add djtutol/narak-detector-project
claude plugin install narak-detector@narak-detector
```

Codex도 두 줄이면 돼요: [Codex 설치](docs/INSTALL.md#codex-github) · [다른 설치 방법과 업데이트](docs/INSTALL.md)

## 쓰는 말

평소 말하듯 부탁하고, 파일 위치를 함께 적으세요.

> 이 글 올려도 될지 나락 감지 좀 해 줘: ./blog-post.md

글(`.md`, `.txt`), 자막(`.srt`, `.vtt`), 이미지(PNG, JPEG)를 볼 수 있어요. 안전을 보증하지는 않아요. 올릴지 말지는 직접 정해 주세요.

## 이런 것을 찾아요

블로그 글, SNS 게시물, 카톡 캡처, 유튜브 자막, 광고 문구, 공지, AI가 쓴 초안을 올리기 전에 쓰세요. 아래는 모두 지어낸 문장이에요.

- 📞 **개인정보**: "이벤트 당첨자 김가상님(010-0000-0000) 축하드려요! 연락 주세요"<br>
  🔴 나락 경보. 전화번호가 그대로 드러나요.
- 💊 **확인되지 않은 건강 주장**: "연구에 따르면 이 차를 마시면 암 발생률이 90% 줄어듭니다."<br>
  🟠 나락 주의보. 사실인지 사람이 확인해야 해요.
- 🎓 **당사자를 가볍게 다루는 표현**: "수능 망친 애들 모여라ㅋㅋ 인생 끝났다 이제"<br>
  🟡 댓글창 주의. 수험생을 놀리는 말로 읽힐 수 있어요.

이미지 속 QR 코드, 출처 없이 쓴 남의 저작물(앨범 표지, 가사, 긴 인용), 잘리면 뜻이 바뀌는 문장, 협찬 표시 누락 등 [전체 사례와 등급의 뜻](docs/CASES.md)도 볼 수 있어요. 동영상은 지금은 자막 파일과 영상 속 QR 코드만 검토하고, 자막 없는 동영상과 음성도 처리할 [계획](docs/CASES.md#앞으로-계획)이에요.

## 꼭 알아 두세요

- 글과 자막은 내용 전체가 Claude Code나 Codex가 쓰는 AI 회사(Anthropic, OpenAI 등)로 전달돼요. 이미지는 Claude Code나 Codex가 AI 모델을 어디서 돌리느냐에 따라 전달될 수 있어요. 공개 전 비밀 자료라면 그 회사의 데이터 처리 조건을 먼저 확인하세요.
- 사진은 다른 사람의 얼굴, 문서, 차량 번호판을 가린 사본으로 넘겨 주세요. 자막은 글자만 읽고, 영상의 화면과 소리는 보지 않아요.
- 한국어로 한국에 공개하는 콘텐츠가 기준이에요. 주제어를 웹 검색에 보내 최근 뉴스를 찾고, 확인하지 못하면 판단을 보류해요.
- 저작권은 침해인지 아닌지 정하지 않아요. 남의 저작물로 보이는 것을 짚고, 출처·허락처럼 직접 확인할 점과 고칠 방법을 알려 줘요.
- 내가 올릴 콘텐츠를 고치는 데 쓰세요. 남의 글에서 공격할 거리를 찾는 도구가 아니에요.

Markdown 보고서의 제목 바로 아래에는 이 안내가 붙어요. `no_material_risk_found`는 중대한 위험을 찾지 못했다는 뜻이에요.

<!-- excerpt-lines: skills/narak-detector/examples/spend-10m.report.md#L3 -->
> 등급은 가장 심각한 발견 사항을 기준으로 한 표시이며 실제 논란 확률이 아닙니다. `no_material_risk_found`도 안전을 보증하지 않으며, 공개 여부는 사람이 결정합니다.

## 더 알아보기

- [사례와 결과 읽는 법](docs/CASES.md)
- [설치](docs/INSTALL.md)
- [사용법과 지원하는 입력](docs/USAGE.md)
- [한계와 데이터 흐름](docs/LIMITS.md)
- [개인정보 안내](docs/PRIVACY.md): 파이썬 스크립트를 실행하고 `narak-reports/`에 파일을 남겨요. 내 글을 제작자에게 보내지 않아요.
- [개발 안내](docs/DEVELOPMENT.md) · [기여 안내](CONTRIBUTING.md) · [변경 기록](CHANGELOG.md)

## 라이선스

MIT 라이선스예요. 전문은 [`LICENSE`](LICENSE)에 있어요.
