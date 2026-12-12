export interface User {
  id: number;
  email: string;
  name: string;
}

export interface ClaimSummary {
  id: number;
  account_id: string;
  hospital_name: string | null;
  claim_number: string;
  patient_ref: string | null;
  payer: string | null;
  status: string;
  denial_reason: string | null;
  denial_received_date: string | null;
  appeal_deadline: string | null;
  days_until_deadline: number | null;
  next_follow_up: string | null;
  expected_amount: number | null;
  paid_amount: number;
  outstanding_amount: number | null;
  is_paid: boolean;
  is_partially_paid: boolean;
  version_count: number;
}

export interface Activity {
  id: number;
  activity_date: string | null;
  type: string;
  author: string | null;
  note: string;
  is_superseded: boolean;
  corrected_from_id: number | null;
  created_at: string;
}

export interface Payment {
  id: number;
  reference: string;
  payment_date: string | null;
  amount: number;
  linked: boolean;
}

export interface StatusChange {
  id: number;
  from_status: string | null;
  to_status: string;
  reason: string | null;
  changed_by: string | null;
  changed_at: string;
}

export interface ClaimVersion {
  id: number;
  status: string | null;
  expected_amount: number | null;
  denial_received_date: string | null;
  source_created_at: string | null;
  created_at: string;
}

export interface ClaimDetail extends ClaimSummary {
  date_of_service: string | null;
  billed_amount: number | null;
  denial_date: string | null;
  activities: Activity[];
  payments: Payment[];
  status_changes: StatusChange[];
  versions: ClaimVersion[];
}

export interface DashboardBucket {
  label: string;
  recovered: number;
  outstanding: number;
  claim_count: number;
}

export interface Dashboard {
  recovered_this_month: number;
  recovered_total: number;
  outstanding_total: number;
  open_claims: number;
  paid_claims: number;
  overdue_claims: number;
  by_month: DashboardBucket[];
  by_hospital: DashboardBucket[];
  by_payer: DashboardBucket[];
}

export interface AiText {
  text: string;
  source: "llm" | "fallback";
  model: string | null;
}

export interface ImportBatch {
  id: number;
  label: string;
  imported_at: string;
  summary: {
    accounts?: Record<string, number>;
    claims?: Record<string, number>;
    payments?: Record<string, number>;
    activities?: Record<string, number>;
    anomalies?: string[];
  };
}

export interface Account {
  account_id: string;
  hospital_name: string;
  city: string | null;
  state: string | null;
}
