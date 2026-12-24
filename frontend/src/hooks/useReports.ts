import { useQuery } from "@tanstack/react-query";
import {
  fetchCategoryRanking,
  fetchCategorySpendingReport,
} from "@/api/reports";
import type { CategoryKind } from "@/types";

export function useCategorySpendingReport(
  categoryId: number | null,
  startDate?: string,
  endDate?: string,
  compare = false,
) {
  return useQuery({
    queryKey: [
      "category-spending-report",
      categoryId,
      startDate,
      endDate,
      compare,
    ],
    queryFn: () =>
      fetchCategorySpendingReport(
        categoryId as number,
        startDate,
        endDate,
        compare,
      ),
    enabled: categoryId !== null,
  });
}

export function useCategoryRanking(
  kind: CategoryKind,
  startDate?: string,
  endDate?: string,
  compare = false,
) {
  return useQuery({
    queryKey: ["category-ranking", kind, startDate, endDate, compare],
    queryFn: () => fetchCategoryRanking(kind, startDate, endDate, compare),
  });
}
