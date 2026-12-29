-- 0039 — the Microsoft Graph connection is set up inside eCapital, by IT
-- (ADR-0041, owner decision 29/12/2026).
--
-- ADR-0040 kept the four values and the client secret in the server's env
-- file. The owner decided that an IT person signs in and enters them on the
-- «E-mail (Microsoft 365)» page instead. Two things follow, and this file is
-- both:
--
--   A. A role for that person, `it_support`, «Πληροφορική», that reaches the
--      e-mail connection and nothing else, and a row of the matrix that is
--      theirs and the administrator's: `mailConnection`.
--   B. A place for the values: one row, with the client secret encrypted by
--      the API before it gets here (AES-256-GCM, apps/api/src/mail/
--      secret-box.ts). The database never sees the secret and has no key.
--
-- RULE (PostgreSQL): a value added to an enum inside a transaction cannot be
-- used before the transaction commits, and the runner wraps each file in one.
-- So nothing below casts to or writes into an `app_role` column; the matrix
-- table's `role` is text (0023), which is why the seeding works.
--
-- Row-level security: no existing policy is added to, dropped or widened.
-- `it_support` carries no units, so every policy that asks `can_read_unit`
-- answers no. The few tables any signed-in user reads (0013, 0015, 0020,
-- 0023, 0030) are closed to it one layer up, by the API's guard
-- (apps/api/src/permissions/it-support.guard.ts), which refuses every route
-- that is not on its short list.
--
-- `ecapital.mail_connection` has row-level security on, no policy and no
-- table grant: the application role cannot select from it at all. Everything
-- goes through the functions below, and the only one that returns the
-- ciphertext answers a session with nobody signed in, the background sender's.
--
-- NO PATIENT DATA. Idempotent: `if not exists`, `create or replace`, `on
-- conflict do nothing`.

-- ============================================================ A. the role --

alter type ecapital.app_role add value if not exists 'it_support' after 'auditor_readonly';

alter table ecapital.role_permission
  drop constraint if exists role_permission_role_known,
  add constraint role_permission_role_known check (role in (
    'admin', 'estates_head', 'project_engineer', 'technician', 'finance',
    'clinical_approver', 'technical_approver', 'executive_readonly', 'auditor_readonly',
    'it_support'));

alter table ecapital.role_permission
  drop constraint if exists role_permission_area_known,
  add constraint role_permission_area_known check (area_key in (
    'portfolio',
    'projectRecords', 'projectPhase', 'approvedBudget',
    'contractRecords', 'rfisInstructions', 'variationSubmit', 'variationDecide',
    'defects', 'paymentCertCreate', 'paymentCertEngineer', 'paymentCertFinance',
    'sapImport', 'budgetLines', 'accruals', 'forecastWarnings',
    'permitRequest', 'permitClinical', 'permitTechnical', 'permitOperate', 'permitCalendar',
    'assetRegister', 'assetCondition', 'assetDocuments', 'assetForecast', 'assetLabels',
    'workOrderRaise', 'workOrderWork', 'maintenanceAgreement', 'backlog',
    'backlogToProject', 'scorecard',
    'reports',
    'users', 'contractors', 'efinance', 'mailConnection',
    'auditTrail'));

-- 0023's guard, with two more rules. `levelBounds` in
-- packages/shared/src/role-matrix.ts says the same; the API's permissions
-- test walks every cell of both.
--
--   itSupportMailOnly     it_support is NONE everywhere but mailConnection,
--                         and never above WRITE there
--   mailConnectionOwners  mailConnection is NONE for every role but admin and
--                         it_support, because the functions below answer to
--                         those two and to nobody else
create or replace function ecapital.role_permission_guard() returns trigger
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_rank  integer := ecapital.level_rank(new.level);
  v_actor text := ecapital.current_actor_id();
begin
  if new.role in ('auditor_readonly', 'executive_readonly') and v_rank > 1 then
    raise exception 'role_permission guardrail: %: readOnlyRoles', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.role = 'it_support'
     and v_rank > (case when new.area_key = 'mailConnection' then 2 else 0 end) then
    raise exception 'role_permission guardrail: %: itSupportMailOnly', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.area_key = 'auditTrail' and v_rank > 1 then
    raise exception 'role_permission guardrail: %: auditTrailRead', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.role = 'admin' and v_rank < 1 then
    raise exception 'role_permission guardrail: %: adminReads', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.role = 'admin' and new.area_key = 'users' and v_rank < 4 then
    raise exception 'role_permission guardrail: %: adminUsers', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.role <> 'admin' and new.area_key = 'users' and v_rank > 0 then
    raise exception 'role_permission guardrail: %: usersAdminOnly', new.area_key
      using errcode = 'restrict_violation';
  end if;
  if new.role not in ('admin', 'it_support') and new.area_key = 'mailConnection' and v_rank > 0 then
    raise exception 'role_permission guardrail: %: mailConnectionOwners', new.area_key
      using errcode = 'restrict_violation';
  end if;

  -- Who and when, from the request itself rather than from the body. The
  -- seed below runs with no actor and leaves both null.
  if v_actor is not null then
    new.updated_at := now();
    new.updated_by := (select u.id from ecapital.app_user u where u.subject = v_actor);
  end if;
  return new;
