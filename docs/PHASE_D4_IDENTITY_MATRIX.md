# Identity Matrix (operators)

**Audience:** Operators / Owner
**Binding:** Web and Telegram Bot use the **same role boundaries**; shop ACL is shared; PG management on Bot is Owner only.

---

## Who can sign in

| Actor | Web login | Shop (Web + Bot) | PasarGuard client | Telegram Bot |
|-------|-----------|------------------|-------------------|--------------|
| Owner | `web_admin.json` → `role=admin` | Full | Main admin `get_pg()` (env) | `ADMIN_IDS` on the main bot |
| Reseller (shop) | `ResellerProfile` | `web_permissions` | None: every shop delivers under the main admin | Shop menus on the **shop bot**; credentials UX on the main bot |
| Shop `bot_admin_ids` | No separate web login | Owner’s shop keys on the shop bot | None | Telegram assistants only |

There is no other account kind. A session cookie or bot identity that still claims a removed role
(`principal`, `pg_staff`) is treated as unknown and signed out; it is never upgraded.

---

## Important separations (not bugs)

1. **Web Owner ≠ Bot admin automatically**
   Putting someone in `ADMIN_IDS` does not create a web login, and vice versa. Configure both if the same person needs both channels.

2. **Shops have no PasarGuard access**
   Bot shop tools cover orders/plans/tickets/etc. PasarGuard users, nodes and hosts are managed in the PasarGuard panel (or, for the Owner, from the bot).

3. **`bot_permissions` column**
   Written as a mirror of `web_permissions`. Authorization **reads** `web_permissions` only.

4. **Synthetic Telegram IDs**
   Some older provisioned resellers have negative internal `telegram_id`s. Notifications skip them; they are not real Telegram users.

---

## Where to change credentials

| Role | Path |
|------|------|
| Owner web | `/security` (does not change env `PG_PASSWORD` by default) |
| Reseller | `/security` or Owner reseller edit |
