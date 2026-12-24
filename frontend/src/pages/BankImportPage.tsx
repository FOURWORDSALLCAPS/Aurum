import { useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Building2, Check, Upload } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Label, Select } from "@/components/ui/Input";
import { ReceiptCategoryPicker } from "@/components/receipts/ReceiptCategoryPicker";
import { useAccounts } from "@/hooks/useAccounts";
import { useCategories } from "@/hooks/useCategories";
import {
  useCommitBankStatement,
  useParseBankStatement,
} from "@/hooks/useBankImports";
import { ApiError } from "@/api/client";
import type { BankImportParseMeta, BankImportRow } from "@/api/bankImports";
import { formatCurrency } from "@/lib/format";
import { translateCategoryName } from "@/lib/categoryLabels";
import { useTranslation } from "@/lib/i18n";
import type { Category, TransactionType } from "@/types";

type Step = "upload" | "review" | "done";

interface ReviewRow {
  index: number;
  skip: boolean;
  type: TransactionType;
  accountId: number;
  transferAccountId: number | null;
  categoryId: number | null;
  description: string;
  amount: string;
  date: string;
  fingerprint: string;
  authCode: string | null;
  bankCategory: string;
  isCredit: boolean;
  needsReview: boolean;
  skipReason: string | null;
  matchedReceiptId: number | null;
  confidence: string;
  matchedRecurringId: number | null;
  suggestSkipRecurring: boolean;
  markRecurringDone: boolean;
}

function needsCategory(row: ReviewRow): boolean {
  // Marking the recurring done skips txn creation — no category required.
  return (
    !row.skip &&
    !row.markRecurringDone &&
    row.type !== "transfer" &&
    row.categoryId == null
  );
}

function toReviewRows(rows: BankImportRow[]): ReviewRow[] {
  return rows.map((row) => ({
    index: row.index,
    skip: row.default_skip,
    type: row.suggested_type,
    accountId: row.suggested_account_id,
    transferAccountId: row.suggested_transfer_account_id,
    categoryId: row.suggested_category_id,
    description: row.description.slice(0, 255),
    amount: row.amount,
    date: row.operation_date,
    fingerprint: row.fingerprint,
    authCode: row.auth_code,
    bankCategory: row.bank_category,
    isCredit: row.is_credit,
    needsReview: row.needs_review,
    skipReason: row.skip_reason,
    matchedReceiptId: row.matched_receipt_id,
    confidence: row.confidence,
    matchedRecurringId: row.matched_recurring_id,
    suggestSkipRecurring: row.suggest_skip_recurring,
    markRecurringDone: false,
  }));
}

