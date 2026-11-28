"use client";

import { useJson } from "../../core/data";
import { Loadable } from "../../ui/States";
import { ChangelogCard } from "./ChangelogCard";
import type { UpdatePayload } from "./types";
import { useUpdateActions } from "./useUpdateActions";
import { VersionCard } from "./VersionCard";

function UpdateContent({ data, reload }: { data: UpdatePayload; reload: () => void }) {
  const actions = useUpdateActions(data, reload);
  return (
    <div className="grid items-start gap-6 xl:grid-cols-2">
      <VersionCard actions={actions} reload={reload} />
      <ChangelogCard changelog={actions.view.changelog} />
    </div>
  );
}

/** «آپدیت»: version check against the channel, migration preflight, running the update and the restart wait. */
export function UpdateView() {
  const state = useJson<UpdatePayload>("/api/panel/system/update?force=1");
  return (
    <Loadable state={state} rows={4}>
      {(data) => <UpdateContent data={data} reload={state.reload} />}
    </Loadable>
  );
}
