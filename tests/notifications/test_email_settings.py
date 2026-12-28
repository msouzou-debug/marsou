"""Settings > Email: the Microsoft Graph values typed by an administrator. Fake opener only, never a network call."""
import io
import json
import logging
import os
import re
import stat
import urllib.error
import urllib.parse
from pathlib import Path

import pytest
from sqlalchemy import text as sql

from ehire import i18n
from ehire.extensions import db
from ehire.mail import graph_config as gc
from ehire.mail.backends import GraphBackend, get_backend
from ehire.models import AuditLog, MailOutbox, Setting, get_setting
from tests.notifications.nhelpers import as_user, create, send_mail
from tests.notifications.test_backends import FakeOpener
from tests.requests.flowhelpers import text

ROOT = Path(__file__).resolve().parents[2]
SECRET = "Zq7~sample-secret-for-tests-ONLY"
TENANT = "11111111-2222-3333-4444-555555555555"
CLIENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
SENDER = "ehire-sender@example.invalid"
GOOD = {"tenant": TENANT, "client_id": CLIENT, "sender": SENDER, "client_secret": SECRET}
ENV_KEYS = ("EHIRE_GRAPH_TENANT", "EHIRE_GRAPH_CLIENT_ID", "EHIRE_GRAPH_CLIENT_SECRET", "EHIRE_GRAPH_SENDER")


@pytest.fixture(autouse=True)
def isolated(app, tmp_path, monkeypatch):
    """A secret file of its own per test, a fake Graph, and no Graph values from the real environment."""
    app.config["EHIRE_MAIL_SECRET_FILE"] = str(tmp_path / "mail-graph-secret")
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    app.config["MAIL_GRAPH_OPENER"] = FakeOpener()
    return tmp_path


@pytest.fixture
def admin(seeded, client):
    as_user(client, "demo.admin")
    return client


@pytest.fixture
def saved(admin):
    assert admin.post("/settings/email/save", data=GOOD).status_code == 302
    return admin


def secret_file(app):
    return Path(app.config["EHIRE_MAIL_SECRET_FILE"])


def everything_in_the_database():
    """Every cell of every table, as text."""
    db.session.expire_all()
    out = []
    for (name,) in db.session.execute(sql("select name from sqlite_master where type='table'")).all():
        for row in db.session.execute(sql('select * from "%s"' % name)).all():
            out.extend(str(cell) for cell in row)
    return "\n".join(out)


def test_only_administrators_open_the_page(seeded, client):
    for who in ("nic.requester", "demo.viewer", "central.ceo"):
        as_user(client, who)
        assert client.get("/settings/email").status_code == 404
        for path in ("save", "test", "backend"):
            assert client.post("/settings/email/" + path, data={"action": "on"}).status_code == 404
    assert not secret_file_exists(client)
    client.post("/logout")
    assert client.get("/settings/email").status_code == 302


def secret_file_exists(client):
    return Path(client.application.config["EHIRE_MAIL_SECRET_FILE"]).exists()


def test_page_opens_in_both_languages_and_is_in_the_menu(admin):
    for lang in ("en", "el"):
        page = text(admin.get("/settings/email?lang=" + lang))
        assert 'href="/settings/email"' in page and i18n.translate("settings.email.status", lang) in page
    assert i18n.translate("settings.email", "el") == "Email"
    assert 'href="/settings/email"' in text(admin.get("/settings/timings"))


def test_the_template_has_no_inline_script_and_the_secret_field_is_safe():
    src = (ROOT / "ehire/templates/settings/email.html").read_text(encoding="utf-8")
    assert "<script" not in src and not re.search(r"\son[a-z]+=", src) and "javascript:" not in src
    assert 'type="password"' in src and 'autocomplete="new-password"' in src and 'name="client_secret" type="password" value=""' in src


