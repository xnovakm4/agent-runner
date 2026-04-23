import email
from email.header import decode_header
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import pytz

from shared import config, imap_client
from shared.llm import classify

AGENT_NAME = "spam_cleaner"
STATE_FILE = Path("/app/data/spam_cleaner_state.json")


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {"last_uid": 0}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def _decode_mime_words(s: str) -> str:
    if not s:
        return ""
    try:
        decoded_parts = []
        for content, charset in decode_header(s):
            if isinstance(content, bytes):
                try:
                    decoded_parts.append(content.decode(charset or "utf-8", errors="replace"))
                except LookupError:
                    decoded_parts.append(content.decode("utf-8", errors="replace"))
            else:
                decoded_parts.append(content)
        return "".join(decoded_parts)
    except Exception:
        return s


def _build_prompt(emails: list[dict]) -> str:
    lines = [
        "Classify these emails as SPAM or KEEP.",
        "",
        "Rules:",
        "- SPAM: bulk marketing, unsolicited newsletters, generic offers, cold sales",
        "- KEEP: order confirmations, shipment tracking, direct personal communication, invoices, security notifications",
        "- When in doubt → KEEP",
        "",
    ]
    for i, e in enumerate(emails):
        lines.append(f"[{i}] FROM: {e['from']} SUBJECT: {e['subject']} PREVIEW: {e['preview']}")
    lines.append("")
    lines.append('Respond ONLY with a JSON array: [{"index": 0, "verdict": "SPAM", "reason": "..."}, ...]')
    return "\n".join(lines)


def _extract_body(msg: email.message.Message) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    body = payload.decode(charset, errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            body = payload.decode(charset, errors="replace")
    return body[:400]


def run() -> None:
    print(f"[{AGENT_NAME}] Starting run (DRY_RUN={config.DRY_RUN})")
    try:
        mail = imap_client.connect()
        imap_client.ensure_folder(mail, config.SPAM_FOLDER)

        mail.select("INBOX")

        state = _load_state()
        last_uid = state.get("last_uid", 0)

        # Search only for unseen emails with UID higher than last processed
        uid_filter = f"{last_uid + 1}:*" if last_uid else "1:*"
        _, data = mail.uid("SEARCH", None, f"UNSEEN UID {uid_filter}")
        uids = data[0].split()

        # Drop UIDs that are <= last_uid (server may include first UID in range as fallback)
        uids = [u for u in uids if int(u) > last_uid]

        if not uids:
            msg = f"No new unseen emails since UID {last_uid}" if last_uid else "No unseen emails"
            print(f"[{AGENT_NAME}] {msg}, nothing to do")
            mail.logout()
            return

        print(f"[{AGENT_NAME}] Found {len(uids)} new unseen emails (last UID: {last_uid}). Fetching into memory...")
        max_uid_seen = last_uid

        all_email_data = []
        for uid in uids:
            _, fetch_data = mail.uid("FETCH", uid, "(BODY.PEEK[])")
            if not fetch_data or not fetch_data[0]:
                continue
            # imaplib uid fetch format: fetch_data[0][1] holds the raw bytes
            raw = fetch_data[0][1]
            msg = email.message_from_bytes(raw)
            all_email_data.append(
                {
                    "uid": uid,
                    "from": _decode_mime_words(msg.get("From", "")),
                    "subject": _decode_mime_words(msg.get("Subject", "")),
                    "preview": _extract_body(msg),
                }
            )
            max_uid_seen = max(max_uid_seen, int(uid))

        total_spam = 0
        total_keep = 0

        while all_email_data:
            batch = all_email_data[: config.BATCH_SIZE]
            all_email_data = all_email_data[config.BATCH_SIZE :]

            print(f"[{AGENT_NAME}] Processing batch of {len(batch)} emails (remaining unseen: {len(all_email_data)})")

            prompt = _build_prompt(batch)
            print(f"[{AGENT_NAME}] Sending batch of {len(batch)} to LLM")
            raw_response = classify(prompt)

            # Robustly extract JSON array if wrapped in extra text
            start_idx = raw_response.find("[")
            end_idx = raw_response.rfind("]")
            if start_idx != -1 and end_idx != -1:
                raw_response = raw_response[start_idx:end_idx+1]

            # Fix any trailing commas in the JSON which causes decode errors
            raw_response = re.sub(r',\s*([\]}])', r'\1', raw_response)

            try:
                verdicts = json.loads(raw_response)
            except json.JSONDecodeError:
                print(f"[{AGENT_NAME}] [DEBUG] Raw LLM response: {raw_response!r}")
                raise

            spam_count = 0
            keep_count = 0
            for v in verdicts:
                idx = v["index"]
                verdict = v["verdict"]
                reason = v.get("reason", "")
                msg_uid = batch[idx]["uid"]
                subject = batch[idx]["subject"]

                if verdict == "SPAM":
                    spam_count += 1
                    if config.DRY_RUN:
                        print(f"[{AGENT_NAME}] [DRY_RUN] Would move [{idx}] {subject!r} → {config.SPAM_FOLDER} – {reason}")
                    else:
                        mail.uid("COPY", msg_uid, config.SPAM_FOLDER)
                        mail.uid("STORE", msg_uid, "+FLAGS", "\\Deleted")
                        print(f"[{AGENT_NAME}] Moved [{idx}] {subject!r} → {config.SPAM_FOLDER} – {reason}")
                else:
                    keep_count += 1
                    print(f"[{AGENT_NAME}] KEEP [{idx}] {subject!r}")

            total_spam += spam_count
            total_keep += keep_count

            print(f"[{AGENT_NAME}] Batch done: {spam_count} spam, {keep_count} kept")

            if all_email_data:
                print(f"[{AGENT_NAME}] Sleeping for {config.BATCH_DELAY}s before next batch...")
                time.sleep(config.BATCH_DELAY)

        if not config.DRY_RUN:
            mail.expunge()

        # Persist highest processed UID so next run skips already-classified emails
        # (persisted even in DRY_RUN to avoid reprocessing on real runs)
        if max_uid_seen > last_uid:
            _save_state({"last_uid": max_uid_seen})
            print(f"[{AGENT_NAME}] State saved: last_uid={max_uid_seen}")

        print(f"[{AGENT_NAME}] Run completed. Total: {total_spam} spam, {total_keep} kept")
        mail.logout()

    except Exception as e:
        print(f"[{AGENT_NAME}] ERROR: {e}")


def register(scheduler) -> None:
    scheduler.add_job(run, "interval", minutes=30, id=AGENT_NAME, next_run_time=datetime.now(pytz.utc))
    print(f"[{AGENT_NAME}] Registered (interval=30min, first run: immediate)")
