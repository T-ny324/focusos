import { useState, type KeyboardEvent } from 'react'
import { Button, Dialog, Field, Input, Textarea, useToast } from '@/components/ui'
import { useSetProgress } from './api'
import { clampPct, formatMinutesCompact } from './progress'
import type { CurriculumItemOut } from './types'

/**
 * "Log progress" for one curriculum item → POST /tracks/items/{id}/progress.
 * Enter submits from any input; ⌘/Ctrl+Enter submits from the notes box. State resets per item.
 */
export function LogProgressDialog({
  item,
  onClose,
}: {
  item: CurriculumItemOut | null
  onClose: () => void
}) {
  return (
    <Dialog
      open={item !== null}
      onClose={onClose}
      title={item ? `Log progress · ${item.title}` : ''}
    >
      {item ? <LogForm key={item.id} item={item} onClose={onClose} /> : null}
    </Dialog>
  )
}

function LogForm({ item, onClose }: { item: CurriculumItemOut; onClose: () => void }) {
  const [pctText, setPctText] = useState(String(item.progress_pct))
  const [minutesText, setMinutesText] = useState('')
  const [notes, setNotes] = useState('')
  const { toast } = useToast()
  const setProgress = useSetProgress()

  const pct = clampPct(Number(pctText === '' ? 0 : pctText))
  const minutes = minutesText.trim() === '' ? 0 : Number(minutesText)
  const minutesValid = Number.isFinite(minutes) && minutes >= 0
  const bump = (delta: number) => setPctText(String(clampPct(pct + delta)))

  function submit() {
    if (setProgress.isPending || !minutesValid) return
    setProgress.mutate(
      {
        id: item.id,
        body: {
          progress_pct: pct,
          minutes_added: Math.round(minutes),
          notes: notes.trim() === '' ? null : notes.trim(),
        },
      },
      {
        onSuccess: (out) => {
          toast(
            `${out.title}: ${out.progress_pct}% · ${formatMinutesCompact(out.time_spent_minutes)} total`,
            'ok',
          )
          onClose()
        },
      },
    )
  }

  const submitOnModEnter = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className="flex items-end gap-1.5">
        <Field label="Progress %" hint={`was ${item.progress_pct}%`} className="w-24">
          <Input
            type="number"
            inputMode="numeric"
            min={0}
            max={100}
            step={1}
            value={pctText}
            onChange={(e) => setPctText(e.target.value)}
          />
        </Field>
        <div className="mb-5 flex gap-1">
          <Button type="button" onClick={() => bump(10)} title="Add 10%">
            +10
          </Button>
          <Button type="button" onClick={() => bump(25)} title="Add 25%">
            +25
          </Button>
          <Button type="button" onClick={() => setPctText('100')} title="Mark complete">
            100
          </Button>
        </div>
        <Field label="Minutes added" className="ml-auto w-32" error={minutesValid ? null : '≥ 0'}>
          <Input
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            autoFocus
            placeholder="0"
            value={minutesText}
            onChange={(e) => setMinutesText(e.target.value)}
          />
        </Field>
      </div>
      <Field
        label="Notes"
        hint={
          <>
            Appended to the item as a dated line
            <span className="pointer-coarse:hidden"> · ⌘⏎ submits</span>
          </>
        }
      >
        <Textarea
          rows={2}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          onKeyDown={submitOnModEnter}
          placeholder="what you covered, what was hard"
        />
      </Field>
      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="primary"
          disabled={setProgress.isPending || !minutesValid}
          hotkey="enter"
        >
          Log
        </Button>
      </div>
    </form>
  )
}
