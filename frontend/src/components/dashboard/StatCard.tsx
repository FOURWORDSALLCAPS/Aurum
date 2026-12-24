import { Card } from "@/components/ui/Card";
import { cn } from "@/lib/utils";

export type StatDelta = {
  label: string;
  tone?: "default" | "success" | "danger";
};

interface StatCardProps {
  label: string;
  value: string;
  /** Static definition when no comparison is available. */
  caption?: string;
  /** MoM / primary comparison line — preferred over caption when present. */
  delta?: StatDelta | null;
  /** Secondary comparison (e.g. YoY), shown under the primary delta. */
  secondaryDelta?: StatDelta | null;
  tone?: "default" | "success" | "danger";
}

const TONE_CLASSES: Record<NonNullable<StatCardProps["tone"]>, string> = {
  default: "text-text-primary",
  success: "text-success",
  danger: "text-danger",
};

const DELTA_TONE_CLASSES: Record<NonNullable<StatDelta["tone"]>, string> = {
  default: "text-text-muted",
  success: "text-success",
  danger: "text-danger",
};

export function StatCard({
  label,
  value,
  caption,
  delta,
  secondaryDelta,
  tone = "default",
}: StatCardProps) {
  return (
    <Card className="p-4 sm:p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
        {label}
      </p>
      <p
        className={cn(
          "mt-1.5 text-2xl font-semibold tabular-nums sm:text-[28px]",
          TONE_CLASSES[tone],
        )}
      >
        {value}
      </p>
      {delta ? (
        <p
          className={cn(
            "mt-1 text-xs tabular-nums",
            DELTA_TONE_CLASSES[delta.tone ?? "default"],
          )}
        >
          {delta.label}
        </p>
      ) : caption ? (
        <p className="mt-1 text-xs text-text-muted">{caption}</p>
      ) : null}
      {secondaryDelta && (
        <p
          className={cn(
            "mt-0.5 text-xs tabular-nums",
            DELTA_TONE_CLASSES[secondaryDelta.tone ?? "default"],
          )}
        >
          {secondaryDelta.label}
        </p>
      )}
    </Card>
  );
}
