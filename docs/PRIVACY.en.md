# Privacy notice

[한국어](PRIVACY.md) · [Back to README](../README.en.md)

Last updated: 2026-12-21. This page describes how the current version of Narak Detector handles data. It is a description, not a legal guarantee.

## In short

- The maker (GitHub user `djtutol`) runs no server for this plugin and does not receive your content, your reports or your search queries from it. The scripts contain no analytics, tracking or network code.
- Your content is processed by the AI provider behind the app you run the plugin in, such as Anthropic for Claude or OpenAI for Codex and ChatGPT.
- Working files and reports stay in a `narak-reports/` folder until you delete them.

## What is processed, why, and who receives it

| Data | Why | Who receives it |
|---|---|---|
| The full text of your post or subtitle file, including any personal data in it | To find passages that could cause trouble | The AI provider behind your app |
| Images you hand over, including anyone or anything visible in them | The app's AI model looks at the image and copies out the text | Depends on where your app runs its model. If it runs on the provider's servers, the provider receives the image |
| Image metadata such as shooting location, device and time | The scripts record only which kinds of metadata are present, not the values | The values stay in the original file. If your app sends that file to its provider, the metadata can go with it |
| Publishing time, region, platform and audience, if you give them | To judge timing and context | The AI provider behind your app |
| Search queries made of topic words | To find recent news that overlaps with your publishing time | The web search service your app uses |

Search queries are meant to hold topic words only. The skill tells the agent to run a check that rejects queries copied from your text or containing phone numbers, email addresses, Korean resident registration numbers or names the script recognizes. The agent carries this out, so the check cannot technically block every query, and it can miss names it does not recognize, such as names in English letters.

The plugin does not ask for passwords, API keys, payment details or an account.

## What is stored, and for how long

The scripts write files only to the output paths they are given. When the agent runs the skill, that is `narak-reports/<file name>/` under your current folder:

- `extract.json`: a copy of your text, with recognized phone numbers, email addresses, resident registration numbers and names masked. The file path is kept as you gave it.
- `image-text.md` (images only): the text the agent copied from the image, not masked.
- `draft.json`, `sources.json`, `evidence.json`: the agent's notes, quotes, search queries and sources. `draft.json` also keeps the file path as you gave it.
- `report.json`, `report.md`: the report, with quotes from your content.

Masking covers the formats the scripts recognize, so some personal data can remain in these files. Nothing deletes them automatically. They stay until you delete them.

The scripts run wherever your app runs commands. With Claude Code or the Codex CLI on your computer, that is your computer. If an app runs them in a cloud environment, the files are created there and follow that service's storage rules. Your app may also keep its own conversation history.

The AI provider and the search service keep data under their own terms. Check those terms before you use unpublished or embargoed material.

## What the maker can see

- If you install the plugin from a directory, Anthropic and OpenAI show plugin publishers usage figures such as the number of installs, active users and how often a skill is used ([Anthropic](https://claude.com/docs/connectors/building/after-publishing#track-published-plugin-usage), [OpenAI](https://developers.openai.com/plugins/deploy/analytics)). Those figures come from the directory, not from code in this plugin.
- Anything you post in [GitHub Issues](https://github.com/djtutol/narak-detector-project/issues) is public.

## Your choices

- Hand over a copy with faces, documents, license plates, phone numbers and metadata removed.
- Delete the `narak-reports/` folder when you are done.
- Turn off web search in your app. The skill then ends with "insufficient evidence" instead of a verdict.
- Uninstall the plugin. Reports you already made stay until you delete them.

The plugin is not directed at children.

## Contact

Ask questions in [GitHub Issues](https://github.com/djtutol/narak-detector-project/issues). Issues are public, so do not include your draft, a report or personal data.

Details of the data flow are in [Limits and data flow](LIMITS.md#데이터-흐름) (Korean). If this page changes, the history is in the [repository](https://github.com/djtutol/narak-detector-project/commits/main/docs/PRIVACY.en.md).
