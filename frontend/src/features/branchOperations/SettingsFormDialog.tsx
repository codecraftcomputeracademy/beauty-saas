import type { FormEvent, ReactNode } from "react";
import { Dialog, Feedback, primary, secondary } from "../clients/customerUi";

type SettingsFormDialogProps = {
  title: string;
  busy: boolean;
  error: string;
  onCancel: () => void;
  onSubmit: (event: FormEvent) => void;
  children: ReactNode;
};

export default function SettingsFormDialog({
  title, busy, error, onCancel, onSubmit, children,
}: SettingsFormDialogProps) {
  return (
    <div className="[&>dialog]:max-w-xl">
      <Dialog title={title} close={onCancel} busy={busy}>
        <form className="space-y-4" onSubmit={onSubmit}>
          <fieldset className="min-w-0 space-y-4" disabled={busy}>
            {children}
          </fieldset>
          <Feedback error={error} />
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button type="button" className={secondary} disabled={busy} onClick={onCancel}>
              Cancel
            </button>
            <button type="submit" className={primary} disabled={busy}>
              {busy ? "Saving…" : "Save"}
            </button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