end $$;

-- The new row for every role, and NONE for the new role on every other row.
insert into ecapital.role_permission (role, area_key, level) values
  ('estates_head', 'mailConnection', 'NONE'), ('project_engineer', 'mailConnection', 'NONE'),
  ('technician', 'mailConnection', 'NONE'), ('finance', 'mailConnection', 'NONE'),
  ('clinical_approver', 'mailConnection', 'NONE'), ('technical_approver', 'mailConnection', 'NONE'),
  ('executive_readonly', 'mailConnection', 'NONE'), ('auditor_readonly', 'mailConnection', 'NONE'),
  ('admin', 'mailConnection', 'MANAGE'), ('it_support', 'mailConnection', 'WRITE')
on conflict (role, area_key) do nothing;

insert into ecapital.role_permission (role, area_key, level)
select 'it_support', a.area_key, 'NONE'
  from (select distinct area_key from ecapital.role_permission) a
on conflict (role, area_key) do nothing;

-- ====================================================== B. the connection --

create table if not exists ecapital.mail_connection (
  -- One row, or none: nothing saved yet, and the env file's values count.
  id                  smallint primary key default 1,
  tenant_id           text not null,
  client_id           text not null,
  sender              text not null,
  -- http or https, no credentials. Null: a direct connection.
  proxy_url           text,
  -- The API's envelope, never the secret: v1.<iv>.<tag>.<ciphertext>.
  secret_encrypted    text,
  secret_updated_at   timestamptz,
  secret_expires      date,
  send_enabled        boolean not null default false,
  -- Counts the changes of tenant, client, sender, proxy and secret. A test
  -- that succeeded proves the revision it ran on and no later one.
  connection_revision integer not null default 1,
  verified_revision   integer,
  last_test_at        timestamptz,
  last_test_ok        boolean,
  last_test_code      text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  updated_by          uuid references ecapital.app_user (id) on delete set null,
  constraint mail_connection_single check (id = 1),
  constraint mail_connection_tenant_guid check (tenant_id ~* '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'),
  constraint mail_connection_client_guid check (client_id ~* '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'),
  constraint mail_connection_proxy_plain check (proxy_url is null or proxy_url ~ '^https?://[^/@?#[:space:]]+$'),
  -- A value that is not the API's envelope is refused, so a secret written
  -- here in the clear by mistake does not stay.
  constraint mail_connection_secret_sealed check (
    secret_encrypted is null or secret_encrypted ~ '^v1(\.[A-Za-z0-9_-]+){3}$')
);

comment on table ecapital.mail_connection is
  'ADR-0041: the Microsoft Graph connection as entered on the page. One row. Read and written only through the mail_connection_* functions.';
comment on column ecapital.mail_connection.secret_encrypted is
  'AES-256-GCM envelope made by the API with a key derived from SESSION_SECRET (ADR-0041). Never the secret; never in audit_log.';

-- -------------------------------------------------------------- audit --
-- R42, and the shape of 0021's password audit: the row says that the secret
-- was changed, when and by whom, and has neither the secret nor its
-- ciphertext in it.
create or replace function ecapital.write_mail_connection_audit() returns trigger
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_before jsonb;
  v_after  jsonb;
  v_ip     text := nullif(current_setting('app.ip', true), '');
begin
  if tg_op in ('DELETE', 'UPDATE') then
    v_before := (to_jsonb(old) - 'secret_encrypted')
      || jsonb_build_object('secret_set', old.secret_encrypted is not null);
  end if;
  if tg_op in ('INSERT', 'UPDATE') then
    v_after := (to_jsonb(new) - 'secret_encrypted')
      || jsonb_build_object('secret_set', new.secret_encrypted is not null);
  end if;
  if tg_op = 'UPDATE' then
    v_after := v_after
      || jsonb_build_object('secret_changed', new.secret_encrypted is distinct from old.secret_encrypted);
  end if;

  insert into ecapital.audit_log (actor_id, entity_type, entity_id, action, before, after, at, ip, org_unit_id)
  values (
    ecapital.current_actor_id(),
    tg_table_name,
    coalesce(v_after ->> 'id', v_before ->> 'id'),
    tg_op::ecapital.audit_action,
    v_before,
    v_after,
    now(),
    case when v_ip is null then null else v_ip::inet end,
    null);

  return null;
