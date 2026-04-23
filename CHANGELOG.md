# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- **spam_cleaner**: Added persistent state tracking via `/app/logs/spam_cleaner_state.json`. Stores the highest processed IMAP UID after each run and filters `UNSEEN` search to only include emails with UID higher than the last processed one — eliminating repeated LLM classification of `KEEP` emails on subsequent runs.
- **spam_cleaner**: Included safe decoding of raw MIME header fields (Subject and From) using `email.header.decode_header`. Subjects like `=?utf-8?B?...?=` now show up in logs cleanly and are parsed better by the LLM.
- **spam_cleaner**: Implemented continuous while-loop processing of all unseen emails in batches during a single run, utilizing a new `BATCH_DELAY` configuration (default 2s) to prevent API rate limiting.
- **llm**: Added native support for Azure OpenAI as an LLM provider integration to bypass restrictive token limits on the Cloudflare free tier, including dynamic `AZURE_OPENAI_API_VERSION` configuration.

### Changed
- **spam_cleaner**: Switched IMAP email fetch command from `(RFC822)` to `(BODY.PEEK[])` to ensure emails preserved via `KEEP` verdict (or during `DRY_RUN` mode) remain strictly unread.

### Fixed
- **spam_cleaner**: Rewrote IMAP extraction completely to fetch all unexplored emails into memory upfront and manage them explicitly via IMAP `UIDs`. This creates indestructible references that won't break via "Message set contains number above the maximum" errors even if the IMAP server asynchronously auto-expunges flagged messages during batch loops.
- **llm**: Fixed `400 Bad Request` in Azure OpenAI integration by removing the `temperature: 0.0` parameter from payload, ensuring compatibility with newer models (e.g., `gpt-5-mini` or `o1-mini`) that enforce default temperature bounds.
- **llm**: Fixed incomplete JSON responses from Cloudflare Workers AI by explicitly setting `max_tokens: 2048`. Also added a workaround for Cloudflare natively JSON-parsing complete responses into `list` or `dict` objects within the REST API output.
- **config**: Reduced default `BATCH_SIZE` from 30 to 10 to fit cleanly within Cloudflare Workers AI context window outputs and prevent hard API truncation for the `llama-3.3-70b-instruct-fp8-fast` model.
- **spam_cleaner**: Robustly handle JSON extraction from LLM responses containing markdown wrapping or trailing commas to prevent `json.JSONDecodeError` (`Expecting property name enclosed in double quotes`).