@pytest.mark.parametrize("field,value", [
    ("tenant", "not a tenant"), ("tenant", "a..b"), ("client_id", "tenant-id"), ("client_id", TENANT + "0"),
    ("sender", "no-at-sign"), ("sender", "a b@example.invalid"), ("sender", "x@y"),
    ("client_secret", "a" * 513), ("client_secret", "line\nbreak"), ("client_secret", "tab\there"),
    ("expires", "2027-01-01"), ("expires", "31/02/2027")])
def test_save_validates_each_field(admin, app, field, value):
    resp = admin.post("/settings/email/save", data=dict(GOOD, **{field: value}))
    assert resp.status_code == 400
    page = text(resp)
    assert 'is-invalid' in page and SECRET not in page
    assert Setting.query.filter(Setting.key.like("mail_graph%")).count() == 0 and not secret_file(app).exists()


def test_valid_values_are_trimmed_and_saved_and_a_domain_tenant_is_accepted(admin, app):
    resp = admin.post("/settings/email/save", data={
        "tenant": "  example.invalid  ", "client_id": " " + CLIENT + " ", "sender": " " + SENDER + " ",
        "client_secret": "  " + SECRET + "  ", "expires": "31/12/2027"})
    assert resp.status_code == 302
    assert get_setting("mail_graph_tenant") == "example.invalid" and get_setting("mail_graph_client_id") == CLIENT
    assert get_setting("mail_graph_sender") == SENDER and get_setting("mail_graph_secret_expires") == "2027-12-31"
    assert get_setting("mail_graph_secret_set_at")
    assert secret_file(app).read_text() == SECRET
    assert gc.values()["client_secret"] == SECRET


def test_secret_file_is_private_and_written_atomically(admin, app, monkeypatch):
    replaced = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (replaced.append((a, b, stat.S_IMODE(os.stat(a).st_mode))), real(a, b))[1])
    admin.post("/settings/email/save", data=GOOD)
    path = secret_file(app)
    (source, target, mode_before_replace), = replaced
    assert Path(source).parent == path.parent and Path(source) != path and Path(target) == path
    assert mode_before_replace == 0o600 and stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in path.parent.iterdir()] == [path.name]  # no temp file left behind
    admin.post("/settings/email/save", data=dict(GOOD, client_secret=SECRET + "-2"))
    assert path.read_text() == SECRET + "-2" and stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_failed_write_keeps_the_old_secret_and_changes_nothing(saved, app, monkeypatch):
    def broken(a, b):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    resp = saved.post("/settings/email/save", data=dict(GOOD, tenant="other.example.invalid", client_secret="new-secret-value"))
    assert resp.status_code == 500 and "new-secret-value" not in text(resp)
    assert secret_file(app).read_text() == SECRET and get_setting("mail_graph_tenant") == TENANT
    assert [p.name for p in secret_file(app).parent.iterdir()] == ["mail-graph-secret"]


def test_the_secret_is_nowhere_but_its_file(admin, app, caplog):
    caplog.set_level(logging.DEBUG)
    responses = [admin.post("/settings/email/save", data=GOOD)]
    responses.append(admin.post("/settings/email/save", data=dict(GOOD, client_id="bad", client_secret=SECRET + "x")))
    responses.append(admin.post("/settings/email/save", data={"client_secret": SECRET + "y\n"}))
    responses += [admin.get("/settings/email"), admin.get("/settings/email?lang=el"), admin.post("/settings/email/test"),
                  admin.get("/settings/outbox"), admin.get("/audit?lang=en"), admin.get("/audit?lang=el")]
    for resp in responses:
        assert SECRET not in text(resp) and "Zq7~" not in text(resp)
        assert SECRET not in "".join(f"{k}{v}" for k, v in resp.headers)
    assert "Zq7~" not in everything_in_the_database() and SECRET not in caplog.text
    assert "Zq7~" in secret_file(app).read_text()
    flashes = text(admin.get("/settings/email"))
    assert "Zq7~" not in flashes
    assert not [s.key for s in Setting.query.all() if "secret" in s.key and s.key not in ("mail_graph_secret_set_at", "mail_graph_secret_expires")]


