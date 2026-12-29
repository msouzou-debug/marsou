"use client";

// S24 «Χρήστες» — R01, R02, R42 (ADR-0020)
//
/**
 * UserSheet — the right sheet for pre-registering an account or changing the
 * roles, units and status of one that exists.
 *
 * | Prop        | Type                   | Notes                                                                 |
 * |-------------|------------------------|-----------------------------------------------------------------------|
 * | open        | boolean                |                                                                       |
 * | user        | AdminUser?             | Omit for «Προσθήκη»; pass the row for an edit.                        |
 * | catalogue   | RoleCatalogueEntry[]   | The roles and their scope, from `GET /admin/roles`. The screen does not hardcode which roles carry units. |
 * | orgUnits    | OrgUnit[]              | Everything the caller may see, which for an administrator is all of them. |
 * | saving      | boolean                |                                                                       |
 * | apiError    | string?                | The API's own sentence for `errors.selfLockout`, `errors.lastAdmin`, `errors.auditorProtected` and `errors.unitRequired`, shown inline. |
 * | localAccounts | boolean?             | ADR-0030: the deployment signs people in with eCapital passwords, so an existing account gets the password block. |
 * | onClose     | () => void             |                                                                       |
 * | onSave      | (values) => void       | `values.approverScopes` is there only when the approver section was changed. |
 *
 * Under each role checkbox, one line from `roleDescriptions.<role>` says
 * what the role gets, and «Τι βλέπει κάθε ρόλος» opens S24r's full table
 * in a new tab.
 *
 * Four rules are visible in the markup and marked `// RULE` below: the
 * auditor checkbox is switched off with a title saying where the role does
 * come from, the unit list is switched off when every ticked role reaches all
 * units, switching an account off asks first, and the sheet has one
 * «Αποθήκευση» for everything on it, the approver section included.
 *
 * States: default only. The sheet is handed its data; loading, error and
 * empty belong to the screen around it.
 */
import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { LoaderCircle } from "lucide-react";
import {
  mayHoldApproverScopes,
  AdminUserUpdate,
  type AdminUser,
  type AppRole,
  type ApproverScopes,
  type OrgUnit,
  type RoleCatalogueEntry,
} from "@ecapital/shared";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ApproverScopesEditor } from "./ApproverScopesEditor";
import { PasswordEditor } from "./PasswordEditor";
import { carriesNoUnits, coversAllUnits, needsAUnit, type UserFormValues } from "./schema";
import { SideSheet } from "@/components/side-sheet";

export interface UserSheetProps {
  open: boolean;
  user?: AdminUser;
  catalogue: RoleCatalogueEntry[];
  orgUnits: OrgUnit[];
  saving?: boolean;
  apiError?: string;
  localAccounts?: boolean;
  onClose: () => void;
  onSave: (values: UserFormValues) => void;
}

