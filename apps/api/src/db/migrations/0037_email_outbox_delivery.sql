-- 0037 — owner decision of 28/12/2026: the e-mails eCapital has been
-- queueing since 0011 are sent, through Microsoft Graph (ADR-0040).
--
-- `email_outbox` has held every system e-mail since M2 — the R31 cost
-- warnings, the permit overruns, eArchive's refusals — with `sent_at` and an
-- `error` column that nothing has ever written, because there was nothing to
-- send with. The sender is in apps/api/src/mail/. What it needs from the
-- table is what the eArchive queue already has (0014): how many times a row
-- was tried, when it may be tried next, why the last try failed, and whether
-- it failed for good.
--
--   attempts         how many times the sender asked Graph. History, not
--                    state: a requeue leaves it as it is.
--   next_attempt_at  not before this. A claim pushes it fifteen minutes out
--                    as a lease, so a process that dies mid-send does not
--                    strand its rows; a failure sets it to the backoff (1,
--                    5, 15, 60 minutes, then hourly) or to a 429's
--                    Retry-After.
--   last_error_code  Graph's own code (ErrorInvalidRecipients, …) or the
--                    sender's (TIMEOUT, NETWORK, TOKEN_invalid_client, …).
--   failed_at        set when Graph refused the message with a 4xx that
--                    sending again will not change. Such a row is not tried
--                    again until an administrator presses «Επανάληψη».
--
-- `error` (0011) keeps its name and becomes what it was always meant to be:
-- the last error's sentence, redacted by the sender before it is written —
-- no client secret and no access token can reach it.
--
-- The writes go through SECURITY DEFINER functions, as the eArchive queue's
-- do (0014): the sender runs on a timer, with no caller and no policy to run
-- under, and the queue is the service's and not any unit's. The requeue,
-- which an administrator asks for, checks the role inside the function as
-- well as in the API.
--
-- Row-level security: no policy is added, dropped or widened. The read stays
-- `email_outbox_read` (0011), the administrator's and the auditor's; there is
-- still no write policy at all. No grant changes beyond the usual re-grant of
-- execute on the new functions.
--
-- NO PATIENT DATA. Self-contained and idempotent.

alter table ecapital.email_outbox
  add column if not exists attempts        integer     not null default 0,
  add column if not exists next_attempt_at timestamptz not null default now(),
  add column if not exists last_error_code text,
  add column if not exists failed_at       timestamptz;

comment on column ecapital.email_outbox.error is
  'The last send error, redacted (0037). No secret and no access token is ever written here.';

-- What the sender asks for every minute: not sent, not refused, due.
create index if not exists email_outbox_due_idx
  on ecapital.email_outbox (next_attempt_at)
  where sent_at is null and failed_at is null;

-- The settings page's «latest failures».
create index if not exists email_outbox_failed_idx
  on ecapital.email_outbox (failed_at desc)
  where failed_at is not null;

-- ----------------------------------------------------------- the sender --

-- A claim is a lease, exactly as dms_claim_due's is. `p_ids` narrows the
-- claim to the rows named — the tests use it so a pass never sends somebody
-- else's queued e-mail, and a repair from psql can send one row on its own.
create or replace function ecapital.email_claim_due(p_limit integer default 10, p_ids uuid[] default null)
returns setof ecapital.email_outbox
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  -- An UPDATE returns its rows in whatever order it met them, so the order
  -- the sender works in (oldest first) is said again on the way out.
  return query
  with due as (
    select e.id from ecapital.email_outbox e
     where e.sent_at is null
       and e.failed_at is null
       and e.next_attempt_at <= now()
       and (p_ids is null or e.id = any (p_ids))
     order by e.next_attempt_at, e.created_at
     limit greatest(p_limit, 1)
     for update skip locked),
  claimed as (
    update ecapital.email_outbox o
       set next_attempt_at = now() + interval '15 minutes'
      from due
     where o.id = due.id
    returning o.*)
  select * from claimed order by claimed.created_at, claimed.id;
end $$;

create or replace function ecapital.email_mark_sent(p_id uuid)
returns void
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  update ecapital.email_outbox
     set sent_at = now(),
         attempts = attempts + 1,
         last_error_code = null,
         error = null
   where id = p_id and sent_at is null;
end $$;

-- Graph said no and will say no again (a 4xx other than 401, 408 and 429).
create or replace function ecapital.email_mark_failed(p_id uuid, p_code text, p_message text)
returns void
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  update ecapital.email_outbox
     set failed_at = now(),
         attempts = attempts + 1,
         last_error_code = left(coalesce(p_code, ''), 200),
         error = left(coalesce(p_message, ''), 2000)
   where id = p_id and sent_at is null;
end $$;

-- Graph was not there, or asked us to wait. Never dropped.
create or replace function ecapital.email_mark_retry(
  p_id uuid, p_code text, p_message text, p_next_attempt_at timestamptz)
returns void
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  update ecapital.email_outbox
     set attempts = attempts + 1,
         last_error_code = left(coalesce(p_code, ''), 200),
         error = left(coalesce(p_message, ''), 2000),
         next_attempt_at = p_next_attempt_at
   where id = p_id and sent_at is null;
end $$;

-- A row claimed in a pass that stopped before reaching it (a 429 on the one
-- before): back to waiting, with no attempt counted, because none was made.
create or replace function ecapital.email_release(p_id uuid, p_next_attempt_at timestamptz)
returns void
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  update ecapital.email_outbox
     set next_attempt_at = p_next_attempt_at
   where id = p_id and sent_at is null;
end $$;

-- «Επανάληψη». An administrator has read the error and says try again: the
-- row goes to the front of the queue with its attempt count intact. A sent
-- row is left alone — sending it again would be a second e-mail.
create or replace function ecapital.email_outbox_requeue(p_id uuid)
returns boolean
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_touched integer;
begin
  if not ecapital.has_role('admin') then
    return false;
  end if;
  update ecapital.email_outbox
     set failed_at = null,
         next_attempt_at = now()
   where id = p_id and sent_at is null;
  get diagnostics v_touched = row_count;
  return v_touched > 0;
end $$;

comment on function ecapital.email_claim_due(integer, uuid[]) is
  'The Graph sender''s claim (0037, ADR-0040): due, unsent, unrefused rows, leased for fifteen minutes.';
comment on function ecapital.email_outbox_requeue(uuid) is
  'An administrator''s «Επανάληψη» (0037): an unsent row back to the front of the queue. Administrators only.';

-- -------------------------------------------------------------- grants --

grant execute on function ecapital.email_claim_due(integer, uuid[]) to ecapital_app;
grant execute on function ecapital.email_mark_sent(uuid) to ecapital_app;
grant execute on function ecapital.email_mark_failed(uuid, text, text) to ecapital_app;
grant execute on function ecapital.email_mark_retry(uuid, text, text, timestamptz) to ecapital_app;
grant execute on function ecapital.email_release(uuid, timestamptz) to ecapital_app;
grant execute on function ecapital.email_outbox_requeue(uuid) to ecapital_app;
