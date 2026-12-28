import appShell from "@/components/app-shell/AppShell.preview";
import type { PreviewEntry } from "./types";
import areaPicker from "@/components/area-picker/AreaPicker.preview";
import assetBreadcrumb from "@/components/asset-breadcrumb/AssetBreadcrumb.preview";
import calendarGrid from "@/components/calendar-grid/CalendarGrid.preview";
import cashflowChart from "@/components/cashflow-chart/CashflowChart.preview";
import closeoutChecklist from "@/components/closeout-checklist/CloseoutChecklist.preview";
import conditionChip from "@/components/condition-chip/ConditionChip.preview";
import confirmDialog from "@/components/confirm-dialog/ConfirmDialog.preview";
import correspondence from "@/components/correspondence/Correspondence.preview";
import controlsChecklist from "@/components/controls-checklist/ControlsChecklist.preview";
import costBar from "@/components/cost-bar/CostBar.preview";
import criticalityChip from "@/components/criticality-chip/CriticalityChip.preview";
import decisionPanel from "@/components/decision-panel/DecisionPanel.preview";
import emptyState from "@/components/empty-state/EmptyState.preview";
import filterBar from "@/components/filter-bar/FilterBar.preview";
import forecastChart from "@/components/forecast-chart/ForecastChart.preview";
import helpDrawer from "@/components/help-drawer/HelpDrawer.preview";
import icraBadge from "@/components/icra-badge/IcraBadge.preview";
import icraMatrixGrid from "@/components/icra-matrix-grid/IcraMatrixGrid.preview";
import inboxList from "@/components/inbox-list/InboxList.preview";
import keyboardHintBar from "@/components/keyboard-hint-bar/KeyboardHintBar.preview";
import kpiTile from "@/components/kpi-tile/KpiTile.preview";
import labelSheet from "@/components/label-sheet/LabelSheet.preview";
import offlineChip from "@/components/offline-chip/OfflineChip.preview";
import permitBanner from "@/components/permit-banner/PermitBanner.preview";
import photoStrip from "@/components/photo-strip/PhotoStrip.preview";
import ragChip from "@/components/rag-chip/RagChip.preview";
import sessionExpired from "@/components/session-expired/SessionExpiredDialog.preview";
import sideSheet from "@/components/side-sheet/SideSheet.preview";
import slaChip from "@/components/sla-chip/SlaChip.preview";
import suggestionPanel from "@/components/suggestion-panel/SuggestionPanel.preview";
import table from "@/components/table/Table.preview";
import tierChip from "@/components/tier-chip/TierChip.preview";
import timeline from "@/components/timeline/Timeline.preview";
import vendorPicker from "@/components/vendor-picker/VendorPicker.preview";
import vatFields from "@/components/vat-fields/VatFields.preview";
import warningStrip from "@/components/warning-strip/WarningStrip.preview";
import wizardShell from "@/components/wizard-shell/WizardShell.preview";
import s01Portfolio from "@/screens/s01-portfolio/Portfolio.preview";
import s02aProjectForm from "@/screens/s02a-project-form/ProjectForm.preview";
import s17aAssetForm from "@/screens/s17a-asset-form/AssetForm.preview";
import s02Projects from "@/screens/s02-projects/Projects.preview";
import s03Project from "@/screens/s03-project/ProjectOverview.preview";
import s03PhaseDialog from "@/screens/s03-project/PhaseDialog.preview";
import s04Cost from "@/screens/s04-cost/Cost.preview";
import s05Schedule from "@/screens/s05-schedule/Schedule.preview";
import s06RisksIssues from "@/screens/s06-risks-issues/RisksIssues.preview";
import s07Contract from "@/screens/s07-contract/ContractOverview.preview";
import s07fEfinanceInvoices from "@/screens/s07f-efinance-invoices/EFinanceInvoices.preview";
import s07gEfinanceRequisitions from "@/screens/s07g-efinance-requisitions/EFinanceRequisitions.preview";
import s07aContractForm from "@/screens/s07a-contract-form/ContractForm.preview";
import s07bRfis from "@/screens/s07b-rfis/Rfis.preview";
import s07cInstructions from "@/screens/s07c-instructions/Instructions.preview";
import s07dDefects from "@/screens/s07d-defects/Defects.preview";
import s07eContracts from "@/screens/s07e-contracts/Contracts.preview";
import s08Variations from "@/screens/s08-variations/Variations.preview";
import s07hDelay from "@/screens/s07h-delay/Delay.preview";
import s07iClaims from "@/screens/s07i-claims/Claims.preview";
import s09PaymentCerts from "@/screens/s09-payment-certs/PaymentCerts.preview";
import s09CertificateDetail from "@/screens/s09-payment-certs/CertificateDetail.preview";
import s09aAccruals from "@/screens/s09a-accruals/Accruals.preview";
import s10Imports from "@/screens/s10-sap-import/Imports.preview";
import s10UnmatchedQueue from "@/screens/s10-sap-import/UnmatchedQueue.preview";
import s18WorkOrders from "@/screens/s18-work-orders/WorkOrders.preview";
import s18aWorkOrder from "@/screens/s18a-work-order/WorkOrderDetail.preview";
import s18bPmPlan from "@/screens/s18b-pm-plan/PmPlan.preview";
import s18bAgreements from "@/screens/s18b-pm-plan/AgreementsDashboard.preview";
import s19WorkOrderRun from "@/screens/s19-work-order-run/WorkOrderRun.preview";
import s20Call from "@/screens/s20-call/CallForm.preview";
import s21Backlog from "@/screens/s21-backlog/Backlog.preview";
import s22Scorecard from "@/screens/s22-scorecard/Scorecard.preview";
import s23Reports, { reportPagePreviews } from "@/screens/s23-reports/Reports.preview";
import s24Contractors from "@/screens/s24-contractors/Contractors.preview";
import s24Users from "@/screens/s24-users/Users.preview";
import s24rRoles from "@/screens/s24r-roles/RolesMatrix.preview";
import s24eEfinance from "@/screens/s24e-efinance/EFinanceAdmin.preview";
import s24mMail from "@/screens/s24m-mail/MailAdmin.preview";
import s26HelpCentre from "@/screens/s26-help-centre/GuideIndexTable.preview";
import s26ScreenTierList from "@/screens/s26-help-centre/ScreenTierList.preview";

