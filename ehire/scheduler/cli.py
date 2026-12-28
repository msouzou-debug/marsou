"""`flask run-timers`, `flask send-mail` and `flask mail-settings`, for cron (see deploy/README.md)."""
from datetime import datetime, timezone

import click
from flask.cli import with_appcontext

from ..mail.outbox import flush
from .timers import run_timers


@click.command("run-timers")
@click.option("--at", "at", default=None, help="Run as if it were this time (ISO 8601). For testing.")
@with_appcontext
def run_timers_command(at):
    """Queue due reminders, escalations and warnings; withdraw returned requests that were not resubmitted."""
    now = datetime.fromisoformat(at) if at else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    counts = run_timers(now)
    click.echo("reminders=%(reminders)d escalations=%(escalations)d warnings=%(warnings)d withdrawn=%(withdrawn)d" % counts)


@click.command("send-mail")
@click.option("--limit", default=100, show_default=True, help="Most messages to try in one run.")
@with_appcontext
def send_mail_command(limit):
    """Send queued emails through the configured backend; retry failed ones up to 5 attempts."""
    counts = flush(limit=limit)
    click.echo("sent=%(sent)d failed=%(failed)d expired=%(expired)d" % counts)


@click.command("mail-settings")
@with_appcontext
def mail_settings_command():
    """Read-only: where each Microsoft Graph mail value comes from, and whether sending is on. Never prints the secret."""
    from ..mail import graph_config as gc
    from ..mail.backends import backend_name

    r = gc.resolve()
    labels = {"page": "saved on the Settings page", "env": "server environment file", "missing": "missing"}
    click.echo("sending: %s (mail_backend=%s)" % ("on" if backend_name() == "graph" else "off", backend_name()))
    for name, text in (("tenant", "tenant id"), ("client_id", "client id"), ("sender", "sender mailbox"),
                       ("secret", "client secret")):
        click.echo("%s: %s" % (text, labels[r[name][1]]))
    click.echo("secret file: %s (%s)" % (gc.secret_path(), r["file_state"]))
    day, left = gc.expiry()
    click.echo("secret expires: %s" % (("%s (%d days left)" % (day.isoformat(), left)) if day else "not recorded"))
    click.echo("last test: %s" % gc.test_state())


def register(app):
    app.cli.add_command(run_timers_command)
    app.cli.add_command(send_mail_command)
    app.cli.add_command(mail_settings_command)
