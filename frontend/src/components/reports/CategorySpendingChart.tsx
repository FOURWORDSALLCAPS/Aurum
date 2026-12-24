import type { ReactNode } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { formatCurrency, getIntlLocale, pluralizeRu } from "@/lib/format";
import { deltaTone, formatDeltaPercent, percentDelta } from "@/lib/deltas";
import { useTranslation, type Language } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { CategorySpendingReport } from "@/types";

interface CategorySpendingChartProps {
  report: CategorySpendingReport | undefined;
  isLoading: boolean;
  invertDelta?: boolean;
  budgetStrip?: ReactNode;
}

function monthKey(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}-01`;
}

function formatMonthLabel(key: string): string {
  return new Intl.DateTimeFormat(getIntlLocale(), {
    month: "short",
    year: "numeric",
  }).format(new Date(`${key}T00:00:00`));
}

function transactionsCountLabel(count: number, language: Language): string {
  if (language === "ru")
    return pluralizeRu(count, "транзакция", "транзакции", "транзакций");
  return count === 1 ? "transaction" : "transactions";
}

/** Year ticks when multi-year; otherwise every-other-month for readability. */
function computeTicks(keys: string[]): string[] {
  if (keys.length < 2) return keys;
  const startYear = Number(keys[0].slice(0, 4));
  const endYear = Number(keys[keys.length - 1].slice(0, 4));
  if (startYear !== endYear) {
    const ticks: string[] = [];
    for (let year = startYear + 1; year <= endYear; year++) {
      const jan = `${year}-01-01`;
      if (keys.includes(jan)) ticks.push(jan);
    }
    return ticks.length > 0 ? ticks : keys.filter((_, i) => i % 3 === 0);
  }
  if (keys.length <= 12) return keys;
  return keys.filter((_, i) => i % 2 === 0 || i === keys.length - 1);
}

function ChartTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: { key: string; amount: number } }>;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-surface-1 px-3 py-2 text-sm shadow-md">
      <p className="text-text-muted">{formatMonthLabel(point.key)}</p>
      <p className="font-medium text-text-primary">
        {formatCurrency(point.amount)}
      </p>
    </div>
  );
}

export function CategorySpendingChart({
  report,
  isLoading,
  invertDelta = true,
  budgetStrip,
}: CategorySpendingChartProps) {
  const { t, language } = useTranslation();
  const chartData =
    report?.series.map((point) => ({
      key: monthKey(point.year, point.month),
      amount: Number(point.amount),
    })) ?? [];
  const ticks = computeTicks(chartData.map((point) => point.key));

  const previous = report?.previous;
  const compareDelta =
    previous != null
      ? percentDelta(
          Number(report?.total_amount ?? 0),
          Number(previous.total_amount),
        )
      : null;
  const compareLabel = formatDeltaPercent(compareDelta);
  const compareTone = deltaTone(compareDelta, invertDelta);

  return (
    <Card>
      <CardHeader className="items-start">
        <div className="w-full">
          <CardTitle>
            {report
              ? translateCategoryName(report.category_name)
              : t("reports.defaultChartTitle")}
          </CardTitle>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-text-primary sm:text-[28px]">
            {isLoading || !report ? "…" : formatCurrency(report.total_amount)}
          </p>
          {report && (
            <p className="mt-1 text-sm text-text-muted">
              {t("reports.averagePerMonth", {
                amount: formatCurrency(report.average_per_month),
              })}{" "}
              · {report.transaction_count}{" "}
              {transactionsCountLabel(report.transaction_count, language)}
              {compareLabel && (
                <>
                  {" · "}
                  <span
                    className={
                      compareTone === "success"
                        ? "text-success"
                        : compareTone === "danger"
                          ? "text-danger"
                          : "text-text-muted"
                    }
                  >
                    {t("reports.compareVsPrevious", { value: compareLabel })}
                  </span>
                </>
              )}
            </p>
          )}
          {budgetStrip}
        </div>
      </CardHeader>
      <CardContent>
        <div className="h-56 w-full sm:h-64">
          {isLoading || !report || chartData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-sm text-text-muted">
              {isLoading ? t("common.loading") : t("reports.noDataForPeriod")}
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartData}
                margin={{ top: 8, right: 4, bottom: 0, left: 4 }}
              >
                <XAxis
                  dataKey="key"
                  type="category"
                  ticks={ticks}
                  tickFormatter={(value: string) =>
                    ticks.length <= 12
                      ? formatMonthLabel(value)
                      : value.slice(0, 4)
                  }
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                  interval={0}
                  minTickGap={4}
                />
                <Tooltip
                  content={<ChartTooltip />}
                  cursor={{ fill: "var(--surface-2)" }}
                />
                <Bar
                  dataKey="amount"
                  fill={report.category_color}
                  radius={[2, 2, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
        {chartData.length > 1 && (
          <div className="mt-2 flex justify-between text-xs text-text-muted">
            <span>{formatMonthLabel(chartData[0].key)}</span>
            <span>{formatMonthLabel(chartData[chartData.length - 1].key)}</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
