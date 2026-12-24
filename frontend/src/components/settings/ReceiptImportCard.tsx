import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { useReceiptStatus } from "@/hooks/useReceipts";
import { useTranslation } from "@/lib/i18n";

/** Shows whether AURUM_PROVERKACHEKA_TOKEN is present — never the secret itself. */
export function ReceiptImportCard() {
  const { t } = useTranslation();
  const { data, isLoading } = useReceiptStatus();

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("settings.receiptsTitle")}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-text-muted">
        {isLoading
          ? t("common.loading")
          : data?.configured
            ? t("settings.receiptsConfigured")
            : t("settings.receiptsNotConfigured")}
      </CardContent>
    </Card>
  );
}
