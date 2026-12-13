export function Kbd({ children }: { children: string }) {
  const parts = children.split(' ')
  return (
    <span className="inline-flex gap-0.5 pointer-coarse:hidden">
      {parts.map((p, i) => (
        <kbd key={i}>{p.replace('mod', '⌘')}</kbd>
      ))}
    </span>
  )
}