export function UserSheet({
  open,
  user,
  catalogue,
  orgUnits,
  saving = false,
  apiError,
  localAccounts = false,
  onClose,
  onSave,
}: UserSheetProps) {
  const t = useTranslations();
  const ts = useTranslations("screens.s24users");
  const tf = useTranslations("screens.s24users.fields");

  const [name, setName] = useState(user?.name ?? "");
  const [username, setUsername] = useState(user?.username ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [roles, setRoles] = useState<AppRole[]>(user?.roles ?? []);
  const [orgUnitIds, setOrgUnitIds] = useState<string[]>(user?.orgUnitIds ?? []);
  const [active, setActive] = useState(user?.active ?? true);
  // The approver section's unsaved picture; null while it is untouched, so
  // a save that did not change it does not send it.
  const [approverScopes, setApproverScopes] = useState<ApproverScopes | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [unitError, setUnitError] = useState(false);
  const [emailError, setEmailError] = useState(false);

  if (!open) return null;

  const allUnits = coversAllUnits(catalogue, roles);
  const noUnits = carriesNoUnits(catalogue, roles);
  const unitRequired = needsAUnit(catalogue, roles);
  // RULE (owner request 29/12/2026): the address is editable, except where a
  // directory supplies it and the next sign-in would write its own back.
  const emailLocked = Boolean(user) && !localAccounts && (user?.authSource === "ldap" || user?.authSource === "oidc");

  function toggleRole(role: AppRole, checked: boolean) {
    setUnitError(false);
    setRoles((current) => (checked ? [...current, role] : current.filter((r) => r !== role)));
  }

  function values(): UserFormValues {
    return { name, username, email, roles, orgUnitIds: noUnits ? [] : orgUnitIds, active, ...(approverScopes ? { approverScopes } : {}) };
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    // A new account may leave it empty and get a derived one; an existing one
    // keeps an address. One nobody touched is not this save's business.
    const emailTouched = email.trim() !== (user?.email ?? "");
    if (emailTouched && !AdminUserUpdate.shape.email.unwrap().safeParse(email).success) {
      setEmailError(true);
      return;
    }
    if (unitRequired && orgUnitIds.length === 0) {
      setUnitError(true);
      return;
    }
    // RULE (ADR-0020): switching an account off stops somebody working, so
    // it is confirmed by name before it is sent — the one destructive thing
    // this sheet can do.
    if (user && user.active && !active) {
      setConfirming(true);
      return;
    }
    onSave(values());
  }

  return (
    <SideSheet title={user ? ts("titleEdit") : ts("titleNew")} onClose={onClose}>
      <div>
        <form noValidate onSubmit={submit} className="flex flex-col gap-s-4">
          {!user && <p className="text-fs-14 text-k-text">{ts(localAccounts ? "newHintLocal" : "newHint")}</p>}

          <div className="flex flex-col gap-s-1">
            <label htmlFor="us-username" className="text-fs-14 text-k-text">
              {tf("username")}
            </label>
            <input
              id="us-username"
              type="text"
              value={username}
              readOnly={Boolean(user)}
              onChange={(event) => setUsername(event.target.value)}
              className="num h-11 rounded-k border border-k-grey bg-k-white px-s-3 text-fs-16 text-k-ink read-only:bg-k-surface"
            />
          </div>

          <div className="flex flex-col gap-s-1">
            <label htmlFor="us-name" className="text-fs-14 text-k-text">
              {tf("name")}
            </label>
            <input
              id="us-name"
              type="text"
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="h-11 rounded-k border border-k-grey bg-k-white px-s-3 text-fs-16 text-k-ink"
            />
          </div>

          <div className="flex flex-col gap-s-1">
            <label htmlFor="us-email" className="text-fs-14 text-k-text">
              {tf("email")}
            </label>
            <input
              id="us-email"
              type="email"
              value={email}
              readOnly={emailLocked}
              aria-invalid={emailError ? "true" : undefined}
              aria-describedby="us-email-hint"
              onChange={(event) => {
                setEmailError(false);
                setEmail(event.target.value);
              }}
              className="h-11 rounded-k border border-k-grey bg-k-white px-s-3 text-fs-16 text-k-ink read-only:bg-k-surface"
            />
            <p id="us-email-hint" role={emailError ? "alert" : undefined} className={`text-fs-14 ${emailError ? "text-k-red" : "text-k-text"}`}>
              {ts(emailError ? "email.invalid" : emailLocked ? "email.directory" : "email.hint")}
            </p>
          </div>

          {user && (
            <p className="text-fs-14 text-k-text">
              {tf("source")}: {ts(`sources.${user.authSource}`)}
            </p>
          )}

          <fieldset className="flex flex-col gap-s-2">
            <legend className="mb-s-1 text-fs-14 text-k-text">{tf("roles")}</legend>
            {catalogue.map((entry) => {
              // RULE (CAPEX-01 §10, ADR-0020): the auditor "cannot be edited
              // by admin". The checkbox is shown so the role is visible where
              // somebody holds it, and it is switched off with a title saying
              // where it does come from — the server, not this screen.
              const locked = entry.role === "auditor_readonly";
              const descriptionId = `us-role-${entry.role}-description`;
              return (
                <div key={entry.role}>
                  <label
                    className="flex min-h-[44px] items-center gap-s-3 text-fs-16 text-k-ink"
                    title={locked ? ts("auditorLocked") : undefined}
                  >
                    <input
                      type="checkbox"
                      checked={roles.includes(entry.role)}
                      disabled={locked}
                      aria-describedby={descriptionId}
                      onChange={(event) => toggleRole(entry.role, event.target.checked)}
                    />
                    {t(`roles.${entry.role}`)}
                  </label>
                  {/* S24r: one line on what the role gets, so the choice is
                      made knowing it; the full table is one link away. */}
                  <p id={descriptionId} className="-mt-s-2 pl-s-6 text-fs-14 text-k-text">
                    {t(`roleDescriptions.${entry.role}`)}
                  </p>
                </div>
              );
            })}
            {/* A new tab, so a half-filled sheet is not lost on the way. */}
            <Link
              href="/admin/roles"
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[44px] items-center text-fs-14 text-k-blue underline-offset-2 hover:underline"
            >
              {ts("rolesLink")}
            </Link>
            {roles.includes("auditor_readonly") && (
              <p className="text-fs-14 text-k-text">{ts("auditorLocked")}</p>
            )}
          </fieldset>

          <div className="flex flex-col gap-s-1">
            <label htmlFor="us-units" className="text-fs-14 text-k-text">
              {tf("units")}
            </label>
            {/* RULE (ADR-0020): roles that reach every unit ignore this list,
                so it is switched off rather than left to collect a choice the
                API would throw away. The same for a role that has no units at
                all (ADR-0041). */}
            <select
              id="us-units"
              multiple
              size={6}
              disabled={allUnits || noUnits}
              value={noUnits ? [] : orgUnitIds}
              onChange={(event) => {
                setUnitError(false);
                setOrgUnitIds(Array.from(event.target.selectedOptions).map((option) => option.value));
              }}
              className="rounded-k border border-k-grey bg-k-white px-s-3 py-s-2 text-fs-16 text-k-ink disabled:bg-k-surface disabled:text-k-text"
            >
              {orgUnits.map((unit) => (
                <option key={unit.id} value={unit.id}>
                  {unit.code} — {unit.nameEl}
                </option>
              ))}
            </select>
            <p className="text-fs-14 text-k-text">
              {allUnits ? ts("unitsAllHint") : noUnits ? ts("unitsNoneHint") : ts("unitsHint")}
            </p>
            {unitError && (
              <p role="alert" className="text-fs-14 text-k-red">
                {ts("unitsHint")}
              </p>
            )}
          </div>

          {user && (
            <label className="flex min-h-[44px] items-center gap-s-3 text-fs-16 text-k-ink">
              <input
                type="checkbox"
                checked={active}
                onChange={(event) => setActive(event.target.checked)}
              />
              {tf("active")}
            </label>
          )}

          {apiError && (
            <p role="alert" className="rounded-k border border-k-red bg-k-white p-s-3 text-fs-14 text-k-red">
              {apiError}
            </p>
          )}

          {/* item 8 (M3, R22): only for an existing account whose roles may
              hold a scope — routing scopes have no meaning before the account
              exists or a role that decides a line is ticked. ADR-0039: the
              clinical approver, the technical and safety approver and the
              estates head, each offered only the scopes their role allows.
              RULE (owner decision 26/11/2026): one «Αποθήκευση» below saves
              this section with the roles, checked against the roles ticked
              here; it stays open while a saved role is being unticked, so
              its scopes can go in the same save. */}
          {user && (mayHoldApproverScopes(roles) || mayHoldApproverScopes(user.roles)) && (
            <ApproverScopesEditor
              userId={user.id}
              orgUnits={orgUnits}
              roles={roles}
              value={approverScopes}
              onChange={setApproverScopes}
            />
          )}

          {/* ADR-0030: only where the deployment signs people in with an
              eCapital password, and only for an account that exists. */}
          {user && localAccounts && <PasswordEditor userId={user.id} hasPassword={user.hasPassword} />}

          <div className="mt-s-2 flex items-center gap-s-3">
            <button
              type="submit"
              disabled={saving}
              className="flex h-11 items-center justify-center gap-s-2 rounded-k bg-k-blue px-s-5 text-fs-14 font-bold text-k-white shadow-k disabled:opacity-60"
            >
              {saving && <LoaderCircle size={20} strokeWidth={1.5} aria-hidden="true" className="animate-spin" />}
              {t("buttons.save")}
            </button>
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="h-11 rounded-k px-s-5 text-fs-14 text-k-text disabled:opacity-60"
            >
              {t("buttons.cancel")}
            </button>
          </div>
        </form>
      </div>

      <ConfirmDialog
        open={confirming}
        title={ts("deactivateTitle", { name: user?.name ?? "" })}
        consequence={ts("deactivateConsequence")}
        destructiveLabel={ts("deactivateConfirm")}
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          onSave(values());
        }}
      />
    </SideSheet>
  );
}
