import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Building2, FileUp, Plus, ScanLine, Search, X } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Select } from "@/components/ui/Input";
import { MonthSelector } from "@/components/layout/MonthSelector";
import { YearSelector } from "@/components/layout/YearSelector";
import { TransactionsTable } from "@/components/transactions/TransactionsTable";
import { TransactionFormModal } from "@/components/transactions/TransactionFormModal";
import { QuickAddBar } from "@/components/transactions/QuickAddBar";
import {
  useTransactions,
  useDeleteTransaction,
  useTransactionYears,
  useBulkRecategorizeTransactions,
  useBulkDeleteTransactions,
} from "@/hooks/useTransactions";
import { useCategories } from "@/hooks/useCategories";
import { useTags } from "@/hooks/useTags";
import type { TransactionSort } from "@/api/transactions";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { ImportSource, Transaction, TransactionType } from "@/types";

const PAGE_SIZE = 20;

/** Parses a query-param month, falling back to `fallback` for anything
 * missing or out of range (e.g. a hand-edited URL). Must check `value`
 * for null before `Number()` — `Number(null)` is 0, not NaN, so a missing
 * param would otherwise silently pass the integer check and clamp to 1. */
function parseMonthParam(value: string | null, fallback: number): number {
  if (value === null) return fallback;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed >= 1 && parsed <= 12
    ? parsed
    : fallback;
}

