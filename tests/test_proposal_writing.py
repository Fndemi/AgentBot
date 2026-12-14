"""Proposal writing (docs/proposal_spec.md): the industry and scenario guidance files, the proposal
document and its PDF on letterhead, the email for each scenario and the checks on it, and the
follow-up sent as a reply in the same thread. Nothing is sent: proposal sending is replaced by a
list, as in test_proposals.py, and the AI by fakes."""
import io
import json
import re

import pdfplumber
import pytest

import crm
import db
import proposal_pdf
import proposals
from test_crm_access import add_lead, app, team  # noqa: F401  (fixtures)
from test_proposals import FORM, outbox  # noqa: F401  (fixture)

SLOTS = ("Tuesday 15 Dec at 10am", "Thursday 17 Dec at 2pm")
SCENARIOS = ("new_prospect", "spoken", "has_provider", "has_provider_spoken", "requested", "followup")


def parts(**changes):
    out = {"industry": "school",
           "understanding": ["You run a day and boarding primary school in Thika.", "Parents hear from you by circular."],
           "uses": [{"title": "Fee reminders", "text": "Remind parents of fee balances before the term starts"},
                    {"title": "Exam timetables", "text": "Send each class its exam dates."},
                    {"title": "Emergency notices", "text": "Reach every parent at once if the school must close."}],
           "example_sms": "Dear Parent, [Name]'s fee balance is KES [amount], due on [date]. Mwangaza Hills Academy.",
           "services": ["portal"], "own_sender_name": False, "meeting_unlikely": False}
    out.update(changes)
    return out


class School:
    to = "principal@mwangaza.ac.ke"
    contact_name = "Mary Kamau"
    company = "Mwangaza Hills Academy"
    website = ""
    proposal_type = "sms"
    notes = "A primary school in Thika."
    industry = ""
    scenario = "new_prospect"
    history = ""
    document = ""


USER = {"name": "Asha Wanjiku", "phone": "0700 111 222", "email": "asha@talksasa.co.ke"}


def writer(parts_json, email_json, asked=None):
    def ask(prompt, groq_model=None):
        if asked is not None:
            asked.append(prompt)
        return json.dumps(parts_json if "You write only the parts about THEM" in prompt else email_json)
    return ask


EMAIL = {"body": "I'm writing from TalkSasa Communications, a Kenyan bulk SMS provider helping businesses "
                 "communicate with their customers through SMS.\n\nSMS could help Mwangaza Hills Academy with fee "
                 "reminders and notices to parents. I've attached a short proposal that sets out how it would "
                 "work and what it costs."}


# ---------------------------------------------------------------- the guidance files

def test_the_guidance_files_have_every_industry_and_scenario_the_spec_names():
    inds = proposals.industries()
    for key in ("isp", "school", "sacco", "fintech", "water", "logistics", "healthcare", "hospitality", "retail",
                "church", "real_estate", "general"):
        entry = inds[key]
        assert entry["label"] and entry["match"] and entry["audience"] and len(entry["uses"]) >= 4, key
    scs = proposals.scenarios()
    assert tuple(scs) == SCENARIOS
    for key, sc in scs.items():
        assert sc["label"] and sc["subject"] and sc["guidance"] and sc["example"], key
        assert not re.search(r"I hope", sc["example"], re.I), key           # section 14.5
    assert [k for k, v in scs.items() if not v["knows_us"]] == ["new_prospect", "has_provider"]
    assert scs["followup"]["attach"] is False and scs["followup"]["subject"].startswith("Re: ")


def test_talksasa_facts_live_only_in_company_facts_yaml():
    for path in (proposals.INDUSTRIES_PATH, proposals.SCENARIOS_PATH):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"KES|\d+\.\d+ per SMS|Isuzu|Sun King|Centipid", text), path.name
    f = proposals.facts()
    assert f["introduction"].startswith("TalkSasa Communications Ltd is a Kenyan bulk SMS provider")


