"""Emails the owner, and nobody else: python notify.py "subject" "text"

Reads .atheon_mail in the home folder (never in this repo): line 1 the address it is sent from, line 2 that
address's Gmail app password, line 3 (if any) the owner's address to send to. Without line 3 it goes to line 1. The password is never printed.
"""
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

FILE = Path.home() / ".atheon_mail"


def send(subject, text, smtp=smtplib.SMTP_SSL):
    lines = [l.strip() for l in FILE.read_text(encoding="utf-8-sig").splitlines() if l.strip()] if FILE.exists() else []
    if len(lines) not in (2, 3) or "@" not in lines[0] or "@" in lines[1] or "@" not in lines[-1 if len(lines) == 3 else 0]:
        return f"Not set up yet: {FILE} needs the sending address, its app password and, if different, the address to send to, a line each."
    who, word = lines[0], lines[1].replace(" ", "")
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = "[Atheon] " + subject, who, lines[2] if len(lines) == 3 else who
    m.set_content(text)
    try:
        with smtp("smtp.gmail.com", 465, timeout=20) as s:
            s.login(who, word)
            s.send_message(m)
    except smtplib.SMTPAuthenticationError: return "Gmail refused the sign-in. The app password is wrong, or 2-Step Verification is off."
    except OSError as e: return f"Could not send: {type(e).__name__}"
    return "sent"


if __name__ == "__main__":
    got = send(sys.argv[1], sys.argv[2])
    print(got)
    sys.exit(got != "sent")
