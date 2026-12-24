import { useState } from "react";
import {
  ArrowLeftRight,
  CalendarSearch,
  Pencil,
  StickyNote,
  Trash2,
} from "lucide-react";
import { Dialog } from "@/components/ui/Dialog";
import { getCategoryIcon } from "@/lib/icons";
import { formatCurrency, formatTransactionDate } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { Transaction } from "@/types";

interface TransactionsTableProps {
  items: Transaction[];
  onEdit: (transaction: Transaction) => void;
  onDelete: (transaction: Transaction) => void;
  /** Present only while showing search results, which span every month —
   * lets a row's date carry the year and offers a way to jump back to
   * browsing that transaction's month instead of just listing it flat. */
  onJumpToMonth?: (transaction: Transaction) => void;
  selectedIds?: Set<number>;
  onToggleSelect?: (id: number) => void;
  onToggleSelectAll?: () => void;
}

export function TransactionsTable({
  items,
  onEdit,
  onDelete,
  onJumpToMonth,
  selectedIds,
  onToggleSelect,
  onToggleSelectAll,
}: TransactionsTableProps) {
  const { t } = useTranslation();
  const [noteTransaction, setNoteTransaction] = useState<Transaction | null>(
    null,
  );
  const selectionEnabled = Boolean(
    selectedIds && onToggleSelect && onToggleSelectAll,
  );
  const allSelected =
    selectionEnabled &&
    items.length > 0 &&
    items.every((tx) => selectedIds!.has(tx.id));

  if (items.length === 0) {
    return (
      <p className="py-12 text-center text-sm text-text-muted">
        {onJumpToMonth
          ? t("transactions.searchNoneFound")
          : t("transactions.noneFound")}
      </p>
    );
  }

  return (
    <>
      {selectionEnabled && (
        <div className="mb-2 flex items-center gap-2 border-b border-gridline pb-2">
          <input
            type="checkbox"
            checked={allSelected}
            onChange={onToggleSelectAll}
            aria-label={t("transactions.selectAllOnPage")}
            className="h-4 w-4 accent-[var(--series-1)]"
          />
          <span className="text-xs text-text-muted">
            {t("transactions.selectAllOnPage")}
          </span>
        </div>
      )}
      <ul className="divide-y divide-gridline">
        {items.map((tx) => {
          const isTransfer = tx.type === "transfer";
          const isExpense = tx.type === "expense";
          const Icon = isTransfer
            ? ArrowLeftRight
            : getCategoryIcon(tx.category?.icon);
          const color = isTransfer
            ? "var(--text-muted)"
            : (tx.category?.color ?? "var(--text-muted)");
          const transferDest = isTransfer
            ? tx.transfer_account
              ? ` → ${tx.transfer_account.name}`
              : ` ${t("transactions.transferSuffix")}`
            : "";

          return (
            <li key={tx.id} className="group flex items-center gap-3 py-3">
              {selectionEnabled && (
                <input
                  type="checkbox"
                  checked={selectedIds!.has(tx.id)}
                  onChange={() => onToggleSelect!(tx.id)}
                  aria-label={t("transactions.selectRow", {
                    description: tx.description,
                  })}
                  className="h-4 w-4 shrink-0 accent-[var(--series-1)]"
                />
              )}
              <span
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full"
                style={{
                  backgroundColor:
                    typeof color === "string" && color.startsWith("#")
                      ? `${color}26`
                      : "var(--surface-2)",
                }}
              >
                <Icon size={16} style={{ color }} />
              </span>

              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-text-primary">
                  {tx.description}
                </span>
                <span className="block truncate text-xs text-text-muted">
                  {formatTransactionDate(tx.date, Boolean(onJumpToMonth))} ·{" "}
                  {tx.account.name}
                  {transferDest}
                  {tx.category
                    ? ` · ${translateCategoryName(tx.category.name)}`
                    : ""}
                  {tx.tags.length > 0
                    ? ` · ${tx.tags.map((tag) => tag.name).join(", ")}`
                    : ""}
                </span>
              </span>

              <span
                className={`shrink-0 text-sm font-medium tabular-nums ${
                  isTransfer
                    ? "text-text-muted"
                    : isExpense
                      ? "text-text-primary"
                      : "text-success"
                }`}
              >
                {isTransfer ? "" : isExpense ? "-" : "+"}
                {formatCurrency(tx.amount)}
              </span>

              <span className="flex shrink-0 gap-1">
                {onJumpToMonth && (
                  <button
                    type="button"
                    aria-label={t("transactions.jumpToMonth")}
                    onClick={() => onJumpToMonth(tx)}
                    className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary"
                  >
                    <CalendarSearch size={15} />
                  </button>
                )}
                {tx.notes && (
                  <button
                    type="button"
                    aria-label={t("transactions.viewNote")}
                    onClick={() => setNoteTransaction(tx)}
                    className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary"
                  >
                    <StickyNote size={15} />
                  </button>
                )}
                <button
                  type="button"
                  aria-label={t("common.edit")}
                  onClick={() => onEdit(tx)}
                  className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text-primary"
                >
                  <Pencil size={15} />
                </button>
                <button
                  type="button"
                  aria-label={t("common.delete")}
                  onClick={() => onDelete(tx)}
                  className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-danger"
                >
                  <Trash2 size={15} />
                </button>
              </span>
            </li>
          );
        })}
      </ul>

      <Dialog
        open={noteTransaction !== null}
        onClose={() => setNoteTransaction(null)}
        title={t("transactions.noteDialogTitle")}
      >
        <p className="whitespace-pre-wrap text-sm text-text-primary">
          {noteTransaction?.notes}
        </p>
      </Dialog>
    </>
  );
}
