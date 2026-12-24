import { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import { Dialog } from "@/components/ui/Dialog";
import { Input } from "@/components/ui/Input";
import { translateCategoryName } from "@/lib/categoryLabels";
import { useTranslation } from "@/lib/i18n";
import type { Category } from "@/types";

interface ReceiptCategoryPickerProps {
  open: boolean;
  onClose: () => void;
  categories: Category[];
  selectedId: number | null;
  onSelect: (categoryId: number | null) => void;
}

/** Searchable expense-category picker for the receipt review step. */
export function ReceiptCategoryPicker({
  open,
  onClose,
  categories,
  selectedId,
  onSelect,
}: ReceiptCategoryPickerProps) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) return;
    setQuery("");
  }, [open]);

  const parents = useMemo(() => {
    const byId = new Map(categories.map((c) => [c.id, c]));
    return categories.map((category) => {
      const parent =
        category.parent_id != null ? byId.get(category.parent_id) : null;
      const label = parent
        ? `${translateCategoryName(parent.name)} → ${translateCategoryName(category.name)}`
        : translateCategoryName(category.name);
      return { category, label };
    });
  }, [categories]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return parents;
    return parents.filter(({ label, category }) => {
      return (
        label.toLowerCase().includes(q) ||
        category.name.toLowerCase().includes(q) ||
        translateCategoryName(category.name).toLowerCase().includes(q)
      );
    });
  }, [parents, query]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t("transactions.receipt.pickCategoryTitle")}
    >
      <div className="space-y-3">
        <div className="relative">
          <Search
            size={16}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-muted"
          />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("transactions.receipt.categorySearchPlaceholder")}
            className="pl-9"
            autoComplete="off"
            autoFocus
          />
        </div>

        <ul className="max-h-[50vh] space-y-1 overflow-y-auto">
          <li>
            <button
              type="button"
              className={`flex w-full items-center rounded-lg px-3 py-2.5 text-left text-sm hover:bg-surface-2 ${
                selectedId == null
                  ? "bg-surface-2 font-medium"
                  : "text-text-muted"
              }`}
              onClick={() => {
                onSelect(null);
                onClose();
              }}
            >
              {t("transactions.receipt.pickCategory")}
            </button>
          </li>
          {filtered.map(({ category, label }) => (
            <li key={category.id}>
              <button
                type="button"
                className={`flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm hover:bg-surface-2 ${
                  selectedId === category.id ? "bg-surface-2 font-medium" : ""
                }`}
                onClick={() => {
                  onSelect(category.id);
                  onClose();
                }}
              >
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: category.color }}
                  aria-hidden
                />
                <span className="min-w-0 truncate">{label}</span>
              </button>
            </li>
          ))}
          {filtered.length === 0 && (
            <li className="px-3 py-4 text-sm text-text-muted">
              {t("transactions.receipt.categorySearchEmpty")}
            </li>
          )}
        </ul>
      </div>
    </Dialog>
  );
}