export function BankImportPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: accounts } = useAccounts();
  const { data: categories } = useCategories();
  const parseMutation = useParseBankStatement();
  const commitMutation = useCommitBankStatement();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [step, setStep] = useState<Step>("upload");
  const [accountId, setAccountId] = useState("");
  const [counterpartId, setCounterpartId] = useState("");
  const [fileName, setFileName] = useState<string | null>(null);
  const [meta, setMeta] = useState<BankImportParseMeta | null>(null);
  const [rows, setRows] = useState<ReviewRow[]>([]);
  const [parseError, setParseError] = useState<string | null>(null);
  const [commitError, setCommitError] = useState<string | null>(null);
  const [createdCount, setCreatedCount] = useState(0);
  const [skippedCount, setSkippedCount] = useState(0);
  const [pickerForIndex, setPickerForIndex] = useState<number | null>(null);

  const activeAccounts = useMemo(
    () => (accounts ?? []).filter((a) => !a.is_archived),
    [accounts],
  );

  const expenseCategories = useMemo(
    () => (categories ?? []).filter((c) => c.kind === "expense"),
    [categories],
  );
  const incomeCategories = useMemo(
    () => (categories ?? []).filter((c) => c.kind === "income"),
    [categories],
  );

  // Rows without a category float to the top; once filled they return to original index order.
  const displayRows = useMemo(() => {
    return [...rows].sort((a, b) => {
      const aMissing = needsCategory(a) ? 0 : 1;
      const bMissing = needsCategory(b) ? 0 : 1;
      if (aMissing !== bMissing) return aMissing - bMissing;
      return a.index - b.index;
    });
  }, [rows]);

  const pendingCount = rows.filter(
    (r) => !r.skip && !r.markRecurringDone,
  ).length;
  const markDoneCount = rows.filter((r) => r.markRecurringDone).length;
  const missingCategoryCount = rows.filter((r) => needsCategory(r)).length;
  const needsReviewCount = rows.filter(
    (r) => !r.skip && !r.markRecurringDone && r.needsReview,
  ).length;
  const invalidCount = rows.filter((r) => {
    if (r.skip || r.markRecurringDone) return false;
    if (r.type === "transfer")
      return r.transferAccountId == null || r.transferAccountId === r.accountId;
    return r.categoryId == null;
  }).length;

  const pickerRow =
    pickerForIndex != null
      ? rows.find((r) => r.index === pickerForIndex)
      : null;
  const pickerCategories: Category[] =
    pickerRow?.type === "income" ? incomeCategories : expenseCategories;

  function reset() {
    setStep("upload");
    setFileName(null);
    setMeta(null);
    setRows([]);
    setParseError(null);
    setCommitError(null);
    setCreatedCount(0);
    setSkippedCount(0);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function handleFile(file: File | undefined) {
    if (!file) return;
    if (!accountId) {
      setParseError(t("transactions.bank.pickAccountFirst"));
      return;
    }
    setParseError(null);
    setFileName(file.name);
    try {
      const result = await parseMutation.mutateAsync({
        file,
        accountId: Number(accountId),
        counterpartAccountId: counterpartId ? Number(counterpartId) : null,
      });
      setMeta(result.meta);
      setRows(toReviewRows(result.rows));
      setStep("review");
    } catch (error) {
      setParseError(
        error instanceof ApiError
          ? error.message
          : t("transactions.bank.parseError"),
      );
    }
  }

  function updateRow(index: number, patch: Partial<ReviewRow>) {
    setRows((prev) =>
      prev.map((row) => (row.index === index ? { ...row, ...patch } : row)),
    );
  }

  async function handleCommit() {
    if (!meta || !accountId) return;
    setCommitError(null);
    try {
      const result = await commitMutation.mutateAsync({
        account_id: Number(accountId),
        counterpart_account_id: counterpartId ? Number(counterpartId) : null,
        file_hash: meta.file_hash,
        file_name: fileName,
        period_from: meta.period_from,
        period_to: meta.period_to,
        items: rows.map((row) => ({
          index: row.index,
          skip: row.skip || row.markRecurringDone,
          type: row.type,
          account_id: row.accountId,
          transfer_account_id:
            row.type === "transfer" ? row.transferAccountId : null,
          category_id: row.type === "transfer" ? null : row.categoryId,
          description: row.description,
          amount: row.amount,
          date: row.date,
          fingerprint: row.fingerprint,
          auth_code: row.authCode,
          bank_category: row.bankCategory,
          is_credit: row.isCredit,
          mark_recurring_done: row.markRecurringDone,
          matched_recurring_id: row.markRecurringDone
            ? row.matchedRecurringId
            : null,
        })),
      });
      setCreatedCount(result.created);
      setSkippedCount(result.skipped);
      setStep("done");
    } catch (error) {
      setCommitError(
        error instanceof ApiError
          ? error.message
          : t("transactions.bank.commitError"),
      );
    }
  }

  function skipReasonLabel(reason: string | null): string | null {
    if (!reason) return null;
    if (reason === "receipt") return t("transactions.bank.skipReceipt");
    if (reason === "duplicate") return t("transactions.bank.skipDuplicate");
    if (reason === "transfer_leg")
      return t("transactions.bank.skipTransferLeg");
    return reason;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            to="/transactions"
            className="mb-2 inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
          >
            <ArrowLeft size={14} />
            {t("transactions.bank.back")}
          </Link>
          <h1 className="text-xl font-semibold text-text sm:text-2xl">
            {t("transactions.bank.title")}
          </h1>
          <p className="mt-1 text-sm text-text-muted">
            {t("transactions.bank.subtitle")}
          </p>
        </div>
      </div>

      {step === "upload" && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("transactions.bank.howTitle")}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm text-text-muted">
              <ol className="list-decimal space-y-1 pl-4">
                <li>{t("transactions.bank.how1")}</li>
                <li>{t("transactions.bank.how2")}</li>
                <li>{t("transactions.bank.how3")}</li>
                <li>{t("transactions.bank.how4")}</li>
              </ol>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="space-y-4 pt-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="bank-account">
                    {t("transactions.bank.accountLabel")}
                  </Label>
                  <Select
                    id="bank-account"
                    value={accountId}
                    onChange={(e) => setAccountId(e.target.value)}
                  >
                    <option value="">
                      {t("transactions.bank.pickAccount")}
                    </option>
                    {activeAccounts.map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="bank-counterpart">
                    {t("transactions.bank.counterpartLabel")}
                  </Label>
                  <Select
                    id="bank-counterpart"
                    value={counterpartId}
                    onChange={(e) => setCounterpartId(e.target.value)}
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
                  <p className="mt-1 text-xs text-text-muted">
                    {t("transactions.bank.counterpartHint")}
                  </p>
                </div>
              </div>

              <div className="rounded-lg border border-dashed border-border bg-surface-1 px-4 py-8 text-center">
                <Building2 className="mx-auto mb-3 text-text-muted" size={28} />
                <p className="mb-3 text-sm text-text-muted">
                  {t("transactions.bank.uploadHint")}
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  className="hidden"
                  onChange={(e) => void handleFile(e.target.files?.[0])}
                />
                <Button
                  type="button"
                  disabled={parseMutation.isPending}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Upload size={16} />
                  {parseMutation.isPending
                    ? t("common.loading")
                    : t("transactions.bank.chooseFile")}
                </Button>
              </div>
              {parseError && (
                <p className="text-sm text-danger">{parseError}</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {step === "review" && meta && (
        <div className="space-y-4">
          <Card>
            <CardContent className="space-y-1 pt-4 text-sm">
              <p>
                <span className="text-text-muted">
                  {t("transactions.bank.period")}:{" "}
                </span>
                {meta.period_from ?? "—"} — {meta.period_to ?? "—"}
              </p>
              {meta.card_last4 && (
                <p>
                  <span className="text-text-muted">
                    {t("transactions.bank.card")}:{" "}
                  </span>
                  •••• {meta.card_last4}
                </p>
              )}
              <p>
                <span className="text-text-muted">
                  {t("transactions.bank.ops")}:{" "}
                </span>
                {meta.operation_count}
              </p>
              <p>
                <span className="text-text-muted">
                  {t("transactions.bank.willCreate")}:{" "}
                </span>
                {pendingCount}
                {markDoneCount > 0
                  ? ` · ${t("transactions.bank.matchedRecurring")}: ${markDoneCount}`
                  : ""}
                {missingCategoryCount > 0
                  ? ` · ${t("transactions.bank.missingCategoryCount", { count: missingCategoryCount })}`
                  : ""}
                {needsReviewCount > 0
                  ? ` · ${t("transactions.bank.needsReviewCount", { count: needsReviewCount })}`
                  : ""}
              </p>
            </CardContent>
          </Card>

          {missingCategoryCount > 0 && (
            <p className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
              {t("transactions.bank.missingCategoryHint", {
                count: missingCategoryCount,
              })}
            </p>
          )}

          {needsReviewCount > 0 && (
            <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-300">
              {t("transactions.bank.needsReviewHint", {
                count: needsReviewCount,
              })}
            </p>
          )}

          <ul className="space-y-3">
            {displayRows.map((row) => {
              const reason = skipReasonLabel(row.skipReason);
              const missing = needsCategory(row);
              const category =
                row.categoryId != null
                  ? (row.type === "income"
                      ? incomeCategories
                      : expenseCategories
                    ).find((c) => c.id === row.categoryId)
                  : undefined;
              return (
                <li key={row.index}>
                  <Card
                    className={
                      row.skip || row.markRecurringDone
                        ? "opacity-70"
                        : missing
                          ? "border-danger/40"
                          : row.needsReview
                            ? "border-amber-500/40"
                            : undefined
                    }
                  >
                    <CardContent className="space-y-3 pt-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-medium text-text">
                            {row.description}
                          </p>
                          <p className="text-sm text-text-muted">
                            {row.date} · {row.bankCategory} ·{" "}
                            <span
                              className={
                                row.isCredit ? "text-success" : "text-danger"
                              }
                            >
                              {row.isCredit ? "+" : "−"}
                              {formatCurrency(Number(row.amount))}
                            </span>
                          </p>
                          {reason && (
                            <p className="mt-1 text-xs text-text-muted">
                              {reason}
                            </p>
                          )}
                          {row.suggestSkipRecurring && !row.skip && (
                            <p className="mt-1 text-xs text-text-muted">
                              {t("transactions.bank.matchedRecurring")}
                            </p>
                          )}
                          {missing && (
                            <p className="mt-1 text-xs text-danger">
                              {t("transactions.bank.rowMissingCategory")}
                            </p>
                          )}
                          {row.needsReview &&
                            !row.skip &&
                            !row.markRecurringDone &&
                            !missing && (
                              <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">
                                {t("transactions.bank.rowNeedsReview")}
                              </p>
                            )}
                        </div>
                        <label className="flex shrink-0 items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={row.skip}
                            disabled={row.markRecurringDone}
                            onChange={(e) =>
                              updateRow(row.index, {
                                skip: e.target.checked,
                                markRecurringDone: e.target.checked
                                  ? false
                                  : row.markRecurringDone,
                              })
                            }
                          />
                          {t("transactions.bank.skip")}
                        </label>
                      </div>

                      {row.suggestSkipRecurring &&
                        row.matchedRecurringId != null &&
                        !row.skip && (
                          <label className="flex items-start gap-2 text-sm text-text">
                            <input
                              type="checkbox"
                              className="mt-0.5"
                              checked={row.markRecurringDone}
                              onChange={(e) =>
                                updateRow(row.index, {
                                  markRecurringDone: e.target.checked,
                                  skip: e.target.checked ? false : row.skip,
                                })
                              }
                            />
                            <span>
                              {t("transactions.bank.markRecurringDone")}
                            </span>
                          </label>
                        )}

                      {!row.skip && !row.markRecurringDone && (
                        <div className="grid gap-2 sm:grid-cols-2">
                          <div>
                            <Label>{t("transactions.bank.type")}</Label>
                            <Select
                              value={row.type}
                              onChange={(e) => {
                                const type = e.target.value as TransactionType;
                                updateRow(row.index, {
                                  type,
                                  categoryId:
                                    type === "transfer" ? null : row.categoryId,
                                  transferAccountId:
                                    type === "transfer"
                                      ? row.transferAccountId
                                      : null,
                                });
                              }}
                            >
                              <option value="expense">
                                {t("transactions.form.typeExpense")}
                              </option>
                              <option value="income">
                                {t("transactions.form.typeIncome")}
                              </option>
                              <option value="transfer">
                                {t("transactions.form.typeTransfer")}
                              </option>
                            </Select>
                          </div>
                          {row.type === "transfer" ? (
                            <div>
                              <Label>{t("transactions.bank.transferTo")}</Label>
                              <Select
                                value={
                                  row.transferAccountId != null
                                    ? String(row.transferAccountId)
                                    : ""
                                }
                                onChange={(e) =>
                                  updateRow(row.index, {
                                    transferAccountId: e.target.value
                                      ? Number(e.target.value)
                                      : null,
                                  })
                                }
                              >
                                <option value="">
                                  {t("transactions.bank.pickCounterpart")}
                                </option>
                                {activeAccounts
                                  .filter((a) => a.id !== row.accountId)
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
                              <Button
                                type="button"
                                variant="secondary"
                                className="mt-1 w-full justify-start"
                                onClick={() => setPickerForIndex(row.index)}
                              >
                                <span className="truncate">
                                  {category
                                    ? translateCategoryName(category.name)
                                    : t("transactions.receipt.pickCategory")}
                                </span>
                              </Button>
                            </div>
                          )}
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </li>
              );
            })}
          </ul>

          <ReceiptCategoryPicker
            open={pickerForIndex != null}
            onClose={() => setPickerForIndex(null)}
            categories={pickerCategories}
            selectedId={pickerRow?.categoryId ?? null}
            onSelect={(categoryId) => {
              if (pickerForIndex != null) {
                updateRow(pickerForIndex, { categoryId });
              }
            }}
          />

          {commitError && <p className="text-sm text-danger">{commitError}</p>}

          <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="ghost" onClick={reset}>
              {t("transactions.bank.startOver")}
            </Button>
            <Button
              type="button"
              disabled={
                commitMutation.isPending ||
                (pendingCount === 0 && markDoneCount === 0) ||
                invalidCount > 0
              }
              onClick={() => void handleCommit()}
            >
              {commitMutation.isPending
                ? t("common.saving")
                : t("transactions.bank.commitButton", {
                    count: pendingCount + markDoneCount,
                  })}
            </Button>
          </div>
        </div>
      )}

      {step === "done" && (
        <Card>
          <CardContent className="flex flex-col items-start gap-3 pt-5">
            <div className="flex items-center gap-2 text-success">
              <Check size={20} />
              <p className="font-medium">
                {t("transactions.bank.commitSuccess", {
                  created: createdCount,
                  skipped: skippedCount,
                })}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" onClick={() => navigate("/transactions")}>
                {t("transactions.import.goToTransactions")}
              </Button>
              <Button type="button" variant="secondary" onClick={reset}>
                {t("transactions.bank.importAnother")}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
