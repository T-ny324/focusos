import { Card } from '@/components/ui/Card'

export function ComingSoon({ name, milestone }: { name: string; milestone: string }) {
  return (
    <Card title={name}>
      <p className="text-sm text-muted">
        Arrives in {milestone}. The backend contract already exists in{' '}
        <code className="font-mono text-xs">backend/modules/</code>.
      </p>
    </Card>
  )
}