@pytest.mark.parametrize("texts, key", [
    (("School or college",), "school"), (("", "college", "St Mary's"), "school"),
    (("", "", "Mwangaza Hills Academy"), "school"), (("Internet service provider (ISP)",), "isp"),
    (("", "", "Kasuku Fibre Ltd", "Home fibre internet in Nakuru"), "isp"), (("SACCO",), "sacco"),
    (("", "digital_lender"), "fintech"), (("", "water_utility"), "water"), (("", "logistics_tech"), "logistics"),
    (("", "health"), "healthcare"), (("Real estate",), "real_estate"), (("", "saas"), "general"),
    (("Something nobody listed",), "general"), ((), "general"),
])
def test_the_industry_comes_from_the_box_the_lead_the_name_or_the_notes(texts, key):
    assert proposals.industry_for(*texts) == key


def test_different_industries_get_different_guidance_in_the_prompt(monkeypatch):
    asked = []
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), EMAIL, asked))
    proposals.proposal_parts(School, "school")
    proposals.proposal_parts(School, "isp")
    school, isp = asked
    assert "parents, guardians" in school and "fee payment reminders" in school
    assert "management system" in school                                  # the school's "avoid" note
    assert "subscribers" in isp and "renewal" in isp and "fee payment" not in isp


# ---------------------------------------------------------------- the proposal document

def test_the_document_has_the_proposal_shape_and_only_facts_about_us():
    doc = proposals.compose_document(School, parts(), SLOTS, sender=USER)
    order = ["# Bulk SMS Proposal for Mwangaza Hills Academy", "Prepared for: Mwangaza Hills Academy, attention Mary Kamau",
             "Prepared by: TalkSasa Communications Ltd", "Date: ", "## About TalkSasa",
             "Our clients include Isuzu, Sun King and Centipid.",
             "## Communicating with your parents, guardians, students and staff",
             "## How SMS could help Mwangaza Hills Academy",
             "- **Fee reminders**: Remind parents of fee balances before the term starts.",
             "An example message: \"Dear Parent", "## What we propose", "- **Web portal**", "- **Support**",
             "## Getting started", "1. Your account is set up in 1 day.", "## Pricing",
             "- Top-ups up to KES 10,000: KES 0.35 per SMS", "- Top-ups of KES 30,001 and above: KES 0.25 per SMS",
             "Prices are negotiable", "## Next steps", SLOTS[0], "## Contact", "**Asha Wanjiku**",
             "Viewpark Towers"]
    at = [doc.index(part) for part in order]
    assert at == sorted(at)
    assert "eseller" not in doc and "one-time fee" not in doc and "99.9" not in doc and "uptime" not in doc
    known = proposals.known_numbers(SLOTS, [proposals.today_text(), USER["phone"]])
    assert proposals.unknown_numbers(doc, known) == []
    assert proposals.check_document(doc) == []


def test_the_document_names_sender_id_fees_api_help_and_reseller_terms_only_when_they_apply():
    doc = proposals.compose_document(School, parts(services=["api", "sender_name"]), SLOTS)
    assert "one-time fee: KES 6,950 with Safaricom and KES 7,500 with Airtel" in doc
    assert "our team helps you with it at no cost" in doc and doc.index("**SMS API**") < doc.index("**Your own sender name**")

    class Reseller(School):
        proposal_type = "reseller"
    doc = proposals.compose_document(Reseller, parts(), SLOTS)
    assert "Reseller (wholesale) rates are shared on request." in doc and "never quote" not in doc
    assert re.findall(r"KES [\d.,]+", doc.split("## Pricing")[1]) == [
        "KES 10,000", "KES 0.35", "KES 10,001", "KES 0.30", "KES 30,001", "KES 0.25"]


def test_a_call_when_convenient_instead_of_set_times_when_a_meeting_is_unlikely():
    doc = proposals.compose_document(School, parts(meeting_unlikely=True), SLOTS)
    assert "best number to reach you" in doc and SLOTS[0] not in doc


def test_the_ai_parts_are_checked_and_the_notes_still_decide(monkeypatch):
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(uses=parts()["uses"][:2]), EMAIL))
    with pytest.raises(ValueError):
        proposals.proposal_parts(School, "school")

    class Busy(School):
        notes = "Wants messages to show their own sender name. The head is too busy to meet."
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(services=["portal", "made-up"]), EMAIL))
    got = proposals.proposal_parts(Busy, "school")
    assert got["services"] == ["portal"] and got["own_sender_name"] and got["meeting_unlikely"]


