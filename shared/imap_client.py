import imaplib
from shared import config


def connect() -> imaplib.IMAP4:
    if config.IMAP_PORT == 993:
        mail = imaplib.IMAP4_SSL(config.IMAP_HOST, config.IMAP_PORT)
    else:
        mail = imaplib.IMAP4(config.IMAP_HOST, config.IMAP_PORT)
        mail.starttls()
    mail.login(config.IMAP_USER, config.IMAP_PASS)
    return mail


def ensure_folder(mail: imaplib.IMAP4_SSL, folder: str) -> None:
    # Try selecting the folder; create it if it doesn't exist
    status, _ = mail.select(folder)
    if status != "OK":
        mail.create(folder)
        print(f"[imap] Created folder: {folder}")
    # Leave the mailbox unselected so the caller chooses what to select next
    mail.select("INBOX")
