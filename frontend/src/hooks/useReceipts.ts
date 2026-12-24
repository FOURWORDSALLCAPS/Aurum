import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  commitReceipt,
  fetchReceipt,
  fetchReceiptStatus,
} from "@/api/receipts";
import type { ReceiptCommitInput, ReceiptFetchInput } from "@/types";

export function useReceiptStatus() {
  return useQuery({
    queryKey: ["receipts-status"],
    queryFn: fetchReceiptStatus,
  });
}

export function useFetchReceipt() {
  return useMutation({
    mutationFn: (input: ReceiptFetchInput) => fetchReceipt(input),
  });
}

export function useCommitReceipt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ReceiptCommitInput) => commitReceipt(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["transactions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      queryClient.invalidateQueries({ queryKey: ["budgets"] });
      queryClient.invalidateQueries({ queryKey: ["budget-status"] });
      queryClient.invalidateQueries({ queryKey: ["cash-flow"] });
      queryClient.invalidateQueries({ queryKey: ["category-spending-report"] });
      queryClient.invalidateQueries({ queryKey: ["category-ranking"] });
    },
  });
}
