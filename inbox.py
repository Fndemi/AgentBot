"""Polls the inbox, matches replies to leads, classifies them and alerts you.

Also (see check_sales_mailboxes and send_forwards): reads the sales team's own mailboxes
(CRM_MAILBOXES) for replies from the leads each person wrote to from the CRM, and forwards each
genuine reply to the bot's own emails once to CRM_CC_EMAIL."""
import email
import email.policy
import html as html_lib
import imaplib
import re
import smtplib
import time
from datetime import date, datetime, timedelta
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from pathlib import Path

import bounces
import classifier
import config
import db
import mailboxes
import notify
import ranking

# needs_review is everything held for a person: an AI failure, an unsure AI, a reply that
# mentions opting out without plainly asking. Each reply is alerted once (alert_outbox).
ALERT_ON = {"interested", "question", "needs_review"}
BOUNCE_SENDERS = ("mailer-daemon@", "postmaster@")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# Where the quoted copy of the email being answered starts in a plain-text reply
QUOTE_START = re.compile(
    r"\nOn [^\n]{5,200}\n?[^\n]{0,100}wrote:"         # Gmail, Apple Mail
    r"|\n-{2,} ?Original Message"                     # older Outlook
    r"|\n_{10,}"                                       # Outlook's line above the quote
    r"|\n\*?From:\*?[ \t][^\n]*\n\*?(?:Sent|Date):",  # Outlook's From:/Sent: block
    re.I)
# Where the quoted copy starts in an HTML reply
HTML_QUOTE_START = re.compile(r"<blockquote|<div[^>]+(?:gmail_quote|divRplyFwdMsg|appendonsend)", re.I)
# Subjects mail apps give automatic replies ("Automatic reply: ...", "Out of Office: ...")
AUTO_SUBJECT = re.compile(r"^\s*(automatic reply|auto[- ]?reply|autoreply|auto[- ]?response|"
                          r"out of (the )?office|away from (the )?office)\b", re.I)
# Our own footer, plain and HTML wording. It says "unsubscribe", so when a reply quotes it
# without the markers above it would read as an unsubscribe request; it is removed first.
OUR_FOOTER = re.compile(r"[^\n]*(?:rather not hear from us|click here to unsubscribe)[^\n]*", re.I)


def _decoded(part):
    payload = part.get_payload(decode=True) or b""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", "ignore")
    except LookupError:  # a charset Python doesn't know: read it as UTF-8
        return payload.decode("utf-8", "ignore")


def header_text(value):
    """A header (e.g. Subject) as text. A part in a charset Python doesn't know, or one that
    is badly encoded, is read as UTF-8 with the unreadable bits replaced instead of raising."""
    try:
        return str(make_header(decode_header(value or "")))
    except (LookupError, UnicodeError, ValueError, HeaderParseError):
        return "".join(raw if isinstance(raw, str) else raw.decode("utf-8", "replace")
                       for raw, _ in decode_header(value or ""))


def html_text(html):
    """The readable text of an HTML email, without the quoted email it answers."""
    html = re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", html)
    html = HTML_QUOTE_START.split(html, maxsplit=1)[0]
    html = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", html)
    return html_lib.unescape(re.sub(r"<[^>]+>", " ", html))


def text_of(msg):
    """Get the reply's own text: the plain-text part (or the HTML part as text), without the
    quoted original email and without our footer."""
    plain = html = None
    for part in msg.walk():
        if part.is_multipart() or "attachment" in str(part.get("Content-Disposition")):
            continue
        if part.get_content_type() == "text/plain" and plain is None:
            plain = _decoded(part)
        elif part.get_content_type() == "text/html" and html is None:
            html = _decoded(part)
    body = plain if plain is not None else html_text(html or "")
    body = QUOTE_START.split("\n" + body.replace("\r\n", "\n"), maxsplit=1)[0]
    body = OUR_FOOTER.sub("", body)
    return "\n".join(l for l in body.splitlines() if not l.startswith(">")).strip()


def is_auto_reply(msg, subject):
    """Whether a mail app sent this by itself (out of office, holiday, auto-response),
    going by the headers it marks such mail with and its subject. The words of the
    reply are not used: a person can write "on leave" in a real reply."""
    auto = (msg.get("Auto-Submitted") or "no").strip().lower()
    if auto != "no":
        return True
    if any(msg.get(h) for h in ("X-Autoreply", "X-Autorespond", "X-Autoresponse")):
        return True
    if (msg.get("Precedence") or "").strip().lower() == "auto_reply":
        return True
    return bool(AUTO_SUBJECT.search(subject))