def test_a_busy_ai_is_asked_again(monkeypatch):
    import requests
    calls = []

    def ask(prompt, groq_model=None):
        calls.append(1)
        if len(calls) == 1:
            err = requests.HTTPError("429")
            err.response = type("R", (), {"status_code": 429})()
            raise err
        return json.dumps(parts())
    monkeypatch.setattr(proposals.classifier, "ask", ask)
    monkeypatch.setattr(proposals, "RETRY_SECONDS", 0)
    assert proposals.proposal_parts(School, "school")["uses"] and len(calls) == 2


# ---------------------------------------------------------------- the PDF

def pdf_text(data):
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return len(pdf.pages), "\n".join(p.extract_text() for p in pdf.pages)


def test_the_pdf_is_on_letterhead_and_has_the_whole_proposal():
    doc = proposals.compose_document(School, parts(), SLOTS, sender=USER).replace("primary", "M‑Pesa primary")
    data = proposal_pdf.render(doc, proposals.facts())
    assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
    pages, text = pdf_text(data)
    assert pages == 2
    for part in ("Bulk SMS Proposal for Mwangaza Hills Academy", "PROPOSAL", "TalkSasa Communications Ltd",
                 "Viewpark Towers, 13th Floor", "0781 000 403", "sales@talksasa.com", "Page 1 of 2", "Page 2 of 2",
                 "ABOUT TALKSASA", "Fee reminders", "KES 0.25 per SMS", "Prices are negotiable", "M-Pesa primary"):
        assert part in text, part
    assert "?" not in text.replace("[", "")   # every character could be shown
    assert b"/XObject << /Logo" in data and b"/DCTDecode" in data   # the logo from the company profile


def test_a_long_line_wraps_inside_the_margins():
    lines = proposal_pdf.wrap([("word " * 200, "R")], 10.5, proposal_pdf.RIGHT - proposal_pdf.LEFT)
    assert len(lines) > 5
    for line in lines:
        assert sum(proposal_pdf.width(t, f, 10.5) for t, f in line) <= proposal_pdf.RIGHT - proposal_pdf.LEFT


def test_the_pdf_can_be_downloaded_from_the_form(team):
    r = team["asha"].post("/api/crm/proposals/pdf", json={"company": "Acme SACCO", "document": "# Hello\n## About\nText."})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert 'filename="TalkSasa proposal for Acme SACCO.pdf"' in r.headers["content-disposition"]
    assert team["asha"].post("/api/crm/proposals/pdf", json={"company": "x", "document": " "}).status_code == 400


# ---------------------------------------------------------------- the email

def test_every_email_greets_by_first_name_and_ends_with_one_next_step():
    body = proposals.compose_email(School, "I hope you're doing well. " + EMAIL["body"], SLOTS, False)
    assert body.startswith("Hello Mary,\n\nI'm writing from TalkSasa")       # the "I hope" opener is taken out
    assert "hope" not in body
    assert body.endswith(f"Would you have time for a short call on {SLOTS[0]} or {SLOTS[1]}? "
                         "If neither suits you, just tell me a day that suits you better.\n\nKind regards,")
    body = proposals.compose_email(School, EMAIL["body"], SLOTS, True)
    assert "What's the best number to reach you on?" in body and SLOTS[0] not in body

    class NoName(School):
        contact_name = ""
    assert proposals.compose_email(NoName, EMAIL["body"], SLOTS, False).startswith("Hello,\n")


def test_the_email_checks():
    sc = {k: proposals.scenario(k) for k in SCENARIOS}
    good = proposals.compose_email(School, EMAIL["body"], SLOTS, False)
    assert proposals.check_email("Bulk SMS proposal", good, sc["new_prospect"], attach=True) == []
    # introducing us to people who know us
    assert any("introduces us again" in w for w in proposals.check_email("s", good, sc["spoken"], True))
    # hype, exclamation marks and the openers
    bad = good.replace("SMS could help", "Our innovative, seamless platform could revolutionise") + "!"
    w = " ".join(proposals.check_email("s", bad, sc["new_prospect"], True))
    assert '"innovative"' in w and '"seamless"' in w and '"revolutionise"' in w and "exclamation" in w
    # knocking their provider
    knock = good.replace("SMS could help", "Unlike your current provider, we could help")
    assert any("criticise" in w for w in proposals.check_email("s", knock, sc["has_provider"], True))
    # no next step, too short, an attachment not mentioned
    short = "Hello Mary,\n\nHere is something.\n\nKind regards,"
    w = " ".join(proposals.check_email("s", short, sc["new_prospect"], True))
    assert "words long" in w and "next step" in w and "doesn't say so" in w