def test_the_form_always_comes_back_with_an_empty_secret_field(saved):
    page = text(saved.get("/settings/email"))
    assert re.search(r'name="client_secret"[^>]*value=""', page)
    assert TENANT in page and CLIENT in page and SENDER in page  # the non-secret values are shown


def test_an_empty_secret_keeps_the_stored_one_and_remove_deletes_it(saved, app):
    saved.post("/settings/email/save", data=dict(GOOD, client_secret="", sender="other@example.invalid"))
    assert secret_file(app).read_text() == SECRET and get_setting("mail_graph_sender") == "other@example.invalid"
    both = saved.post("/settings/email/save", data=dict(GOOD, remove_secret="1"))
    assert both.status_code == 400 and secret_file(app).read_text() == SECRET
    saved.post("/settings/email/save", data={"tenant": TENANT, "client_id": CLIENT, "sender": SENDER, "remove_secret": "1"})
    assert not secret_file(app).exists() and gc.resolve()["secret"][1] == "missing"
    assert get_setting("mail_graph_secret_set_at") == ""


def test_an_unsafe_secret_file_is_refused_and_the_page_says_so(saved, app):
    path = secret_file(app)
    os.chmod(path, 0o644)
    assert gc.read_secret() == ("", "unsafe") and gc.values()["client_secret"] == ""
    page = text(saved.get("/settings/email?lang=en"))
    assert "data-email-file-unsafe" in page and SECRET not in page
    saved.post("/settings/email/save", data=GOOD)  # saving again replaces the file with a private one
    assert gc.read_secret() == (SECRET, "ok")
    os.chmod(path, 0o640)
    assert gc.read_secret()[1] == "unsafe"
    path.unlink()
    path.symlink_to(path.parent / "elsewhere")
    assert gc.read_secret()[1] == "unsafe"  # a link is not a plain file


def test_page_values_win_over_the_environment_and_empty_ones_fall_back(admin, app, monkeypatch):
    monkeypatch.setenv("EHIRE_GRAPH_TENANT", "env.example.invalid")
    monkeypatch.setenv("EHIRE_GRAPH_CLIENT_ID", "env-client")
    monkeypatch.setenv("EHIRE_GRAPH_CLIENT_SECRET", "env-secret-value")
    monkeypatch.setenv("EHIRE_GRAPH_SENDER", "env@example.invalid")
    page = text(admin.get("/settings/email?lang=en"))
    for name in ("tenant", "client_id", "sender", "secret"):
        assert re.search(r'data-email-source="%s">\s*From the server file' % name, page)
    assert "env-secret-value" not in page
    backend = get_backend_for_graph(app)
    assert (backend.tenant, backend.client_secret) == ("env.example.invalid", "env-secret-value")
    admin.post("/settings/email/save", data={"tenant": TENANT, "client_secret": SECRET})
    backend = get_backend_for_graph(app)
    assert (backend.tenant, backend.client_id, backend.client_secret, backend.sender) == (
        TENANT, "env-client", SECRET, "env@example.invalid")
    page = text(admin.get("/settings/email?lang=en"))
    assert re.search(r'data-email-source="tenant">\s*Saved on this page', page)
    assert re.search(r'data-email-source="client_id">\s*From the server file', page)
    assert re.search(r'data-email-source="secret">\s*Saved on this page', page)
    admin.post("/settings/email/save", data={"tenant": "", "remove_secret": "1"})  # emptied: back to the server file
    assert get_backend_for_graph(app).tenant == "env.example.invalid"
    assert get_backend_for_graph(app).client_secret == "env-secret-value"


def get_backend_for_graph(app):
    db.session.merge(Setting(key="mail_backend", value="graph"))
    db.session.commit()
    return get_backend()


