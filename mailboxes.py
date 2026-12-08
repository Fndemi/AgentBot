"""The sales team's own mailboxes: CRM_MAILBOXES in .env, email:password pairs, comma-separated.

    CRM_MAILBOXES=asha@talksasa.co.ke:her-password,ben@talksasa.co.ke:his-password

A password may contain ":" (only the first one after the address splits them) but not ",".
The passwords are read from the environment each time they are needed and are never logged,
shown, saved to the database or written to a file: a Mailbox prints as its address alone, and
error messages have the password taken out before they are kept or shown anywhere.

A mailbox is used for the CRM user with the same email: their proposals go out from it
(proposals.py), and the inbox check reads it for replies from the leads they wrote to (inbox.py).
"""
import os

import db


class Mailbox:
    __slots__ = ("email", "_password")

    def __init__(self, email, password):
        self.email = email
        self._password = password

    @property
    def password(self):
        return self._password

    def scrub(self, text):
        """Text (an error message, say) with this mailbox's password taken out."""
        text = str(text or "")
        return text.replace(self._password, "********") if self._password else text

    def __repr__(self):
        return f"Mailbox({self.email})"

    __str__ = __repr__


def all_mailboxes():
    """{email (lower case): Mailbox} from CRM_MAILBOXES. Entries without an address or a
    password are ignored."""
    out = {}
    for item in os.environ.get("CRM_MAILBOXES", "").split(","):
        address, sep, password = item.strip().partition(":")
        address = address.strip().lower()
        if sep and "@" in address and password:
            out[address] = Mailbox(address, password)
    return out


def for_email(email):
    """The mailbox of the CRM user with this email, or None."""
    return all_mailboxes().get((email or "").strip().lower())


# ---------------------------------------------------------------- login problems

def login_failed(mailbox, error, today):
    """Remember that this mailbox couldn't be signed in to. Returns True the first time on
    `today` (a date string), when the one Telegram alert of the day is due."""
    message = mailbox.scrub(error)[:200]
    with db.conn() as c:
        row = c.execute("SELECT alerted_on FROM mailbox_status WHERE email=?", (mailbox.email,)).fetchone()
        if row:
            c.execute("UPDATE mailbox_status SET ok=0, error=?, checked_at=CURRENT_TIMESTAMP,"
                      " failing_since=COALESCE(failing_since, CURRENT_TIMESTAMP) WHERE email=?",
                      (message, mailbox.email))
        else:
            c.execute("INSERT INTO mailbox_status (email, ok, error, checked_at, failing_since)"
                      " VALUES (?, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)", (mailbox.email, message))
        if row and row["alerted_on"] == today:
            return False
        c.execute("UPDATE mailbox_status SET alerted_on=? WHERE email=?", (today, mailbox.email))
    return True


def login_ok(mailbox):
    with db.conn() as c:
        c.execute("INSERT INTO mailbox_status (email, ok, checked_at) VALUES (?, 1, CURRENT_TIMESTAMP)"
                  " ON CONFLICT (email) DO UPDATE SET ok=1, error=NULL, failing_since=NULL,"
                  " checked_at=CURRENT_TIMESTAMP", (mailbox.email,))


def warnings():
    """Mailboxes in CRM_MAILBOXES whose last sign-in failed: [{email, error, since}]."""
    current = all_mailboxes()
    if not current:
        return []
    with db.conn() as c:
        rows = c.execute("SELECT email, error, failing_since FROM mailbox_status WHERE ok=0 ORDER BY email").fetchall()
    return [{"email": r["email"], "error": r["error"], "since": r["failing_since"]}
            for r in rows if r["email"] in current]