function parseYearParam(value: string | null, fallback: number): number {
  if (value === null) return fallback;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

export function TransactionsPage() {
  const { t } = useTranslation();
  const now = new Date();
  // Deep-linked from the Dashboard's "All transactions" link, which carries
  // the month/year the user was already looking at (?year=&month=) so this
  // page doesn't reset back to the current month.
  const [searchParams] = useSearchParams();
  const [year, setYear] = useState(() =>
    parseYearParam(searchParams.get("year"), now.getFullYear()),
  );
  const [month, setMonth] = useState(() =>
    parseMonthParam(searchParams.get("month"), now.getMonth() + 1),
  );
  const [type, setType] = useState<TransactionType | "">("");
  const [categoryId, setCategoryId] = useState<string>("");
  const [tagId, setTagId] = useState<string>("");
  const [uncategorized, setUncategorized] = useState(false);
  const [importSource, setImportSource] = useState<ImportSource | "">("");
  const [sort, setSort] = useState<TransactionSort>("date_desc");
  const [page, setPage] = useState(1);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [bulkCategoryId, setBulkCategoryId] = useState<string>("");

  // Raw text follows every keystroke; the debounced value is what actually
  // drives the query, so we're not refetching on every character typed.
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timeout = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timeout);
  }, [searchInput]);
  const isSearching = search.length > 0;

  const [modalOpen, setModalOpen] = useState(false);
  const [editingTransaction, setEditingTransaction] =
    useState<Transaction | null>(null);

  const { data: categories } = useCategories();
  const { data: tags } = useTags();
  const { data: years } = useTransactionYears();
  const { data, isLoading, isError } = useTransactions({
    // A search looks for a purchase from an unknown month, so it must span
    // every period instead of being boxed into the currently selected one.
    year: isSearching ? undefined : year,
    month: isSearching ? undefined : month,
    search: isSearching ? search : undefined,
    type: type || undefined,
    category_id: categoryId ? Number(categoryId) : undefined,
    tag_id: tagId ? Number(tagId) : undefined,
    uncategorized: uncategorized || undefined,
    import_source: importSource || undefined,
    sort,
    page,
    page_size: PAGE_SIZE,
  });
  const deleteTransaction = useDeleteTransaction();
  const bulkRecategorize = useBulkRecategorizeTransactions();
  const bulkDelete = useBulkDeleteTransactions();

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const pageItems = data?.items ?? [];

  // Selection is page-scoped — clear when filters/page change so IDs from a
  // previous result set can't silently bulk-edit the wrong rows.
  useEffect(() => {
    setSelectedIds(new Set());
  }, [
    year,
    month,
    type,
    categoryId,
    tagId,
    uncategorized,
    importSource,
    sort,
    page,
    search,
  ]);

  function openCreateModal() {
    setEditingTransaction(null);
    setModalOpen(true);
  }

  function openEditModal(transaction: Transaction) {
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

  function toggleSelect(id: number) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleSelectAll() {
    setSelectedIds((prev) => {
      const allSelected =
        pageItems.length > 0 && pageItems.every((tx) => prev.has(tx.id));
      if (allSelected) return new Set();
      return new Set(pageItems.map((tx) => tx.id));
    });
  }

  async function handleBulkRecategorize() {
    if (selectedIds.size === 0) return;
    const category_id = bulkCategoryId === "" ? null : Number(bulkCategoryId);
    try {
      await bulkRecategorize.mutateAsync({
        ids: Array.from(selectedIds),
        category_id,
      });
      setSelectedIds(new Set());
      setBulkCategoryId("");
    } catch {
      window.alert(t("transactions.bulkRecategorizeError"));
    }
  }

  async function handleBulkDelete() {
    if (selectedIds.size === 0) return;
    if (
      !window.confirm(
        t("transactions.confirmBulkDelete", { count: selectedIds.size }),
      )
    )
      return;
    try {
      await bulkDelete.mutateAsync(Array.from(selectedIds));
      setSelectedIds(new Set());
    } catch {
      window.alert(t("transactions.bulkDeleteError"));
    }
  }

  /** Leaves search mode and switches the month/year selectors to whichever
   * month the picked transaction is in, so the user lands back in the normal
   * browsing view with it in context instead of a flat result list. */
  function handleJumpToMonth(transaction: Transaction) {
    const date = new Date(`${transaction.date}T00:00:00`);
    setYear(date.getFullYear());
    setMonth(date.getMonth() + 1);
    setSearchInput("");
    setSearch("");
    setPage(1);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <div
            className={`min-w-0 flex-1 ${isSearching ? "pointer-events-none opacity-50" : ""}`}
          >
            <MonthSelector
              month={month}
              onChange={(value) => {
                setMonth(value);
                setPage(1);
              }}
            />
          </div>
          <div className={isSearching ? "pointer-events-none opacity-50" : ""}>
            <YearSelector
              years={years ?? [now.getFullYear()]}
              year={year}
              onChange={(value) => {
                setYear(value);
                setPage(1);
              }}
            />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/transactions/bank-import" className="flex-1 sm:flex-none">
            <Button variant="secondary" className="w-full sm:w-auto">
              <Building2 size={16} />
              {t("transactions.bankButton")}
            </Button>
          </Link>
          <Link to="/transactions/receipt" className="flex-1 sm:flex-none">
            <Button variant="secondary" className="w-full sm:w-auto">
              <ScanLine size={16} />
              {t("transactions.receiptButton")}
            </Button>
          </Link>
          <Link to="/transactions/import" className="flex-1 sm:flex-none">
            <Button variant="secondary" className="w-full sm:w-auto">
              <FileUp size={16} />
              {t("transactions.importButton")}
            </Button>
          </Link>
          <Button onClick={openCreateModal} className="flex-1 sm:w-auto">
            <Plus size={16} />
            {t("transactions.addButton")}
          </Button>
        </div>
      </div>

      <QuickAddBar />

      <div className="relative">
        <Search
          size={16}
          className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-muted"
        />
        <Input
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
          placeholder={t("transactions.searchPlaceholder")}
          className="pl-9 pr-9"
        />
        {searchInput && (
          <button
            type="button"
            aria-label={t("common.clear")}
            onClick={() => {
              setSearchInput("");
              setSearch("");
              setPage(1);
            }}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-text-muted hover:bg-surface-2 hover:text-text-primary"
          >
            <X size={15} />
          </button>
        )}
      </div>
      {isSearching && (
        <p className="text-xs text-text-muted">
          {t("transactions.searchAcrossAllTime")}
        </p>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
        <Select
          value={type}
          onChange={(event) => {
            setType(event.target.value as TransactionType | "");
            setPage(1);
          }}
          className="sm:w-48"
        >
          <option value="">{t("transactions.allTypes")}</option>
          <option value="expense">{t("transactions.expense")}</option>
          <option value="income">{t("transactions.income")}</option>
          <option value="transfer">{t("transactions.transfer")}</option>
        </Select>
        <Select
          value={categoryId}
          onChange={(event) => {
            setCategoryId(event.target.value);
            setPage(1);
          }}
          className="sm:w-56"
        >
          <option value="">{t("transactions.allCategories")}</option>
          {categories?.map((category) => (
            <option key={category.id} value={category.id}>
              {translateCategoryName(category.name)}
            </option>
          ))}
        </Select>
        {tags && tags.length > 0 && (
          <Select
            value={tagId}
            onChange={(event) => {
              setTagId(event.target.value);
              setPage(1);
            }}
            className="sm:w-48"
          >
            <option value="">{t("transactions.allTags")}</option>
            {tags.map((tag) => (
              <option key={tag.id} value={tag.id}>
                {tag.name}
              </option>
            ))}
          </Select>
        )}
        <Select
          value={importSource}
          onChange={(event) => {
            setImportSource(event.target.value as ImportSource | "");
            setPage(1);
          }}
          className="sm:w-48"
        >
          <option value="">{t("transactions.allImportSources")}</option>
          <option value="manual">{t("transactions.importSourceManual")}</option>
          <option value="csv">{t("transactions.importSourceCsv")}</option>
          <option value="bank">{t("transactions.importSourceBank")}</option>
          <option value="receipt">
            {t("transactions.importSourceReceipt")}
          </option>
        </Select>
        <Select
          value={sort}
          onChange={(event) => {
            setSort(event.target.value as TransactionSort);
            setPage(1);
          }}
          className="sm:w-56"
        >
          <option value="date_desc">{t("transactions.sortDateDesc")}</option>
          <option value="amount_desc">
            {t("transactions.sortAmountDesc")}
          </option>
          <option value="amount_asc">{t("transactions.sortAmountAsc")}</option>
        </Select>
        <label className="flex h-9 cursor-pointer items-center gap-2 text-sm text-text-secondary">
          <input
            type="checkbox"
            checked={uncategorized}
            onChange={(event) => {
              setUncategorized(event.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 accent-[var(--series-1)]"
          />
          {t("transactions.uncategorizedOnly")}
        </label>
      </div>

      {selectedIds.size > 0 && (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface-1 p-3 sm:flex-row sm:flex-wrap sm:items-center">
          <span className="text-sm text-text-secondary">
            {t("transactions.selectedCount", { count: selectedIds.size })}
          </span>
          <Select
            value={bulkCategoryId}
            onChange={(event) => setBulkCategoryId(event.target.value)}
            className="sm:w-56"
          >
            <option value="">{t("transactions.form.noCategory")}</option>
            {categories?.map((category) => (
              <option key={category.id} value={category.id}>
                {translateCategoryName(category.name)}
              </option>
            ))}
          </Select>
          <Button
            variant="secondary"
            disabled={bulkRecategorize.isPending}
            onClick={() => void handleBulkRecategorize()}
            className="w-full sm:w-auto"
          >
            {t("transactions.bulkRecategorize")}
          </Button>
          <Button
            variant="secondary"
            disabled={bulkDelete.isPending}
            onClick={() => void handleBulkDelete()}
            className="w-full sm:w-auto"
          >
            {t("transactions.bulkDelete")}
          </Button>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>{t("nav.transactions")}</CardTitle>
          {data && (
            <span className="text-xs text-text-muted">
              {t("common.totalCount", { count: data.total })}
            </span>
          )}
        </CardHeader>
        <CardContent>
          {isError && (
            <p className="py-6 text-center text-sm text-danger">
              {t("transactions.failedToLoad")}
            </p>
          )}
          {isLoading ? (
            <p className="py-12 text-center text-sm text-text-muted">
              {t("common.loading")}
            </p>
          ) : (
            <TransactionsTable
              items={pageItems}
              onEdit={openEditModal}
              onDelete={handleDelete}
              onJumpToMonth={isSearching ? handleJumpToMonth : undefined}
              selectedIds={selectedIds}
              onToggleSelect={toggleSelect}
              onToggleSelectAll={toggleSelectAll}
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