def test_a_missing_value_is_shown_as_missing(admin):
    page = text(admin.get("/settings/email?lang=en"))
    assert len(re.findall(r'data-email-source="[a-z_]+">\s*Missing', page)) == 4


def test_the_old_env_only_constructor_still_works():
    backend = GraphBackend({"EHIRE_GRAPH_TENANT": "t", "EHIRE_GRAPH_CLIENT_ID": "c", "EHIRE_GRAPH_CLIENT_SECRET": "s",
                            "EHIRE_GRAPH_SENDER": "x@example.invalid"})
    assert (backend.tenant, backend.client_id, backend.client_secret, backend.sender) == ("t", "c", "s", "x@example.invalid")


# ------------------------------------------------------------------------------------------------ the test button
def token_and_send(opener):
    forms = [urllib.parse.parse_qs(c.data.decode()) for c in opener.calls if "login" in c.full_url]
    sends = [c for c in opener.calls if "sendMail" in c.full_url]
    return forms, sends


def test_the_test_email_goes_through_graph_in_the_normal_frame_and_is_recorded(saved, app):
    opener = app.config["MAIL_GRAPH_OPENER"]
    resp = saved.post("/settings/email/test", follow_redirects=True)
    assert "Zq7~" not in text(resp)
    forms, sends = token_and_send(opener)
    assert forms[0]["client_secret"] == [SECRET] and forms[0]["client_id"] == [CLIENT] and len(sends) == 1
    assert sends[0].full_url == "https://graph.microsoft.com/v1.0/users/%s/sendMail" % SENDER
    import base64
    import email
    import email.policy
    msg = email.message_from_bytes(base64.b64decode(sends[0].data), policy=email.policy.default)
    assert msg["To"] == "demo.admin@example.invalid" and msg["Subject"] == i18n.translate("mail.test.subject", "en")
    html = msg.get_body(("html",)).get_content()
    assert i18n.translate("mail.status.info", "en") in html and "cid:okypylogo" in html and "#EAEAEA" in html  # the info bar
    assert get_setting("mail_graph_test_ok") == "1" and get_setting("mail_graph_test_at") and gc.test_state() == "passed"
    row = MailOutbox.query.filter_by(event="mail_test").one()
    assert row.state == "sent" and row.to_email == "demo.admin@example.invalid" and row.request_id is None
    assert SECRET not in row.html + row.text
    from ehire.mail.outbox import pending_counts
    assert pending_counts() == (0, 0)  # the test row is never retried
    assert "mail_test_sent" in {a.event for a in AuditLog.query}
    log = text(saved.get("/settings/outbox?lang=en"))
    assert i18n.translate("mail.test.subject", "en") in log and i18n.translate("mail.status.info", "en") in log


@pytest.mark.parametrize("kind,expected", [("token401", "Graph HTTP 401 invalid_client"), ("send403", "Graph HTTP 403 ErrorAccessDenied"),
                                           ("network", "Graph network error: URLError")])
def test_the_test_button_failure_paths(saved, app, kind, expected):
    def opener(req, timeout=None):
        if "login" in req.full_url:
            if kind == "token401":
                raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(
                    json.dumps({"error": "invalid_client", "error_description": "bad " + SECRET}).encode()))
            if kind == "network":
                raise urllib.error.URLError("no route to " + SECRET)
            return FakeOpener()(req)
        raise urllib.error.HTTPError(req.full_url, 403, "x", {}, io.BytesIO(b'{"error":{"code":"ErrorAccessDenied","message":"x"}}'))

    app.config["MAIL_GRAPH_OPENER"] = opener
    resp = saved.post("/settings/email/test", follow_redirects=True)
    page = text(resp)
    assert expected in page and "Zq7~" not in page
    assert get_setting("mail_graph_test_ok") == "0" and get_setting("mail_graph_test_error") == expected
    assert gc.test_state() == "failed" and "Zq7~" not in everything_in_the_database()
    row = MailOutbox.query.filter_by(event="mail_test").one()
    assert row.state == "failed" and row.last_error == expected
    from ehire.mail.outbox import pending_counts
    assert pending_counts() == (0, 0)
    audit = [json.loads(a.detail_json) for a in AuditLog.query.filter_by(event="mail_test_sent")]
    assert audit == [{"ok": False, "error": expected}]


