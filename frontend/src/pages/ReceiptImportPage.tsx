import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Check, Plus, ScanLine } from "lucide-react";
import { CategoryFormModal } from "@/components/categories/CategoryFormModal";
import { QrScanner } from "@/components/receipts/QrScanner";
import { ReceiptCategoryPicker } from "@/components/receipts/ReceiptCategoryPicker";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input, Label, Select } from "@/components/ui/Input";
import { ApiError } from "@/api/client";
import { useAccounts } from "@/hooks/useAccounts";
import { useCategories } from "@/hooks/useCategories";
import {
  useCommitReceipt,
  useFetchReceipt,
  useReceiptStatus,
} from "@/hooks/useReceipts";
import { translateCategoryName } from "@/lib/categoryLabels";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { ReceiptFetchResult, ReceiptFiscalFields } from "@/types";

type Step = "scan" | "review" | "done";

interface LineDraft {
  id: number;
  name: string;
  amount: string;
  quantity: string;
  categoryId: number | null;
  source: string;
}

function looksLikeFiscalQr(text: string): boolean {
  const lower = text.toLowerCase();
  return (
    lower.includes("fn=") && (lower.includes("fp=") || lower.includes("i="))
  );
}

/** Same normalization as backend product_category_rules keys. */
function normalizeProductName(name: string): string {
  return name.trim().toLowerCase().replace(/\s+/g, " ");
}

function applyCategoryToMatchingLines(
  lines: LineDraft[],
  productName: string,
  categoryId: number | null,
): LineDraft[] {
  const key = normalizeProductName(productName);
  return lines.map((row) =>
    normalizeProductName(row.name) === key
      ? { ...row, categoryId, source: categoryId != null ? "manual" : "none" }
      : row,
  );
}

