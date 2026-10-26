import type { TextareaHTMLAttributes } from 'react'
import { inputClass } from './Input'

export function Textarea({
  className = '',
  rows = 3,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea rows={rows} className={`${inputClass} resize-y ${className}`} {...rest} />
}
