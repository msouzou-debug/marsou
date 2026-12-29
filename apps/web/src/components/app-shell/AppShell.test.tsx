import { describe, expect, it, vi } from "vitest";
import type { OrgUnit } from "@ecapital/shared";
import { renderWithIntl } from "@/test/render";
import { orgUnits } from "@/mocks/org-units";
import { BottomTabBar } from "./BottomTabBar";
import { NAV_ITEMS, moreSheetItemsFor } from "./nav-items";
import { NavRail } from "./NavRail";
import { UnitSwitcher } from "./UnitSwitcher";

// NavRail and UnitSwitcher are the two client islands that hold the rules
// this file exists to guard. AppShell itself is an async server component
// (it awaits getTranslations) and composes an async TopBar underneath it —
// React's client renderer, which is what @testing-library/react drives here,
// cannot render async function components directly, only Next's real RSC
// pipeline can. That full composition is exercised by Playwright instead;
// here we test the islands that carry the business rules directly.
const push = vi.fn();
vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ refresh: vi.fn(), push }),
}));

// The switcher now renders whatever `GET /org-units` gave the server; there is
// no fallback list any more (see AppShell's header comment). These fixtures
// stand in for that response.
const visible: OrgUnit[] = orgUnits;

describe("UnitSwitcher", () => {
  // RULE: the org unit switcher is labelled «Μονάδα», never «Νοσοκομείο»
  // (UI instructions §2; CAPEX-02 §7) — hospital names are values only.
  it("is labelled «Μονάδα» in Greek, never «Νοσοκομείο»", () => {
    renderWithIntl(<UnitSwitcher orgUnits={visible} />, { locale: "el" });
    const select = document.querySelector("select");
    expect(select).toBeTruthy();
    const label = select?.getAttribute("aria-label");
    expect(label).toBe("Μονάδα");
    expect(label).not.toContain("Νοσοκομείο");
  });

  // RULE (R01, ADR-0010): the options are exactly what the API returned for
  // this caller. A caller with one unit gets one option — not twelve with
  // eleven of them disabled, and not a seeded fallback.
  it("lists only the units it was given", () => {
    const own = visible.slice(0, 1);
    renderWithIntl(<UnitSwitcher orgUnits={own} />, { locale: "el" });
    const options = document.querySelectorAll("option");
    expect(options).toHaveLength(1);
    expect(options[0]?.textContent).toBe(own[0]!.nameEl);
  });

  it("disables itself when the caller has no visible units", () => {
    renderWithIntl(<UnitSwitcher orgUnits={[]} />, { locale: "el" });
    expect(document.querySelector("select")?.disabled).toBe(true);
  });

  // RULE: Central Administration sees every unit (R01, ADR-0010). Owner
  // decisions of 19/09/2026 made that twelve with HQ and then eleven again
  // with the Ambulance Service out of ΟΚΥπΥ (ADR-0024), and 20/09/2026 made
  // it twelve again with Community Nursing given its own unit (ADR-0024's
  // addendum).
  it("lists all twelve units for a Central Administration caller, after the whole-ΟΚΥπΥ option", () => {
    renderWithIntl(<UnitSwitcher orgUnits={visible} />, { locale: "el" });
    const options = document.querySelectorAll("option");
    expect(options).toHaveLength(13);
    const names = Array.from(options).map((o) => o.textContent);
    expect(names[0]).toBe("ΟΚΥπΥ — όλες οι μονάδες");
    expect(document.querySelector("select")?.value).toBe("all");
    expect(names).toContain("Κεντρικά Γραφεία");
    expect(names).toContain("Κοινοτική Νοσηλευτική");
    expect(names).not.toContain("Υπηρεσία Ασθενοφόρων");
  });
});

describe("NavRail", () => {
  // M2 added «Κόστος» as the tenth nav group, gated by role rather than
  // always shown; M6 gated «Αναφορές» the same way — see the tests below.
  it("defines all eleven nav groups, two of them role-gated", () => {
    expect(NAV_ITEMS).toHaveLength(11);
    expect(NAV_ITEMS.filter((item) => item.visibleFor).map((item) => item.id)).toEqual(["cost", "reports"]);
  });

  it("hides the role-gated «Κόστος» and «Αναφορές» items for a caller with no role that reaches them", () => {
    renderWithIntl(<NavRail />, { locale: "el" });
    const nav = document.querySelector("nav");
    expect(nav).toBeTruthy();
    expect(nav?.querySelectorAll("a")).toHaveLength(9);
    expect(document.body.textContent).not.toContain("Κόστος");
    expect(document.body.textContent).not.toContain("Αναφορές");
  });

  // RULE (`canViewCostNav`, `@/auth/roles`): visible to a caller who can
  // reach either S10 (Εισαγωγή SAP) or S09a (Δεδουλευμένα). RULE
  // (`canViewReports`, ADR-0032 §6): finance reads the reports too.
  it("shows «Κόστος» and «Αναφορές» for a finance caller", () => {
    renderWithIntl(<NavRail roles={["finance"]} />, { locale: "el" });
    const nav = document.querySelector("nav");
    expect(nav?.querySelectorAll("a")).toHaveLength(11);
    expect(document.body.textContent).toContain("Κόστος");
    expect(document.body.textContent).toContain("Αναφορές");
  });

  it("hides «Αναφορές» from a project engineer", () => {
    renderWithIntl(<NavRail roles={["project_engineer"]} />, { locale: "el" });
    expect(document.body.textContent).not.toContain("Αναφορές");
  });

  // ADR-0041: one page, the guides, and nothing that would come back 403.
  it("offers an IT account its page and the guides only, on the rail and on the phone", () => {
    const { unmount } = renderWithIntl(<NavRail roles={["it_support"]} />, { locale: "el" });
    const hrefs = () => Array.from(document.querySelectorAll("nav a")).map((a) => a.getAttribute("href"));
    expect(hrefs()).toEqual(["/admin/mail", "/help"]);
    unmount();
    renderWithIntl(<BottomTabBar roles={["it_support"]} />, { locale: "el" });
    expect(hrefs()).toEqual(["/admin/mail", "/help"]);
    expect(moreSheetItemsFor(["it_support"])).toEqual([]);
  });

  it("offers an IT account that also holds another role that role's menu", () => {
    renderWithIntl(<NavRail roles={["it_support", "project_engineer"]} />, { locale: "el" });
    expect(document.body.textContent).toContain("Έργα");
    expect(document.querySelector('a[href="/admin/mail"]')).toBeNull();
  });

  it("shows the approvals count as a badge", () => {
    renderWithIntl(<NavRail approvalsCount={7} />, { locale: "el" });
    // The visible pill next to the icon:
    expect(document.body.textContent).toContain("7");
    // The screen-reader text that survives icon-only (tablet) mode:
    expect(document.body.textContent).toContain("7 εγκρίσεις σε αναμονή");
  });

  it("hides the badge when there are no approvals waiting", () => {
    renderWithIntl(<NavRail approvalsCount={0} />, { locale: "el" });
    expect(document.body.textContent).not.toContain("εγκρίσεις σε αναμονή");
  });
});