def status_after(current, label):
    """A lead's status after a reply with this label, or None to leave it as it is. Only
    replies change status here; the dashboard can still set any status by hand.
      - unsubscribe: always unsubscribed, whatever the lead's status (an opt-out is absolute)
      - out_of_office: no change; nobody has answered yet, so the lead still counts as
        waiting for a reply (and for a follow-up)
      - bounce: bounced, except for a lead already at meeting or client, or unsubscribed
      - anything else: replied, but only from new, verified, sent or proposal_sent (a
        proposal from the CRM), so a lead at meeting or client never drops back to replied
        when it writes again"""
    if label == "unsubscribe":
        return "unsubscribed"
    if label == "out_of_office":
        return None
    if label == "bounce":
        return None if current in ("meeting", "client", "unsubscribed") else "bounced"
    return "replied" if current in ("new", "verified", "sent", "proposal_sent") else None


def send_alerts():
    """Send the Telegram alerts waiting in the queue, oldest first. One that fails stays
    queued and is tried again at the next check, so an alert is never lost to a network
    error. Returns how many were sent."""
    sent = 0
    for alert in db.pending_alerts():
        try:
            notify.send(alert["text"])
        except Exception as e:
            db.alert_failed(alert["id"], str(e))
            print(f"  Telegram alert not sent ({e}); will try again next check.")
            break  # Telegram is down or unreachable: the rest wait too
        db.alert_sent(alert["id"])
        sent += 1
    return sent


def thread_lead(headers):
    """The lead one of our emails went to, if this message answers it (In-Reply-To / References)."""
    ids = re.findall(r"<[^>]+>", f"{headers.get('In-Reply-To', '')} {headers.get('References', '')}")
    return db.lead_by_message_ids(ids)


def colleague_leads(sender):
    """Leads at the sender's company: same email domain, never a free-mail one like gmail.com."""
    domain = sender.rsplit("@", 1)[-1]
    if not domain or domain in ranking.FREE_MAIL:
        return []
    return db.leads_on_domain(domain)


def since_first_send():
    """IMAP date the day before our first email, or None if nothing was sent yet."""
    first = db.first_sent_date()
    if not first:
        return None
    d = date.fromisoformat(first) - timedelta(days=1)
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def find_original_recipient(msg):
    """For bounces, the failed address is inside the message body."""
    raw = msg.as_string()
    m = re.search(r"Final-Recipient:.*?;\s*([^\s]+@[^\s]+)", raw, re.I)
    return m.group(1).lower() if m else None


# Replies stored for a person to read, never sent to the AI and never acted on ("hold"
# means: alert on Telegram, whatever the label)
HELD = {"label": "needs_review", "hold": True,
        "summary": "Missed by an earlier check and caught up later; not read by the AI. Please read it."}
NOT_LINKED = {"label": "needs_review", "hold": True,
              "summary": "A reply to our email from an address not linked to any lead; not read by the AI."}
# The Message-IDs LeadBot gives its own emails (email.utils.make_msgid): <digits.digits.digits@domain>
LEADBOT_MESSAGE_ID = re.compile(r"<\d+\.\d+\.\d+@([^>\s]+)>")
TEMPLATE_DIR = Path(__file__).parent / "templates"


def outreach_subjects():
    """The subjects our emails go out with: every template's, and every one recorded as sent."""
    subjects = {path.read_text(encoding="utf-8").split("\n", 1)[0].replace("Subject:", "").strip()
                for path in TEMPLATE_DIR.glob("*.txt")}
    return {s.lower() for s in subjects | db.sent_subjects() if s}


def answers_our_email(headers, subject, subjects):
    """Whether a message is a reply to one of our emails, whoever sent it: it answers a
    Message-ID that LeadBot made, or its subject contains one of our outreach subjects."""
    domain = config.FROM_EMAIL.rsplit("@", 1)[-1].lower()
    refs = f"{headers.get('In-Reply-To', '')} {headers.get('References', '')}"
    if any(d.lower() == domain for d in LEADBOT_MESSAGE_ID.findall(refs)):
        return True
    return any(s in subject.lower() for s in subjects)


