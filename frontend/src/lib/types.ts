// Shapes returned by the CyberGuard API (/api/v1). Kept in sync with backend/app/api/serializers.py.

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type FindingStatus = "pass" | "fail" | "info" | "not_assessed";
export type Category = "web" | "tls" | "email" | "dns";
export type ScanStatus = "queued" | "running" | "completed" | "failed";
export type Spoofing = "protected" | "partial" | "vulnerable";
export type SeverityCounts = Partial<Record<Severity, number>>;

export interface Plan {
  code: string;
  name: string;
  description: string;
  currency: string;
  price_monthly: string;
  price_yearly: string;
  max_domains: number;
  manual_scans_per_month: number;
  monitoring_enabled: boolean;
  min_monitoring_interval_hours: number;
  email_notifications: boolean;
  report_level: "basic" | "detailed";
  history_comparison: boolean;
  history_retention_days: number;
  priority_support: boolean;
  features: string[];
  is_active?: boolean;
}

export interface Usage {
  domains_used: number;
  domains_limit: number;
  manual_scans_used: number;
  manual_scans_limit: number;
  period_start: string;
}

export interface Me {
  user: {
    id: string;
    email: string;
    full_name: string;
    language: "en" | "az";
    email_notifications: boolean;
    is_platform_admin: boolean;
    created_at: string | null;
  };
  organization: {
    id: string;
    name: string;
    role: "owner" | "admin" | "member";
    plan_code: string;
    subscription_status: string;
    billing_cycle: string;
    current_period_end: string | null;
    notify_new_critical: boolean;
    notify_score_drop: boolean;
    notify_cert_expiry: boolean;
    notify_scan_completed: boolean;
    score_drop_threshold: number;
  };
  plan: Plan;
  usage: Usage;
  smtp_configured: boolean;
}

export interface ScanBrief {
  id: string;
  domain_id: string;
  hostname: string;
  status: ScanStatus;
  trigger: "manual" | "scheduled" | string;
  profile: "baseline" | "extended";
  score: number | null;
  grade: string | null;
  severity_counts: SeverityCounts;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  score_delta: number | null;
  spoofing_protection: Spoofing | null;
}

export interface Verification {
  dns: { type: string; names: string[]; value: string };
  http: { url: string; content: string };
}

export interface Domain {
  id: string;
  hostname: string;
  label: string;
  verified: boolean;
  verified_at: string | null;
  verification_method: string | null;
  monitoring_enabled: boolean;
  monitoring_interval_hours: number;
  next_scan_at: string | null;
  last_scan_at: string | null;
  last_score: number | null;
  dkim_selectors: string[];
  created_at: string | null;
  latest_scan: ScanBrief | null;
  verification?: Verification;
}

export interface Finding {
  id: string;
  key: string;
  check: string;
  check_name: string;
  category: Category;
  category_label: string;
  status: FindingStatus;
  status_label: string;
  severity: Severity;
  severity_label: string;
  deduction: number;
  title: string;
  description: string;
  impact: string | null;
  recommendation: string | null;
  evidence?: Record<string, unknown>;
  params?: Record<string, unknown>;
}

export interface Deduction {
  key: string;
  severity: Severity;
  points: number;
  category: Category;
  title: string;
  severity_label: string;
  category_label: string;
}

export interface CategoryScore {
  deduction: number;
  failed: number;
  passed: number;
  informational: number;
  not_assessed: number;
  score: number;
  assessed: boolean;
  label: string;
}

export interface ScoreBreakdown {
  method: string;
  weights: Record<Severity, number>;
  grade_bands: { min: number; grade: string }[];
  deductions: Deduction[];
  categories: Record<string, CategoryScore>;
  coverage: { assessed: number; total: number };
}

export interface IssueRef {
  key: string;
  severity: Severity;
  title: string;
  severity_label: string;
}

export interface Comparison {
  previous_score: number | null;
  score_delta: number | null;
  new_issues: IssueRef[];
  resolved_issues: IssueRef[];
  changed_checks?: string[];
  unchanged_issue_count?: number;
}

export interface ScanSummary {
  hostname?: string;
  profile?: string;
  dns?: { a?: string[]; aaaa?: string[]; nameservers?: string[]; caa?: string[]; dnssec?: boolean; error?: string };
  email?: {
    mx?: { preference: number; host: string }[];
    spf?: { record: string; dns_lookups?: number };
    dmarc?: { record: string; source: string; tags: Record<string, string> };
    dkim?: { selectors_checked: number; found: { selector: string; key_type: string; bits: number | null }[] };
    spoofing_protection?: Spoofing;
    has_mx?: boolean;
  };
  web?: {
    https?: { status: number; final_url: string; chain: { url: string; status: number }[]; cert_warning: boolean };
    headers?: Record<string, string>;
    error?: string;
  };
  tls?: {
    highest_protocol?: string | null;
    certificate?: {
      subject: string | null;
      issuer: string | null;
      not_before: string;
      not_after: string;
      days_left: number;
      san_count: number;
      key_type: string;
      key_bits: number | null;
      signature_hash: string | null;
      trusted: boolean;
    };
    protocols?: { supported: string[]; unknown: string[] };
    error?: string;
  };
}