end $$;

drop trigger if exists mail_connection_audit on ecapital.mail_connection;
create trigger mail_connection_audit
  after insert or update or delete on ecapital.mail_connection
  for each row execute function ecapital.write_mail_connection_audit();

-- --------------------------------------------------- row-level security --

alter table ecapital.mail_connection enable row level security;
revoke all on ecapital.mail_connection from public;
revoke all on ecapital.mail_connection from ecapital_app;

-- ------------------------------------------------------------ the rule --

-- Who may change the connection: the administrator or IT, at WRITE on the
-- row, and never an account that also holds a read-only role (ADR-0010).
create or replace function ecapital.can_write_mail_connection() returns boolean
language sql stable set search_path = ecapital, pg_catalog as $$
  select ecapital.current_actor_id() is not null
     and (ecapital.has_role('admin') or ecapital.has_role('it_support'))
     and not ecapital.has_role('auditor_readonly')
     and not ecapital.has_role('executive_readonly')
     and ecapital.allowed('mailConnection', 'WRITE')
$$;

-- --------------------------------------------------------------- reads --

-- What the page shows. No column for the ciphertext, only whether there is
-- one. Nothing at all for any role but the two.
create or replace function ecapital.mail_connection_view()
returns table (
  tenant_id text, client_id text, sender text, proxy_url text,
  secret_set boolean, secret_updated_at timestamptz, secret_expires text,
  send_enabled boolean, connection_revision integer, tested_since_change boolean,
  last_test_at timestamptz, last_test_ok boolean, last_test_code text,
  updated_at timestamptz, updated_by_name text)
language sql stable security definer set search_path = ecapital, pg_catalog as $$
  select c.tenant_id, c.client_id, c.sender, c.proxy_url,
         c.secret_encrypted is not null, c.secret_updated_at, to_char(c.secret_expires, 'YYYY-MM-DD'),
         c.send_enabled, c.connection_revision, coalesce(c.verified_revision = c.connection_revision, false),
         c.last_test_at, c.last_test_ok, c.last_test_code,
         c.updated_at, u.name
    from ecapital.mail_connection c
    left join ecapital.app_user u on u.id = c.updated_by
   where ecapital.current_actor_id() is not null
     and (ecapital.has_role('admin') or ecapital.has_role('it_support'))
$$;

-- What the Graph client is built from. RULE (ADR-0041): the one function that
-- returns the ciphertext, and it answers only a session with nobody signed
-- in, which is the API's own unscoped pool. Every request runs with an actor
-- set (ADR-0010) and gets no row.
create or replace function ecapital.mail_connection_runtime()
returns table (
  tenant_id text, client_id text, sender text, proxy_url text,
  secret_encrypted text, secret_expires text, send_enabled boolean, connection_revision integer)
language sql stable security definer set search_path = ecapital, pg_catalog as $$
  select c.tenant_id, c.client_id, c.sender, c.proxy_url,
         c.secret_encrypted, to_char(c.secret_expires, 'YYYY-MM-DD'), c.send_enabled, c.connection_revision
    from ecapital.mail_connection c
   where ecapital.current_actor_id() is null
     and cardinality(ecapital.current_roles()) = 0
$$;

-- -------------------------------------------------------------- writes --

-- «Αποθήκευση». `p_secret_encrypted` null keeps the secret that is stored.
--
-- RULE (owner decision 29/12/2026): a changed tenant, application, sender or
-- proxy switches the queue off, because a wrong sender would mark every
-- waiting message failed. A new secret or a new expiry leaves it as it was:
-- renewing the secret is routine and must not stop the mail.
create or replace function ecapital.mail_connection_save(
  p_tenant_id text, p_client_id text, p_sender text, p_proxy_url text,
  p_secret_expires date, p_secret_encrypted text)
returns boolean
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_old  ecapital.mail_connection%rowtype;
  v_who  uuid;
  v_moved boolean;