// Every component adds its `<Name>.preview.tsx` default export here.
// Keep alphabetical. The gallery at /preview reads this list.
const entries: PreviewEntry[] = [
  appShell,
  areaPicker,
  assetBreadcrumb,
  calendarGrid,
  cashflowChart,
  closeoutChecklist,
  conditionChip,
  confirmDialog,
  controlsChecklist,
  correspondence,
  costBar,
  criticalityChip,
  decisionPanel,
  emptyState,
  filterBar,
  forecastChart,
  helpDrawer,
  icraBadge,
  icraMatrixGrid,
  inboxList,
  keyboardHintBar,
  kpiTile,
  labelSheet,
  offlineChip,
  permitBanner,
  photoStrip,
  ragChip,
  sessionExpired,
  sideSheet,
  slaChip,
  suggestionPanel,
  table,
  tierChip,
  timeline,
  vatFields,
  vendorPicker,
  warningStrip,
  wizardShell,
  s01Portfolio,
  s02aProjectForm,
  s17aAssetForm,
  s02Projects,
  s03Project,
  s03PhaseDialog,
  s04Cost,
  s05Schedule,
  s06RisksIssues,
  s07Contract,
  s07aContractForm,
  s07bRfis,
  s07cInstructions,
  s07dDefects,
  s07eContracts,
  s07fEfinanceInvoices,
  s07gEfinanceRequisitions,
  s08Variations,
  s07hDelay,
  s07iClaims,
  s09PaymentCerts,
  s09CertificateDetail,
  s09aAccruals,
  s10Imports,
  s10UnmatchedQueue,
  s18WorkOrders,
  s18aWorkOrder,
  s18bAgreements,
  s18bPmPlan,
  s19WorkOrderRun,
  s20Call,
  s21Backlog,
  s22Scorecard,
  s23Reports,
  ...reportPagePreviews,
  s24Contractors,
  s24Users,
  s24rRoles,
  s24eEfinance,
  s24mMail,
  s26HelpCentre,
  s26ScreenTierList,
];

export function getPreviewEntries(): PreviewEntry[] {
  return entries;
}

export function getPreviewEntry(id: string): PreviewEntry | undefined {
  return entries.find((e) => e.id === id);
}
