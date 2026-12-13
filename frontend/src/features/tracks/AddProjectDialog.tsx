import { useState, type KeyboardEvent } from 'react'
import {
  Button,
  Dialog,
  Field,
  Input,
  Segmented,
  Select,
  Textarea,
  useToast,
} from '@/components/ui'
import { useCreateProject, useUpdateProject } from './api'
import { defaultProjectTrack } from './projects'
import type { ProjectOut, ProjectStatus, Track } from './types'

const STATUS_OPTIONS: Array<{ value: ProjectStatus; label: string }> = [
  { value: 'active', label: 'Active' },
  { value: 'paused', label: 'Paused' },
  { value: 'done', label: 'Done' },
]

/**
 * Create (project === null) or edit a project. Enter submits from single-line fields, ⌘/Ctrl+Enter
 * from the text areas. Mounts a fresh form per open/project.
 */
export function AddProjectDialog({
  open,
  onClose,
  project,
  tracks,
}: {
  open: boolean
  onClose: () => void
  project: ProjectOut | null
  tracks: Track[]
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={project ? `Edit · ${project.name}` : 'New project'}
    >
      {open ? (
        <ProjectForm
          key={project?.id ?? 'new'}
          project={project}
          tracks={tracks}
          onClose={onClose}
        />
      ) : null}
    </Dialog>
  )
}

function ProjectForm({
  project,
  tracks,
  onClose,
}: {
  project: ProjectOut | null
  tracks: Track[]
  onClose: () => void
}) {
  const active = tracks.filter((t) => t.active)
  const [trackKey, setTrackKey] = useState(project?.track_key ?? defaultProjectTrack(tracks))
  const [name, setName] = useState(project?.name ?? '')
  const [goal, setGoal] = useState(project?.goal ?? '')
  const [nextAction, setNextAction] = useState(project?.next_action ?? '')
  const [blockers, setBlockers] = useState(project?.blockers ?? '')
  const [status, setStatus] = useState<ProjectStatus>(project?.status ?? 'active')
  const { toast } = useToast()
  const create = useCreateProject()
  const update = useUpdateProject()
  const pending = create.isPending || update.isPending
  const valid = name.trim().length > 0 && goal.trim().length > 0 && trackKey !== ''

  function submit() {
    if (pending || !valid) return
    // Editing: an empty string is the backend's "clear to null"; null would mean "leave unchanged".
    const empty = project ? '' : null
    const fields = {
      name: name.trim(),
      goal: goal.trim(),
      next_action: nextAction.trim() === '' ? empty : nextAction.trim(),
      blockers: blockers.trim() === '' ? empty : blockers.trim(),
    }
    if (project) {
      update.mutate(
        { id: project.id, patch: { ...fields, status } },
        {
          onSuccess: (out) => {
            toast(`Saved “${out.name}”`, 'ok')
            onClose()
          },
        },
      )
    } else {
      create.mutate(
        { track_key: trackKey, ...fields },
        {
          onSuccess: (out) => {
            toast(`Added project “${out.name}”`, 'ok')
            onClose()
          },
        },
      )
    }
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
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_2fr]">
        <Field label="Track">
          <Select
            value={trackKey}
            disabled={project !== null}
            onChange={(e) => setTrackKey(e.target.value)}
            options={active.map((t) => ({ value: t.key, label: `T${t.tier} · ${t.name}` }))}
          />
        </Field>
        <Field label="Name">
          <Input
            autoFocus
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. UART core on the Artix board"
          />
        </Field>
      </div>
      <Field label="Goal" hint="one line: what “done” looks like">
        <Input value={goal} onChange={(e) => setGoal(e.target.value)} />
      </Field>
      <Field label="Next action" hint="the very next concrete step · the planner shows this">
        <Input
          value={nextAction}
          onChange={(e) => setNextAction(e.target.value)}
          placeholder="e.g. write the testbench for the baud generator"
        />
      </Field>
      <Field
        label="Blockers"
        hint={
          <>
            optional<span className="pointer-coarse:hidden"> · ⌘⏎ submits</span>
          </>
        }
      >
        <Textarea
          rows={2}
          value={blockers}
          onChange={(e) => setBlockers(e.target.value)}
          onKeyDown={submitOnModEnter}
        />
      </Field>
      {project ? (
        <Field label="Status">
          <Segmented options={STATUS_OPTIONS} value={status} onChange={setStatus} />
        </Field>
      ) : null}
      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={pending || !valid} hotkey="enter">
          {project ? 'Save' : 'Add'}
        </Button>
      </div>
    </form>
  )
}