begin
  if not ecapital.can_write_mail_connection() then
    return false;
  end if;
  -- Two people saving at once: the second waits, then sees the first's row.
  perform pg_advisory_xact_lock(hashtext('ecapital.mail_connection'));
  select u.id into v_who from ecapital.app_user u where u.subject = ecapital.current_actor_id();
  select * into v_old from ecapital.mail_connection where id = 1 for update;

  if not found then
    insert into ecapital.mail_connection
      (tenant_id, client_id, sender, proxy_url, secret_encrypted, secret_updated_at, secret_expires, updated_by)
    values
      (p_tenant_id, p_client_id, p_sender, p_proxy_url, p_secret_encrypted,
       case when p_secret_encrypted is null then null else now() end, p_secret_expires, v_who);
    return true;
  end if;

  v_moved := (v_old.tenant_id, v_old.client_id, v_old.sender, v_old.proxy_url)
     is distinct from (p_tenant_id, p_client_id, p_sender, p_proxy_url);
  if not v_moved and p_secret_encrypted is null and v_old.secret_expires is not distinct from p_secret_expires then
    return true;
  end if;

  update ecapital.mail_connection
     set tenant_id = p_tenant_id,
         client_id = p_client_id,
         sender = p_sender,
         proxy_url = p_proxy_url,
         secret_expires = p_secret_expires,
         secret_encrypted = coalesce(p_secret_encrypted, secret_encrypted),
         secret_updated_at = case when p_secret_encrypted is null then secret_updated_at else now() end,
         send_enabled = send_enabled and not v_moved,
         connection_revision = connection_revision
           + case when v_moved or p_secret_encrypted is not null then 1 else 0 end,
         updated_at = now(),
         updated_by = v_who
   where id = 1;
  return true;
end $$;

-- «Διαγραφή μυστικού κλειδιού». The queue goes off with it: the next secret
-- somebody enters must not start sending on its own.
create or replace function ecapital.mail_connection_clear_secret()
returns boolean
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
begin
  if not ecapital.can_write_mail_connection() then
    return false;
  end if;
  update ecapital.mail_connection
     set secret_encrypted = null,
         secret_updated_at = null,
         secret_expires = null,
         send_enabled = false,
         connection_revision = connection_revision + 1,
         updated_at = now(),
         updated_by = (select u.id from ecapital.app_user u where u.subject = ecapital.current_actor_id())
   where id = 1 and secret_encrypted is not null;
  return true;
end $$;

-- «Αποστολή της ουράς», the administrator's alone. Answers `ok`, or why not.
create or replace function ecapital.mail_connection_set_sending(p_on boolean)
returns text
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_row ecapital.mail_connection%rowtype;
begin
  if not ecapital.can_write_mail_connection()
     or not ecapital.has_role('admin')
     or not ecapital.allowed('mailConnection', 'MANAGE') then
    return 'denied';
  end if;
  select * into v_row from ecapital.mail_connection where id = 1 for update;
  if not found then
    return 'notStored';
  end if;
  if p_on and v_row.secret_encrypted is null then
    return 'notConfigured';
  end if;
  if p_on and v_row.verified_revision is distinct from v_row.connection_revision then
    return 'notTested';
  end if;
  if v_row.send_enabled is distinct from p_on then
    update ecapital.mail_connection
       set send_enabled = p_on,
           updated_at = now(),
           updated_by = (select u.id from ecapital.app_user u where u.subject = ecapital.current_actor_id())
     where id = 1;
  end if;
  return 'ok';
end $$;

-- The result of «Δοκιμή», for the revision it ran on. One that was overtaken
-- by a save says nothing about what is there now, so it is dropped.
create or replace function ecapital.mail_connection_record_test(p_revision integer, p_ok boolean, p_code text)
returns boolean
language plpgsql security definer set search_path = ecapital, pg_catalog as $$
declare
  v_touched integer;
begin
  if not ecapital.can_write_mail_connection() then
    return false;
  end if;
  update ecapital.mail_connection
     set last_test_at = now(),
         last_test_ok = p_ok,
         last_test_code = left(p_code, 200),
         verified_revision = case when p_ok then connection_revision else verified_revision end
   where id = 1 and connection_revision = p_revision;
  get diagnostics v_touched = row_count;
  return v_touched > 0;
end $$;

comment on function ecapital.mail_connection_view() is
  'The page''s read (0039, ADR-0041): no ciphertext, administrator and IT only.';
comment on function ecapital.mail_connection_runtime() is
  'The background sender''s read (0039, ADR-0041): the ciphertext, and only for a session with nobody signed in.';

-- -------------------------------------------------------------- grants --

grant execute on function ecapital.can_write_mail_connection() to ecapital_app;
grant execute on function ecapital.mail_connection_view() to ecapital_app;
grant execute on function ecapital.mail_connection_runtime() to ecapital_app;
grant execute on function ecapital.mail_connection_save(text, text, text, text, date, text) to ecapital_app;
grant execute on function ecapital.mail_connection_clear_secret() to ecapital_app;
grant execute on function ecapital.mail_connection_set_sending(boolean) to ecapital_app;
grant execute on function ecapital.mail_connection_record_test(integer, boolean, text) to ecapital_app;

-- Said again for the reason every migration before it says it (R42).
revoke insert, update, delete on ecapital.audit_log from ecapital_app;