# Folders never read: our own outgoing mail. Everything else is, Junk and Trash included,
# so a reply that was filtered or moved before a check still shows.
SKIP_FOLDER_FLAGS = {"\\sent", "\\drafts", "\\noselect"}
SKIP_FOLDER_NAMES = {"sent", "drafts", "sent items", "sent messages", "sent mail", "[gmail]/sent mail",
                     "[gmail]/drafts", "[gmail]/all mail"}


def mail_folders(box):
    """The folders replies can be in, INBOX first: every folder but Sent and Drafts."""
    from sender import _folders  # the LIST parser that also finds the Sent folder
    names = []
    for flags, name in _folders(box):
        short = name.lower().removeprefix("inbox.").removeprefix("inbox/")
        if not SKIP_FOLDER_FLAGS & set(flags) and short not in SKIP_FOLDER_NAMES:
            names.append(name)
    return sorted(names, key=lambda n: n.upper() != "INBOX")


def first_mailbox():
    return (config.IMAP_USER or "").lower() == (config.FIRST_IMAP_USER or "").lower()


def mail_key(folder, uid):
    """How a message is remembered: its UID in INBOX (as it always was), folder:UID elsewhere,
    with "account/" in front for any mailbox but the first one."""
    key = uid if folder.upper() == "INBOX" else f"{folder}:{uid}"
    return key if first_mailbox() else f"{config.IMAP_USER.lower()}/{key}"


