"use client";

import React, { useEffect } from "react";
import { AnimatedModal } from "./Motion";

interface ConfirmationDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "primary" | "critical";
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmationDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "primary",
  onConfirm,
  onCancel,
}: ConfirmationDialogProps) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onCancel]);

  return (
    <AnimatedModal open={open} onClose={onCancel} maxWidth="max-w-md">
      <div
        className="p-6 space-y-4"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
      >
        <div className="space-y-1.5">
          <h2 id="confirm-dialog-title" className="text-[15px] font-semibold text-on-surface">
            {title}
          </h2>
          <p className="text-[13px] text-text-secondary">{description}</p>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="px-3.5 py-2 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary transition-colors duration-150"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-3.5 py-2 rounded-[10px] text-xs font-medium text-on-primary transition-colors duration-150 ${
              tone === "critical"
                ? "bg-critical hover:bg-critical/90"
                : "bg-primary hover:bg-primary-hover"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </AnimatedModal>
  );
}