@pytest.mark.parametrize("key", SCENARIOS)
def test_each_scenario_tells_the_ai_what_the_email_is_for(monkeypatch, key):
    asked = []
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), EMAIL, asked))

    class Form(School):
        scenario = key
        history = "Spoke to Mary on Tuesday; they agreed to receive a proposal."
    sc = proposals.scenario(key)
    original = {"subject": "Bulk SMS proposal for Mwangaza Hills Academy", "sent_on": "Mon, 14 Dec 2026 at 09:51"}
    proposals.email_middle(Form, "school", sc, ["Fee reminders"], "Asha", bool(sc["attach"]), original)
    prompt = asked[0]
    assert sc["label"] in prompt and sc["guidance"].strip()[:40] in prompt
    assert "agreed to receive a proposal" in prompt and "wins over this" in prompt     # the history overrides
    assert ("don't introduce us" in prompt) == bool(sc["knows_us"])
    assert ("Introduce TalkSasa in one sentence" in prompt) == (not sc["knows_us"])
    assert "Never criticise their current SMS provider" in prompt
    if key == "followup":
        assert "reply under our proposal email" in prompt and "NOT attached again" in prompt
    assert proposals.subject_for(sc, "Mwangaza Hills Academy", original) == (
        "Re: Bulk SMS proposal for Mwangaza Hills Academy" if key == "followup"
        else sc["subject"].replace("{company}", "Mwangaza Hills Academy"))


def test_redrafting_one_part_leaves_the_other_alone(team, monkeypatch):
    asked = []
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), EMAIL, asked))
    doc = "# Proposal\n## How SMS could help\n- **Loan reminders**: x\n- **AGM notices**: y"
    d = team["asha"].post("/api/crm/proposals/draft", json={**FORM, "part": "email", "document": doc}).json()
    assert "document" not in d and d["body"].startswith("Hello Jane,")
    assert len(asked) == 1 and "Loan reminders; AGM notices" in asked[0]   # the email follows the proposal's uses
    d = team["asha"].post("/api/crm/proposals/draft", json={**FORM, "part": "proposal"}).json()
    assert "body" not in d and d["document"].startswith("# Bulk SMS Proposal")
    assert team["asha"].post("/api/crm/proposals/draft", json={**FORM, "part": "nonsense"}).status_code == 400
    assert team["asha"].post("/api/crm/proposals/draft", json={**FORM, "scenario": "nonsense"}).status_code == 400


def test_the_wording_checks_run_as_the_sender_edits(team):
    r = team["asha"].post("/api/crm/proposals/check", json={**FORM, "scenario": "spoken", "subject": "Hi",
                                                            "body": "TalkSasa is a Kenyan bulk SMS provider!",
                                                            "document": "Our robust platform."})
    assert r.status_code == 200
    out = r.json()
    assert any("introduces us again" in w for w in out["email"]) and any("next step" in w for w in out["email"])
    assert out["document"] == ['Reads like marketing copy: "robust".']


# ---------------------------------------------------------------- sending it

DOC = "# Bulk SMS Proposal for Acme SACCO\n## Pricing\n- Top-ups of KES 30,001 and above: KES 0.25 per SMS"
EMAIL_TEXT = ("Hello Jane,\n\nAs discussed, I've attached our proposal.\n\n"
              "Would you have time for a short call on Tuesday? If neither suits you, just tell me a day that suits you "
              "better.\n\nKind regards,")


def send(client, **changes):
    return client.post("/api/crm/proposals", json={**FORM, "subject": "Bulk SMS proposal for Acme SACCO",
                                                    "body": EMAIL_TEXT, "document": DOC, "scenario": "spoken",
                                                    "attach_profile": False, **changes})


