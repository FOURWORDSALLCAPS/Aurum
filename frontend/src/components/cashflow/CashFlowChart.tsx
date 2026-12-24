import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  formatCurrency,
  formatSignedCurrency,
  getIntlLocale,
} from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { CashFlowResponse } from "@/types";

interface CashFlowChartProps {
  cashFlow: CashFlowResponse | undefined;
  isLoading: boolean;
}

function monthKey(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}-01`;
}

function formatMonthLabel(key: string, short = false): string {
  return new Intl.DateTimeFormat(getIntlLocale(), {
    month: short ? "short" : "short",
    year: short ? undefined : "numeric",
  }).format(new Date(`${key}T00:00:00`));
}

interface ChartPoint {
  key: string;
  income: number;
  expense: number;
  net: number;
  setAside: number;
}

function ChartTooltip({
  active,
  payload,
  incomeLabel,
  expenseLabel,
  netLabel,
  setAsideLabel,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartPoint }>;
  incomeLabel: string;
  expenseLabel: string;
  netLabel: string;
  setAsideLabel: string;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-surface-1 px-3 py-2 text-sm shadow-md">
      <p className="text-text-muted">{formatMonthLabel(point.key)}</p>
      <p className="text-success">
        {incomeLabel}: {formatCurrency(point.income)}
      </p>
      <p className="text-danger">
        {expenseLabel}: {formatCurrency(point.expense)}
      </p>
      <p className="font-medium text-text-primary">
        {netLabel}: {formatSignedCurrency(point.net)}
      </p>
      <p className="text-text-secondary">
        {setAsideLabel}: {formatSignedCurrency(point.setAside)}
      </p>
    </div>
  );
}

export function CashFlowChart({ cashFlow, isLoading }: CashFlowChartProps) {
  const { t } = useTranslation();
  const incomeLabel = t("cashFlow.income");
  const expenseLabel = t("cashFlow.expense");
  const netLabel = t("cashFlow.net");
  const setAsideLabel = t("cashFlow.setAside");

  const chartData: ChartPoint[] =
    cashFlow?.points.map((point) => ({
      key: monthKey(point.year, point.month),
      income: Number(point.income),
      expense: Number(point.expense),
      net: Number(point.net),
      setAside: Number(point.set_aside),
    })) ?? [];

  // Always show readable month ticks — denser labels only when few months.
  const showEveryMonth = chartData.length <= 14;
  const monthTicks = showEveryMonth
    ? chartData.map((point) => point.key)
    : chartData
        .filter((_, index) => index % 3 === 0 || index === chartData.length - 1)
        .map((p) => p.key);

  return (
    <Card>
      <CardHeader className="items-start">
        <div>
          <CardTitle>{t("nav.cashFlow")}</CardTitle>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-text-primary sm:text-[28px]">
            {isLoading || !cashFlow
              ? "…"
              : formatSignedCurrency(cashFlow.total_net)}
          </p>
          {cashFlow && (
            <p className="mt-1 text-sm">
              <span className="font-medium text-success">
                {incomeLabel} {formatCurrency(cashFlow.total_income)}
              </span>
              <span className="text-text-muted"> · </span>
              <span className="font-medium text-danger">
                {expenseLabel} {formatCurrency(cashFlow.total_expense)}
              </span>
              <span className="text-text-muted"> · </span>
              <span className="font-medium text-text-primary">
                {t("cashFlow.totalSetAside")}{" "}
                {formatSignedCurrency(cashFlow.total_set_aside)}
              </span>
            </p>
          )}
        </div>
      </CardHeader>
      <CardContent>
        <div className="h-56 w-full sm:h-72">
          {isLoading || !cashFlow || chartData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-sm text-text-muted">
              {isLoading ? t("common.loading") : t("cashFlow.noData")}
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={chartData}
                margin={{ top: 8, right: 4, bottom: 0, left: 4 }}
              >
                <CartesianGrid
                  vertical={false}
                  stroke="var(--gridline)"
                  strokeDasharray="3 3"
                />
                <XAxis
                  dataKey="key"
                  type="category"
                  ticks={monthTicks}
                  tickFormatter={(value: string) =>
                    showEveryMonth
                      ? formatMonthLabel(value, true)
                      : value.slice(5, 7) === "01"
                        ? value.slice(0, 4)
                        : formatMonthLabel(value, true)
                  }
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                  interval={0}
                  minTickGap={8}
                />
                <YAxis hide />
                <Tooltip
                  content={
                    <ChartTooltip
                      incomeLabel={incomeLabel}
                      expenseLabel={expenseLabel}
                      netLabel={netLabel}
                      setAsideLabel={setAsideLabel}
                    />
                  }
                  cursor={{ fill: "var(--surface-2)" }}
                />
                <Legend
                  verticalAlign="top"
                  height={28}
                  formatter={(value) => {
                    if (value === "income") return incomeLabel;
                    if (value === "expense") return expenseLabel;
                    if (value === "net") return netLabel;
                    return value;
                  }}
                  wrapperStyle={{ fontSize: 12, color: "var(--text-muted)" }}
                />
                <Bar
                  dataKey="income"
                  fill="var(--success)"
                  radius={[2, 2, 0, 0]}
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="expense"
                  fill="var(--danger)"
                  radius={[2, 2, 0, 0]}
                  isAnimationActive={false}
                />
                <Line
                  type="monotone"
                  dataKey="net"
                  stroke="var(--text-primary)"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          )}
        </div>

        {chartData.length > 0 && (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm">
              <thead>
                <tr className="border-b border-gridline text-xs uppercase tracking-wide text-text-muted">
                  <th className="py-2 pr-3 font-semibold">
                    {t("cashFlow.tableMonth")}
                  </th>
                  <th className="py-2 pr-3 text-right font-semibold">
                    {incomeLabel}
                  </th>
                  <th className="py-2 pr-3 text-right font-semibold">
                    {expenseLabel}
                  </th>
                  <th className="py-2 pr-3 text-right font-semibold">
                    {netLabel}
                  </th>
                  <th className="py-2 pr-3 text-right font-semibold">
                    {t("cashFlow.tableDeltaNet")}
                  </th>
                  <th className="py-2 text-right font-semibold">
                    {setAsideLabel}
                  </th>
                </tr>
              </thead>
              <tbody>
                {chartData.map((point, index) => {
                  const prevNet = index > 0 ? chartData[index - 1].net : null;
                  const deltaNet =
                    prevNet === null ? null : point.net - prevNet;
                  return (
                    <tr
                      key={point.key}
                      className="border-b border-gridline/60 last:border-0"
                    >
                      <td className="py-2 pr-3 text-text-primary">
                        {formatMonthLabel(point.key)}
                      </td>
                      <td className="py-2 pr-3 text-right tabular-nums text-success">
                        {formatCurrency(point.income)}
                      </td>
                      <td className="py-2 pr-3 text-right tabular-nums text-danger">
                        {formatCurrency(point.expense)}
                      </td>
                      <td className="py-2 pr-3 text-right tabular-nums text-text-primary">
                        {formatSignedCurrency(point.net)}
                      </td>
                      <td
                        className={`py-2 pr-3 text-right tabular-nums ${
                          deltaNet === null
                            ? "text-text-muted"
                            : deltaNet >= 0
                              ? "text-success"
                              : "text-danger"
                        }`}
                      >
                        {deltaNet === null
                          ? "—"
                          : formatSignedCurrency(deltaNet)}
                      </td>
                      <td className="py-2 text-right tabular-nums text-text-secondary">
                        {formatSignedCurrency(point.setAside)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
