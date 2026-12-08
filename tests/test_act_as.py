"""Act as: an admin sees and does everything as an active sales user, for 60 minutes at most,
with every action logged as "{admin} acting as {user}". Nothing is sent: CRM and proposal
sending are replaced by a list that keeps each email."""
import json

import db
from test_crm_access import add_lead, add_user, app, signed_in, team  # noqa: F401  (fixtures)
from test_proposals import ASHA_PW, DRAFT, FORM, asha_mailbox, outbox  # noqa: F401  (fixtures)

ACTING = "Ada acting as Asha"


def start(team):
    r = team["admin"].post(f"/api/crm/act-as/{team['ids']['asha']}")
    assert r.status_code == 200, r.text
    return team["admin"]


def crm_events(action=None):
    with db.conn() as c:
        rows = c.execute("SELECT * FROM crm_events ORDER BY id").fetchall()
    return [dict(r) for r in rows if action is None or r["action"] == action]


def lead_history(lead_id):
    with db.conn() as c:
        rows = c.execute("SELECT event_type, detail FROM lead_events WHERE lead_id = ? ORDER BY id", (lead_id,)).fetchall()
    return [(r["event_type"], json.loads(r["detail"]) if r["detail"] else {}) for r in rows]


def test_acting_sees_everything_as_the_sales_user(team):
    admin = start(team)
    me = admin.get("/api/auth/me").json()
    assert me["user"]["email"] == "asha@talksasa.co.ke" and me["user"]["role"] == "sales"
    assert me["acting"]["name"] == "Asha" and me["acting"]["admin"] == "Ada" and me["acting"]["until"]
    ben_lead = team["leads"]["ben"][0]
    assert admin.get(f"/api/crm/leads/{ben_lead}").status_code == 404           # a colleague's lead, as for Asha
    emails = {l["email"] for l in admin.get("/api/crm/leads?scope=open").json()["leads"]}
    assert emails == {"info@asha-school.com", "info@free-school.com"}
    page = admin.get("/", follow_redirects=False)                                # the dashboard is admin-only
    assert page.status_code == 403 and "You are acting as Asha" in page.text and "Stop" in page.text
    crm_page = admin.get("/crm").text
    assert 'id="actbar"' in crm_page and 'id="act-stop"' in crm_page and 'data-u="act"' in crm_page


def test_only_admins_act_and_only_as_active_sales_users(team):
    add_user("Abe", "abe@talksasa.co.ke", "admin")
    off = add_user("Olive", "olive@talksasa.co.ke", "sales")
    with db.conn() as c:
        c.execute("UPDATE users SET active = 0 WHERE id = ?", (off,))
    abe = [u["id"] for u in team["admin"].get("/api/crm/users").json()["users"] if u["name"] == "Abe"][0]
    for target in (abe, team["ids"]["admin"], off, 99999):
        assert team["admin"].post(f"/api/crm/act-as/{target}").status_code == 400, target
    assert team["asha"].post(f"/api/crm/act-as/{team['ids']['ben']}").status_code == 403
    admin = start(team)
    assert admin.post(f"/api/crm/act-as/{team['ids']['ben']}").status_code == 403   # already acting
    assert crm_events("act_as_started") and len(crm_events("act_as_started")) == 1


def test_every_action_while_acting_is_logged_as_the_admin_acting_as_the_user(team, outbox):
    admin = start(team)
    lead_id, reply_id = team["leads"]["free"]
    assert admin.post(f"/api/crm/leads/{lead_id}/claim").status_code == 200
    assert admin.post(f"/api/crm/leads/{lead_id}/notes", json={"body": "Called them"}).status_code == 200
    assert admin.post(f"/api/crm/leads/{lead_id}/reply", json={"body": "Thanks"}).status_code == 200
    assert admin.post(f"/api/crm/leads/{lead_id}/status", json={"status": "meeting"}).status_code == 200
    lead = db.find_lead_by_email("info@free-school.com")
    assert lead["claimed_by"] == team["ids"]["asha"]                       # claimed as Asha
    events = [e for e in crm_events() if e["lead_id"] == lead_id]
    assert {e["action"] for e in events} >= {"claimed", "note_added", "replied", "stage"}
    assert all(ACTING in e["detail"] and e["user_id"] == team["ids"]["asha"] for e in events)
    history = lead_history(lead_id)
    acted = [t for t, d in history if d.get("acting") == ACTING or ACTING in str(d.get("detail", ""))]
    assert {"crm_claimed", "crm_note_added", "crm_replied", "crm_stage", "status_changed"} <= set(acted)
    [(msg, _)] = outbox
    assert msg["To"] == "info@free-school.com"