def test_the_test_is_refused_without_values(admin):
    resp = admin.post("/settings/email/test", follow_redirects=True)
    assert i18n.translate("settings.email.test.incomplete", "en") in text(resp)
    assert not MailOutbox.query.filter_by(event="mail_test").count()


def test_the_test_is_refused_when_the_administrator_has_no_address(saved):
    from ehire.models import User
    User.query.filter_by(username="demo.admin").one().email = None
    db.session.commit()
    resp = saved.post("/settings/email/test", follow_redirects=True)
    assert i18n.translate("settings.email.test.no_address", "en") in text(resp)
    assert not saved.application.config["MAIL_GRAPH_OPENER"].calls


# ------------------------------------------------------------------------------------------------ the switch
def switch(client, action, **extra):
    return client.post("/settings/email/backend", data=dict(action=action, **extra), follow_redirects=True)


def test_sending_cannot_be_switched_on_before_a_passing_test(saved, app):
    assert i18n.translate("settings.email.switch.need_test", "en") in text(switch(saved, "on", confirm="1"))
    assert get_setting("mail_backend") == "outbox_only"
    saved.post("/settings/email/test")
    assert gc.test_state() == "passed"
    assert 'data-email-confirm' in text(switch(saved, "on"))  # first post: the confirm step
    assert get_setting("mail_backend") == "outbox_only"
    switch(saved, "on", confirm="1")
    assert get_setting("mail_backend") == "graph"
    events = [a.event for a in AuditLog.query.order_by(AuditLog.id)]
    assert "mail_sending_on" in events
    switch(saved, "off")
    assert get_setting("mail_backend") == "outbox_only" and "mail_sending_off" in [a.event for a in AuditLog.query]


def test_a_failed_test_or_a_change_of_values_blocks_the_switch(saved, app):
    saved.post("/settings/email/test")
    saved.post("/settings/email/save", data=dict(GOOD, sender="changed@example.invalid", client_secret=""))
    assert gc.test_state() == "stale" and get_setting("mail_graph_test_ok") == ""
    assert i18n.translate("settings.email.test_stale", "en") in text(saved.get("/settings/email?lang=en"))
    switch(saved, "on", confirm="1")
    assert get_setting("mail_backend") == "outbox_only"
    saved.post("/settings/email/test")
    saved.post("/settings/email/save", data=dict(GOOD, client_secret="another-secret"))  # a new secret also counts
    switch(saved, "on", confirm="1")
    assert get_setting("mail_backend") == "outbox_only"
    app.config["MAIL_GRAPH_OPENER"] = lambda req, timeout=None: (_ for _ in ()).throw(urllib.error.URLError("down"))
    saved.post("/settings/email/test")
    switch(saved, "on", confirm="1")
    assert get_setting("mail_backend") == "outbox_only"


def test_a_change_of_the_environment_value_after_a_passing_test_is_noticed(saved, monkeypatch):
    saved.post("/settings/email/save", data={"tenant": TENANT, "client_id": CLIENT, "sender": ""})
    monkeypatch.setenv("EHIRE_GRAPH_SENDER", "one@example.invalid")
    saved.post("/settings/email/test")
    assert gc.test_state() == "passed"
    monkeypatch.setenv("EHIRE_GRAPH_SENDER", "two@example.invalid")
    assert gc.test_state() == "stale"


