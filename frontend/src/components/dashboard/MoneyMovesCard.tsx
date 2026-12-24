import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { formatCurrency, formatSignedCurrency } from "@/lib/format";
import { useTranslation } from "@/lib/i18n";

interface MoneyMovesCardProps {
  setAside: string | number;
  transferredOut: string | number;
  isLoading?: boolean;
}

/** Separates P&L from internal moves: set aside vs gross transfer volume. */
export function MoneyMovesCard({
  setAside,
  transferredOut,
  isLoading,
}: MoneyMovesCardProps) {
  const { t } = useTranslation();
  const setAsideNum = Number(setAside);
  const transfersNum = Number(transferredOut);

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("dashboard.moneyMovesTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-lg border border-border bg-surface-2/40 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
              {t("dashboard.moneyMovesSetAside")}
            </p>
            <p
              className={`mt-1 text-xl font-semibold tabular-nums ${
                setAsideNum >= 0 ? "text-success" : "text-danger"
              }`}
            >
              {isLoading ? "…" : formatSignedCurrency(setAsideNum)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-surface-2/40 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
              {t("dashboard.moneyMovesTransfers")}
            </p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-text-primary">
              {isLoading ? "…" : formatCurrency(transfersNum)}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
