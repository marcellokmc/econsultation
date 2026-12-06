"use client";

import { FormDialog, type FieldDef } from "@/components/forms/form-dialog";
import { useToast } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { t } from "@/lib/i18n/fr";

const fields: FieldDef[] = [
  { name: "current_password", label: t.auth.currentPassword, type: "password", required: true, wide: true },
  { name: "new_password", label: t.auth.newPassword, type: "password", required: true, minLength: 10, hint: "10 caractères minimum", wide: true },
  { name: "confirm", label: t.auth.confirmPassword, type: "password", required: true, wide: true },
];

export function ChangePasswordDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const toast = useToast();
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t.auth.changePassword}
      fields={fields}
      size="sm"
      onSubmit={async (v) => {
        if (v.new_password !== v.confirm) throw new ApiError(422, "validation_failed", t.auth.passwordsMismatch);
        await api.post("/auth/change-password", { current_password: v.current_password, new_password: v.new_password });
        toast.success(t.auth.passwordChanged);
      }}
    />
  );
}
