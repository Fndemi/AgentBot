"""New proposal in the CRM, sending as the salesperson, the Cc on CRM emails, reading the sales
mailboxes for replies to proposals, forwarding the bot's genuine replies, and the records each
proposal leaves. Nothing is sent: proposal sending, the CRM's own sending and reply forwards are
all replaced by lists that keep each email, and the mail servers are fakes."""
import email
import imaplib
import json
import re

import pytest

import campaigns
import config
import crm
import db
import inbox
import mailboxes
import proposals
import sender
from fakemail import SENT_ID, message, run, status
from test_crm_access import PASSWORD, add_lead, add_user, app, signed_in, team  # noqa: F401  (fixtures)

ASHA_PW = "Asha:s3cret-pw"   # a password with a colon in it
FORM = {"to": "jane@acme.co.ke", "contact_name": "Jane Wanjiru", "company": "Acme SACCO",
        "website": "acme.co.ke", "proposal_type": "sms",
        "notes": "A SACCO with 3,000 members. Wants loan reminders by SMS."}
DRAFT = {"subject": "Loan reminders by SMS for Acme SACCO",
         "body": "Hello Jane,\n\nYou can send loan reminders from your own sender name at KES 0.25 per SMS. "
                 "We set you up in 1 day and you get 50 test SMS.\n\nCall us on 0781 000 403."}


@pytest.fixture
def outbox(app, monkeypatch):
    """Every proposal and CRM email sent, as (email, mailbox or None)."""
    sent = []
    monkeypatch.setattr(proposals, "deliver", lambda msg, mailbox: sent.append((msg, mailbox)))
    monkeypatch.setattr(proposals, "file_in_sent", lambda msg, mailbox: None)
    monkeypatch.setattr(crm, "_deliver", lambda msg: sent.append((msg, None)))
    monkeypatch.setattr(config, "COMPANY", "TalkSasa Communications Ltd")
    return sent


@pytest.fixture
def asha_mailbox(monkeypatch):
    monkeypatch.setenv("CRM_MAILBOXES", f"asha@talksasa.co.ke:{ASHA_PW}, broken-entry ,ben@talksasa.co.ke:benpw123")


def propose(client, **changes):
    return client.post("/api/crm/proposals", json={**FORM, **DRAFT, **changes})


def everything_stored():
    """Every value in every table, as one text, to search for what must never be stored."""
    out = []
    with db.conn() as c:
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        for t in tables:
            for row in c.execute(f"SELECT * FROM {t}"):
                out.append(" ".join(str(v) for v in tuple(row)))
    return "\n".join(out)


# ---------------------------------------------------------------- 1. the facts and the draft

def test_the_facts_file_has_the_agreed_facts_and_leaves_todo_lines_out():
    text = proposals.facts_text()
    for fact in ("KES 0.25 per SMS", "1 day", "50 test SMS", "sender name", "separate account for each",
                 "Free API integration support", "0781 000 403", "0712 295 880", "talksasa.com"):
        assert fact in text, fact
    assert "TODO" in proposals.FACTS_PATH.read_text(encoding="utf-8")   # price tiers left for you to fill in
    assert "TODO" not in text and "tier 1" not in text
    assert {"0.25", "1", "50", "0781", "000", "403", "0712", "295", "880"} <= proposals.fact_numbers()


def test_numbers_not_in_the_facts_are_found():
    known = proposals.fact_numbers()
    text = "KES 0.25 per SMS, or KES 0.20 from 10,000 SMS. 50 test SMS, 20% off this month."
    assert proposals.unknown_numbers(text, known) == ["0.20", "20"]   # 10,000 is a top-up tier in the facts
    warnings = proposals.warnings_for("Subject", text, known)
    assert "0.20, 20" in warnings[0] and '"% off"' in warnings[1]
    assert proposals.warnings_for(DRAFT["subject"], DRAFT["body"], known) == []


AI_PARTS = {"why": "You told us you want to remind your members about loan repayments by SMS.",
            "uses": ["Loan repayment reminders before each due date", "AGM notices to every member",
                     "Monthly statements on members' phones", "Bulk plans from KES 0.18"],
            "own_sender_name": False, "meeting_unlikely": False}


