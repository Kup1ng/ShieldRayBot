/** What the edit form posts to /resellers/{id}/edit, with the exact field names of the old form. */

import { formatIdList } from "./idList";

export type EditFormState = {
  perms: string[];
  webPassword: string;
  botAdminIds: string[];
  isActive: boolean;
};

export type EditFields = Record<string, string | boolean>;

export function buildEditFields(form: EditFormState): EditFields {
  const fields: EditFields = {
    bot_admin_ids: formatIdList(form.botAdminIds),
    is_active: form.isActive,
  };
  for (const key of form.perms) fields[`perm_${key}`] = true;
  // An empty password keeps the current one.
  if (form.webPassword.trim()) fields.web_password = form.webPassword.trim();
  return fields;
}

/** After a handler answered: stay on this edit page, or follow its redirect to the list. */
export function nextStep(location: string | undefined, shopId: number): "stay" | "leave" {
  if (!location || !location.startsWith("/resellers") || location.startsWith("//")) return "stay";
  const query = new URLSearchParams(location.split("?")[1] ?? "");
  return query.get("edit") === String(shopId) ? "stay" : "leave";
}
