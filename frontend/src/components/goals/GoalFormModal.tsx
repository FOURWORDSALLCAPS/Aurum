import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { useAccounts } from "@/hooks/useAccounts";
import { useCreateGoal, useUpdateGoal } from "@/hooks/useGoals";
import { useTranslation } from "@/lib/i18n";
import type { Goal } from "@/types";

interface GoalFormModalProps {
  open: boolean;
  onClose: () => void;
  goal?: Goal | null;
}

const EMPTY_FORM = {
  name: "",
  target_amount: "",
  target_date: "",
  linked_account_id: "",
};

const LINKABLE_TYPES = new Set(["savings", "investment"]);

export function GoalFormModal({ open, onClose, goal }: GoalFormModalProps) {
  const { t } = useTranslation();
  const { data: accounts } = useAccounts();
  const createGoal = useCreateGoal();
  const updateGoal = useUpdateGoal();

  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);

  const linkableAccounts = (accounts ?? []).filter(
    (account) => !account.is_archived && LINKABLE_TYPES.has(account.type),
  );

  useEffect(() => {
    if (!open) return;
    if (goal) {
      setForm({
        name: goal.name,
        target_amount: goal.target_amount,
        target_date: goal.target_date ?? "",
        linked_account_id:
          goal.linked_account_id != null ? String(goal.linked_account_id) : "",
      });
    } else {
      setForm(EMPTY_FORM);
    }
    setError(null);
  }, [open, goal]);

  const isSaving = createGoal.isPending || updateGoal.isPending;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    const input = {
      name: form.name,
      target_amount: form.target_amount,
      target_date: form.target_date || null,
      linked_account_id: form.linked_account_id
        ? Number(form.linked_account_id)
        : null,
    };

    try {
      if (goal) {
        await updateGoal.mutateAsync({ id: goal.id, input });
      } else {
        await createGoal.mutateAsync(input);
      }
      onClose();
    } catch {
      setError(t("goal.form.saveError"));
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={goal ? t("goal.form.editTitle") : t("goal.form.newTitle")}
    >
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <Label htmlFor="goal-name">{t("goal.form.nameLabel")}</Label>
          <Input
            id="goal-name"
            required
            placeholder={t("goal.form.namePlaceholder")}
            value={form.name}
            onChange={(event) =>
              setForm((prev) => ({ ...prev, name: event.target.value }))
            }
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="goal-target">
              {t("goal.form.targetAmountLabel")}
            </Label>
            <Input
              id="goal-target"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={form.target_amount}
              onChange={(event) =>
                setForm((prev) => ({
                  ...prev,
                  target_amount: event.target.value,
                }))
              }
            />
          </div>
          <div>
            <Label htmlFor="goal-date">{t("goal.form.targetDateLabel")}</Label>
            <Input
              id="goal-date"
              type="date"
              value={form.target_date}
              onChange={(event) =>
                setForm((prev) => ({
                  ...prev,
                  target_date: event.target.value,
                }))
              }
            />
          </div>
        </div>

        <div>
          <Label htmlFor="goal-linked-account">
            {t("goal.form.linkedAccountLabel")}
          </Label>
          <Select
            id="goal-linked-account"
            value={form.linked_account_id}
            onChange={(event) =>
              setForm((prev) => ({
                ...prev,
                linked_account_id: event.target.value,
              }))
            }
          >
            <option value="">{t("goal.form.linkedAccountNone")}</option>
            {linkableAccounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </Select>
          <p className="mt-1 text-xs text-text-muted">
            {form.linked_account_id
              ? t("goal.form.linkedAccountHint")
              : t("goal.form.trackerOnlyHint")}
          </p>
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" disabled={isSaving}>
            {isSaving ? t("common.saving") : t("common.save")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
