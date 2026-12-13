import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button, Dialog, Field, Input, Segmented, Select, Textarea } from '@/components/ui'
import { useCreateApplication, useUpdateApplication } from './api'
import { ROLE_TYPES, STAGES } from './labels'
import { emptyForm, formFrom, isSentStage, toPatch, type ApplicationForm } from './pipeline'
import type { ApplicationOut, ApplicationStage, RoleType } from './types'

const FORM_ID = 'application-form'

function ApplicationFormBody({
  editing,
  onDone,
}: {
  editing?: ApplicationOut
  onDone: () => void
}) {
  const [form, setForm] = useState<ApplicationForm>(() =>
    editing ? formFrom(editing) : emptyForm(),
  )
  const create = useCreateApplication()
  const update = useUpdateApplication()
  const pending = create.isPending || update.isPending
  const set = <K extends keyof ApplicationForm>(key: K, value: ApplicationForm[K]) =>
    setForm((f) => ({ ...f, [key]: value }))

  const valid = form.company.trim() !== '' && form.role.trim() !== ''

  function submit(e?: FormEvent) {
    e?.preventDefault()
    if (!valid || pending) return
    if (editing) {
      const body = toPatch(form, editing)
      if (Object.keys(body).length === 0) return onDone()
      update.mutate({ id: editing.id, body }, { onSuccess: onDone })
    } else {
      const orNull = (s: string) => (s.trim() === '' ? null : s.trim())
      create.mutate(
        {
          company: form.company.trim(),
          role: form.role.trim(),
          role_type: form.role_type,
          stage: form.stage,
          priority: form.priority,
          deadline: orNull(form.deadline),
          next_action: orNull(form.next_action),
          url: orNull(form.url),
          notes: orNull(form.notes),
          applied_day: isSentStage(form.stage) ? orNull(form.applied_day) : null,
        },
        { onSuccess: onDone },
      )
    }
  }

  function onNotesKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <>
      <form id={FORM_ID} onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="Company">
            <Input
              autoFocus
              value={form.company}
              maxLength={120}
              onChange={(e) => set('company', e.target.value)}
            />
          </Field>
          <Field label="Role">
            <Input
              value={form.role}
              maxLength={160}
              onChange={(e) => set('role', e.target.value)}
            />
          </Field>
          <Field label="Role type">
            <Select
              options={ROLE_TYPES.map((r) => ({ value: r.value, label: r.label }))}
              value={form.role_type}
              onChange={(e) => set('role_type', e.target.value as RoleType)}
            />
          </Field>
          <Field label="Stage">
            <Select
              options={STAGES.map((s) => ({ value: s.value, label: s.label }))}
              value={form.stage}
              onChange={(e) => set('stage', e.target.value as ApplicationStage)}
            />
          </Field>
          <Field label="Priority (1 = top target)">
            <Segmented
              options={[
                { value: '1', label: '1' },
                { value: '2', label: '2' },
                { value: '3', label: '3' },
              ]}
              value={String(form.priority)}
              onChange={(v) => set('priority', Number(v))}
            />
          </Field>
          <Field label="Deadline">
            <Input
              type="date"
              value={form.deadline}
              onChange={(e) => set('deadline', e.target.value)}
            />
          </Field>
        </div>
        {!editing && isSentStage(form.stage) ? (
          <Field label="Applied on" hint="optional · defaults to today">
            <Input
              type="date"
              value={form.applied_day}
              onChange={(e) => set('applied_day', e.target.value)}
            />
          </Field>
        ) : null}
        <Field label="Next action">
          <Input
            value={form.next_action}
            maxLength={300}
            placeholder="e.g. Send CV to recruiter"
            onChange={(e) => set('next_action', e.target.value)}
          />
        </Field>
        <Field label="URL">
          <Input value={form.url} onChange={(e) => set('url', e.target.value)} />
        </Field>
        <Field
          label="Notes"
          hint={<span className="pointer-coarse:hidden">⌘/Ctrl+Enter saves</span>}
        >
          <Textarea
            value={form.notes}
            onChange={(e) => set('notes', e.target.value)}
            onKeyDown={onNotesKey}
          />
        </Field>
      </form>
      <div className="flex justify-end gap-2 pt-2">
        <Button type="submit" form={FORM_ID} variant="primary" disabled={!valid || pending}>
          {editing ? 'Save' : 'Add'}
        </Button>
      </div>
    </>
  )
}

/** Create (no `editing`) or edit an application. Enter submits from single-line fields. */
export function ApplicationDialog({
  open,
  onClose,
  editing,
}: {
  open: boolean
  onClose: () => void
  editing?: ApplicationOut
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={editing ? `Edit ${editing.company}` : 'New application'}
      width="max-w-2xl"
    >
      {open ? (
        <ApplicationFormBody key={editing?.id ?? 'new'} editing={editing} onDone={onClose} />
      ) : null}
    </Dialog>
  )
}
