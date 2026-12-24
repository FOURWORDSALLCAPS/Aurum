import { api } from "@/api/client";
import type {
  CategoryKind,
  CategoryRankingReport,
  CategorySpendingReport,
} from "@/types";

export function fetchCategorySpendingReport(
  categoryId: number,
  startDate?: string,
  endDate?: string,
  compare = false,
) {
  const params = new URLSearchParams({ category_id: String(categoryId) });
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  if (compare) params.set("compare", "true");
  return api.get<CategorySpendingReport>(
    `/reports/category-spending?${params.toString()}`,
  );
}

export function fetchCategoryRanking(
  kind: CategoryKind,
  startDate?: string,
  endDate?: string,
  compare = false,
) {
  const params = new URLSearchParams({ kind });
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  if (compare) params.set("compare", "true");
  return api.get<CategoryRankingReport>(
    `/reports/category-ranking?${params.toString()}`,
  );
}
