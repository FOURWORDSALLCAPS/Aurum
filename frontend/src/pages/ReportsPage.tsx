import { useEffect, useMemo, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Label, Select } from "@/components/ui/Input";
import { PillSelector } from "@/components/layout/PillSelector";
import { YearRangeSelector } from "@/components/layout/YearSelector";
import { CategoryRankingCard } from "@/components/reports/CategoryRankingCard";
import { CategorySpendingChart } from "@/components/reports/CategorySpendingChart";
import { TransactionsTable } from "@/components/transactions/TransactionsTable";
import { TransactionFormModal } from "@/components/transactions/TransactionFormModal";
import { useCategories } from "@/hooks/useCategories";
import {
  useCategoryRanking,
  useCategorySpendingReport,
} from "@/hooks/useReports";
import { useBudgetStatus } from "@/hooks/useBudgets";
import {
  useDeleteTransaction,
  useTransactions,
  useTransactionYears,
} from "@/hooks/useTransactions";
import type { TransactionSort } from "@/api/transactions";
import {
  computeRange,
  type CustomYearRange,
  type RangePreset,
} from "@/lib/dateRange";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { CategoryKind, Transaction } from "@/types";

const PAGE_SIZE = 20;

/** True when the closed date range sits inside a single calendar month. */
function singleMonthOf(
  startDate?: string,
  endDate?: string,
): { year: number; month: number } | null {
  if (!startDate || !endDate) return null;
  const start = new Date(`${startDate}T00:00:00`);
  const end = new Date(`${endDate}T00:00:00`);
  if (
    start.getFullYear() !== end.getFullYear() ||
    start.getMonth() !== end.getMonth()
  )
    return null;
  return { year: start.getFullYear(), month: start.getMonth() + 1 };
}

