import { useMemo, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { Card, CardContent } from "@/components/ui/Card";
import { useAccounts } from "@/hooks/useAccounts";
import { useCategories } from "@/hooks/useCategories";
import {
  useCreateTransaction,
  useRecentMerchants,
} from "@/hooks/useTransactions";
import { ApiError } from "@/api/client";
import { translateCategoryName } from "@/lib/categoryLabels";
import { useTranslation } from "@/lib/i18n";
import type { TransactionType } from "@/types";

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

const LAST_ACCOUNT_KEY = "aurum:quick-add-account";

export function QuickAddBar() {
  const { t } = useTranslation();
  const { data: accounts } = useAccounts();
  const { data: categories } = useCategories();
  const { data: recent } = useRecentMerchants();
  const createTransaction = useCreateTransaction();

  const activeAccounts = useMemo(
    () => (accounts ?? []).filter((a) => !a.is_archived),
    [accounts],
  );

  const [type, setType] = useState<TransactionType>("expense");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [accountId, setAccountId] = useState(() => {
    try {
      return localStorage.getItem(LAST_ACCOUNT_KEY) ?? "";
    } catch {
      return "";
    }
  });
  const [transferAccountId, setTransferAccountId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const filteredCategories = useMemo(() => {
    const kind = type === "income" ? "income" : "expense";
    return (categories ?? []).filter((c) => c.kind === kind);
  }, [categories, type]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const parsedAmount = Number(amount.replace(",", "."));
    if (!accountId || !description.trim() || !(parsedAmount > 0)) {
      setError(t("transactions.quickAdd.error"));
      return;
    }
    if (
      type === "transfer" &&
      (!transferAccountId || transferAccountId === accountId)
    ) {
      setError(t("transactions.quickAdd.error"));
      return;
    }
    try {
      localStorage.setItem(LAST_ACCOUNT_KEY, accountId);
    } catch {
      // ignore storage failures
    }
    try {
      await createTransaction.mutateAsync({
        type,
        account_id: Number(accountId),
        transfer_account_id:
          type === "transfer" ? Number(transferAccountId) : null,
        category_id:
          type === "transfer" ? null : categoryId ? Number(categoryId) : null,
        amount: parsedAmount.toFixed(2),
        description: description.trim(),
        merchant: description.trim().slice(0, 150),
        notes: null,
        date: todayIso(),
        tag_ids: [],
      });
      setAmount("");
      setDescription("");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : t("transactions.quickAdd.error"),
      );
    }
  }

  return (
    <Card>
      <CardContent className="space-y-3 pt-4">
        <p className="text-sm font-medium text-text">
          {t("transactions.quickAdd.title")}
        </p>
        <form className="space-y-3" onSubmit={(e) => void handleSubmit(e)}>
          <div className="flex flex-wrap gap-2">
            {(["expense", "income", "transfer"] as TransactionType[]).map(
              (value) => (
                <Button
                  key={value}
                  type="button"
                  variant={type === value ? "primary" : "secondary"}
                  className="h-8 px-3 text-xs"
                  onClick={() => {
                    setType(value);
                    setCategoryId("");
                  }}
                >
                  {value === "expense"
                    ? t("transactions.form.typeExpense")
                    : value === "income"
                      ? t("transactions.form.typeIncome")
                      : t("transactions.form.typeTransfer")}
                </Button>
              ),
            )}
          </div>

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <Label htmlFor="qa-amount">
                {t("transactions.quickAdd.amount")}
              </Label>
              <Input
                id="qa-amount"
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="0.00"
              />
            </div>
            <div className="sm:col-span-1 lg:col-span-2">
              <Label htmlFor="qa-desc">
                {t("transactions.quickAdd.description")}
              </Label>
              <Input
                id="qa-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder={t("transactions.quickAdd.description")}
              />
            </div>
            <div>
              <Label htmlFor="qa-account">
                {t("transactions.bank.accountLabel")}
              </Label>
              <Select
                id="qa-account"
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
              >
                <option value="">{t("transactions.bank.pickAccount")}</option>
                {activeAccounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.name}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            {type === "transfer" ? (
              <div>
                <Label>{t("transactions.bank.transferTo")}</Label>
                <Select
                  value={transferAccountId}
                  onChange={(e) => setTransferAccountId(e.target.value)}
                >
                  <option value="">
                    {t("transactions.bank.pickCounterpart")}
                  </option>
                  {activeAccounts
                    .filter((a) => String(a.id) !== accountId)
                    .map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                </Select>
              </div>
            ) : (
              <div>
                <Label>{t("transactions.bank.category")}</Label>
                <Select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                >
                  <option value="">
                    {t("transactions.receipt.pickCategory")}
                  </option>
                  {filteredCategories.map((category) => (
                    <option key={category.id} value={category.id}>
                      {translateCategoryName(category.name)}
                    </option>
                  ))}
                </Select>
              </div>
            )}
            <div className="flex items-end">
              <Button
                type="submit"
                className="w-full"
                disabled={createTransaction.isPending}
              >
                {createTransaction.isPending
                  ? t("common.saving")
                  : t("transactions.quickAdd.save")}
              </Button>
            </div>
          </div>

          {(recent?.items.length ?? 0) > 0 && (
            <div className="space-y-1">
              <p className="text-xs text-text-muted">
                {t("transactions.quickAdd.recent")}
              </p>
              <div className="flex flex-wrap gap-2">
                {recent!.items.map((item) => (
                  <button
                    key={`${item.type}-${item.label}`}
                    type="button"
                    className="rounded-full border border-border bg-surface-1 px-3 py-1 text-xs text-text hover:bg-surface-2"
                    onClick={() => {
                      setDescription(item.label);
                      setType(item.type);
                      if (item.account_id)
                        setAccountId(String(item.account_id));
                      if (item.category_id)
                        setCategoryId(String(item.category_id));
                    }}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {error && <p className="text-sm text-danger">{error}</p>}
        </form>
      </CardContent>
    </Card>
  );
}