def test_saving_while_sending_is_on_asks_for_a_new_test_and_does_not_switch_off(saved):
    saved.post("/settings/email/test")
    switch(saved, "on", confirm="1")
    resp = saved.post("/settings/email/save", data=dict(GOOD, client_id=CLIENT.replace("a", "b"), client_secret=""), follow_redirects=True)
    assert i18n.translate("settings.email.retest", "en") in text(resp)
    assert get_setting("mail_backend") == "graph"


def test_the_confirm_step_counts_what_goes_out_and_what_expires(saved, app):
    from datetime import timedelta
    from ehire.models.access import utcnow
    saved.post("/settings/email/test")
    old = utcnow() - timedelta(hours=app.config["MAIL_MAX_AGE_HOURS"] + 5)
    for i, created in enumerate([old, old, utcnow(), utcnow(), utcnow()]):
        db.session.add(MailOutbox(event="request_submitted", to_email="a@example.invalid", subject="s%d" % i, html="<p>x</p>",
                                  text="x", state="queued", created_at=created))
    db.session.commit()
    page = text(switch(saved, "on"))
    assert i18n.translate("settings.email.confirm.send", "en", n=3) in page
    assert i18n.translate("settings.email.confirm.expired", "en", n=2) in page
    status = text(saved.get("/settings/email"))
    assert 'data-email-pending="5"' in status
    done = text(switch(saved, "on", confirm="1"))
    assert i18n.translate("settings.email.switch.on_done", "en", send=3, expired=2) in done
    detail = json.loads(AuditLog.query.filter_by(event="mail_sending_on").one().detail_json)
    assert (detail["waiting"], detail["expired"]) == (5, 2)
    # the next run behaves as the numbers said
    counts = send_mail(app)
    assert counts == {"sent": 3, "failed": 0, "expired": 2}


def test_smtp_set_by_command_is_shown_and_can_be_switched_off_or_to_graph(saved):
    db.session.merge(Setting(key="mail_backend", value="smtp"))
    db.session.commit()
    page = text(saved.get("/settings/email?lang=en"))
    assert "SMTP" in page and 'name="action" value="off"' in page
    switch(saved, "off")
    assert get_setting("mail_backend") == "outbox_only"
    db.session.merge(Setting(key="mail_backend", value="smtp"))
    db.session.commit()
    saved.post("/settings/email/test")
    switch(saved, "on", confirm="1")
    assert get_setting("mail_backend") == "graph"


# ------------------------------------------------------------------------------------------------ the backend
def test_a_saved_change_is_used_by_the_next_send_without_a_restart(saved, app):
    opener = app.config["MAIL_GRAPH_OPENER"]
    saved.post("/settings/email/test")
    saved.post("/settings/email/save", data=dict(GOOD, client_id="99999999-bbbb-cccc-dddd-eeeeeeeeeeee", client_secret="second-secret"))
    saved.post("/settings/email/test")
    forms, _sends = token_and_send(opener)
    assert len(forms) == 2  # no token carried over from the first test
    assert forms[0]["client_secret"] == [SECRET] and forms[1]["client_secret"] == ["second-secret"]
    assert forms[1]["client_id"] == ["99999999-bbbb-cccc-dddd-eeeeeeeeeeee"]


def test_the_send_mail_command_uses_the_saved_values(saved, app):
    saved.post("/settings/email/test")
    switch(saved, "on", confirm="1")
    db.session.add(MailOutbox(event="request_submitted", to_email="a@example.invalid", subject="s", html="<p>x</p>", text="x"))
    db.session.commit()
    opener = app.config["MAIL_GRAPH_OPENER"]
    opener.calls.clear()
    assert send_mail(app) == {"sent": 1, "failed": 0, "expired": 0}
    forms, sends = token_and_send(opener)
    assert forms[0]["client_secret"] == [SECRET] and sends[0].full_url.endswith("%s/sendMail" % SENDER)


