"use client";

import { Button } from "@heroui/react";
import { useState } from "react";

import { usePending } from "../../core/actions";
import { FormModal, TextInput } from "../../ui/Fields";
import type { StatusLine } from "./types";

const LATIN_PHRASE = /^[\x20-\x7e]+$/;

function PhraseForm({ line, onClose, onSubmit }: { line: StatusLine; onClose: () => void; onSubmit: (line: StatusLine, typed: string) => Promise<void> }) {
  const [typed, setTyped] = useState("");
  const { pending, track } = usePending();
  const matches = typed === line.confirm_phrase;
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (matches) void track(() => onSubmit(line, typed));
      }}
    >
      <TextInput label={`برای تأیید بنویسید: ${line.confirm_phrase}`} value={typed} onChange={setTyped} ltr={LATIN_PHRASE.test(line.confirm_phrase)} disabled={pending} />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" className="!h-10 !rounded-lg" isDisabled={pending} onPress={onClose}>
          انصراف
        </Button>
        <Button type="submit" variant="danger" className="!h-10 !rounded-lg" isPending={pending} isDisabled={!matches}>
          {line.confirm_label}
        </Button>
      </div>
    </form>
  );
}

/** The confirmation of a line that must not run by accident: the owner types the word first. */
export function PhraseDialog({ line, onClose, onSubmit }: { line: StatusLine | null; onClose: () => void; onSubmit: (line: StatusLine, typed: string) => Promise<void> }) {
  return (
    <FormModal isOpen={line !== null} onOpenChange={(open) => !open && onClose()} title={line?.confirm_title ?? ""} description={line?.confirm} size="md">
      {line ? <PhraseForm key={line.key} line={line} onClose={onClose} onSubmit={onSubmit} /> : null}
    </FormModal>
  );
}
