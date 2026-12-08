"""Admins change a CRM user's sign-in email: same account, leads, claims, history and password;
signed out everywhere; the change logged; a reminder about CRM_MAILBOXES. Nothing is sent."""
from fastapi.testclient import TestClient

import db
from test_crm_access import PASSWORD, add_lead, add_user, app, signed_in, team  # noqa: F401  (fixtures)


def change(team, user_id, email, who="admin"):
    return team[who].post(f"/api/crm/users/{user_id}", json={"email": email})


def test_the_email_changes_and_everything_else_stays(team, app):
    asha = team["ids"]["asha"]
    lead_id, _ = team["leads"]["asha"]
    with db.conn() as c:
        c.execute("INSERT INTO crm_notes (lead_id, user_id, body) VALUES (?, ?, 'hi')", (lead_id, asha))
    r = change(team, asha, "  Asha.New@TalkSasa.co.ke ")
    assert r.status_code == 200, r.text
    assert "CRM_MAILBOXES" in r.json()["reminder"] and "asha.new@talksasa.co.ke" in r.json()["reminder"]
    with db.conn() as c:
        user = c.execute("SELECT * FROM users WHERE id = ?", (asha,)).fetchone()
        assert user["email"] == "asha.new@talksasa.co.ke"
        assert c.execute("SELECT COUNT(*) FROM crm_notes WHERE user_id = ?", (asha,)).fetchone()[0] == 1
    assert db.find_lead_by_email("info@asha-school.com")["claimed_by"] == asha
    # signed out everywhere; the new email and the same password sign in, the old email doesn't
    assert team["asha"].get("/api/auth/me").status_code == 401
    assert TestClient(app).post("/api/auth/login", json={"email": "asha@talksasa.co.ke", "password": PASSWORD}).status_code == 401
    new = signed_in(app, "asha.new@talksasa.co.ke")
    me = new.get("/api/auth/me").json()["user"]
    assert me["id"] == asha and me["name"] == "Asha"
    assert lead_id in {l["id"] for l in new.get("/api/crm/leads?scope=mine").json()["leads"]}


def test_the_change_is_logged_with_both_addresses_and_the_admin(team):
    change(team, team["ids"]["asha"], "asha.new@talksasa.co.ke")
    with db.conn() as c:
        [e] = c.execute("SELECT * FROM crm_events WHERE action = 'email_changed'").fetchall()
    assert e["user_id"] == team["ids"]["admin"]
    assert "asha@talksasa.co.ke" in e["detail"] and "asha.new@talksasa.co.ke" in e["detail"] and "Ada" in e["detail"]


def test_bad_or_taken_emails_are_refused_and_nothing_changes(team):
    asha = team["ids"]["asha"]
    for bad in ("not-an-email", "asha@", "two@@talksasa.co.ke", ""):
        assert change(team, asha, bad).status_code == 400, bad
    assert change(team, asha, "BEN@talksasa.co.ke").status_code == 409
    with db.conn() as c:
        assert c.execute("SELECT email FROM users WHERE id = ?", (asha,)).fetchone()[0] == "asha@talksasa.co.ke"
        assert c.execute("SELECT COUNT(*) FROM crm_events WHERE action = 'email_changed'").fetchone()[0] == 0
    assert team["asha"].get("/api/auth/me").status_code == 200   # still signed in


def test_the_same_email_changes_nothing(team):
    r = change(team, team["ids"]["asha"], "ASHA@talksasa.co.ke")
    assert r.status_code == 200 and r.json()["reminder"] is None
    assert team["asha"].get("/api/auth/me").status_code == 200


def test_only_admins_change_emails(team):
    assert change(team, team["ids"]["ben"], "x@talksasa.co.ke", who="asha").status_code == 403
    assert team["admin"].post(f"/api/crm/act-as/{team['ids']['asha']}").status_code == 200
    assert change(team, team["ids"]["asha"], "x@talksasa.co.ke").status_code == 403   # not while acting


def test_the_team_page_has_the_button(team):
    assert 'data-u="email"' in team["admin"].get("/crm").text
