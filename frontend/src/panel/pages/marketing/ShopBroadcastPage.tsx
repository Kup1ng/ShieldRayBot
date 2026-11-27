"use client";

import { GroupMessagePage, SHOP_DATA_PATH } from "./groupMessage/GroupMessagePage";

/** A shop's group messages to its own customers (/shop-broadcast). */
export function ShopBroadcastPage() {
  return <GroupMessagePage dataPath={SHOP_DATA_PATH} />;
}
