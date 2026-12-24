import { Lightbulb, TrendingUp, TriangleAlert } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useAdvice } from "@/hooks/useAdvice";
import { formatCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";
import { translateCategoryName } from "@/lib/categoryLabels";
import type { AdviceItem } from "@/types";

const TONE_STYLES: Record<AdviceItem["tone"], string> = {
  positive: "border-success/30 bg-success/10 text-success",
  warning: "border-danger/30 bg-danger/10 text-danger",
  neutral: "border-border bg-surface-1 text-text-primary",
};

const TONE_ICONS: Record<AdviceItem["tone"], typeof Lightbulb> = {
  positive: TrendingUp,
  warning: TriangleAlert,
  neutral: Lightbulb,
};

const MAX_SIGNALS = 3;

function adviceMessage(
  item: AdviceItem,
  t: ReturnType<typeof useTranslation>["t"],
): string {
  switch (item.key) {
    case "rising_category":
      return t("advice.risingCategory", {
        category: translateCategoryName(String(item.params.category)),
        percent: item.params.percent,
        current: formatCurrency(Number(item.params.current)),
        average: formatCurrency(Number(item.params.average)),
      });
    case "unbudgeted_top_category":
      return t("advice.unbudgetedTopCategory", {
        category: translateCategoryName(String(item.params.category)),
        amount: formatCurrency(Number(item.params.amount)),
      });
    case "savings_rate_trend": {
      const diff = Number(item.params.diff);
      return t("advice.savingsRateTrend", {
        rate: item.params.rate,
        diff: `${diff > 0 ? "+" : ""}${diff}`,
      });
    }
    default:
      return item.key;
  }
}

/** Compact advice signals next to dashboard numbers — max 3, no empty card. */
export function DashboardSignalsCard() {
  const { t } = useTranslation();
  const { data, isLoading } = useAdvice();
  const items = (data?.items ?? []).slice(0, MAX_SIGNALS);

  if (isLoading || items.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("dashboard.signalsTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          {items.map((item) => {
            const Icon = TONE_ICONS[item.tone];
            return (
              <div
                key={item.key}
                className={`flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-sm ${TONE_STYLES[item.tone]}`}
              >
                <Icon size={15} className="mt-0.5 shrink-0" />
                <span>{adviceMessage(item, t)}</span>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
