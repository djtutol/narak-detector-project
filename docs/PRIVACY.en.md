# Privacy notice

[한국어](PRIVACY.md) · [Back to README](../README.en.md)

Last updated: 2026-12-21. This page describes how the current version of Narak Detector handles data. It is a description, not a legal guarantee.

## In short

- The maker (GitHub user `djtutol`) runs no server for this plugin and does not receive your content, your reports or your search queries from it. The scripts contain no analytics, tracking or network code.
- Your content is processed by the AI provider behind the app you run the plugin in, such as Anthropic for Claude or OpenAI for Codex and ChatGPT. Your app's settings can change which company that is.
- Working files and reports stay in a `narak-reports/` folder until you delete them.

## What is processed, why, and who receives it

| Data | Why | Who receives it |
|---|---|---|
| The full text of your post or subtitle file, including any personal data in it | To find passages that could cause trouble | The AI provider behind your app |
| Images you hand over, including anyone or anything visible in them | The app's AI model looks at the image, copies out the text and checks whether a QR code is visible. It does not decode QR codes or open their links | Depends on where your app runs its model. If it runs on the provider's servers, the provider receives the image |
| Frame sheets taken from a video (scenes with their time stamps) | You make them yourself with ffmpeg. The app's AI model looks at the sheets only to check whether a QR code is visible. The scripts only measure the video file's hash and size and do not decode the video | Same as images |
| Image metadata such as shooting location, device and time | The scripts record only which kinds of metadata are present, not the values | The values stay in the original file. If your app sends that file to its provider, the metadata can go with it |
| Publishing time, region, platform and audience, if you give them | To judge timing and context | The AI provider behind your app |
| Web search queries (the skill asks for topic words only) | To find recent news that overlaps with your publishing time | The web search service your app uses |

The skill tells the agent to use topic words only and to run a query check before searching. The check blocks less than the instruction asks for, and nothing technically stops the agent from skipping it.

- Queries the check rejects: those with a phone number, email address, resident registration number or name in a format the script recognizes; those that match 30 or more consecutive characters of your text after both are normalized and spaces are removed; and those longer than 80 characters as entered.
- Queries that can pass: those with a number or name the script does not recognize (for example, a Korean 070 number, a phone number from another country, or a name without a Korean honorific), or a sentence from your text shorter than 30 characters.
- What your app does: it may rewrite the query or send other information with it, such as an approximate location ([ChatGPT example](https://help.openai.com/en/articles/9237897-searching-the-web-with-chatgpt)). The app's own terms cover this.

The plugin does not ask for passwords, API keys, payment details or an account.

## What is stored, and for how long

The scripts write files only to the output paths they are given. When the agent runs the skill, that is `narak-reports/<file name without extension>/` under your current folder. Nothing deletes the files automatically, so they stay until you delete them. Checking a file with the same name again can overwrite the earlier results. When a post with pictures is checked in two runs (manuscript and pictures), the pictures' results go to a separate `narak-reports/<name>-images/` folder.

| File | What it holds | Masking |
|---|---|---|
| `extract.json` | A copy of your text, the platform and audience you gave, the file path | Only what is recognized in the text and title |
| `image-text.md` (images only) | The text copied from the image | Not masked |
| `draft.json` | The agent's notes, quotes, search queries, platform and audience, the file path | Not masked automatically. The agent is told to mask quotes, but the scripts do not guarantee it |
| `sources.json`, `evidence.json` | Titles, URLs and descriptions of sources | Not masked |
| `report.json`, `report.md` | The report, quotes, sources, the file path | Only what is recognized |

"Recognized" means phone numbers, email addresses, resident registration numbers and names in formats the scripts know. Anything else can remain, even in the report. **Do not share the working files or the folder name as they are.** Read the report too before you pass it on.

Also recorded:

- A hash of your text, and each image's file name, hash, size, format and kinds of metadata: to check that the files did not change during the review.
- Whether a QR code was seen in each image, where it is and what it seems to be for: to point out what a person should check. If you scan a code yourself and describe it, leave out passwords, tokens, account numbers and links, and give only the kind, such as "Wi-Fi login". The agent is told not to copy such values, but the scripts do not guarantee it.
- The video's file name, hash, size and length and the times of the extracted scenes (video QR check only): to confirm the sheets did not change and to state in the report what was looked at. The sheet folder you make (`narak-reports/<name>/sheets/`) holds the video's scenes as they are, so delete it too when you are done.
- The person you say checked an image: recorded to show who checked it, so a name or role can remain in the draft and the report. You can give a role such as "editor" instead of a real name.
- Paths in the conversation: the agent writes the path with the original file name to tell you where the results are.

The scripts run wherever your app runs commands. With Claude Code or the Codex CLI on your computer, that is your computer. If an app runs them in a cloud environment, the files are created there and follow that service's storage rules. Your app may also keep its own conversation history.

The AI provider and the search service keep data under their own terms (for example, [Anthropic](https://www.anthropic.com/legal/privacy) and [OpenAI](https://openai.com/policies/privacy-policy/)). The terms can differ by plan and contract. Check them before you use unpublished or embargoed material.

## What the maker can see

- If you install the plugin from a directory, Anthropic and OpenAI show plugin publishers usage figures such as the number of installs, active users and how often a skill is used ([Anthropic](https://claude.com/docs/connectors/building/after-publishing#track-published-plugin-usage), [OpenAI](https://developers.openai.com/plugins/deploy/analytics)). Those figures come from the directory, not from code in this plugin.
- Anything you post in [GitHub Issues](https://github.com/djtutol/narak-detector-project/issues) is public.

## Your choices

- Hand over a copy with faces, documents, license plates, phone numbers, QR codes and metadata removed.
- Always remove resident registration numbers and personal data of children under 13 before you hand anything over.
- Delete the `narak-reports/` folder when you are done.
- Turn off web search in your app. The skill then ends with "insufficient evidence" instead of a verdict.
- Uninstall the plugin. Reports you already made stay until you delete them.

The plugin is not directed at children.

## Contact

Ask questions in [GitHub Issues](https://github.com/djtutol/narak-detector-project/issues). Issues are public, so do not include your draft, a report or personal data.

Details of the data flow are in [Limits and data flow](LIMITS.md#데이터-흐름) (Korean). If this page changes, the history is in the [repository](https://github.com/djtutol/narak-detector-project/commits/main/docs/PRIVACY.en.md).
