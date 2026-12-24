import { useState } from "react";
import { MonthSelector } from "@/components/layout/MonthSelector";
import { YearSelector } from "@/components/layout/YearSelector";
import { PillSelector } from "@/components/layout/PillSelector";
import { StatCard, type StatDelta } from "@/components/dashboard/StatCard";
import { SpendingByCategoryCard } from "@/components/dashboard/SpendingByCategoryCard";
import { MoneyMovesCard } from "@/components/dashboard/MoneyMovesCard";
import { DashboardSignalsCard } from "@/components/dashboard/DashboardSignalsCard";
import { RecentTransactionsCard } from "@/components/dashboard/RecentTransactionsCard";
import { AlertBanner } from "@/components/insights/AlertBanner";
import { useDashboardSummary } from "@/hooks/useDashboard";
import { useTransactionYears } from "@/hooks/useTransactions";
import { deltaTone, formatDeltaPercent, percentDelta } from "@/lib/deltas";
import { formatCurrency, formatSignedCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import type { PeriodSnapshot } from "@/types";

type BreakdownTab = "expense" | "income";

function formatPercent(value: number): string {
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(0)}%`;
}

function buildDelta(
  current: number,
  snapshot: PeriodSnapshot | null | undefined,
  field: keyof PeriodSnapshot,
  t: ReturnType<typeof useTranslation>["t"],
  key: "dashboard.deltaVsPrevMonth" | "dashboard.deltaVsLastYear",
  invert = false,
): StatDelta | null {
  if (!snapshot) return null;
  const previous = Number(snapshot[field]);
  const delta = percentDelta(current, previous);
  const formatted = formatDeltaPercent(delta);
  if (formatted === null) {
    return { label: t("dashboard.deltaNoBaseline"), tone: "default" };
  }
  return {
    label: t(key, { value: formatted }),
    tone: deltaTone(delta, invert),
  };
}

export function DashboardPage() {
  const { t } = useTranslation();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [breakdownTab, setBreakdownTab] = useState<BreakdownTab>("expense");
  const { data: years } = useTransactionYears();

  const { data, isLoading, isError } = useDashboardSummary(year, month);
  const rate = data?.savings_rate ?? null;

  const income = Number(data?.real_income ?? 0);
  const spent = Number(data?.spent ?? 0);
  const net = Number(data?.net ?? 0);
  const setAside = Number(data?.set_aside ?? 0);

  const TAB_OPTIONS: Array<{ value: BreakdownTab; label: string }> = [
    { value: "expense", label: t("dashboard.tabExpense") },
    { value: "income", label: t("dashboard.tabIncome") },
  ];

  return (
    <div className="space-y-5">
      <AlertBanner excludeKeys={["risky_allocation_exceeded"]} />

      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <MonthSelector month={month} onChange={setMonth} />
        </div>
        <YearSelector
          years={years ?? [now.getFullYear()]}
          year={year}
          onChange={setYear}
        />
      </div>

      {isError && (
        <p className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {t("dashboard.errorLoading")}
        </p>
      )}

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        <StatCard
          label={t("dashboard.statRealIncomeLabel")}
          value={isLoading ? "…" : formatCurrency(income)}
          caption={t("dashboard.statRealIncomeCaption")}
          delta={buildDelta(
            income,
            data?.previous_month,
            "real_income",
            t,
            "dashboard.deltaVsPrevMonth",
          )}
          secondaryDelta={buildDelta(
            income,
            data?.same_month_last_year,
            "real_income",
            t,
            "dashboard.deltaVsLastYear",
          )}
          tone="success"
        />
        <StatCard
          label={t("dashboard.statSpentLabel")}
          value={isLoading ? "…" : formatCurrency(spent)}
          caption={t("dashboard.statSpentCaption")}
          delta={buildDelta(
            spent,
            data?.previous_month,
            "spent",
            t,
            "dashboard.deltaVsPrevMonth",
            true,
          )}
          secondaryDelta={buildDelta(
            spent,
            data?.same_month_last_year,
            "spent",
            t,
            "dashboard.deltaVsLastYear",
            true,
          )}
          tone="danger"
        />
        <StatCard
          label={t("dashboard.statNetLabel")}
          value={isLoading ? "…" : formatSignedCurrency(net)}
          caption={t("dashboard.statNetCaption")}
          delta={buildDelta(
            net,
            data?.previous_month,
            "net",
            t,
            "dashboard.deltaVsPrevMonth",
          )}
          secondaryDelta={buildDelta(
            net,
            data?.same_month_last_year,
            "net",
            t,
            "dashboard.deltaVsLastYear",
          )}
          tone={net >= 0 ? "success" : "danger"}
        />
        <StatCard
          label={t("dashboard.statSavingsRateLabel")}
          value={isLoading ? "…" : rate === null ? "—" : formatPercent(rate)}
          caption={t("dashboard.statSavingsRateCaption")}
          tone={rate === null ? "default" : rate >= 0 ? "success" : "danger"}
        />
        <StatCard
          label={t("dashboard.statSetAsideLabel")}
          value={isLoading ? "…" : formatSignedCurrency(setAside)}
          caption={t("dashboard.statSetAsideCaption")}
          delta={buildDelta(
            setAside,
            data?.previous_month,
            "set_aside",
            t,
            "dashboard.deltaVsPrevMonth",
          )}
          secondaryDelta={buildDelta(
            setAside,
            data?.same_month_last_year,
            "set_aside",
            t,
            "dashboard.deltaVsLastYear",
          )}
          tone={setAside >= 0 ? "success" : "danger"}
        />
      </div>

      <div className="flex justify-start">
        <PillSelector
          options={TAB_OPTIONS}
          value={breakdownTab}
          onChange={setBreakdownTab}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
        {breakdownTab === "expense" ? (
          <SpendingByCategoryCard
            title={t("dashboard.spendingByCategoryTitle")}
            emptyMessage={t("dashboard.noExpensesThisMonth")}
            items={data?.spending_by_category ?? []}
            centerTotal={spent}
          />
        ) : (
          <SpendingByCategoryCard
            title={t("dashboard.incomeByCategoryTitle")}
            emptyMessage={t("dashboard.noIncomeThisMonth")}
            items={data?.income_by_category ?? []}
            centerTotal={income}
          />
        )}
        <div className="space-y-4">
          <MoneyMovesCard
            setAside={data?.set_aside ?? 0}
            transferredOut={data?.transferred_out ?? 0}
            isLoading={isLoading}
          />
          <RecentTransactionsCard year={year} month={month} />
        </div>
      </div>

      <DashboardSignalsCard />
    </div>
  );
}