def test_draft_uses_the_writer_model_the_form_and_the_facts_alone(team, outbox, monkeypatch):
    asked = []

    def fake_ask(prompt, groq_model=None):
        asked.append((prompt, groq_model))
        return json.dumps(AI_PARTS)

    monkeypatch.setattr(proposals.classifier, "ask", fake_ask)
    monkeypatch.setattr(config, "WRITER_MODEL", "writer-model-x")
    for who in ("asha", "admin"):   # sales and admins alike
        r = team[who].post("/api/crm/proposals/draft", json=FORM)
        assert r.status_code == 200, r.text
    d = r.json()
    assert d["subject"] == "Bulk SMS proposal for Acme SACCO" and d["body"].startswith("Hello Jane,")
    assert d["unknown_numbers"] == ["0.18"] and "0.18" in d["warnings"][0]   # an AI-made price is flagged
    assert set(proposals.numbers_in(" ".join(d["slots"]))) <= set(d["known_numbers"])   # the meeting times aren't
    prompt, model = asked[0]
    assert model == "writer-model-x"
    assert "Acme SACCO" in prompt and "loan reminders" in prompt and "SMS service" in prompt
    assert "KES" not in prompt and "say NOTHING about TalkSasa" in prompt   # it writes only the parts about them
    assert outbox == []                                      # drafting never sends
    assert db.find_lead_by_email("jane@acme.co.ke") is None  # nor records anything


def test_a_draft_that_fails_says_so(team, monkeypatch):
    monkeypatch.setattr(proposals.classifier, "ask", lambda prompt, groq_model=None: "not json")
    r = team["asha"].post("/api/crm/proposals/draft", json=FORM)
    assert r.status_code == 502 and "couldn't be written" in r.json()["detail"]


def test_the_form_is_checked(team, outbox):
    for bad in ({"to": "not-an-email"}, {"company": " "}, {"proposal_type": "free_lunch"}, {"website": "not a site"}):
        assert team["asha"].post("/api/crm/proposals/draft", json={**FORM, **bad}).status_code == 400, bad
    assert propose(team["asha"], subject="").status_code == 400
    assert propose(team["asha"], body=" ").status_code == 400
    assert outbox == []


def test_the_page_has_the_form_the_editable_draft_and_the_highlighting(team):
    page = team["asha"].get("/crm").text
    for part in ('data-go="proposal"', 'id="f-prop"', 'name="to"', 'name="contact_name"', 'name="company"',
                 'name="website"', 'name="proposal_type"', 'name="notes"', 'id="p-draft"', 'id="p-subject"',
                 '<textarea class="textarea" id="p-body"', 'id="p-send"', "<mark", 'id="p-attach"'):
        assert part in page, part
    setup = team["asha"].get("/api/crm/proposals/setup").json()
    assert setup["types"] == {"sms": "SMS service", "api": "API integration", "reseller": "Reseller account",
                              "pricing": "Pricing"}
    assert "0.25" in setup["fact_numbers"]


# ---------------------------------------------------------------- 2. sending as the salesperson

def test_a_proposal_goes_from_the_senders_own_mailbox_with_their_signature_and_the_cc(team, outbox, asha_mailbox, monkeypatch):
    with db.conn() as c:
        c.execute("UPDATE users SET phone = '+254 711 111111' WHERE email = 'asha@talksasa.co.ke'")
    r = propose(team["asha"], attach_profile=True)
    assert r.status_code == 200, r.text
    [(msg, mailbox)] = outbox
    assert msg["From"] == "Asha <asha@talksasa.co.ke>" and msg["To"] == "jane@acme.co.ke"
    assert msg["Cc"] == "sales@talksasa.com" and msg["Reply-To"] is None
    assert mailbox.email == "asha@talksasa.co.ke" and mailbox.password == ASHA_PW
    plain = msg.get_body(("plain",)).get_content()
    assert plain.startswith(DRAFT["body"])
    assert plain.rstrip().endswith("Asha\n+254 711 111111\nasha@talksasa.co.ke")   # name, phone and email
    assert [p.get_filename() for p in msg.iter_attachments()] == [sender.attachment().name]
    assert ASHA_PW not in r.text and ASHA_PW not in str(mailbox) and ASHA_PW not in everything_stored()


def test_without_a_mailbox_it_goes_from_the_crm_address_with_reply_to_the_sender(team, outbox):
    r = propose(team["asha"])
    assert r.status_code == 200, r.text
    [(msg, mailbox)] = outbox
    assert mailbox is None
    assert msg["From"] == "Asha from TalkSasa <sales@talksasa.co.ke>"
    assert msg["Reply-To"] == "asha@talksasa.co.ke" and msg["Cc"] == "sales@talksasa.com"
    assert [p.get_filename() for p in msg.iter_attachments()] == [sender.attachment().name]   # by default
    setup = team["asha"].get("/api/crm/proposals/setup").json()
    assert not setup["own_mailbox"] and setup["reply_to"] == "asha@talksasa.co.ke"