export function ReceiptImportPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: status, isLoading: statusLoading } = useReceiptStatus();
  const { data: accounts } = useAccounts();
  const { data: categories } = useCategories();
  const fetchReceipt = useFetchReceipt();
  const commitReceipt = useCommitReceipt();

  const [step, setStep] = useState<Step>("scan");
  const [accountId, setAccountId] = useState("");
  const [mode, setMode] = useState<"camera" | "paste" | "manual">("camera");
  const [qrraw, setQrraw] = useState("");
  const [manual, setManual] = useState<ReceiptFiscalFields>({
    fn: "",
    fd: "",
    fp: "",
    t: "",
    s: "",
    n: "1",
  });
  const [cameraActive, setCameraActive] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [commitError, setCommitError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<ReceiptFetchResult | null>(null);
  const [lines, setLines] = useState<LineDraft[]>([]);
  const [assignItemId, setAssignItemId] = useState<number | null>(null);
  const [createForItemId, setCreateForItemId] = useState<number | null>(null);
  const [pickerForItemId, setPickerForItemId] = useState<number | null>(null);
  const [createdCount, setCreatedCount] = useState(0);

  const pickerLine =
    pickerForItemId != null
      ? lines.find((line) => line.id === pickerForItemId)
      : null;

  const expenseCategories = useMemo(
    () => (categories ?? []).filter((c) => c.kind === "expense"),
    [categories],
  );

  const uncategorizedCount = lines.filter(
    (line) => line.categoryId == null,
  ).length;
  const canCommit =
    Boolean(accountId) && lines.length > 0 && uncategorizedCount === 0;

  const applyFetched = useCallback((result: ReceiptFetchResult) => {
    setReceipt(result);
    const suggestionById = new Map(
      result.suggestions.map((s) => [s.item_id, s]),
    );
    setLines(
      result.items.map((item) => {
        const suggestion = suggestionById.get(item.id);
        return {
          id: item.id,
          name: item.name,
          amount: item.amount,
          quantity: item.quantity,
          categoryId: suggestion?.category_id ?? null,
          source: suggestion?.source ?? "none",
        };
      }),
    );
    setStep("review");
    setCameraActive(false);
  }, []);

  const handleFetch = useCallback(
    async (input: { qrraw?: string; fiscal?: ReceiptFiscalFields }) => {
      setFetchError(null);
      try {
        const result = await fetchReceipt.mutateAsync(input);
        applyFetched(result);
      } catch (error) {
        const message =
          error instanceof ApiError
            ? error.message
            : t("transactions.receipt.fetchError");
        setFetchError(message);
      }
    },
    [applyFetched, fetchReceipt, t],
  );

  const onQrScan = useCallback(
    (text: string) => {
      if (!accountId) {
        setFetchError(t("transactions.receipt.pickAccountFirst"));
        setCameraActive(true);
        return;
      }
      if (!looksLikeFiscalQr(text)) {
        setFetchError(t("transactions.receipt.notFiscalQr"));
        setCameraActive(true);
        return;
      }
      void handleFetch({ qrraw: text });
    },
    [accountId, handleFetch, t],
  );

  async function handleCommit() {
    if (!receipt || !canCommit) return;
    setCommitError(null);
    try {
      const result = await commitReceipt.mutateAsync({
        account_id: Number(accountId),
        merchant: receipt.merchant,
        date: receipt.date,
        total: receipt.total,
        fiscal: receipt.fiscal,
        items: lines.map((line) => ({
          name: line.name,
          amount: line.amount,
          quantity: line.quantity,
          category_id: line.categoryId as number,
        })),
      });
      setCreatedCount(result.created);
      setStep("done");
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.message
          : t("transactions.receipt.commitError");
      setCommitError(message);
    }
  }

  function reset() {
    setStep("scan");
    setReceipt(null);
    setLines([]);
    setFetchError(null);
    setCommitError(null);
    setQrraw("");
    setCameraActive(true);
    setCreatedCount(0);
  }

  if (statusLoading) {
    return <p className="text-sm text-text-muted">{t("common.loading")}</p>;
  }

  if (!status?.configured) {
    return (
      <div className="space-y-4">
        <Link
          to="/transactions"
          className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
        >
          <ArrowLeft size={16} />
          {t("transactions.receipt.back")}
        </Link>
        <Card>
          <CardHeader>
            <CardTitle>{t("transactions.receipt.title")}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-text-muted">
            <p>{t("transactions.receipt.notConfigured")}</p>
            <p>{t("transactions.receipt.notConfiguredHint")}</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/transactions"
          className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text"
        >
          <ArrowLeft size={16} />
          {t("transactions.receipt.back")}
        </Link>
        {step !== "done" && (
          <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
            {step === "scan"
              ? t("transactions.receipt.stepScan")
              : t("transactions.receipt.stepReview")}
          </p>
        )}
      </div>

      <h1 className="text-xl font-semibold text-text sm:text-2xl">
        {t("transactions.receipt.title")}
      </h1>

      {step === "scan" && (
        <div className="space-y-4">
          <Card>
            <CardContent className="space-y-3 pt-4">
              <div>
                <Label htmlFor="receipt-account">
                  {t("transactions.receipt.accountLabel")}
                </Label>
                <Select
                  id="receipt-account"
                  value={accountId}
                  onChange={(event) => setAccountId(event.target.value)}
                >
                  <option value="">
                    {t("transactions.receipt.pickAccount")}
                  </option>
                  {(accounts ?? [])
                    .filter((a) => !a.is_archived)
                    .map((account) => (
                      <option key={account.id} value={account.id}>
                        {account.name}
                      </option>
                    ))}
                </Select>
              </div>

              <div className="flex flex-wrap gap-2">
                {(
                  [
                    ["camera", t("transactions.receipt.modeCamera")],
                    ["paste", t("transactions.receipt.modePaste")],
                    ["manual", t("transactions.receipt.modeManual")],
                  ] as const
                ).map(([value, label]) => (
                  <Button
                    key={value}
                    type="button"
                    variant={mode === value ? "primary" : "secondary"}
                    className="h-8 text-xs"
                    onClick={() => {
                      setMode(value);
                      setCameraActive(value === "camera");
                      setFetchError(null);
                    }}
                  >
                    {label}
                  </Button>
                ))}
              </div>
            </CardContent>
          </Card>

          {mode === "camera" && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ScanLine size={18} />
                  {t("transactions.receipt.scanTitle")}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <QrScanner
                  active={cameraActive && !fetchReceipt.isPending}
                  onScan={onQrScan}
                />
              </CardContent>
            </Card>
          )}

          {mode === "paste" && (
            <Card>
              <CardContent className="space-y-3 pt-4">
                <div>
                  <Label htmlFor="qrraw">
                    {t("transactions.receipt.qrrawLabel")}
                  </Label>
                  <Input
                    id="qrraw"
                    value={qrraw}
                    onChange={(event) => setQrraw(event.target.value)}
                    placeholder="t=20241001T1200&s=100.00&fn=…&i=…&fp=…&n=1"
                  />
                </div>
                <Button
                  type="button"
                  disabled={
                    !accountId || !qrraw.trim() || fetchReceipt.isPending
                  }
                  onClick={() => void handleFetch({ qrraw })}
                >
                  {fetchReceipt.isPending
                    ? t("common.loading")
                    : t("transactions.receipt.fetchButton")}
                </Button>
              </CardContent>
            </Card>
          )}

          {mode === "manual" && (
            <Card>
              <CardContent className="space-y-3 pt-4">
                {(
                  [
                    ["fn", t("transactions.receipt.fn")],
                    ["fd", t("transactions.receipt.fd")],
                    ["fp", t("transactions.receipt.fp")],
                    ["t", t("transactions.receipt.t")],
                    ["s", t("transactions.receipt.s")],
                    ["n", t("transactions.receipt.n")],
                  ] as const
                ).map(([key, label]) => (
                  <div key={key}>
                    <Label htmlFor={`fiscal-${key}`}>{label}</Label>
                    <Input
                      id={`fiscal-${key}`}
                      value={manual[key]}
                      onChange={(event) =>
                        setManual((prev) => ({
                          ...prev,
                          [key]: event.target.value,
                        }))
                      }
                    />
                  </div>
                ))}
                <Button
                  type="button"
                  disabled={
                    !accountId ||
                    !manual.fn ||
                    !manual.fd ||
                    !manual.fp ||
                    !manual.t ||
                    !manual.s ||
                    fetchReceipt.isPending
                  }
                  onClick={() => void handleFetch({ fiscal: manual })}
                >
                  {fetchReceipt.isPending
                    ? t("common.loading")
                    : t("transactions.receipt.fetchButton")}
                </Button>
              </CardContent>
            </Card>
          )}

          {fetchError && <p className="text-sm text-danger">{fetchError}</p>}
          {!accountId && (
            <p className="text-sm text-text-muted">
              {t("transactions.receipt.pickAccountFirst")}
            </p>
          )}
        </div>
      )}

      {step === "review" && receipt && (
        <div className="space-y-4">
          <Card>
            <CardContent className="space-y-1 pt-4 text-sm">
              <p>
                <span className="text-text-muted">
                  {t("transactions.receipt.merchant")}:{" "}
                </span>
                {receipt.merchant || "—"}
              </p>
              <p>
                <span className="text-text-muted">
                  {t("transactions.receipt.date")}:{" "}
                </span>
                {receipt.date}
              </p>
              <p>
                <span className="text-text-muted">
                  {t("transactions.receipt.total")}:{" "}
                </span>
                {formatCurrency(Number(receipt.total))}
              </p>
              {receipt.already_imported && (
                <p className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm font-medium text-danger">
                  {t("transactions.receipt.alreadyImportedBanner")}
                </p>
              )}
            </CardContent>
          </Card>

          {uncategorizedCount > 0 && !receipt.already_imported && (
            <p className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
              {t("transactions.receipt.needCategories", {
                count: uncategorizedCount,
              })}
            </p>
          )}

          <ul className="space-y-3">
            {lines.map((line) => {
              const category = expenseCategories.find(
                (c) => c.id === line.categoryId,
              );
              const needsCategory = line.categoryId == null;
              return (
                <li key={line.id}>
                  <Card
                    className={needsCategory ? "border-danger/40" : undefined}
                  >
                    <CardContent className="space-y-3 pt-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-medium text-text">{line.name}</p>
                          <p className="text-sm text-text-muted">
                            {formatCurrency(Number(line.amount))}
                            {Number(line.quantity) !== 1
                              ? ` × ${line.quantity}`
                              : ""}
                          </p>
                        </div>
                        {category && (
                          <span
                            className="shrink-0 rounded-full px-2 py-0.5 text-xs font-medium text-white"
                            style={{ backgroundColor: category.color }}
                          >
                            {translateCategoryName(category.name)}
                          </span>
                        )}
                      </div>

                      <div className="flex flex-col gap-2 sm:flex-row">
                        <Button
                          type="button"
                          variant="secondary"
                          className="min-w-0 flex-1 justify-start"
                          onClick={() => setPickerForItemId(line.id)}
                        >
                          <span className="truncate">
                            {category
                              ? translateCategoryName(category.name)
                              : t("transactions.receipt.pickCategory")}
                          </span>
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          className="shrink-0"
                          onClick={() => {
                            setCreateForItemId(line.id);
                            setAssignItemId(line.id);
                          }}
                        >
                          <Plus size={16} />
                          {t("transactions.receipt.createCategory")}
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                </li>
              );
            })}
          </ul>

          {commitError && <p className="text-sm text-danger">{commitError}</p>}

          <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="ghost" onClick={reset}>
              {t("transactions.receipt.startOver")}
            </Button>
            <Button
              type="button"
              disabled={
                !canCommit ||
                commitReceipt.isPending ||
                receipt.already_imported
              }
              onClick={() => void handleCommit()}
            >
              {commitReceipt.isPending
                ? t("common.saving")
                : t("transactions.receipt.commitButton", {
                    count: lines.length,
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
                {t("transactions.receipt.commitSuccess", {
                  count: createdCount,
                })}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" onClick={() => navigate("/transactions")}>
                {t("transactions.import.goToTransactions")}
              </Button>
              <Button type="button" variant="secondary" onClick={reset}>
                {t("transactions.receipt.scanAnother")}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <ReceiptCategoryPicker
        open={pickerLine != null}
        onClose={() => setPickerForItemId(null)}
        categories={expenseCategories}
        selectedId={pickerLine?.categoryId ?? null}
        onSelect={(categoryId) => {
          if (pickerLine == null) return;
          setLines((prev) =>
            applyCategoryToMatchingLines(prev, pickerLine.name, categoryId),
          );
          setPickerForItemId(null);
        }}
      />

      <CategoryFormModal
        open={createForItemId != null}
        onClose={() => setCreateForItemId(null)}
        defaultKind="expense"
        onCreated={(category) => {
          const targetId = assignItemId;
          if (targetId == null) return;
          const target = lines.find((row) => row.id === targetId);
          if (!target) return;
          setLines((prev) =>
            applyCategoryToMatchingLines(prev, target.name, category.id),
          );
          setAssignItemId(null);
        }}
      />
    </div>
  );
}