export interface Scan extends ScanBrief {
  summary: ScanSummary;
  score_breakdown: ScoreBreakdown;
  comparison: Comparison | null;
  comparison_locked: boolean;
  previous_scan_id: string | null;
  findings: Finding[];
  domain: { id: string; hostname: string; verified: boolean } | null;
}

export interface FindingDetail {
  scan: ScanBrief;
  finding: Finding;
  related: Finding[];
  history: { key: string; status: FindingStatus; status_label: string; severity: Severity; title: string; scan_id: string; date: string }[];
}

export interface RecommendedAction {
  domain_id: string;
  hostname: string;
  scan_id: string;
  key: string;
  severity: Severity;
  severity_label: string;
  deduction: number;
  title: string;
  recommendation: string | null;
  category: Category;
}

export interface Dashboard {
  overall_score: number | null;
  domains_total: number;
  domains_verified: number;
  domains_monitored: number;
  open_issues: Record<Severity, number>;
  domains: Domain[];
  recent_scans: ScanBrief[];
  score_history: { domain_id: string; hostname: string; score: number; date: string }[];
  recommended_actions: RecommendedAction[];
  monitoring: {
    domain_id: string;
    hostname: string;
    enabled: boolean;
    verified: boolean;
    interval_hours: number;
    next_scan_at: string | null;
    last_scan_at: string | null;
  }[];
  plan: { code: string; name: string; monitoring_enabled: boolean };
}

export interface DomainHistory {
  domain_id: string;
  points: { scan_id: string; date: string; score: number; categories: Record<string, number>; severity_counts: SeverityCounts }[];
}

export interface CompareResult {
  older: ScanBrief;
  newer: ScanBrief;
  summary: Comparison;
  checks: {
    check: string;
    check_name: string;
    category: Category;
    before: { status: FindingStatus; severity: Severity; title: string; status_label: string } | null;
    after: { status: FindingStatus; severity: Severity; title: string; status_label: string } | null;
    changed: boolean;
  }[];
}

export interface Notification {
  id: string;
  kind: string;
  title: string;
  domain_id: string | null;
  scan_id: string | null;
  email_status: string;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface BillingRequest {
  id: string;
  plan_code: string;
  billing_cycle: "monthly" | "yearly";
  amount: string;
  currency: string;
  provider: string;
  status: "pending" | "approved" | "rejected" | "canceled";
  invoice_number: string | null;
  company_name: string;
  tax_id: string;
  created_at: string;
  decided_at: string | null;
  organization?: string;
  org_id?: string;
  admin_note?: string;
}

export interface BillingOverview {
  current_plan: Plan;
  subscribed_plan_code: string;
  subscription_status: string;
  billing_cycle: string;
  current_period_end: string | null;
  usage: Usage;
  plans: Plan[];
  requests: BillingRequest[];
  provider: { code: string; name: string; self_service_checkout: boolean };
}

export interface CheckoutResult {
  kind: "redirect" | "manual" | string;
  billing_request_id: string | null;
  redirect_url: string | null;
  message: string | null;
}

export interface PublicEmailCheckResult {
  domain: string;
  spoofing_protection: Spoofing;
  spoofing_label: string;
  spf: string | null;
  dmarc: string | null;
  findings: {
    key: string;
    check_name: string;
    status: FindingStatus;
    severity: Severity;
    severity_label: string;
    title: string;
    description: string;
    impact: string | null;
    recommendation: string | null;
  }[];
}

export interface AdminStats {
  users: number;
  organizations: number;
  domains: number;
  verified_domains: number;
  monitored_domains: number;
  scans_period: number;
  failed_scans_period: number;
  active_organizations_period: number;
  plan_distribution: Record<string, number>;
  estimated_mrr: number;
  currency: string;
  pending_billing_requests: number;
  open_tickets: number;
  events: Record<string, number>;
  signups_daily: { date: string; count: number }[];
  scans_daily: { date: string; count: number }[];
  period_days: number;
}

export interface AdminOrg {
  id: string;
  name: string;
  plan_code: string;
  subscription_status: string;
  billing_cycle: string;
  current_period_end: string | null;
  created_at: string;
  owner_email: string | null;
  owner_id: string | null;
  owner_disabled: boolean | null;
  domains: number;
  scans: number;
}

export interface Ticket {
  id: string;
  name: string;
  email: string;
  company: string;
  subject: string;
  message: string;
  priority: "high" | "normal";
  status: "open" | "in_progress" | "closed";
  org_id: string | null;
  created_at: string;
}

export interface AuditEntry {
  id: string;
  action: string;
  actor_email: string | null;
  org_id: string | null;
  target_type: string | null;
  target_id: string | null;
  ip: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface EmailLogEntry {
  id: string;
  recipient: string;
  subject: string;
  template: string;
  status: string;
  error: string | null;
  created_at: string;
}
