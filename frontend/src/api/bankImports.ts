import { ApiError } from "@/api/client";
import type { TransactionType } from "@/types";

const API_BASE = "/api";

export interface BankImportParseMeta {
  period_from: string | null;
  period_to: string | null;
  card_last4: string | null;
  account_number: string | null;
  file_hash: string;
  operation_count: number;
}

export interface BankImportRow {
  index: number;
  operation_date: string;
  processing_date: string | null;
  auth_code: string | null;
  bank_category: string;
  description: string;
  amount: string;
  is_credit: boolean;
  balance: string | null;
  fingerprint: string;
  suggested_type: TransactionType;
  suggested_account_id: number;
  suggested_transfer_account_id: number | null;
  suggested_category_id: number | null;
  category_source: string;
  confidence: string;
  skip_reason: string | null;
  matched_receipt_id: number | null;
  needs_review: boolean;
  default_skip: boolean;
  matched_recurring_id: number | null;
  suggest_skip_recurring: boolean;
}

export interface BankImportParseResult {
  meta: BankImportParseMeta;
  rows: BankImportRow[];
}

export interface BankImportCommitItem {
  index: number;
  skip: boolean;
  type: TransactionType;
  account_id: number;
  transfer_account_id: number | null;
  category_id: number | null;
  description: string;
  amount: string;
  date: string;
  fingerprint: string;
  auth_code: string | null;
  bank_category: string | null;
  is_credit: boolean;
  mark_recurring_done?: boolean;
  matched_recurring_id?: number | null;
}

export interface BankImportCommitPayload {
  account_id: number;
  counterpart_account_id: number | null;
  file_hash: string;
  file_name: string | null;
  period_from: string | null;
  period_to: string | null;
  items: BankImportCommitItem[];
}

export interface BankImportCommitResult {
  created: number;
  skipped: number;
  bank_import_id: number;
}

export async function parseBankStatement(params: {
  file: File;
  accountId: number;
  counterpartAccountId: number | null;
}): Promise<BankImportParseResult> {
  const body = new FormData();
  body.append("file", params.file);
  body.append("account_id", String(params.accountId));
  if (params.counterpartAccountId != null) {
    body.append("counterpart_account_id", String(params.counterpartAccountId));
  }

  const response = await fetch(`${API_BASE}/bank-imports/parse`, {
    method: "POST",
    body,
  });
  if (!response.ok) {
    const text = await response.text();
    let message = text || response.statusText;
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string") message = parsed.detail;
    } catch {
      // keep raw text
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as BankImportParseResult;
}

export async function commitBankStatement(
  payload: BankImportCommitPayload,
): Promise<BankImportCommitResult> {
  const response = await fetch(`${API_BASE}/bank-imports/commit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const text = await response.text();
    let message = text || response.statusText;
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string") message = parsed.detail;
    } catch {
      // keep raw text
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as BankImportCommitResult;
}
