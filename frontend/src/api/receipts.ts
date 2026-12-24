import { api } from "@/api/client";
import type {
  ReceiptCommitInput,
  ReceiptCommitResult,
  ReceiptFetchInput,
  ReceiptFetchResult,
  ReceiptStatus,
} from "@/types";

export function fetchReceiptStatus() {
  return api.get<ReceiptStatus>("/receipts/status");
}

export function fetchReceipt(input: ReceiptFetchInput) {
  return api.post<ReceiptFetchResult>("/receipts/fetch", input);
}

export function commitReceipt(input: ReceiptCommitInput) {
  return api.post<ReceiptCommitResult>("/receipts/commit", input);
}
