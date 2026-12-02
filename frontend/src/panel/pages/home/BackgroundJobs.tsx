"use client";

/** The owner's «کارهای پس‌زمینه» card: the busiest scheduled jobs of this process since it started. */

import { Table } from "@heroui/react";

import { fa } from "../../core/format";
import { Ltr } from "../../ui/Data";
import { WithHeavyTag } from "../../ui/HeavyTag";
import { GlassSection } from "../../ui/Page";
import type { JobUsage } from "./types";

const NOTE = "از آخرین راه‌اندازی ربات، پرکارترین‌ها بالاتر؛ زمان‌ها به میلی‌ثانیه است. «خطا» یعنی اجرایی که در آن خطایی ثبت شد، حتی اگر کار ادامه پیدا کرد.";
const EMPTY = "هنوز کاری از آخرین راه‌اندازی اجرا نشده.";

function FailureCell({ job }: { job: JobUsage }) {
  return (
    <>
      <Ltr>{fa(job.failures)}</Ltr>
      {job.overlaps ? (
        <span className="text-muted">
          {" · "}
          <Ltr>{fa(job.overlaps)}</Ltr> هم‌پوشانی
        </span>
      ) : null}
    </>
  );
}

export function BackgroundJobs({ jobs }: { jobs: JobUsage[] }) {
  return (
    <GlassSection title="کارهای پس‌زمینه" description={jobs.length ? NOTE : undefined}>
      {jobs.length ? (
        <Table>
          <Table.ScrollContainer>
            <Table.Content aria-label="کارهای پس‌زمینه" className="min-w-[320px]">
              <Table.Header>
                <Table.Column isRowHeader>کار</Table.Column>
                <Table.Column className="hidden sm:table-cell">اجرا</Table.Column>
                <Table.Column>میانگین</Table.Column>
                <Table.Column className="hidden sm:table-cell">بیشترین</Table.Column>
                <Table.Column>خطا</Table.Column>
              </Table.Header>
              <Table.Body>
                {jobs.map((job) => (
                  <Table.Row key={job.job_id} id={job.job_id}>
                    <Table.Cell>{job.is_heavy ? <WithHeavyTag>{job.label}</WithHeavyTag> : job.label}</Table.Cell>
                    <Table.Cell className="hidden sm:table-cell">
                      <Ltr>{fa(job.runs)}</Ltr>
                    </Table.Cell>
                    <Table.Cell>
                      <Ltr>{fa(job.average_ms)}</Ltr>
                    </Table.Cell>
                    <Table.Cell className="hidden sm:table-cell">
                      <Ltr>{fa(job.max_ms)}</Ltr>
                    </Table.Cell>
                    <Table.Cell>
                      <FailureCell job={job} />
                    </Table.Cell>
                  </Table.Row>
                ))}
              </Table.Body>
            </Table.Content>
          </Table.ScrollContainer>
        </Table>
      ) : (
        <p className="rounded-lg bg-default/50 px-4 py-8 text-center text-sm text-muted">{EMPTY}</p>
      )}
    </GlassSection>
  );
}
