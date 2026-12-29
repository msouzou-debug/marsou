-- 0038 — ADR-0040, owner decision of 29/12/2026: an alert older than seven
-- days is not sent.
--
-- `email_outbox` has been filling since go-live with nothing sending it. The
-- day MSGRAPH_SEND_ENABLED is switched on, weeks-old overrun alerts would
-- otherwise go out as if they were news. The sender now passes over anything
-- that has waited more than seven days: the row stays, marked `skipped_at`,
-- and the settings page counts and lists it.
--
-- The same rule holds afterwards: a message that could not leave for seven
-- days (Microsoft unreachable, an expired secret) is skipped rather than
-- delivered late.
--
--   skipped_at    set by the sender when it passed the row over for its age.
--   requeued_at   set by «Επανάληψη». The seven days count from it when it is
--                 there, so an administrator who asks for an old message to go
--                 gets it sent and not skipped again.
--
-- No policy or table grant changes. One new SECURITY DEFINER function, and
-- two of 0037's replaced with the same signatures.
--
-- NO PATIENT DATA. Idempotent: `if not exists`, `create or replace`.

alter table ecapital.email_outbox
  add column if not exists skipped_at  timestamptz,
  add column if not exists requeued_at timestamptz;

comment on column ecapital.email_outbox.skipped_at is
  'When the sender passed this message over because it had waited too long (0038). Null for one sent, refused or waiting.';
comment on column ecapital.email_outbox.requeued_at is
  'When an administrator last pressed «Επανάληψη» (0038). The age limit counts from here when set.';

-- Only rows that are due: one leased by a pass in progress is left to it.
create or replace function ecapital.email_skip_stale(p_max_age_days integer, p_ids uuid[] default null)
returns integer
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_touched integer;
begin
  update ecapital.email_outbox e
     set skipped_at = now()
   where e.sent_at is null
     and e.failed_at is null
     and e.skipped_at is null
     and e.next_attempt_at <= now()
     and greatest(e.created_at, coalesce(e.requeued_at, e.created_at))
           < now() - make_interval(days => greatest(p_max_age_days, 1))
     and (p_ids is null or e.id = any (p_ids));
  get diagnostics v_touched = row_count;
  return v_touched;
end $$;

create or replace function ecapital.email_claim_due(p_limit integer default 10, p_ids uuid[] default null)
returns setof ecapital.email_outbox
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  return query
  with due as (
    select e.id from ecapital.email_outbox e
     where e.sent_at is null
       and e.failed_at is null
       and e.skipped_at is null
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
         skipped_at = null,
         requeued_at = now(),
         next_attempt_at = now()
   where id = p_id and sent_at is null;
  get diagnostics v_touched = row_count;
  return v_touched > 0;
end $$;

comment on function ecapital.email_skip_stale(integer, uuid[]) is
  'The Graph sender passes over messages that have waited longer than the given days (0038, ADR-0040). They stay in the table, marked.';

grant execute on function ecapital.email_skip_stale(integer, uuid[]) to ecapital_app;
