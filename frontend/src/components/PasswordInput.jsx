import { useState } from 'react'

export default function PasswordInput(props) {
  const [show, setShow] = useState(false)

  return (
    <div className="input-wrap">
      <input {...props} className="has-toggle" type={show ? 'text' : 'password'} />
      <button type="button" className="toggle-password"
        aria-label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}>
        {show ? '🙈' : '👁'}
      </button>
    </div>
  )
}