def test_the_proposal_goes_as_a_pdf_attachment_and_is_recorded(team, outbox):
    r = send(team["asha"], industry="SACCO", history="Spoke on Tuesday.")
    assert r.status_code == 200, r.text
    assert r.json()["attachments"] == ["TalkSasa proposal for Acme SACCO.pdf"]
    [(msg, _)] = outbox
    [att] = list(msg.iter_attachments())
    assert att.get_filename() == "TalkSasa proposal for Acme SACCO.pdf" and att.get_content_type() == "application/pdf"
    assert "KES 0.25 per SMS" in pdf_text(att.get_content())[1]
    plain = msg.get_body(("plain",)).get_content()
    assert "Kind regards,\nAsha" in plain                      # the sign-off sits right above the name
    assert msg["Cc"] == "sales@talksasa.com" and msg["In-Reply-To"] is None
    with db.conn() as c:
        p = c.execute("SELECT scenario, industry, history, document FROM crm_proposals").fetchone()
        assert tuple(p) == ("spoken", "SACCO", "Spoke on Tuesday.", DOC)
        assert c.execute("SELECT filename FROM crm_attachments").fetchone()[0] == "TalkSasa proposal for Acme SACCO.pdf"


def test_unticked_or_empty_the_proposal_isnt_attached(team, outbox):
    assert send(team["asha"], attach_proposal=False).json()["attachments"] == []
    assert send(team["asha"], document="", attach_proposal=None).json()["attachments"] == []
    assert send(team["asha"], document="", attach_proposal=True).status_code == 400
    assert len(outbox) == 2


def test_a_follow_up_needs_an_earlier_proposal(team, outbox, monkeypatch):
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), EMAIL))
    r = team["asha"].post("/api/crm/proposals/draft", json={**FORM, "scenario": "followup", "part": "email"})
    assert r.status_code == 400 and "nothing to follow up" in r.json()["detail"]
    assert send(team["asha"], scenario="followup").status_code == 400
    assert outbox == []


def test_a_follow_up_is_a_reply_in_the_same_thread_without_the_pdf_again(team, outbox, monkeypatch):
    assert send(team["asha"]).status_code == 200
    first = outbox[0][0]
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), {
        "body": "I wanted to follow up on the bulk SMS proposal I sent and check whether you've had a chance to "
                "look at it. I'm happy to clarify anything in it, or adjust it to what you need."}))
    d = team["asha"].post("/api/crm/proposals/draft", json={**FORM, "scenario": "followup", "part": "email"}).json()
    assert d["subject"] == "Re: Bulk SMS proposal for Acme SACCO" and d["attach"] is False
    assert d["original"]["subject"] == "Bulk SMS proposal for Acme SACCO"
    r = send(team["asha"], scenario="followup", subject=d["subject"], body=d["body"], document="", attach_proposal=None)
    assert r.status_code == 200, r.text
    follow = outbox[1][0]
    assert follow["In-Reply-To"] == first["Message-ID"] and follow["References"] == first["Message-ID"]
    assert follow["Subject"] == "Re: Bulk SMS proposal for Acme SACCO"
    assert list(follow.iter_attachments()) == []
    plain = follow.get_body(("plain",)).get_content()
    assert "wrote:\n> Hello Jane," in plain                    # the earlier email quoted under it
    with db.conn() as c:
        row = c.execute("SELECT m.in_reply_to, p.scenario FROM crm_proposals p JOIN crm_messages m "
                        "ON m.id = p.crm_message_id ORDER BY p.id DESC").fetchone()
        assert tuple(row) == (first["Message-ID"], "followup")
        assert c.execute("SELECT count(*) FROM leads WHERE email LIKE '%@acme.co.ke'").fetchone()[0] == 1
    # ticked, the proposal goes again
    r = send(team["asha"], scenario="followup", subject=d["subject"], body=d["body"], attach_proposal=True)
    assert r.json()["attachments"] == ["TalkSasa proposal for Acme SACCO.pdf"]


def test_test_mode_sends_no_follow_up_either(team, monkeypatch):
    monkeypatch.setattr(crm, "CRM_DRY_RUN", True)
    monkeypatch.setattr(proposals, "file_in_sent", lambda msg, mailbox: None)
    monkeypatch.setattr(proposals.smtplib, "SMTP", lambda *a, **k: pytest.fail("a proposal was sent in test mode"))
    monkeypatch.setattr(proposals.smtplib, "SMTP_SSL", lambda *a, **k: pytest.fail("a proposal was sent in test mode"))
    assert send(team["asha"]).json()["status"] == "dry_run"
    assert send(team["asha"], scenario="followup", subject="Re: x").json()["status"] == "dry_run"


