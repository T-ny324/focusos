import { useState } from 'react'
import { Button, Card } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { AlgorithmList } from './AlgorithmList'
import { ChessLog } from './ChessLog'
import { CubeTimer } from './CubeTimer'

export function BraingymPage() {
  const [algOpen, setAlgOpen] = useState(false)
  const [chessOpen, setChessOpen] = useState(false)
  const dialogOpen = algOpen || chessOpen

  useHotkey('a', () => setAlgOpen(true), 'Add algorithm', {
    group: 'Brain gym',
    enabled: !dialogOpen,
  })
  useHotkey('c', () => setChessOpen(true), 'Log chess', {
    group: 'Brain gym',
    enabled: !dialogOpen,
  })

  return (
    <div className="mx-auto grid max-w-6xl gap-4 lg:grid-cols-[3fr_2fr]">
      <Card title="Cube timer · 3x3">
        <CubeTimer active={!dialogOpen} />
      </Card>
      <div className="space-y-4">
        <Card
          title="Algorithms"
          action={
            <Button onClick={() => setAlgOpen(true)} hotkey="a">
              Add
            </Button>
          }
        >
          <AlgorithmList addOpen={algOpen} onAddOpenChange={setAlgOpen} />
        </Card>
        <Card
          title="Chess"
          action={
            <Button onClick={() => setChessOpen(true)} hotkey="c">
              Log
            </Button>
          }
        >
          <ChessLog logOpen={chessOpen} onLogOpenChange={setChessOpen} />
        </Card>
      </div>
    </div>
  )
}