def test_mailboxes_come_from_the_environment_alone_and_never_show_the_password(monkeypatch, capsys):
    monkeypatch.setenv("CRM_MAILBOXES", " Asha@TalkSasa.co.ke:pw:with:colons ,nopassword@x.com:, :x")
    boxes = mailboxes.all_mailboxes()
    assert list(boxes) == ["asha@talksasa.co.ke"]
    box = boxes["asha@talksasa.co.ke"]
    assert box.password == "pw:with:colons"
    print(box, repr(box), [box])
    assert "pw:with" not in capsys.readouterr().out
    assert box.scrub("login failed for pw:with:colons") == "login failed for ********"
    assert not hasattr(config, "CRM_MAILBOXES")
    monkeypatch.delenv("CRM_MAILBOXES")
    assert mailboxes.all_mailboxes() == {}


def test_sending_logs_in_to_the_senders_mailbox_and_a_failure_never_carries_the_password(team, asha_mailbox, monkeypatch):
    logins = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def starttls(self, context=None):
            pass

        def login(self, user, password):
            logins.append((user, password))
            raise OSError(f"login refused for {user} with {password}")

    monkeypatch.setattr(proposals.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(config, "SMTP_HOST", "mail.example")
    monkeypatch.setattr(config, "SMTP_PORT", 587)
    r = propose(team["asha"])
    assert logins == [("asha@talksasa.co.ke", ASHA_PW)]
    assert r.status_code == 502 and ASHA_PW not in r.text and "********" in r.text
    assert ASHA_PW not in everything_stored()
    assert db.find_lead_by_email("jane@acme.co.ke") is None  # nothing went out: no lead made


# ---------------------------------------------------------------- 3. Cc on CRM emails

def test_every_crm_reply_and_email_is_copied_to_the_cc_address(team, outbox, monkeypatch):
    lead_id, _ = team["leads"]["free"]
    assert team["asha"].post(f"/api/crm/leads/{lead_id}/reply", json={"body": "Thanks"}).status_code == 200
    assert team["asha"].post(f"/api/crm/leads/{lead_id}/email", json={"subject": "Hi", "body": "More"}).status_code == 200
    assert [m["Cc"] for m, _ in outbox] == ["sales@talksasa.com", "sales@talksasa.com"]
    monkeypatch.setattr(config, "CRM_CC_EMAIL", "")  # empty: no Cc
    assert team["asha"].post(f"/api/crm/leads/{lead_id}/reply", json={"body": "Again"}).status_code == 200
    assert outbox[-1][0]["Cc"] is None


def test_the_bots_own_emails_and_campaign_emails_never_have_a_cc():
    lead = crm._sample_lead("school")
    first = sender.compose(lead, "Hello", "Hello {company}", None)
    followup = sender.compose(lead, "Re: Hello", "Just checking in", None, in_reply_to="<x@y>")
    group = campaigns.message({"to": "jane@acme.co.ke"}, "Hello", "Hi Jane")
    assert first["Cc"] is None and followup["Cc"] is None and group["Cc"] is None


# ---------------------------------------------------------------- 6. records

def test_a_proposal_makes_the_lead_assigns_it_logs_it_and_stops_the_bot_for_the_company(team, outbox):
    asha = team["ids"]["asha"]
    r = propose(team["asha"], to="Jane@Acme.co.ke")
    assert r.status_code == 200, r.text
    lead = db.find_lead_by_email("jane@acme.co.ke")
    assert r.json()["lead_id"] == lead["id"]
    assert (lead["company"], lead["website"], lead["status"], lead["claimed_by"], lead["source"]) == \
        ("Acme SACCO", "acme.co.ke", "proposal_sent", asha, "proposal")
    assert lead["crm_emailed_at"]
    with db.conn() as c:
        p = c.execute("SELECT * FROM crm_proposals").fetchone()
        history = [r["event_type"] for r in c.execute("SELECT event_type FROM lead_events WHERE lead_id = ?", (lead["id"],))]
        crm_history = [r["action"] for r in c.execute("SELECT action FROM crm_events WHERE lead_id = ?", (lead["id"],))]
    assert (p["lead_id"], p["user_id"], p["proposal_type"], p["status"], p["to_email"]) == \
        (lead["id"], asha, "sms", "proposal_sent", "jane@acme.co.ke")
    assert p["body"].startswith(DRAFT["body"]) and p["subject"] == DRAFT["subject"] and p["sent_at"]
    assert "proposal_sent" in history and {"proposal_sent", "assigned"} <= set(crm_history)
    assert "acme.co.ke" in db.do_not_contact_domains()
    assert db.do_not_contact("someone-else@acme.co.ke")  # the bot's templates and follow-ups stop for the company
    thread = team["asha"].get(f"/api/crm/leads/{lead['id']}").json()["thread"]
    assert [m["kind"] for m in thread] == ["out"] and thread[0]["to"] == "jane@acme.co.ke"
    mine = {l["id"] for l in team["asha"].get("/api/crm/leads?scope=mine").json()["leads"]}
    assert lead["id"] in mine


def test_a_known_address_or_domain_is_linked_not_made_again(team, outbox):
    lead_id, _ = add_lead("info@acme.co.ke", status="sent", label=None)
    assert propose(team["asha"]).status_code == 200   # jane@ at the same company
    assert db.find_lead_by_email("jane@acme.co.ke") is None
    lead = db.find_lead_by_email("info@acme.co.ke")
    assert lead["status"] == "proposal_sent" and lead["claimed_by"] == team["ids"]["asha"]
    with db.conn() as c:
        assert c.execute("SELECT lead_id FROM crm_proposals").fetchone()[0] == lead_id
        assert c.execute("SELECT to_email FROM crm_messages").fetchone()[0] == "jane@acme.co.ke"
    # a lead further on keeps its stage
    with db.conn() as c:
        c.execute("UPDATE leads SET status = 'meeting' WHERE id = ?", (lead_id,))
    assert propose(team["asha"], to="info@acme.co.ke").status_code == 200
    assert db.find_lead_by_email("info@acme.co.ke")["status"] == "meeting"


def test_a_free_mail_address_never_puts_the_whole_free_mail_domain_on_do_not_contact(team, outbox):
    assert propose(team["asha"], to="jane.wanjiru@gmail.com", website="").status_code == 200
    assert "gmail.com" not in db.do_not_contact_domains()
    lead = db.find_lead_by_email("jane.wanjiru@gmail.com")
    assert lead["crm_emailed_at"] and lead["website"] == ""  # the bot sends that lead nothing more


def test_no_proposal_to_a_colleagues_company_an_opt_out_or_a_bounced_address(team, outbox):
    add_lead("info@ben-company.co.ke", team["ids"]["ben"])
    r = propose(team["asha"], to="ceo@ben-company.co.ke")
    assert r.status_code == 409 and "Ben" not in r.text
    assert propose(team["admin"], to="ceo@ben-company.co.ke").status_code == 200   # an admin can
    add_lead("info@gone.co.ke", status="unsubscribed")
    assert propose(team["asha"], to="ceo@gone.co.ke").status_code == 409
    db.suppress("bounced@acme.co.ke", "bounced")
    assert propose(team["asha"], to="bounced@acme.co.ke").status_code == 409
    assert len(outbox) == 1


def test_a_reply_to_a_proposal_moves_the_lead_to_replied():
    assert inbox.status_after("proposal_sent", "interested") == "replied"
    assert inbox.status_after("proposal_sent", "out_of_office") is None
    assert inbox.status_after("sent", "interested") == "replied"   # as before


# ---------------------------------------------------------------- 7. limits and test mode

def test_proposals_dont_count_toward_the_daily_limits(team, outbox):
    before = (db.sent_today(), campaigns.room("Group A"))
    for i in range(3):
        assert propose(team["asha"], to=f"p{i}@company{i}.co.ke").status_code == 200
    assert (db.sent_today(), campaigns.room("Group A")) == before


def test_test_mode_records_a_proposal_but_sends_nothing(team, app, monkeypatch):
    monkeypatch.setattr(crm, "CRM_DRY_RUN", True)
    monkeypatch.setattr(proposals, "file_in_sent", lambda msg, mailbox: None)
    monkeypatch.setattr(proposals.smtplib, "SMTP", lambda *a, **k: pytest.fail("a proposal was sent in test mode"))
    r = propose(team["asha"])
    assert r.status_code == 200 and r.json()["status"] == "dry_run"
    with db.conn() as c:
        assert c.execute("SELECT status FROM crm_messages").fetchone()[0] == "dry_run"
        assert c.execute("SELECT status FROM crm_proposals").fetchone()[0] == "proposal_sent"


# ---------------------------------------------------------------- 4. reading the sales mailboxes

class Server:
    """Fake IMAP server: boxes[user] = {folder: {uid: raw}}; passwords[user] = password.
    SEARCH honours FROM (a substring of the From header, as real servers do)."""

    def __init__(self, boxes, passwords):
        self.boxes, self.passwords, self.sessions = boxes, passwords, []

    def __call__(self, host, *a, **k):
        session = Session(self)
        self.sessions.append(session)
        return session

    def session(self, user):
        return next(s for s in self.sessions if s.user == user)


class Session:
    def __init__(self, server):
        self.server, self.user, self.fetched, self.stored, self.current = server, None, [], [], "INBOX"

    def login(self, user, password):
        if self.server.passwords.get(user) != password:
            raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Authentication failed.")
        self.user = user
        self.folders = {"INBOX": {}, "Sent": {}, "Drafts": {}, **self.server.boxes.get(user, {})}

    def list(self):
        flags = {"Sent": "\\Sent", "Drafts": "\\Drafts"}
        return ("OK", [f'(\\HasNoChildren {flags.get(n, "")}) "/" "{n}"'.encode() for n in self.folders])

    def select(self, name="INBOX", readonly=False):
        self.current = name.strip('"')
        return ("OK", [b"1"])

    def logout(self):
        pass

    def uid(self, cmd, *args):
        box = self.folders[self.current]
        if cmd == "search":
            args = list(args)
            if "FROM" in args:
                term = args[args.index("FROM") + 1].strip('"').lower()
                hits = [u for u, raw in box.items()
                        if term in email.message_from_bytes(raw).get("From", "").lower()]
                return ("OK", [b" ".join(hits)])
            return ("OK", [b" ".join(box)])
        if cmd == "fetch":
            self.fetched.append((self.current, args[0], args[1]))
            return ("OK", [(b"1", box[args[0]])]) if args[0] in box else ("OK", [None])
        if cmd == "store":
            self.stored.append(args)
        return ("OK", [b""])


@pytest.fixture
def sent_proposal(team, outbox, asha_mailbox, monkeypatch, tmp_path, ai, alerts):
    """Asha has sent a proposal to jane@acme.co.ke; the inbox check uses the fake server."""
    monkeypatch.setattr(inbox, "Path", lambda *_: tmp_path / "inbox.py")
    monkeypatch.setattr(config, "IMAP_PASS", "botpw")
    assert propose(team["asha"]).status_code == 200
    return db.find_lead_by_email("jane@acme.co.ke")


def check(monkeypatch, sales_mail, passwords=None):
    server = Server({"asha@talksasa.co.ke": sales_mail},
                    passwords or {"florence@talksasa.co.ke": "botpw", "asha@talksasa.co.ke": ASHA_PW,
                                  "ben@talksasa.co.ke": "benpw123"})
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", server)
    inbox.check_once()
    return server


def test_the_sales_mailbox_is_read_only_for_mail_from_the_leads_written_to(sent_proposal, monkeypatch, alerts, forwards):
    lead = sent_proposal
    mail = {"INBOX": {
        b"1": message("Jane Wanjiru <jane@acme.co.ke>", "Re: Loan reminders", "Yes, let's talk on Monday.",
                      message_id="<jane1@acme.co.ke>"),
        b"2": message("Bob <bob@acme.co.ke>", "Re: Loan reminders", "I'm Jane's colleague, call me.",
                      message_id="<bob1@acme.co.ke>"),
        b"3": message('"orders@acme.co.ke" <promo@shop.example>', "Big sale", "Private: not about any lead"),
        b"4": message("A friend <friend@gmail.com>", "Lunch?", "Private: see you at 1"),
    }}
    server = check(monkeypatch, mail)
    asha = server.session("asha@talksasa.co.ke")
    with db.conn() as c:
        replies = c.execute("SELECT * FROM replies WHERE lead_id = ? ORDER BY id", (lead["id"],)).fetchall()
    assert [(r["from_email"], r["lead_id"], r["label"]) for r in replies] == \
        [("jane@acme.co.ke", lead["id"], "interested"), ("bob@acme.co.ke", lead["id"], "interested")]
    assert replies[0]["imap_uid"] == "asha@talksasa.co.ke/1"
    assert db.find_lead_by_email("jane@acme.co.ke")["status"] == "replied"
    bodies = [uid for _, uid, what in asha.fetched if what == "(BODY.PEEK[])"]
    assert sorted(bodies) == [b"1", b"2"]                                   # only the leads' mail was read
    assert b"4" not in [uid for _, uid, _ in asha.fetched]                  # other mail isn't even looked at
    assert asha.stored == []                                                # nothing marked read
    stored = everything_stored()
    assert "Private:" not in stored and "promo@shop.example" not in stored and "friend@gmail.com" not in stored
    assert "asha@talksasa.co.ke/3" not in stored and "asha@talksasa.co.ke/4" not in stored
    assert len(alerts) == 2 and "In asha@talksasa.co.ke's mailbox" in alerts[0] and "Acme SACCO" in alerts[0]
    assert forwards == []   # a reply to a proposal is not one to the bot's emails
    # a second check stores and alerts nothing again
    check(monkeypatch, mail)
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM replies WHERE lead_id = ?", (lead["id"],)).fetchone()[0] == 2
    assert len(alerts) == 2


def test_a_mailbox_with_nothing_sent_from_it_is_not_read(sent_proposal, monkeypatch):
    mail = {"INBOX": {b"1": message("jane@acme.co.ke", "Re: x", "hello")}}
    server = Server({"ben@talksasa.co.ke": mail}, {"florence@talksasa.co.ke": "botpw", "asha@talksasa.co.ke": ASHA_PW,
                                                  "ben@talksasa.co.ke": "benpw123"})
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", server)
    inbox.check_once()
    assert server.session("ben@talksasa.co.ke").fetched == []  # Ben wrote to nobody


def test_a_failed_mailbox_sign_in_warns_admins_and_alerts_once_a_day(sent_proposal, team, monkeypatch, alerts, capsys):
    wrong = {"florence@talksasa.co.ke": "botpw", "asha@talksasa.co.ke": "changed-password", "ben@talksasa.co.ke": "benpw123"}
    check(monkeypatch, {}, wrong)
    check(monkeypatch, {}, wrong)
    failures = [a for a in alerts if "couldn't sign in" in a]
    assert len(failures) == 1 and "asha@talksasa.co.ke" in failures[0] and ASHA_PW not in failures[0]
    warnings = team["admin"].get("/api/auth/me").json()["mailbox_warnings"]
    assert [w["email"] for w in warnings] == ["asha@talksasa.co.ke"]
    assert team["asha"].get("/api/auth/me").json()["mailbox_warnings"] == []   # admins only
    assert ASHA_PW not in everything_stored() and ASHA_PW not in capsys.readouterr().out
    check(monkeypatch, {})   # the password works again: the warning goes
    assert team["admin"].get("/api/auth/me").json()["mailbox_warnings"] == []


def test_the_next_day_brings_one_more_alert(sent_proposal, monkeypatch, alerts):
    import datetime
    import rotation
    wrong = {"florence@talksasa.co.ke": "botpw", "asha@talksasa.co.ke": "nope", "ben@talksasa.co.ke": "benpw123"}
    check(monkeypatch, {}, wrong)
    monkeypatch.setattr(rotation, "today", lambda: datetime.date(2099, 1, 1))
    check(monkeypatch, {}, wrong)
    assert len([a for a in alerts if "couldn't sign in" in a]) == 2


# ---------------------------------------------------------------- 5. forwarding the bot's replies

def test_a_genuine_reply_to_the_bot_is_forwarded_once_with_a_note_and_the_original(leads, ai, alerts, monkeypatch, forwards):
    lead_id = leads["info@nyerihigh.com"]
    run(monkeypatch, message("info@nyerihigh.com", "Re: SMS for your school", "Sounds good, call me.",
                             in_reply_to=SENT_ID, message_id="<r1@nyerihigh.com>"))
    [fwd] = forwards
    assert fwd["To"] == "sales@talksasa.com" and fwd["Cc"] is None
    assert fwd["From"] == formatted_bot_from()
    assert fwd["Subject"] == "Fwd: Re: SMS for your school"
    text = fwd.get_body(("plain",)).get_content()
    assert "Label: interested" in text and "Company: Test" in text and "Niche: school" in text
    assert f"Lead in the CRM: https://crm.example/crm#open/{lead_id}" in text
    assert text.index("Label:") < text.index("Sounds good, call me.")   # the note is at the top
    [original] = list(fwd.iter_attachments())
    assert original.get_content_type() == "message/rfc822"
    assert original.get_content()["Message-ID"] == "<r1@nyerihigh.com>"
    run(monkeypatch, message("info@nyerihigh.com", "Re: SMS for your school", "Sounds good, call me.",
                             in_reply_to=SENT_ID, message_id="<r1@nyerihigh.com>"))
    inbox.send_forwards()
    assert len(forwards) == 1   # once
    with db.conn() as c:
        row = c.execute("SELECT status, raw FROM reply_forwards").fetchone()
    assert row["status"] == "sent" and row["raw"] is None   # the copy isn't kept once forwarded


def formatted_bot_from():
    from email.utils import formataddr
    return formataddr((config.FROM_NAME or "LeadBot", config.FROM_EMAIL))


@pytest.mark.parametrize("mail", [
    message("info@nyerihigh.com", "Automatic reply: SMS", "I'm away until Monday.", in_reply_to=SENT_ID,
            headers={"Auto-Submitted": "auto-replied"}),
    message("info@nyerihigh.com", "Re: SMS", "Please remove me from your list.", in_reply_to=SENT_ID),
    message("info@nyerihigh.com", "[Ticket #48213] Re: SMS", "Thank you for contacting us. Your request has "
            "been received and an agent will respond.", in_reply_to=SENT_ID),
    message("support@nyerihigh.com", "Re: SMS", "We have received your email and logged it.", in_reply_to=SENT_ID),
    message("mailer-daemon@mail.nyerihigh.com", "Undelivered Mail Returned to Sender",
            "Action: failed\nFinal-Recipient: rfc822; info@nyerihigh.com\nStatus: 5.1.1"),
], ids=["out-of-office", "unsubscribe", "helpdesk-ticket", "helpdesk-received", "bounce"])
def test_bounces_auto_replies_helpdesks_and_unsubscribes_are_not_forwarded(leads, ai, alerts, monkeypatch, forwards, mail):
    run(monkeypatch, mail)
    assert forwards == []
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM reply_forwards").fetchone()[0] == 0


def test_a_reply_in_a_crm_conversation_is_not_forwarded(leads, ai, alerts, monkeypatch, forwards):
    with db.conn() as c:
        c.execute("UPDATE leads SET crm_emailed_at = '2026-12-01 10:00:00' WHERE email = 'info@nyerihigh.com'")
    run(monkeypatch, message("info@nyerihigh.com", "Re: Our call", "See you then."))
    assert forwards == []


def test_test_mode_records_a_forward_but_sends_nothing(leads, ai, alerts, monkeypatch, forwards):
    monkeypatch.setattr(config, "CRM_DRY_RUN", True)
    run(monkeypatch, message("info@nyerihigh.com", "Re: SMS", "Interested!", in_reply_to=SENT_ID))
    assert forwards == []
    with db.conn() as c:
        assert c.execute("SELECT status FROM reply_forwards").fetchone()[0] == "dry_run"


def test_a_forward_that_fails_is_tried_again_at_the_next_check(leads, ai, alerts, monkeypatch, forwards):
    def down(msg):
        raise ConnectionRefusedError("mail server down")

    monkeypatch.setattr(inbox, "deliver_forward", down)
    run(monkeypatch, message("info@nyerihigh.com", "Re: SMS", "Interested!", in_reply_to=SENT_ID))
    with db.conn() as c:
        assert tuple(c.execute("SELECT status, attempts FROM reply_forwards").fetchone()) == ("pending", 1)
    assert status("info@nyerihigh.com") == "replied" and len(alerts) == 1  # the check itself went on as usual
    monkeypatch.setattr(inbox, "deliver_forward", forwards.append)
    inbox.send_forwards()
    assert len(forwards) == 1


def test_no_forwards_without_a_cc_address(leads, ai, alerts, monkeypatch, forwards):
    monkeypatch.setattr(config, "CRM_CC_EMAIL", "")
    run(monkeypatch, message("info@nyerihigh.com", "Re: SMS", "Interested!", in_reply_to=SENT_ID))
    assert forwards == []


# ---------------------------------------------------------------- 8. settings documented

def test_the_new_settings_are_documented_with_placeholders_only():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    example = (root / ".env.example").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")
    for name in ("CRM_CC_EMAIL", "CRM_MAILBOXES"):
        assert name in example and name in readme
    line = next(l for l in example.splitlines() if re.match(r"#?\s*CRM_MAILBOXES=", l))
    assert "your-password" in line or "PASSWORD" in line.upper()


# ---------------------------------------------------------------- the default proposal

class Form:
    to = "jane@umojasacco.co.ke"
    contact_name = "Jane Wanjiru"
    company = "Umoja SACCO"
    website = ""
    proposal_type = "sms"
    notes = "A SACCO with about 2,000 members."


SLOTS = ("Tuesday 9 Dec at 10am", "Thursday 11 Dec at 2pm")
USES = ["Loan repayment reminders", "AGM notices", "Monthly statements"]


def compose(form=Form, own_name=False, unlikely=False, uses=USES):
    return proposals.compose(form, "You want to keep your 2,000 members informed.", uses, own_name, unlikely, SLOTS)


def test_every_draft_has_the_default_shape():
    d = compose()
    body = d["body"]
    assert d["subject"] == "Bulk SMS proposal for Umoja SACCO"
    order = ["Hello Jane,", "You want to keep your 2,000 members informed.",
             "TalkSasa is a Nairobi-based bulk SMS provider. Our clients include Isuzu, Sun King and Centipid.",
             "SMS could help you:\n- Loan repayment reminders\n- AGM notices\n- Monthly statements",
             "What you get:\n- A web portal",
             "- An SMS API with delivery reports, and free API integration support from our team",
             "- Your own sender name, usually ready in under 24 hours", "- 24/7 support from our Nairobi team",
             "- Top-ups up to KES 10,000: KES 0.35 per SMS", "- Top-ups of KES 10,001 - 30,000: KES 0.30 per SMS",
             "- Top-ups of KES 30,001 and above: KES 0.25 per SMS",
             "Prices are negotiable, especially for larger volumes. SMS credits never expire.",
             "Getting started:\n1. Your account is set up in 1 day.\n2. You get 50 test SMS to try the service "
             "before you pay.\n3. You go live.",
             "Could we meet for 20 minutes on Tuesday 9 Dec at 10am or Thursday 11 Dec at 2pm? "
             "If neither works, just tell me which day suits you better."]
    at = [body.index(part) for part in order]
    assert at == sorted(at)
    assert body.rstrip().endswith("which day suits you better.")
    assert "one-time" not in body and "6,950" not in body      # no sender ID fees unless they need their own name
    assert "eseller" not in body                                # nor anything about resellers
    assert proposals.unknown_numbers(d["subject"] + body, proposals.known_numbers(SLOTS)) == ["2000"]   # from the notes


def test_sender_id_fees_only_when_they_need_their_own_name():
    body = compose(own_name=True)["body"]
    assert "Registering your own sender name is a one-time fee: KES 6,950 with Safaricom and KES 7,500 with Airtel." in body


def test_a_call_instead_of_a_meeting_when_one_is_unlikely():
    body = compose(unlikely=True)["body"]
    assert body.rstrip().endswith("What's the best phone number and time to call you? I'll keep it short.")
    assert "20 minutes" not in body and SLOTS[0] not in body


def test_reseller_proposals_never_quote_a_reseller_price():
    class Reseller(Form):
        proposal_type = "reseller"
    body = compose(Reseller)["body"]
    assert "Reseller accounts with a white-label portal" in body
    assert "Reseller (wholesale) rates are shared on request." in body and "never quote" not in body
    prices = re.findall(r"KES [\d.,]+", body)
    assert prices == ["KES 10,000", "KES 0.35", "KES 10,001", "KES 0.30", "KES 30,001", "KES 0.25"]


def test_no_greeting_name_without_a_contact():
    class NoName(Form):
        contact_name = ""
    assert compose(NoName)["body"].startswith("Hello,\n")


def test_the_notes_decide_the_sender_name_fees_and_the_call_even_if_the_ai_misses_them(monkeypatch):
    monkeypatch.setattr(proposals.classifier, "ask", lambda prompt, groq_model=None: json.dumps(
        {"why": "You run a busy SACCO.", "uses": USES, "own_sender_name": False, "meeting_unlikely": False}))

    class Busy(Form):
        notes = "Wants messages to show their own sender name. The CEO is too busy to meet, prefers a call."
    body = proposals.draft(Busy)["body"]
    assert "one-time fee" in body and "best phone number and time to call you" in body


def test_a_draft_needs_three_uses(monkeypatch):
    monkeypatch.setattr(proposals.classifier, "ask", lambda prompt, groq_model=None: json.dumps(
        {"why": "Hi.", "uses": ["one", "two"]}))
    with pytest.raises(ValueError):
        proposals.draft(Form)


def test_no_pdf_when_the_sender_unticks_it(team, outbox):
    assert propose(team["asha"], attach_profile=False).status_code == 200
    [(msg, _)] = outbox
    assert list(msg.iter_attachments()) == []


def test_the_facts_file_has_the_price_tiers_sender_id_fees_and_clients():
    f = proposals.facts()
    assert [f["pricing"][k] for k in ("tier_1", "tier_2", "tier_3")] == [
        "Top-ups up to KES 10,000: KES 0.35 per SMS", "Top-ups of KES 10,001 - 30,000: KES 0.30 per SMS",
        "Top-ups of KES 30,001 and above: KES 0.25 per SMS"]
    assert f["sender_id"]["fees"] == {"safaricom": "KES 6,950 one-time", "airtel": "KES 7,500 one-time"}
    assert f["clients_we_may_name"] == ["Isuzu", "Sun King", "Centipid"]


# ---------------------------------------------------------------- "from" prices in the bot's templates

def template_files():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "templates"
    return [p for p in root.rglob("*.txt") if "legacy" not in p.parts]


def test_our_price_is_always_a_from_price_in_the_templates():
    for path in template_files():
        text = path.read_text(encoding="utf-8")
        assert "at our rate of" not in text, path
        for m in re.finditer(r"(\S+ )(KES 0\.25|\{price_from\}) per SMS", text):
            assert m.group(1) == "from ", (path, m.group(0))


def test_cost_examples_at_our_price_say_from_about():
    for path in template_files():
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"(KES 0\.25|\{price_from\}) per SMS", line) and "about KES" in line:
                assert re.search(r"from about KES", line) and not re.search(r"(?<!from )about KES", line), (path, line)


def test_price_from_renders_as_kes_0_25():
    for kind, name in (("first", "ecommerce_C"), ("first", "sacco_C"), ("followup", "sacco_C")):
        subject, body = crm._read_template(kind, crm._template_path(kind, name))
        text = crm._render(kind, name, subject, body)["text"]
        assert "from KES 0.25 per SMS" in text and "{price_from}" not in text, name
    assert "from about KES 3,750 at prices from KES 0.25 per SMS" in crm._render(
        "first", "ecommerce_C", *crm._read_template("first", crm._template_path("first", "ecommerce_C")))["text"]