# ---------------------------------------------------------------- the form

def test_the_form_is_filled_in_from_what_the_crm_knows(team, outbox):
    add_lead("jane@umoja.co.ke", status="new", company="Umoja SACCO", industry="sacco", website="umoja.co.ke",
             contact_name="Jane Wanjiru")
    r = team["asha"].get("/api/crm/proposals/lookup", params={"to": "Jane@umoja.co.ke"}).json()
    assert r["lead"]["company"] == "Umoja SACCO" and r["lead"]["industry"] == "sacco"
    assert r["lead"]["contact_name"] == "Jane Wanjiru" and r["lead"]["website"] == "umoja.co.ke" and r["previous"] is None
    assert send(team["asha"], to="jane@umoja.co.ke", company="Umoja SACCO").status_code == 200
    r = team["asha"].get("/api/crm/proposals/lookup", params={"to": "jane@umoja.co.ke"}).json()
    assert r["previous"]["subject"] == "Bulk SMS proposal for Acme SACCO" and r["previous"]["scenario"] == "spoken"
    # a colleague's lead says only that someone else has it
    other = team["asha"].get("/api/crm/proposals/lookup", params={"to": "info@ben-school.com"}).json()
    assert other["lead"] is None and other["previous"] is None and "Someone else" in other["note"]
    assert team["admin"].get("/api/crm/proposals/lookup", params={"to": "info@ben-school.com"}).json()["lead"]
    assert team["asha"].get("/api/crm/proposals/lookup", params={"to": "nope"}).json() == {"lead": None, "previous": None}


def test_the_page_has_the_scenario_the_industry_both_texts_and_the_pdf(team):
    page = team["asha"].get("/crm").text
    for part in ('name="industry"', 'list="p-industries"', 'name="scenario"', 'name="history"', 'id="p-doc"',
                 'id="p-redraft-doc"', 'id="p-redraft-email"', 'id="p-pdf"', 'id="p-attach-proposal"', 'id="p-thread"',
                 "/api/crm/proposals/check", "/api/crm/proposals/lookup", "localStorage"):
        assert part in page, part
    setup = team["asha"].get("/api/crm/proposals/setup").json()
    assert list(setup["scenarios"]) == list(SCENARIOS) and setup["default_scenario"] == "new_prospect"
    assert setup["industries"]["school"] == "School or college" and "seamless" in setup["cliches"]
    assert setup["facts_problem"] is None


def test_an_older_proposals_table_gets_the_new_columns(app):
    with crm.conn() as c:
        c.execute("ALTER TABLE crm_proposals RENAME TO old_p")
        c.execute("CREATE TABLE crm_proposals (id INTEGER PRIMARY KEY, lead_id INTEGER, subject TEXT)")
        proposals.migrate(c)
        assert set(proposals.NEW_COLUMNS) <= set(db.columns(c, "crm_proposals"))
        proposals.migrate(c)   # twice is fine


def test_a_flagged_email_is_written_once_more_and_the_better_one_kept(monkeypatch):
    asked = []
    tries = iter([{"body": "I hope you're doing well. I see Mwangaza Hills Academy serves 600 pupils and uses "
                           "circulars. Our seamless platform reaches parents instantly. I've attached a proposal."},
                  EMAIL])

    def ask(prompt, groq_model=None):
        asked.append(prompt)
        return json.dumps(parts() if "You write only the parts about THEM" in prompt else next(tries))
    monkeypatch.setattr(proposals.classifier, "ask", ask)
    out = proposals.draft(School, USER, "email")
    assert len(asked) == 2
    assert "Your last try had these problems" in asked[1]
    for problem in ('"seamless"', "figures (600)", "repeats our research notes"):
        assert problem in asked[1], problem
    assert out["body"] == proposals.compose_email(School, EMAIL["body"], out["slots"], False)


def test_a_good_email_is_not_asked_for_again(monkeypatch):
    asked = []
    monkeypatch.setattr(proposals.classifier, "ask", writer(parts(), EMAIL, asked))
    proposals.draft(School, USER, "email")
    assert len(asked) == 1