def quoted(folder):
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def fill_message_ids(box):
    """Give replies stored before Message-IDs were kept their Message-ID, read from INBOX,
    so the same email found later in another folder is recognised as already stored."""
    for reply_id, uid in db.replies_without_message_id():
        typ, head = box.uid("fetch", uid.encode(), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
        if typ == "OK" and head and isinstance(head[0], tuple):
            mid = email.message_from_bytes(head[0][1]).get("Message-ID", "").strip()
            if mid:
                db.set_reply_message_id(reply_id, mid)


def check_once(catch_up=False):
    """Reads mail from leads, replies to our emails from anyone (matched by In-Reply-To),
    bounces of our own emails, and unsubscribe requests from a lead's colleagues (same
    company domain). Read and unread mail alike, since our first send: each message is
    handled once, then remembered. Everything else is skipped: never downloaded in full,
    never sent to the AI, and left unread exactly as it was. Every folder but Sent and
    Drafts is read; an email found in two folders (moved after it was stored) counts once.

    A reply to one of our emails from an address linked to no lead (a forward, a personal
    address, a test) is stored too, as needs_review, and sent to you without the AI.

    catch_up=True reads only the mail an earlier check skipped, for when the matching has
    improved since. Whatever now matches a lead is stored as needs_review and sent to you
    on Telegram, without the AI and without acting on it (bounces and auto-replies are
    still recognised by their headers). What still doesn't match stays skipped."""
    send_alerts()  # alerts left over from a check when Telegram was unreachable
    box = imaplib.IMAP4_SSL(config.IMAP_HOST)
    box.login(config.IMAP_USER, config.IMAP_PASS)
    since = since_first_send()
    handled = 0
    skipped, newly_skipped, caught = db.skipped_uids(), [], []
    subjects = outreach_subjects()
    for folder in mail_folders(box) if since else []:
        if box.select(quoted(folder))[0] != "OK":
            continue
        if folder.upper() == "INBOX" and first_mailbox():  # those UIDs are the first mailbox's
            fill_message_ids(box)
        for uid in box.uid("search", None, "SINCE", since)[1][0].split():
            key = mail_key(folder, uid.decode())
            if db.reply_seen(key) or (key in skipped) != catch_up:
                continue  # a normal check leaves skipped mail alone; a catch-up reads only that
            try:
                result = check_message(box, uid, key, subjects, catch_up, newly_skipped)
            except CHECK_ERRORS:
                raise  # the connection or the database, not this email: the next check tries again
            except Exception as e:
                set_aside(folder, uid, key, e, catch_up, newly_skipped)
                continue
            if result:
                if catch_up:
                    caught.append(key)
                handled += 1

    db.add_skipped(newly_skipped)
    db.unskip(caught)
    box.logout()
    if not catch_up:
        try:
            handled += check_sales_mailboxes()
        except CHECK_ERRORS as e:  # the database or the network: the next check tries again
            print(f"  sales mailboxes not checked ({safe_error(e)})")
    # Heartbeat for the dashboard: when the inbox was last checked
    (Path(__file__).parent / "last_check.txt").write_text(datetime.now().isoformat(timespec="seconds"))
    try:
        send_forwards()
    except CHECK_ERRORS as e:
        print(f"  replies not forwarded ({safe_error(e)}); will try again next check")
    send_alerts()
    return handled


# Errors about the mail server connection or the database, not about one email. They stop the
# check, as before, and the next check tries again; anything else is that email's own problem.
CHECK_ERRORS = (imaplib.IMAP4.error, OSError) + db.Error


def set_aside(folder, uid, key, error, catch_up, newly_skipped):
    """An email that could not be handled (e.g. one malformed in a way the code doesn't
    expect): it is left unread in the mailbox, never looked at again by a normal check, and
    alerted once, so one bad email can't stop every check. A catch-up that fails on it again
    leaves it skipped and doesn't alert again."""
    where = f"{folder} message {uid.decode() if isinstance(uid, bytes) else uid}"
    reason = f"{type(error).__name__}: {str(error)[:200]}"
    print(f"  could not read {where} ({reason}); set aside")
    if catch_up:
        return
    newly_skipped.append(key)
    db.queue_alert(None, f"⚠️ LeadBot could not read one email ({where}): {reason}\n\n"
                         "It was left unread and set aside; the other mail was checked as usual. "
                         "Please open it in your mail app and check whether it is a reply from a lead.")


def check_message(box, uid, key, subjects, catch_up, newly_skipped):
    """Handle one message of the selected folder. Returns its result if it was stored,
    None if it was skipped (added to newly_skipped when it should never be looked at again)."""
    # Look at the headers only. BODY.PEEK never marks the mail as read.
    _, head = box.uid("fetch", uid,
                      "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID IN-REPLY-TO REFERENCES)])")
    if not head or not isinstance(head[0], tuple):
        return None
    headers = email.message_from_bytes(head[0][1])
    message_id = headers.get("Message-ID", "").strip() or None
    if message_id and db.reply_with_message_id(message_id):
        if not catch_up:
            newly_skipped.append(key)  # the same email, already stored from another folder
        return None
    sender = parseaddr(headers.get("From", ""))[1].lower()
    is_bounce = sender.startswith(BOUNCE_SENDERS)
    lead = db.find_lead_by_email(sender) or (None if is_bounce else thread_lead(headers))
    colleagues = [] if lead or is_bounce else colleague_leads(sender)
    to_us = not is_bounce and answers_our_email(
        headers, header_text(headers.get("Subject", "")), subjects)
    if not lead and not is_bounce and not colleagues and not to_us:
        newly_skipped.append(key)  # not a lead and not a reply to us: leave it alone
        return None

    _, msg_data = box.uid("fetch", uid, "(BODY.PEEK[])")
    raw = msg_data[0][1]
    msg = email.message_from_bytes(raw)
    subject = header_text(msg.get("Subject", ""))
    body = text_of(msg)

    if colleagues:
        # Someone else at a lead's company, not in our email's thread. An unsubscribe
        # request is acted on by the rules alone; a reply to our email is held for you;
        # anything else is left alone. Never sent to the AI.
        rule = classifier.quick_rules(f"Subject: {subject}\n\n{body}")
        opt_out = rule == "unsubscribe"
        if not opt_out and not to_us and rule != "needs_review":
            newly_skipped.append(key)
            return None
        lead = colleagues[0]
        if catch_up or not opt_out:  # held for you to read and act on
            colleagues = []
            result = HELD if catch_up else {
                "label": "needs_review", "hold": True,
                "summary": ("Mentions unsubscribing, but is not a plain request to stop," if rule == "needs_review"
                            else "A reply to our email") +
                           f" from someone else at {sender.rsplit('@', 1)[-1]}; not read by the AI."}
        else:
            result = {"label": "unsubscribe",
                      "summary": f"{sender} asked to unsubscribe {sender.rsplit('@', 1)[-1]}"}
    elif is_bounce:
        # "Delayed Mail" warnings mean the server is still retrying: not a bounce
        action = re.search(r"^Action:\s*(\w+)", msg.as_string(), re.I | re.M)
        if action and action.group(1).lower() != "failed":
            newly_skipped.append(key)
            return None
        raw = msg.as_string()
        failed = find_original_recipient(msg)
        returned = bounces.sent_message_ids(raw)  # the returned email's Message-ID: one of ours
        # A failed address that is no lead's (a forward, say) links to no lead: the lead is
        # never bounced for another address's failure. That address is still suppressed below.
        lead = (db.find_lead_by_email(failed) if failed
                else thread_lead(msg) or db.lead_by_message_ids(returned))
        kind, code, reason = bounces.from_report(raw)
        sent = bounces.sent_by_ids(returned)
        step = sent[1] if lead and sent and sent[0] == lead["id"] else bounces.last_step(lead["id"] if lead else None)
        bounce = {"email": failed or (lead["email"] if lead else None), "kind": kind, "code": code,
                  "reason": reason, "step": step}
        why = f"{kind} bounce" + (f": {reason[:150]}" if reason else "")
        if lead:
            result = {"label": "bounce", "summary": f"delivery to {bounce['email']} failed ({why})", "bounce": bounce}
        else:  # shown, so you can tell whose email it was; it changes no lead
            result = {"label": "bounce", "bounce": bounce,
                      "summary": f"A delivery failure the bot could not link to a lead ({why}); not read "
                                 "by the AI. Check which email it was."}
    elif is_auto_reply(msg, subject):
        result = {"label": "out_of_office", "summary": "automatic reply"}
    elif lead is None:  # a reply to our email from an address linked to no lead
        # A plain request to stop is still kept: that address is never emailed or added
        opted_out = not catch_up and classifier.quick_rules(f"Subject: {subject}\n\n{body}") == "unsubscribe"
        result = {"label": "unsubscribe", "summary": f"{sender} asked to unsubscribe"} if opted_out else NOT_LINKED
    else:
        result = HELD if catch_up else classifier.classify(f"Subject: {subject}\n\n{body}")
    label = result["label"]

    reply_id = db.add_reply(lead["id"] if lead else None, sender, subject, body, label,
                            result["summary"], key, message_id)
    if not reply_id:
        return None  # stored by an earlier check: nothing is logged or alerted twice
    bounce = result.get("bounce")
    if bounce:  # recorded first: a hard bounce suppresses the failed address at once
        bounces.record(lead["id"] if lead else None, bounce["email"], bounce["kind"], bounce["code"],
                       bounce["reason"], bounce["step"], "inbox", reply_id=reply_id)
    for each in colleagues or ([lead] if lead else []):  # a colleague's opt-out covers the company
        if bounce and bounce["kind"] == bounces.SOFT:
            continue  # mailbox full, try later: the lead carries on as it was
        new_status = status_after(each["status"], label)
        if new_status:
            db.set_status(each["id"], new_status, "inbox")
    if label == "unsubscribe" and (not lead or sender != lead["email"]):
        db.unsubscribe(sender)  # the person who asked is never emailed or added either

    if label in ALERT_ON or result.get("hold"):  # one alert per stored reply: reply_id is unique in the outbox
        # Queued, then sent after the loop: a Telegram error can't stop the check
        db.queue_alert(reply_id, notify.alert_text(lead, sender, subject, label, result["summary"], body))
        box.uid("store", uid, "+FLAGS", "(\\Seen)")  # the alert is on its way
    if lead and not catch_up and not bounce and genuine_reply(label, msg, subject, body) and answers_bot(lead, headers):
        queue_forward(reply_id, lead, sender, subject, label, raw)  # sent after the loop, like the alerts
    print(f"  {label:15} {sender}  {result['summary']}")
    return result


# ---------------------------------------------------------------- forwarding the bot's replies

# Acknowledgements a helpdesk sends by itself ("Ticket #48213: we have received your request").
# Most also carry an auto-reply header (is_auto_reply); these words catch the ones that don't.
HELPDESK = re.compile(
    r"\bticket\s*(#|no\.?|number|id)?\s*:?\s*#?[A-Z]{0,6}-?\d{3,}\b"
    r"|\b(case|request|incident|reference|ref)\s*(#|no\.|number|id)\s*:?\s*#?[A-Z]{0,6}-?\d{3,}\b"
    r"|\b(we|i)\s+(have|'ve)\s+received\s+your\s+(e-?mail|message|request|enquiry|inquiry|ticket|query)"
    r"|\b(your|this)\s+(request|ticket|enquiry|inquiry|case|query)\s+(has\s+been|was|is)\s+"
    r"(received|logged|created|opened|assigned|registered)"
    r"|\brequest\s+received\b"
    r"|\bthank\s+you\s+for\s+contacting\s+(us|our\s+(support|help\s*desk|customer))"
    r"|\b(do\s+not|don't|please\s+do\s+not)\s+reply\s+(to\s+)?this\s+(e-?mail|message|address)"
    r"|\bthis\s+is\s+an\s+automated\s+(message|response|reply|e-?mail|notification)", re.I)
NOT_GENUINE = {"bounce", "out_of_office", "unsubscribe"}
FORWARD_TRIES = 5


def is_helpdesk_ack(msg, subject, body):
    """Whether this is a helpdesk's automatic acknowledgement rather than a person's reply."""
    if any(msg.get(h) for h in ("X-Zendesk-From-Account-Id", "X-Freshdesk-API-Version", "X-Helpscout-Thread-Id",
                                "X-OTRS-Loop", "X-osTicket-Mailer", "X-Jira-Fingerprint")):
        return True
    return bool(HELPDESK.search(subject or "") or HELPDESK.search((body or "")[:1500]))


def genuine_reply(label, msg, subject, body):
    """A person's reply: not a bounce, an auto-reply or out-of-office, an unsubscribe (or a
    reply that only mentions unsubscribing), nor a helpdesk's acknowledgement."""
    if label in NOT_GENUINE or is_auto_reply(msg, subject) or is_helpdesk_ack(msg, subject, body):
        return False
    return not classifier.quick_rules(f"Subject: {subject}\n\n{body}")


def answers_bot(lead, headers):
    """Whether a reply answers one of the bot's own emails (first emails, follow-ups and
    campaign emails, all in the sent table) rather than an email someone sent from the CRM.
    By its In-Reply-To/References when it has them; otherwise, a lead the bot emailed that
    nobody has emailed from the CRM."""
    ids = re.findall(r"<[^>]+>", f"{headers.get('In-Reply-To', '')} {headers.get('References', '')}")
    if ids and db.lead_by_message_ids(ids):
        return True
    return not dict(lead).get("crm_emailed_at") and db.sent_count(lead["id"]) > 0


def crm_link(lead_id):
    return f"{config.CRM_URL}/crm#open/{lead_id}"


def queue_forward(reply_id, lead, sender, subject, label, raw):
    """Keep a genuine reply to forward once to CRM_CC_EMAIL. Nothing is kept when there is
    no CRM_CC_EMAIL."""
    if not (config.CRM_CC_EMAIL or "").strip():
        return
    lead = dict(lead)
    note = (f"A reply to LeadBot's email, forwarded by LeadBot. The original message is attached.\n\n"
            f"Label: {label.replace('_', ' ')}\n"
            f"Company: {lead.get('company') or '(unknown)'}\n"
            f"Niche: {lead.get('industry') or 'default'}\n"
            f"From: {sender}\n"
            f"Subject: {subject}\n"
            f"Lead in the CRM: {crm_link(lead['id'])}")
    with db.conn() as c:
        c.execute("INSERT INTO reply_forwards (reply_id, lead_id, note, raw) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                  (reply_id, lead["id"], note, raw))


def forward_message(row, reply):
    """The forward: from the bot's own address to CRM_CC_EMAIL, the note at the top, the
    reply's text below it and the reply itself attached as it arrived. No Cc."""
    fwd = EmailMessage()
    fwd["From"] = formataddr((config.FROM_NAME or "LeadBot", config.FROM_EMAIL))
    fwd["To"] = config.CRM_CC_EMAIL
    subject = (reply["subject"] or "").replace("\r", " ").replace("\n", " ")
    fwd["Subject"] = ("Fwd: " + subject)[:200]
    fwd["Date"] = formatdate(localtime=True)
    fwd["Message-ID"] = make_msgid(domain=(config.FROM_EMAIL or "talksasa.co.ke").split("@")[-1])
    fwd.set_content(f"{row['note']}\n\n---------- Their reply ----------\n{reply['body'] or ''}\n")
    if row["raw"]:
        original = email.message_from_bytes(bytes(row["raw"]), policy=email.policy.default)
        fwd.add_attachment(original, filename="reply.eml")
    return fwd


def deliver_forward(msg):
    """Send one forward through the bot's own mailbox (not counted toward any daily limit)."""
    import sender
    s = sender.connect()
    try:
        s.send_message(msg)
    finally:
        sender.close(s)


def send_forwards():
    """Forward the replies waiting to go, oldest first. With CRM_DRY_RUN they are marked
    dry_run and not sent. One that fails is tried again at the next check, FORWARD_TRIES
    times in all. Returns how many went (or would have, in test mode)."""
    with db.conn() as c:
        rows = c.execute("SELECT f.*, r.subject, r.body FROM reply_forwards f JOIN replies r ON r.id = f.reply_id"
                         " WHERE f.status = 'pending' ORDER BY f.id").fetchall()
    done = 0
    for row in rows:
        if not (config.CRM_CC_EMAIL or "").strip():
            break
        msg = forward_message(row, row)
        status, error = ("dry_run" if config.CRM_DRY_RUN else "sent"), None
        if not config.CRM_DRY_RUN:
            try:
                deliver_forward(msg)
            except (smtplib.SMTPException, OSError) as e:
                status, error = "pending", f"{type(e).__name__}: {str(e)[:200]}"
        with db.conn() as c:
            if status == "pending":
                c.execute("UPDATE reply_forwards SET attempts = attempts + 1, last_error = ?,"
                          " status = CASE WHEN attempts + 1 >= ? THEN 'failed' ELSE 'pending' END WHERE id = ?",
                          (error, FORWARD_TRIES, row["id"]))
            else:
                c.execute("UPDATE reply_forwards SET status = ?, sent_at = CURRENT_TIMESTAMP, raw = NULL,"
                          " attempts = attempts + 1 WHERE id = ?", (status, row["id"]))
                done += 1
        if status == "pending":
            print(f"  reply not forwarded ({error}); will try again next check")
            break  # the mail server is down: the rest wait too
    return done


# ---------------------------------------------------------------- the sales team's mailboxes

def safe_error(error):
    """An error as text, with every CRM_MAILBOXES password taken out."""
    text = f"{type(error).__name__}: {str(error)[:200]}"
    for mailbox in mailboxes.all_mailboxes().values():
        text = mailbox.scrub(text)
    return text


def sales_targets(mailbox_email):
    """What the inbox check may read in this person's mailbox: the leads they sent a proposal
    or a CRM email to, as ({address: lead_id}, {domain: lead_id}, IMAP SINCE date). Domains are
    the leads' own and the recipients', never a free-mail one. None if there are none."""
    try:
        with db.conn() as c:
            rows = c.execute("""SELECT m.lead_id, m.to_email, m.sent_at, l.email AS lead_email FROM crm_messages m
                                JOIN users u ON u.id = m.user_id JOIN leads l ON l.id = m.lead_id
                                WHERE lower(u.email) = ? AND m.status != 'failed' ORDER BY m.id""",
                             (mailbox_email,)).fetchall()
    except db.Error as e:  # the CRM has never run here: it has no tables yet
        if "no such table" in str(e) or "does not exist" in str(e):
            return None
        raise
    if not rows:
        return None
    addresses, domains = {}, {}
    for r in rows:  # later rows win: a domain belongs to the lead written to most recently
        for address in (r["to_email"], r["lead_email"]):
            address = (address or "").strip().lower()
            if "@" not in address:
                continue
            addresses[address] = r["lead_id"]
            domain = address.rsplit("@", 1)[1]
            if domain not in ranking.FREE_MAIL:
                domains[domain] = r["lead_id"]
    first = date.fromisoformat(min(r["sent_at"] for r in rows)[:10]) - timedelta(days=1)
    return addresses, domains, f"{first.day:02d}-{MONTHS[first.month - 1]}-{first.year}"


def sales_key(mailbox_email, folder, uid):
    """How a message read in a sales mailbox is remembered: always with the account in front."""
    return f"{mailbox_email}/{uid if folder.upper() == 'INBOX' else f'{folder}:{uid}'}"


def check_sales_mailboxes():
    """Sign in to each mailbox in CRM_MAILBOXES (except the bot's own) and read only mail from
    the addresses or company domains of the leads that person sent a proposal or CRM email to.
    The mail server is asked for those senders alone, and each message's sender is checked
    again before anything else is read: no other mail is read, stored or shown, and nothing is
    marked read. A sign-in that fails is shown to admins in the CRM and alerted on Telegram
    once a day, naming the mailbox only. Returns how many replies were stored."""
    import rotation
    own = {(config.IMAP_USER or "").lower(), (config.FIRST_IMAP_USER or "").lower()}
    handled = 0
    for mailbox in mailboxes.all_mailboxes().values():
        if mailbox.email in own:
            continue  # the bot's own mailbox is read by the check above
        try:
            box = imaplib.IMAP4_SSL(config.IMAP_HOST)
        except OSError as e:
            print(f"  {mailbox.email}: mail server not reachable ({safe_error(e)})")
            continue
        try:
            try:
                box.login(mailbox.email, mailbox.password)
            except imaplib.IMAP4.error as e:
                if mailboxes.login_failed(mailbox, e, rotation.today().isoformat()):
                    db.queue_alert(None, f"⚠️ LeadBot couldn't sign in to the mailbox {mailbox.email}, so replies "
                                         "to proposals sent from it aren't being read. Check its password in "
                                         "CRM_MAILBOXES in .env (this alert repeats once a day until it works).")
                print(f"  {mailbox.email}: sign-in failed")
                continue
            mailboxes.login_ok(mailbox)
            handled += read_sales_mailbox(box, mailbox)
        finally:
            try:
                box.logout()
            except Exception:
                pass
    return handled


def read_sales_mailbox(box, mailbox):
    targets = sales_targets(mailbox.email)
    if not targets:
        return 0
    addresses, domains, since = targets
    terms = sorted(set(addresses) | {"@" + d for d in domains})
    skipped, newly_skipped, handled = db.skipped_uids(), [], 0
    for folder in mail_folders(box):
        if box.select(quoted(folder), readonly=True)[0] != "OK":
            continue
        uids = set()
        for term in terms:  # the server picks the mail from these senders; nothing else is fetched
            typ, data = box.uid("search", None, "SINCE", since, "FROM", quoted(term))
            if typ == "OK" and data and data[0]:
                uids |= set(data[0].split())
        for uid in sorted(uids, key=int):
            key = sales_key(mailbox.email, folder, uid.decode())
            if key in skipped or db.reply_seen(key):
                continue
            try:
                if read_sales_message(box, uid, key, mailbox, addresses, domains, newly_skipped):
                    handled += 1
            except CHECK_ERRORS:
                raise
            except Exception as e:
                print(f"  could not read a message in {mailbox.email} ({safe_error(e)}); left as it was")
    db.add_skipped(newly_skipped)
    return handled


def read_sales_message(box, uid, key, mailbox, addresses, domains, newly_skipped):
    """One message the server matched by sender. Its From header is checked against the leads
    before anything else is read; one that doesn't match is left alone and not remembered."""
    _, head = box.uid("fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM)])")
    if not head or not isinstance(head[0], tuple):
        return None
    sender = parseaddr(email.message_from_bytes(head[0][1]).get("From", ""))[1].lower()
    lead_id = addresses.get(sender) or domains.get(sender.rsplit("@", 1)[-1])
    if not lead_id or sender.startswith(BOUNCE_SENDERS):
        return None
    _, msg_data = box.uid("fetch", uid, "(BODY.PEEK[])")
    msg = email.message_from_bytes(msg_data[0][1])
    message_id = (msg.get("Message-ID") or "").strip() or None
    if message_id and db.reply_with_message_id(message_id):
        newly_skipped.append(key)  # already stored from another mailbox or folder
        return None
    with db.conn() as c:
        lead = c.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    subject = header_text(msg.get("Subject", ""))
    body = text_of(msg)
    result = ({"label": "out_of_office", "summary": "automatic reply"} if is_auto_reply(msg, subject)
              else classifier.classify(f"Subject: {subject}\n\n{body}"))
    label = result["label"]
    reply_id = db.add_reply(lead_id, sender, subject, body, label, result["summary"], key, message_id)
    if not reply_id:
        return None
    new_status = status_after(lead["status"], label)
    if new_status:
        db.set_status(lead_id, new_status, "inbox")
    if label == "unsubscribe" and sender != (lead["email"] or "").lower():
        db.unsubscribe(sender)
    if label in ALERT_ON or result.get("hold"):
        db.queue_alert(reply_id, notify.alert_text(lead, sender, subject, label, result["summary"], body)
                       + f"\n\n(In {mailbox.email}'s mailbox)")
    print(f"  {label:15} {sender}  {result['summary']}  (in {mailbox.email})")
    return result


def watch():
    print(f"Watching inbox every {config.POLL_MINUTES} min. Ctrl+C to stop.")
    while True:
        try:
            n = check_once()
            if n:
                print(f"Handled {n} replies.")
        except Exception as e:
            print(f"Inbox check failed: {e}")
        time.sleep(config.POLL_MINUTES * 60)
