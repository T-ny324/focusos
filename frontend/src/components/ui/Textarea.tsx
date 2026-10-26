import type { Ref, TextareaHTMLAttributes } from 'react'
import { inputClass } from './Input'

export type TextareaProps = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  ref?: Ref<HTMLTextAreaElement>
}

export function Textarea({ className = '', rows = 3, ref, ...rest }: TextareaProps) {
  return (
    <textarea ref={ref} rows={rows} className={`${inputClass} resize-y ${className}`} {...rest} />
  )
}
