import type { ComponentType } from "react";
import {
  BarChart3,
  BookOpen,
  Building2,
  Construction,
  FileSignature,
  FolderKanban,
  Inbox,
  LayoutDashboard,
  Mail,
  Receipt,
  Settings,
  Wrench,
} from "lucide-react";
import type { AppRole } from "@ecapital/shared";
import { canViewCostNav, canViewReports, isItSupportOnly } from "@/auth/roles";

type IconComponent = ComponentType<{
  size?: number | string;
  strokeWidth?: number;
  className?: string;
  "aria-hidden"?: boolean | "true" | "false";
}>;

export interface NavItem {
  /** kebab-case, also used as the React key */
  id: string;
  href: string;
  /** key into nav.* in el.json / en.json */
  labelKey:
    | "nav.portfolio"
    | "nav.projects"
    | "nav.contracts"
    | "nav.shutdowns"
    | "nav.assets"
    | "nav.maintenance"
    | "nav.cost"
    | "nav.approvals"
    | "nav.reports"
    | "nav.admin"
    | "nav.help"
    | "nav.mail";
  icon: IconComponent;
  /** true for the one item that carries a count badge (Εγκρίσεις) */
  hasBadge?: boolean;
  /** Omitted: visible to everyone. Present: shown only when it returns true for the caller's roles (M2's «Κόστος» and M6's «Αναφορές»). */
  visibleFor?: (roles: AppRole[]) => boolean;
}

// UI instructions §2: fixed order, one Lucide icon each. «Αναφορές» opens
// S23, the index of the eight M6 reports. «Συντήρηση» opens S18, the work
// order list.
export const NAV_ITEMS: NavItem[] = [
  { id: "portfolio", href: "/", labelKey: "nav.portfolio", icon: LayoutDashboard },
  { id: "projects", href: "/projects", labelKey: "nav.projects", icon: FolderKanban },
  { id: "contracts", href: "/contracts", labelKey: "nav.contracts", icon: FileSignature },
  // M3 (R19–R25): «Διακοπές και άδειες» — S11 permits list, with S15's
  // calendar as a second tab under it (`PermitTabs`).
  { id: "shutdowns", href: "/permits", labelKey: "nav.shutdowns", icon: Construction },
  { id: "assets", href: "/assets", labelKey: "nav.assets", icon: Building2 },
  { id: "maintenance", href: "/maintenance", labelKey: "nav.maintenance", icon: Wrench },
  // M2 (R14, R18): groups S10 Εισαγωγή SAP and S09a Δεδουλευμένα
  // (`CostNavTabs`). Visible only to a caller who can reach at least one of
  // the two — `canViewCostNav` (`@/auth/roles`). One of two nav entries this
  // build gates by role rather than leaving to the page's own NoPermission;
  // every other item's screen is open to everyone who has a reason to
  // browse it.
  { id: "cost", href: "/cost/imports", labelKey: "nav.cost", icon: Receipt, visibleFor: canViewCostNav },
  { id: "approvals", href: "/approvals", labelKey: "nav.approvals", icon: Inbox, hasBadge: true },
  // M6 (R39): the other gated entry. RULE (ADR-0032 §6): the reports are
  // for the head of estates, finance, executive, auditor and admin; the API
  // refuses anyone else, so nobody else is shown the item.
  { id: "reports", href: "/reports", labelKey: "nav.reports", icon: BarChart3, visibleFor: canViewReports },
  // RULE (ADR-0020): «Διαχείριση» lands on Χρήστες, which is the first tab
  // and the reason most people open the area at all. Ανάδοχοι is the second
  // tab and keeps its own route.
  { id: "admin", href: "/admin/users", labelKey: "nav.admin", icon: Settings },
  // S26 (R50): the help centre with the sixteen downloadable guides. Owner
  // ask, 05/10/2026: people could not find the manuals, because the only
  // way in was the drawer's empty-state link. Last, after Διαχείριση.
  { id: "help", href: "/help", labelKey: "nav.help", icon: BookOpen },
];

/**
 * RULE (ADR-0041, owner decision 29/12/2026): an account that is IT and
 * nothing else is offered its one page and the guides. Its own item, because
 * «Διαχείριση» opens the users, which it may not see.
 */
const IT_SUPPORT_ITEMS: NavItem[] = [
  { id: "mail", href: "/admin/mail", labelKey: "nav.mail", icon: Mail },
  ...NAV_ITEMS.filter((item) => item.id === "help"),
];

/** The items a caller is offered, in the rail's order. */
export function navItemsFor(roles: AppRole[]): NavItem[] {
  if (isItSupportOnly(roles)) return IT_SUPPORT_ITEMS;
  return NAV_ITEMS.filter((item) => !item.visibleFor || item.visibleFor(roles));
}

// Phone bottom tab bar: 4 slots total. Three come from the rail, in this
// fixed order; the 4th slot is always "more" (UI instructions §2). IT has
// two items in all, so both are tabs and the sheet holds only the language.
export const PHONE_TAB_IDS = ["portfolio", "approvals", "maintenance"] as const;

export function phoneTabItemsFor(roles: AppRole[]): NavItem[] {
  if (isItSupportOnly(roles)) return IT_SUPPORT_ITEMS;
  return navItemsFor(roles).filter((item) => (PHONE_TAB_IDS as readonly string[]).includes(item.id));
}

export function moreSheetItemsFor(roles: AppRole[]): NavItem[] {
  const tabs = new Set(phoneTabItemsFor(roles).map((item) => item.id));
  return navItemsFor(roles).filter((item) => !tabs.has(item.id));
}
