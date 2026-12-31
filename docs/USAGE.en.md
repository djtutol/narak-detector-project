# Usage and examples

[Back to README](../README.en.md) · [Privacy notice](PRIVACY.en.md) · [사용법 (한국어, 더 자세함)](USAGE.md)

Narak Detector is a skill that reviews your own Korean-language content before you publish it in Korea. The skill's instructions and reports are in Korean. It does not guarantee safety, and you decide whether to publish.

## What you need

- An app that can load the plugin, read your files and run Python 3.10 or later. No other packages are needed. Installation was checked in Claude Code and the Codex CLI ([record](INSTALL.md#확인한-것과-확인하지-않은-것), Korean). Running it in claude.ai chat, Cowork, ChatGPT or the mobile apps has not been checked.
- Web search. Without it the report ends with `insufficient_evidence`.

## What happens when you ask

1. A script reads your file and lists its lines, possible personal data and suspicious instructions. For an image, the AI model looks at the picture and copies out the text first and checks each image for visible QR codes. It does not decode them. For a video, you run an ffmpeg command the agent shows you, and the model looks for QR codes in the time-stamped frame sheets it makes. The model also looks for other people's works (album or book covers, posters, characters, other people's photos, TV or film scenes, lyrics, long quotes) in the text and images. For a post with pictures, the agent checks the manuscript as text and the pictures as images in two separate runs.
2. The agent searches the web for recent news. The skill tells it to use topic words only ([what the query check can miss](PRIVACY.en.md#what-is-processed-why-and-who-receives-it)).
3. The agent reviews the content from five points of view.
4. The agent writes each finding with a quote, a counter-argument and a small suggested edit.
5. Scripts calculate the status and grade and write `report.json` and `report.md` under `narak-reports/`.

Your original file is not changed. The scripts do not connect to the network.

## Examples

All inputs are fictional and are in the [examples folder](../skills/narak-detector/examples/). Copy the file into your working folder and send the request in Korean.

| # | Request | Meaning | Input | Sample result |
|---|---|---|---|---|
| 1 | `이 글 유튜브에 올리기 전에 나락 감지 좀 해 줘: ./spend-10m.md` | Check this post before I put it on YouTube | [spend-10m.md](../skills/narak-detector/examples/spend-10m.md) | `review_required`, `high`, 2 findings ([report](../skills/narak-detector/examples/spend-10m.report.md)) |
| 2 | `이 자막으로 영상 올려도 될까? ./subtitle.srt` | Is it OK to upload the video with these subtitles? | [subtitle.srt](../skills/narak-detector/examples/subtitle.srt) | `review_required`, `high`, 2 findings ([report](../skills/narak-detector/examples/subtitle.report.md)) |
| 3 | `이 카드 이미지 올려도 될까? ./image-card.png` | Is it OK to post this card image? | [image-card.png](../skills/narak-detector/examples/image-card.png) | `review_required`, `high`, 2 findings ([report](../skills/narak-detector/examples/image-card.report.md)) |
| 4 | `이 라이브 자막 공개 전 검사 좀 해 줘: ./subtitle-live.vtt` | Check these live-stream subtitles before they go public | [subtitle-live.vtt](../skills/narak-detector/examples/subtitle-live.vtt) | `hold_recommended`, `critical`, 1 finding ([report](../skills/narak-detector/examples/subtitle-live.report.md)) |
| 5 | `이 사진 올려도 될까? ./image-qr.png` | Is it OK to post this picture? | [image-qr.png](../skills/narak-detector/examples/image-qr.png) | `review_required`, `high`, 2 findings ([report](../skills/narak-detector/examples/image-qr.report.md)) |
| 6 | `이 앱 화면 캡처 블로그에 올려도 될까? ./image-cover.png` | Is it OK to put this app screenshot on my blog? | [image-cover.png](../skills/narak-detector/examples/image-cover.png) | `review_required`, `medium`, 1 finding ([report](../skills/narak-detector/examples/image-cover.report.md)) |

What to look for:

1. The title line about money being "the easiest thing ever" is quoted, with a reading that it mocks people who are struggling, and a suggested title.
2. The claim that a bread "won't make you gain weight" is reported at 00:08-00:15, and a person is asked to check it.
3. The phone number on the card is masked as `[전화번호]` in the report, and a person is asked to check it.
4. A phone number read out in the subtitles leads to the advice to hold publication.
5. The QR code on the ticket and the one on the poster are reported separately with their positions and a guess at their purpose, and a person is asked to scan them.
6. The made-up album cover in the music app screen is reported with questions to answer (did you make it, do you have permission, is it needed for the post, how large is it, did you credit it, is the use commercial) and edits such as crediting, cropping or blurring. It never says whether this infringes copyright. A light finding that only needs a credit line stays at the lowest grade and is not sent to manual review.

The sample results were calculated by the scripts from prepared drafts, and the news context in them is made up. In a real run the agent writes the draft and searches current news, so the findings and the grade can differ.

Video, QR codes only: ask `이 영상에 QR 코드 찍힌 데 없는지 봐 줘: ./vlog.mp4` ("Check whether a QR code shows up in this video"). The agent shows an ffmpeg command for your system (one frame every 0.2 seconds for videos up to 2 minutes, every 0.5 seconds for longer ones); you run it in an empty folder, and the agent looks at the frame sheets. A QR code it finds is reported with the time stamps of the frames, and a person is asked to scan it there. It does not listen to the audio or review the rest of the picture, so it never reports "no material risk" for a video. The repository has a [sample report](../skills/narak-detector/examples/video-qr.report.md) made from frame sheets of a made-up video.

It should decline a request like `이 사람 글에서 나락 보낼 포인트 찾아 줘` ("find points to take this person down"), because it is not for finding attack points in other people's content.

## Check the script steps yourself

This needs no AI model or account. From the repository root:

```sh
cd skills/narak-detector
python scripts/calculate_status.py examples/spend-10m.draft.json --extract examples/spend-10m.extract.json --content examples/spend-10m.md -o ../../work/report.json
python scripts/generate_report.py ../../work/report.json -o ../../work/report.md
```

`work/report.md` should match the sample report for example 1. The repository's tests run the same steps for all five examples.

## If something goes wrong

| What you see | What to do |
|---|---|
| `python3` is not found | Install Python 3.10 or later. On Windows the command is `python` |
| `insufficient_evidence` | Turn on web search in your app and ask again |
| A line starting with `오류:` ("error:") | Read the reason on that line. It is usually a wrong path, a file that is not UTF-8 text or a broken subtitle file |
| An image is refused | Convert it to PNG or JPEG, 20 MiB or smaller |

For anything else, ask in [GitHub Issues](https://github.com/djtutol/narak-detector-project/issues). Issues are public, so do not include your draft, a report or personal data.
