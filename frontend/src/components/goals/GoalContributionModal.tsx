import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { useAccounts } from "@/hooks/useAccounts";
import { useAddGoalContribution } from "@/hooks/useGoals";
import { useTranslation } from "@/lib/i18n";
import type { Goal } from "@/types";

interface GoalContributionModalProps {
  open: boolean;
  onClose: () => void;
  goal: Goal | null;
}

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

export function GoalContributionModal({
  open,
  onClose,
  goal,
}: GoalContributionModalProps) {
  const { t } = useTranslation();
  const { data: accounts } = useAccounts();
  const addContribution = useAddGoalContribution();

  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(todayIso());
  const [createTransfer, setCreateTransfer] = useState(false);
  const [fromAccountId, setFromAccountId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const hasLinkedAccount = goal?.linked_account_id != null;
  const amountNumber = Number(amount);
  const canTransfer =
    hasLinkedAccount && Number.isFinite(amountNumber) && amountNumber > 0;

  const fromAccounts = (accounts ?? []).filter(
    (account) => !account.is_archived && account.id !== goal?.linked_account_id,
  );

  useEffect(() => {
    if (!open) return;
    setAmount("");
    setDate(todayIso());
    setCreateTransfer(false);
    setFromAccountId(fromAccounts[0] ? String(fromAccounts[0].id) : "");
    setError(null);
    // fromAccounts identity changes with accounts fetch; reset only on open/goal.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, goal]);

  // If amount turns non-positive, clear the transfer opt-in so we don't
  // submit create_transfer with a withdrawal.
  useEffect(() => {
    if (!canTransfer && createTransfer) {
      setCreateTransfer(false);
    }
  }, [canTransfer, createTransfer]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!goal) return;
    setError(null);

    const input = {
      amount,
      date,
      create_transfer: canTransfer && createTransfer,
      from_account_id:
        canTransfer && createTransfer && fromAccountId
          ? Number(fromAccountId)
          : null,
    };

    try {
      await addContribution.mutateAsync({ id: goal.id, input });
      onClose();
    } catch {
      setError(t("goal.contribution.saveError"));
    }
  }

  const linkedName = goal?.linked_account_name ?? "";

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={goal ? t("goal.contribution.title", { name: goal.name }) : ""}
    >
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="contribution-amount">
              {t("goal.contribution.amountLabel")}
            </Label>
            <Input
              id="contribution-amount"
              type="number"
              step="0.01"
              required
              placeholder={t("goal.contribution.amountPlaceholder")}
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="contribution-date">
              {t("goal.contribution.dateLabel")}
            </Label>
            <Input
              id="contribution-date"
              type="date"
              required
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </div>
        </div>
        <p className="text-xs text-text-muted">{t("goal.contribution.hint")}</p>

        <div className="space-y-2 rounded-lg border border-border bg-surface-2/40 p-3">
          <label className="flex items-start gap-2 text-sm text-text-primary">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--series-1)]"
              checked={createTransfer}
              disabled={!canTransfer}
              onChange={(event) => setCreateTransfer(event.target.checked)}
            />
            <span>
              {hasLinkedAccount
                ? t("goal.contribution.transferLabel", { account: linkedName })
                : t("goal.contribution.transferDisabled")}
            </span>
          </label>
          {!hasLinkedAccount && (
            <p className="pl-6 text-xs text-text-muted">
              {t("goal.contribution.transferNoLinkedHint")}
            </p>
          )}
          {hasLinkedAccount && amount !== "" && amountNumber <= 0 && (
            <p className="pl-6 text-xs text-text-muted">
              {t("goal.contribution.transferPositiveOnlyHint")}
            </p>
          )}
          {canTransfer && createTransfer && (
            <div className="pl-6">
              <Label htmlFor="contribution-from">
                {t("goal.contribution.fromAccountLabel")}
              </Label>
              <Select
                id="contribution-from"
                required
                value={fromAccountId}
                onChange={(event) => setFromAccountId(event.target.value)}
              >
                {fromAccounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.name}
                  </option>
                ))}
              </Select>
            </div>
          )}
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={addContribution.isPending}>
            {addContribution.isPending ? t("common.saving") : t("common.save")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
