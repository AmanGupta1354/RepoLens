import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'

export default function PasswordField({ id, ...input }) {
  const [shown, setShown] = useState(false)
  const Icon = shown ? EyeOff : Eye
  return (
    <div className="password">
      <input id={id} type={shown ? 'text' : 'password'} spellCheck={false} autoCapitalize="none" {...input} />
      <button
        type="button"
        onClick={() => setShown(!shown)}
        aria-label={shown ? 'Hide the password' : 'Show the password'}
        aria-controls={id}
      >
        <Icon aria-hidden="true" size={18} />
      </button>
    </div>
  )
}
