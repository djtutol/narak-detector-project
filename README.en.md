# Narak Detector (나락 감지기)

**Find the line that could backfire before you post it.**<br>
[한국어](README.md)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme-example-dark.svg">
  <img src="docs/images/readme-example-light.svg" width="520" alt="Fictional example in Korean. The draft title 'Spending 10 million won in a day! Spending money was the easiest thing ever lol' gets the grade 'Narak advisory', and the suggested edit is 'A day of spending 10 million won: was it really worth that much?'">
</picture>
</p>

Narak Detector is an Agent Skill for Claude Code and Codex that reviews your own content before you publish it (text and Markdown, SRT/VTT subtitles, PNG/JPEG images) for reputation risk, and writes a JSON + Markdown report with evidence, possible readings, counter-arguments and minimal edits. ("Narak" is Korean slang for a public downfall.)

Use it before posting blog posts, community posts, SNS captions, screenshots, video subtitles, ad copy, official notices, or AI-written drafts.

It is Korean-language and Korea-focused: the instructions and reports are in Korean, and personal-data detection and news context assume Korean content published in Korea (KST).

## Example

A fictional case, translated from the [sample report](skills/narak-detector/examples/spend-10m.report.md) (Korean). The orange dot in the picture is added for this page and does not appear in reports.

- Original: "Spending 10 million won in a day! Spending money was the easiest thing ever lol"
- Possible reading: while the news keeps covering people who struggle to make ends meet, "the easiest thing ever lol" can read as mocking them.
- Suggested edit: "A day of spending 10 million won: was it really worth that much?"

## Install

Python 3.10+, no dependencies. Restart the tool after installing.

Claude Code:

```sh
claude plugin marketplace add djtutol/narak-detector-project
claude plugin install narak-detector@narak-detector
```

Codex:

```sh
codex plugin marketplace add djtutol/narak-detector-project
codex plugin add narak-detector@narak-detector
```

Or install as a Claude Code personal skill, without the plugin: `git clone https://github.com/djtutol/narak-detector-project ~/narak-detector-project && mkdir -p ~/.claude/skills/narak-detector && cp -R ~/narak-detector-project/skills/narak-detector/. ~/.claude/skills/narak-detector/`

## Use

Ask in Korean and give the file path. This one means "Check whether this post is OK to publish":

> 이 글 올려도 될지 나락 감지 좀 해 줘: ./blog-post.md

## Limits

- It does not guarantee safety. The grade is not a probability of backlash, and you decide whether to publish.
- It does not review audio files or the sound and full picture of a video. For a video, the scripts only measure the file's hash and size; the AI model looks for QR codes only in time-stamped frame sheets you make with ffmpeg (audio and full video review are planned). For subtitle files it reads only the text.
- It points out other people's works it sees (album covers, lyrics, long quotes) and asks about source and permission, but it never decides whether something infringes copyright.
- It is not for finding attack points in other people's content.
- The full text of your post or subtitles is sent to the AI provider behind Claude Code or Codex (for example, Anthropic or OpenAI), and topic words go to web search to find recent news. Images may be sent too, depending on where Claude Code or Codex runs its model. Check the provider's data terms first if the content is under embargo.

## More (in Korean)

[Cases and grades](docs/CASES.md) · [Install](docs/INSTALL.md) · [Usage and inputs](docs/USAGE.md) · [Limits and data flow](docs/LIMITS.md) · [Development](docs/DEVELOPMENT.md) · [Privacy notice (English)](docs/PRIVACY.en.md)

MIT License. See [`LICENSE`](LICENSE).
