import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  commitBankStatement,
  parseBankStatement,
  type BankImportCommitPayload,
} from "@/api/bankImports";

function useInvalidateAfterBankImport() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: ["transactions"] });
    queryClient.invalidateQueries({ queryKey: ["transaction-years"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    queryClient.invalidateQueries({ queryKey: ["net-worth-summary"] });
    queryClient.invalidateQueries({ queryKey: ["cash-flow"] });
    queryClient.invalidateQueries({ queryKey: ["budget-status"] });
    queryClient.invalidateQueries({ queryKey: ["recent-merchants"] });
    // Commit may advance a matched recurring via mark_recurring_done.
    queryClient.invalidateQueries({ queryKey: ["recurring"] });
  };
}

export function useParseBankStatement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: parseBankStatement,
    onSuccess: () => {
      // Classify may auto-create categories from Sber labels.
      queryClient.invalidateQueries({ queryKey: ["categories"] });
    },
  });
}

export function useCommitBankStatement() {
  const invalidate = useInvalidateAfterBankImport();
  return useMutation({
    mutationFn: (payload: BankImportCommitPayload) =>
      commitBankStatement(payload),
    onSuccess: invalidate,
  });
}
