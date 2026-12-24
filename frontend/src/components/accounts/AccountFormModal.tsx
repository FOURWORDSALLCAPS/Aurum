import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { useCreateAccount, useUpdateAccount } from "@/hooks/useAccounts";
import { CURRENCIES, getCurrencyLabel } from "@/lib/currency";
import { useTranslation, type TranslationKey } from "@/lib/i18n";
import type { Account, AccountType } from "@/types";

interface AccountFormModalProps {
  open: boolean;
  onClose: () => void;
  account?: Account | null;
}

const ACCOUNT_TYPES: AccountType[] = [
  "checking",
  "savings",
  "credit_card",
  "cash",
  "investment",
  "other",
];

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

const EMPTY_FORM = {
  name: "",
  type: "checking" as AccountType,
  currency: "USD",
  opening_balance: "",
  opening_date: todayIso(),
};

export function AccountFormModal({
  open,
  onClose,
  account,
}: AccountFormModalProps) {
  const { t, language, currency: appCurrency } = useTranslation();
  const createAccount = useCreateAccount();
  const updateAccount = useUpdateAccount();

  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    // Opening fields are create-only — edit never sends them (avoids silent
    // duplicate opening transactions on PATCH).
    setForm(
      account
        ? {
            name: account.name,
            type: account.type,
            currency: account.currency,
            opening_balance: "",
            opening_date: todayIso(),
          }
        : {
            ...EMPTY_FORM,
            currency: appCurrency || "USD",
            opening_date: todayIso(),
          },
    );
    setError(null);
  }, [open, account, appCurrency]);

  const isSaving = createAccount.isPending || updateAccount.isPending;
  const isCreate = !account;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);

    try {
      if (account) {
        await updateAccount.mutateAsync({
          id: account.id,
          input: { name: form.name, type: form.type, currency: form.currency },
        });
      } else {
        const opening = form.opening_balance.trim();
        await createAccount.mutateAsync({
          name: form.name,
          type: form.type,
          currency: form.currency,
          ...(opening && opening !== "0"
            ? {
                opening_balance: opening,
                opening_date: form.opening_date || todayIso(),
              }
            : {}),
        });
      }
      onClose();
    } catch {
      setError(t("account.form.saveError"));
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={account ? t("account.form.editTitle") : t("account.form.newTitle")}
    >
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <Label htmlFor="account-name">{t("account.form.nameLabel")}</Label>
          <Input
            id="account-name"
            required
            placeholder={t("account.form.namePlaceholder")}
            value={form.name}
            onChange={(event) =>
              setForm((prev) => ({ ...prev, name: event.target.value }))
            }
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="account-type">{t("account.form.typeLabel")}</Label>
            <Select
              id="account-type"
              value={form.type}
              onChange={(event) =>
                setForm((prev) => ({
                  ...prev,
                  type: event.target.value as AccountType,
                }))
              }
            >
              {ACCOUNT_TYPES.map((type) => (
                <option key={type} value={type}>
                  {t(`account.type.${type}` as TranslationKey)}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="account-currency">
              {t("account.form.currencyLabel")}
            </Label>
            <Select
              id="account-currency"
              value={form.currency}
              onChange={(event) =>
                setForm((prev) => ({ ...prev, currency: event.target.value }))
              }
            >
              {CURRENCIES.map((option) => (
                <option key={option.code} value={option.code}>
                  {getCurrencyLabel(option.code, language)}
                </option>
              ))}
            </Select>
          </div>
        </div>

        {isCreate && (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <Label htmlFor="account-opening-balance">
                  {t("account.form.openingBalanceLabel")}
                </Label>
                <Input
                  id="account-opening-balance"
                  type="number"
                  step="0.01"
                  placeholder="0"
                  value={form.opening_balance}
                  onChange={(event) =>
                    setForm((prev) => ({
                      ...prev,
                      opening_balance: event.target.value,
                    }))
                  }
                />
              </div>
              <div>
                <Label htmlFor="account-opening-date">
                  {t("account.form.openingDateLabel")}
                </Label>
                <Input
                  id="account-opening-date"
                  type="date"
                  value={form.opening_date}
                  onChange={(event) =>
                    setForm((prev) => ({
                      ...prev,
                      opening_date: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <p className="text-xs text-text-muted">
              {t("account.form.openingHint")}
            </p>
          </>
        )}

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
