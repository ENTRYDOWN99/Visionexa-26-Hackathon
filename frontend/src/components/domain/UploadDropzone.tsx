import { useRef, useState, type DragEvent } from "react";
import { FileUp, FileText, X } from "lucide-react";
import { formatBytes } from "../../lib/format";

export function UploadDropzone({
  file,
  onFileChange,
  disabled = false,
  error,
}: {
  file: File | null;
  onFileChange: (file: File | null) => void;
  disabled?: boolean;
  error?: string | null;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const acceptFile = (f: File | undefined) => {
    if (!f) return;
    onFileChange(f);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (disabled) return;
    acceptFile(e.dataTransfer.files?.[0]);
  };

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`relative rounded-xl border-2 border-dashed p-5 text-center transition-colors ${
          error
            ? "border-[#DC2626] bg-red-50/40"
            : dragging
              ? "border-[#0F766E] bg-[#E6F6F4]/60"
              : "border-[#CBD5E1] bg-[#F8FAFC] hover:border-[#94A3B8]"
        } ${disabled ? "opacity-60" : ""}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          disabled={disabled}
          onChange={(e) => acceptFile(e.target.files?.[0])}
          className="sr-only"
          aria-label="Choose PDF file"
        />

        {file ? (
          <div className="flex flex-col items-center gap-3 sm:flex-row sm:justify-between sm:text-left">
            <div className="flex min-w-0 items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#E6F6F4] text-[#0F2A33]">
                <FileText className="h-5 w-5" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-[#0F172A]">{file.name}</p>
                <p className="text-xs text-[#64748B] tabular-nums">{formatBytes(file.size)} · PDF</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                onFileChange(null);
                if (inputRef.current) inputRef.current.value = "";
              }}
              aria-label="Remove selected file"
              className="inline-flex min-h-[38px] items-center gap-1 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#334155] hover:bg-slate-50 cursor-pointer"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Remove</span>
            </button>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-white border border-[#E2E8F0] text-[#0F2A33]">
              <FileUp className="h-5 w-5" aria-hidden="true" />
            </span>
            <p className="text-sm font-medium text-[#0F172A]">
              Drag and drop a PDF here, or{" "}
              <button
                type="button"
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
                className="font-semibold text-[#0F766E] underline-offset-2 hover:underline cursor-pointer"
              >
                browse files
              </button>
            </p>
            <p className="text-xs text-[#64748B]">
              Uploads create an isolated <strong>draft</strong> version — live student answers stay untouched until you publish.
            </p>
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-1.5 text-xs font-medium text-[#DC2626]">
          {error}
        </p>
      )}
    </div>
  );
}
