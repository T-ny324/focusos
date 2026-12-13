import { useState } from 'react'
import { Button, Dialog, Field, Input, Segmented, useToast } from '@/components/ui'
import { useAlgorithms, useCreateAlgorithm, useDeleteAlgorithm, useUpdateAlgorithm } from './api'
import type { AlgorithmOut } from './types'

const GROUPS = ['OLL', 'PLL', 'F2L', 'other'] as const
type Group = (typeof GROUPS)[number]

function groupOf(alg: AlgorithmOut): string {
  return (GROUPS as readonly string[]).includes(alg.group) ? alg.group : 'other'
}

export function AlgorithmList({
  addOpen,
  onAddOpenChange,
}: {
  addOpen: boolean
  onAddOpenChange: (open: boolean) => void
}) {
  const algs = useAlgorithms()
  const update = useUpdateAlgorithm()
  const del = useDeleteAlgorithm()

  const all = algs.data ?? []
  const byGroup = GROUPS.map((g) => ({ group: g, items: all.filter((a) => groupOf(a) === g) }))

  function toggleLearned(a: AlgorithmOut) {
    update.mutate({
      id: a.id,
      body: {
        name: a.name,
        group: a.group,
        notation: a.notation,
        learned: !a.learned,
        notes: a.notes,
      },
    })
  }

  function remove(a: AlgorithmOut) {
    if (window.confirm(`Delete algorithm “${a.name}”?`)) del.mutate(a.id)
  }

  return (
    <div>
      {algs.isSuccess && all.length === 0 ? (
        <p className="text-sm text-muted">
          No algorithms yet. <span className="pointer-coarse:hidden">Press a to add one.</span>
        </p>
      ) : null}
      <div className="space-y-4">
        {byGroup
          .filter((g) => g.items.length > 0)
          .map(({ group, items }) => (
            <section key={group}>
              <h3 className="mb-1 flex items-baseline gap-2 text-xs font-medium text-muted">
                {group}
                <span className="font-mono tabular-nums">
                  {items.filter((a) => a.learned).length}/{items.length} learned
                </span>
              </h3>
              <ul className="divide-y divide-border">
                {items.map((a) => (
                  <li key={a.id} className="flex items-start gap-2 py-1.5 text-sm">
                    <input
                      type="checkbox"
                      checked={a.learned}
                      onChange={() => toggleLearned(a)}
                      aria-label={`${a.name} learned`}
                      className="mt-1 accent-[var(--color-accent)] pointer-coarse:mt-3 pointer-coarse:size-5"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-medium">{a.name}</span>
                        <span className="break-all font-mono text-xs text-muted">{a.notation}</span>
                      </div>
                      {a.notes ? <p className="text-xs text-muted">{a.notes}</p> : null}
                    </div>
                    <button
                      type="button"
                      aria-label={`Delete ${a.name}`}
                      onClick={() => remove(a)}
                      className="px-1 text-muted hover:text-bad pointer-coarse:min-h-11 pointer-coarse:min-w-11 pointer-coarse:text-lg"
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
      </div>
      <Dialog open={addOpen} onClose={() => onAddOpenChange(false)} title="Add algorithm">
        <AddForm onClose={() => onAddOpenChange(false)} />
      </Dialog>
    </div>
  )
}

function AddForm({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState('')
  const [group, setGroup] = useState<Group>('PLL')
  const [notation, setNotation] = useState('')
  const [notes, setNotes] = useState('')
  const { toast } = useToast()
  const create = useCreateAlgorithm()
  const valid = name.trim() !== '' && notation.trim() !== ''

  function submit() {
    if (!valid || create.isPending) return
    create.mutate(
      {
        name: name.trim(),
        group,
        notation: notation.trim(),
        learned: false,
        notes: notes.trim() === '' ? null : notes.trim(),
      },
      {
        onSuccess: (out) => {
          toast(`Added ${out.name}`, 'ok')
          onClose()
        },
      },
    )
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Field label="Name">
        <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
      </Field>
      <Field label="Group">
        <div>
          <Segmented
            options={GROUPS.map((g) => ({ value: g, label: g }))}
            value={group}
            onChange={setGroup}
          />
        </div>
      </Field>
      <Field label="Notation">
        <Input
          className="font-mono"
          value={notation}
          onChange={(e) => setNotation(e.target.value)}
          maxLength={200}
        />
      </Field>
      <Field label="Notes (optional)">
        <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>
      <div className="flex justify-end gap-2 pt-2">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={!valid || create.isPending} hotkey="↵">
          Add
        </Button>
      </div>
    </form>
  )
}
