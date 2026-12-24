import { useEffect, useId, useRef, useState } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { useTranslation } from "@/lib/i18n";

interface QrScannerProps {
  onScan: (text: string) => void;
  active: boolean;
}

/** Camera QR reader for Russian fiscal receipt barcodes (t=&s=&fn=&i=&fp=&n=). */
export function QrScanner({ onScan, active }: QrScannerProps) {
  const { t } = useTranslation();
  const elementId = useId().replace(/:/g, "");
  const scannerRef = useRef<Html5Qrcode | null>(null);
  const onScanRef = useRef(onScan);
  const [error, setError] = useState<string | null>(null);
  const handledRef = useRef(false);

  useEffect(() => {
    onScanRef.current = onScan;
  }, [onScan]);

  useEffect(() => {
    if (!active) {
      handledRef.current = false;
      const scanner = scannerRef.current;
      scannerRef.current = null;
      if (scanner?.isScanning) {
        void scanner.stop().catch(() => undefined);
      }
      return;
    }

    handledRef.current = false;
    const scanner = new Html5Qrcode(elementId);
    scannerRef.current = scanner;
    setError(null);

    void scanner
      .start(
        { facingMode: "environment" },
        { fps: 8, qrbox: { width: 240, height: 240 } },
        (decoded) => {
          if (handledRef.current) return;
          handledRef.current = true;
          onScanRef.current(decoded);
          void scanner.stop().catch(() => undefined);
        },
        () => undefined,
      )
      .catch(() => {
        setError(t("transactions.receipt.cameraError"));
      });

    return () => {
      if (scanner.isScanning) {
        void scanner.stop().catch(() => undefined);
      }
      scannerRef.current = null;
    };
  }, [active, elementId, t]);

  return (
    <div className="space-y-2">
      <div
        id={elementId}
        className="overflow-hidden rounded-lg bg-black/80 [&_video]:max-h-[55vh] [&_video]:w-full [&_video]:object-cover"
      />
      {error && <p className="text-sm text-danger">{error}</p>}
    </div>
  );
}
