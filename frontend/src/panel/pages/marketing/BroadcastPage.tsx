"use client";

import { GroupMessagePage, OWNER_DATA_PATH } from "./groupMessage/GroupMessagePage";

/** The platform owner's group messages (/broadcast). */
export function BroadcastPage() {
  return <GroupMessagePage dataPath={OWNER_DATA_PATH} />;
}