export function ReportsPage() {
  const { t } = useTranslation();
  const now = new Date();
  const RANGE_OPTIONS: Array<{ value: RangePreset; label: string }> = [
    { value: "all", label: t("reports.rangeAll") },
    { value: "this_year", label: t("reports.rangeThisYear") },
    { value: "5y", label: t("reports.range5y") },
    { value: "custom", label: t("reports.rangeCustom") },
  ];
  const KIND_OPTIONS: Array<{ value: CategoryKind; label: string }> = [
    { value: "expense", label: t("reports.rankingKindExpense") },
    { value: "income", label: t("reports.rankingKindIncome") },
  ];

  const { data: categories } = useCategories();
  const { data: years } = useTransactionYears();
  const [categoryId, setCategoryId] = useState<number | null>(null);
  const [rankingKind, setRankingKind] = useState<CategoryKind>("expense");
  const [compare, setCompare] = useState(false);
  const [range, setRange] = useState<RangePreset>("this_year");
  const [customRange, setCustomRange] = useState<CustomYearRange>({
    fromYear: now.getFullYear(),
    toYear: now.getFullYear(),
  });
  const [sort, setSort] = useState<TransactionSort>("date_desc");
  const [page, setPage] = useState(1);
  const [editingTransaction, setEditingTransaction] =
    useState<Transaction | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  useEffect(() => {
    if (categoryId === null && categories && categories.length > 0) {
      const firstExpense = categories.find(
        (category) => category.kind === "expense",
      );
      setCategoryId((firstExpense ?? categories[0]).id);
    }
  }, [categories, categoryId]);

  // Keep ranking kind aligned with the selected category's kind.
  useEffect(() => {
    const selected = categories?.find((category) => category.id === categoryId);
    if (selected) setRankingKind(selected.kind);
  }, [categoryId, categories]);

  const { startDate, endDate } = computeRange(range, customRange);
  // Compare needs a closed window — "all time" has no previous equal period.
  const compareEnabled = compare && Boolean(startDate && endDate);

  const { data: ranking, isLoading: isRankingLoading } = useCategoryRanking(
    rankingKind,
    startDate,
    endDate,
    compareEnabled,
  );
  const { data: report, isLoading: isReportLoading } =
    useCategorySpendingReport(categoryId, startDate, endDate, compareEnabled);
  const { data: transactions, isLoading: isTransactionsLoading } =
    useTransactions({
      category_id: categoryId ?? undefined,
      start_date: startDate,
      end_date: endDate,
      sort,
      page,
      page_size: PAGE_SIZE,
    });
  const deleteTransaction = useDeleteTransaction();

  const monthScope = useMemo(
    () => singleMonthOf(startDate, endDate),
    [startDate, endDate],
  );
  const budgetYear = monthScope?.year ?? now.getFullYear();
  const budgetMonth = monthScope?.month ?? now.getMonth() + 1;
  const { data: budgetStatus } = useBudgetStatus(budgetYear, budgetMonth);

  const selectedCategory = categories?.find(
    (category) => category.id === categoryId,
  );
  const budgetItem =
    monthScope && selectedCategory?.kind === "expense"
      ? budgetStatus?.items.find((item) => item.category_id === categoryId)
      : undefined;

  const expenseCategories =
    categories?.filter((category) => category.kind === "expense") ?? [];
  const incomeCategories =
    categories?.filter((category) => category.kind === "income") ?? [];
  const totalPages = transactions
    ? Math.max(1, Math.ceil(transactions.total / PAGE_SIZE))
    : 1;

  function handleEdit(transaction: Transaction) {
    setEditingTransaction(transaction);
    setModalOpen(true);
  }

  function handleDelete(transaction: Transaction) {
    if (
      window.confirm(
        t("transactions.confirmDelete", {
          description: transaction.description,
        }),
      )
    ) {
      deleteTransaction.mutate(transaction.id);
    }
  }

  const budgetStrip =
    budgetItem != null ? (
      <p className="mt-2 text-sm text-text-secondary">
        {t("reports.budgetStrip", {
          spent: formatCurrency(budgetItem.spent),
          limit: formatCurrency(budgetItem.monthly_limit),
        })}
        {" · "}
        {Number(budgetItem.remaining) < 0
          ? t("reports.budgetOver", {
              amount: formatCurrency(Math.abs(Number(budgetItem.remaining))),
            })
          : t("reports.budgetRemaining", {
              amount: formatCurrency(budgetItem.remaining),
            })}
      </p>
    ) : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-xs flex-1">
          <Label htmlFor="report-category">{t("reports.categoryLabel")}</Label>
          <Select
            id="report-category"
            value={categoryId ?? ""}
            onChange={(event) => {
              setCategoryId(Number(event.target.value));
              setPage(1);
            }}
          >
            {expenseCategories.length > 0 && (
              <optgroup label={t("reports.expenseGroup")}>
                {expenseCategories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {translateCategoryName(category.name)}
                  </option>
                ))}
              </optgroup>
            )}
            {incomeCategories.length > 0 && (
              <optgroup label={t("reports.incomeGroup")}>
                {incomeCategories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {translateCategoryName(category.name)}
                  </option>
                ))}
              </optgroup>
            )}
          </Select>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <PillSelector
            options={KIND_OPTIONS}
            value={rankingKind}
            onChange={(value) => {
              setRankingKind(value);
              const firstOfKind = categories?.find(
                (category) => category.kind === value,
              );
              if (firstOfKind) {
                setCategoryId(firstOfKind.id);
                setPage(1);
              }
            }}
          />
          <PillSelector
            options={RANGE_OPTIONS}
            value={range}
            onChange={(value) => {
              setRange(value);
              setPage(1);
            }}
          />
          {range === "custom" && (
            <YearRangeSelector
              years={years ?? [now.getFullYear()]}
              fromYear={customRange.fromYear}
              toYear={customRange.toYear}
              onChange={(value) => {
                setCustomRange(value);
                setPage(1);
              }}
            />
          )}
        </div>
      </div>

      <label className="flex items-center gap-2 text-sm text-text-secondary">
        <input
          type="checkbox"
          className="h-4 w-4 rounded border-border"
          checked={compare}
          disabled={range === "all"}
          onChange={(event) => setCompare(event.target.checked)}
        />
        {t("reports.compareToggle")}
      </label>

      <CategorySpendingChart
        report={report}
        isLoading={isReportLoading}
        invertDelta={selectedCategory?.kind !== "income"}
        budgetStrip={budgetStrip}
      />

      <CategoryRankingCard
        items={ranking?.items ?? []}
        isLoading={isRankingLoading}
        selectedCategoryId={categoryId}
        compare={compareEnabled}
        invertDelta={rankingKind === "expense"}
        onSelectCategory={(id) => {
          setCategoryId(id);
          setPage(1);
        }}
      />

      <Card>
        <CardHeader>
          <CardTitle>{t("reports.transactionsTitle")}</CardTitle>
          {transactions && (
            <span className="text-xs text-text-muted">
              {t("common.totalCount", { count: transactions.total })}
            </span>
          )}
        </CardHeader>
        <CardContent>
          <Select
            value={sort}
            onChange={(event) => {
              setSort(event.target.value as TransactionSort);
              setPage(1);
            }}
            className="mb-3 sm:w-56"
          >
            <option value="date_desc">{t("transactions.sortDateDesc")}</option>
            <option value="amount_desc">
              {t("transactions.sortAmountDesc")}
            </option>
            <option value="amount_asc">
              {t("transactions.sortAmountAsc")}
            </option>
          </Select>
          {isTransactionsLoading ? (
            <p className="py-12 text-center text-sm text-text-muted">
              {t("common.loading")}
            </p>
          ) : (
            <TransactionsTable
              items={transactions?.items ?? []}
              onEdit={handleEdit}
              onDelete={handleDelete}
            />
          )}

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-center gap-3 text-sm">
              <Button
                variant="secondary"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                {t("common.back")}
              </Button>
              <span className="text-text-muted">
                {t("common.pageOf", { page, total: totalPages })}
              </span>
              <Button
                variant="secondary"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                {t("common.next")}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        transaction={editingTransaction}
      />
    </div>
  );
}
