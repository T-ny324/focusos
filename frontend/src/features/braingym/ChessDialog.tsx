import { useState } from 'react'
import { Button, Dialog, Field, Input, Segmented, useToast } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { useLogChess } from './api'
import type { ChessEntryCreate, ChessEntryKind, ChessResult } from './types'

const KINDS = [
  { value: 'game', label: 'Game', hotkey: '1' },
  { value: 'puzzles', label: 'Puzzles', hotkey: '2' },
  { value: 'study', label: 'Study', hotkey: '3' },
] as const satisfies readonly { value: ChessEntryKind; label: string; hotkey: string }[]

const RESULTS = [
  { value: 'win', label: 'Win', hotkey: 'w' },
  { value: 'loss', label: 'Loss', hotkey: 'l' },
  { value: 'draw', label: 'Draw', hotkey: 'd' },
] as const satisfies readonly { value: ChessResult; label: string; hotkey: string }[]

const COLORS = [
  { value: 'white', label: 'White' },
  { value: 'black', label: 'Black' },
] as const

export function ChessDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title="Log chess">
      <ChessForm onClose={onClose} />
    </Dialog>
  )
}

function optText(v: string): string | null {
  const t = v.trim()
  return t === '' ? null : t
}

function optInt(v: string): number | null {
  const t = v.trim()
  if (t === '') return null
  const n = Number(t)
  return Number.isFinite(n) && n >= 0 ? Math.round(n) : null
}

function ChessForm({ onClose }: { onClose: () => void }) {
  const [kind, setKind] = useState<ChessEntryKind>('game')
  const [result, setResult] = useState<ChessResult | null>(null)
  const [color, setColor] = useState<'white' | 'black' | null>(null)
  const [opening, setOpening] = useState('')
  const [timeControl, setTimeControl] = useState('')
  const [rating, setRating] = useState('')
  const [count, setCount] = useState('')
  const [minutes, setMinutes] = useState('')
  const [url, setUrl] = useState('')
  const [notes, setNotes] = useState('')
  const { toast } = useToast()
  const log = useLogChess()

  const group = 'Chess dialog'
  useHotkey('1', () => setKind('game'), 'Kind: game', { group })
  useHotkey('2', () => setKind('puzzles'), 'Kind: puzzles', { group })
  useHotkey('3', () => setKind('study'), 'Kind: study', { group })
  const game = kind === 'game'
  useHotkey('w', () => setResult('win'), 'Result: win', { group, enabled: game })
  useHotkey('l', () => setResult('loss'), 'Result: loss', { group, enabled: game })
  useHotkey('d', () => setResult('draw'), 'Result: draw', { group, enabled: game })

  const valid = !game || result !== null

  function submit() {
    if (!valid || log.isPending) return
    const body: ChessEntryCreate = { kind, minutes: optInt(minutes) ?? 0, url: optText(url) }
    if (kind === 'game') {
      body.result = result
      body.color = color
      body.opening = optText(opening)
      body.time_control = optText(timeControl)
      body.rating = optInt(rating)
    } else if (kind === 'puzzles') {
      body.puzzles_count = optInt(count) ?? 0
      body.rating = optInt(rating)
    } else {
      body.opening = optText(opening)
      body.notes = optText(notes)
    }
    log.mutate(body, {
      onSuccess: () => {
        toast(`Logged ${kind}`, 'ok')
        onClose()
      },
    })
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Field label="Kind">
        <div>
          <Segmented options={[...KINDS]} value={kind} onChange={setKind} />
        </div>
      </Field>
      {game ? (
        <>
          <Field label="Result" hint={result === null ? 'Required for a game.' : undefined}>
            <div>
              <Segmented options={[...RESULTS]} value={result} onChange={setResult} />
            </div>
          </Field>
          <Field label="Colour">
            <div>
              <Segmented options={[...COLORS]} value={color} onChange={setColor} />
            </div>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Opening">
              <Input value={opening} onChange={(e) => setOpening(e.target.value)} />
            </Field>
            <Field label="Time control">
              <Input
                value={timeControl}
                onChange={(e) => setTimeControl(e.target.value)}
                placeholder="10+0"
              />
            </Field>
          </div>
        </>
      ) : null}
      {kind === 'puzzles' ? (
        <Field label="Puzzles solved">
          <Input type="number" min={0} value={count} onChange={(e) => setCount(e.target.value)} />
        </Field>
      ) : null}
      {kind === 'study' ? (
        <>
          <Field label="Opening">
            <Input value={opening} onChange={(e) => setOpening(e.target.value)} />
          </Field>
          <Field label="Notes">
            <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
          </Field>
        </>
      ) : null}
      <div className="grid grid-cols-2 gap-3">
        {kind !== 'study' ? (
          <Field label="Rating">
            <Input
              type="number"
              min={0}
              value={rating}
              onChange={(e) => setRating(e.target.value)}
            />
          </Field>
        ) : null}
        <Field label="Minutes">
          <Input
            type="number"
            min={0}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
          />
        </Field>
      </div>
      <Field label="URL (optional)">
        <Input value={url} onChange={(e) => setUrl(e.target.value)} />
      </Field>
      <div className="flex justify-end gap-2 pt-2">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={!valid || log.isPending} hotkey="↵">
          Log
        </Button>
      </div>
    </form>
  )
}