def test_a_proposal_while_acting_goes_from_the_users_own_mailbox(team, outbox, asha_mailbox):
    admin = start(team)
    r = admin.post("/api/crm/proposals", json={**FORM, **DRAFT})
    assert r.status_code == 200, r.text
    [(msg, mailbox)] = outbox
    assert msg["From"] == "Asha <asha@talksasa.co.ke>" and mailbox.email == "asha@talksasa.co.ke"
    lead = db.find_lead_by_email("jane@acme.co.ke")
    assert lead["claimed_by"] == team["ids"]["asha"]
    assert ("proposal_sent", ACTING) in [(t, d.get("acting")) for t, d in lead_history(lead["id"])]
    assert ASHA_PW not in r.text


def test_stop_ends_it_and_the_admin_is_back(team):
    admin = start(team)
    assert admin.post("/api/crm/act-as/stop").status_code == 200
    me = admin.get("/api/auth/me").json()
    assert me["user"]["email"] == "ada@talksasa.co.ke" and me["acting"] is None
    assert admin.get("/").status_code == 200
    [started], [ended] = crm_events("act_as_started"), crm_events("act_as_ended")
    assert "Ada acting as Asha from " in started["detail"] and "UTC until" in started["detail"]
    assert "(stopped) at " in ended["detail"] and ended["created_at"]


def test_it_ends_after_60_minutes(team):
    admin = start(team)
    with db.conn() as c:
        until = c.execute("SELECT acting_until FROM sessions WHERE acting_as IS NOT NULL").fetchone()[0]
        c.execute("UPDATE sessions SET acting_until = '2000-01-01 00:00:00' WHERE acting_as IS NOT NULL")
    import crm
    from datetime import datetime, timedelta
    started = datetime.strptime(until, "%Y-%m-%d %H:%M:%S") - timedelta(minutes=crm.ACT_MINUTES)
    assert abs((datetime.strptime(crm.now_utc(), "%Y-%m-%d %H:%M:%S") - started).total_seconds()) < 120
    assert admin.get("/api/auth/me").json()["user"]["email"] == "ada@talksasa.co.ke"
    assert "after 60 minutes" in crm_events("act_as_ended")[0]["detail"]


def test_it_ends_at_sign_out(team):
    admin = start(team)
    assert admin.post("/api/auth/logout").status_code == 200
    assert "at sign-out" in crm_events("act_as_ended")[0]["detail"]
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM sessions WHERE acting_as IS NOT NULL").fetchone()[0] == 0


def test_no_password_settings_or_role_changes_while_acting(team):
    admin = start(team)
    asha = team["ids"]["asha"]
    with db.conn() as c:
        before = c.execute("SELECT password_hash, role FROM users WHERE id = ?", (asha,)).fetchone()
    assert admin.post("/api/auth/password", json={"current": "correct horse battery",
                                                  "new": "a brand new password"}).status_code == 403
    assert admin.post(f"/api/crm/users/{asha}", json={"role": "admin"}).status_code == 403
    assert admin.post(f"/api/crm/users/{asha}", json={"temp_password": "another password 1"}).status_code == 403
    assert admin.post("/api/crm/settings/profile", json={"profile_url": "https://x.example"}).status_code == 403
    with db.conn() as c:
        assert tuple(c.execute("SELECT password_hash, role FROM users WHERE id = ?", (asha,)).fetchone()) == tuple(before)


def test_nothing_says_acting_when_nobody_is(team):
    lead_id, _ = team["leads"]["free"]
    assert team["asha"].post(f"/api/crm/leads/{lead_id}/claim").status_code == 200
    assert all("acting" not in (e["detail"] or "") for e in crm_events())
    assert all("acting" not in d for _, d in lead_history(lead_id))