def test_mail_settings_command_never_prints_the_secret(saved, app, monkeypatch):
    monkeypatch.setenv("EHIRE_GRAPH_SENDER", "env@example.invalid")
    saved.post("/settings/email/save", data={"tenant": TENANT, "client_id": CLIENT, "sender": "", "expires": "01/01/2020"})
    out = app.test_cli_runner().invoke(args=["mail-settings"])
    assert out.exit_code == 0 and SECRET not in out.output and "Zq7~" not in out.output
    assert "sending: off" in out.output and "tenant id: saved on the Settings page" in out.output
    assert "sender mailbox: server environment file" in out.output and "client secret: saved on the Settings page" in out.output
    assert "2020-01-01" in out.output and str(secret_file(app)) in out.output


def test_the_expiry_warning_shows_within_thirty_days_and_when_past(saved):
    from datetime import timedelta
    from ehire import localtime
    from ehire.services.request_dates import format_date

    def warns(days):
        saved.post("/settings/email/save", data=dict(GOOD, client_secret="", expires=format_date(localtime.today() + timedelta(days=days))))
        return "data-email-expiry-warning" in text(saved.get("/settings/email"))

    assert not warns(31) and warns(30) and warns(1) and warns(-1)
    assert "has expired" in text(saved.get("/settings/email?lang=en"))
    saved.post("/settings/email/save", data=dict(GOOD, client_secret="", expires=""))
    assert "data-email-expiry-warning" not in text(saved.get("/settings/email"))


def test_every_change_is_audited_without_the_secret(admin):
    admin.post("/settings/email/save", data=dict(GOOD, expires="01/06/2030"))
    admin.post("/settings/email/save", data={"tenant": "other.example.invalid", "client_id": CLIENT, "sender": SENDER, "remove_secret": "1"})
    rows = {a.event: json.loads(a.detail_json) for a in AuditLog.query.order_by(AuditLog.id) if a.event.startswith("mail_")}
    assert rows["mail_secret_removed"] == {"credential": "removed"}
    saved_rows = [json.loads(a.detail_json) for a in AuditLog.query.filter_by(event="mail_settings_saved")]
    assert saved_rows[0]["fields"] == ["tenant", "client_id", "sender"] and saved_rows[0]["after"]["tenant"] == TENANT
    assert {"fields": ["tenant"], "before": {"tenant": TENANT}, "after": {"tenant": "other.example.invalid"}} in saved_rows
    assert {"fields": ["expires"], "before": {"expires": ""}, "after": {"expires": "2030-06-01"}} in saved_rows
    assert json.loads(AuditLog.query.filter_by(event="mail_secret_set").one().detail_json) == {"credential": "set"}
    assert SECRET not in everything_in_the_database()


def test_nothing_changes_when_nothing_was_typed(saved):
    before = AuditLog.query.count()
    saved.post("/settings/email/save", data=dict(GOOD, client_secret=""))
    assert AuditLog.query.count() == before


def test_new_strings_exist_in_both_languages_with_the_same_keys():
    el, en = (json.loads((ROOT / "ehire/i18n" / ("%s.json" % l)).read_text(encoding="utf-8")) for l in ("el", "en"))
    assert set(el) == set(en)
    keys = {k for k in en if k.startswith(("settings.email", "mail.test.", "audit.event.mail_settings", "audit.event.mail_secret",
                                            "audit.event.mail_test", "audit.event.mail_sending"))}
    assert len(keys) > 60
    for key in keys:
        assert el[key].strip() and en[key].strip(), key
        assert re.findall(r"\{\w+\}", el[key]) == re.findall(r"\{\w+\}", en[key]), key
        assert "—" not in el[key] and "—" not in en[key]
    src = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "ehire/settings/mail_page.py", ROOT / "ehire/templates/settings/email.html"))
    assert not re.search(r"[Ͱ-Ͽ]", src)  # no Greek in code or template


def test_the_sample_documents_name_no_real_data():
    assert SENDER.endswith("example.invalid")
