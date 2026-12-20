import React, { useState } from "react"
import { useAuth } from "@/context/AuthContext"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"

const USERNAME_PATTERN = /^[A-Za-z0-9_.-]+$/

function FormError({ message }: { message: string }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="p-3 text-sm font-bold text-red-600 bg-red-50 dark:bg-red-950/30 border border-red-100 dark:border-red-900 rounded-xl w-full text-center"
    >
      {message}
    </div>
  )
}

function Label({ htmlFor, children }: { htmlFor: string; children: React.ReactNode }) {
  return (
    <label htmlFor={htmlFor} className="block text-xs font-bold text-slate-600 dark:text-slate-300 mb-1">
      {children}
    </label>
  )
}

/** Thin "or" separator between the Google button and the email form. */
export function OrDivider() {
  return (
    <div className="flex items-center gap-3 w-full" aria-hidden="true">
      <div className="h-px flex-1 bg-slate-200 dark:bg-slate-700" />
      <span className="text-xs font-bold uppercase tracking-wider text-slate-400">or</span>
      <div className="h-px flex-1 bg-slate-200 dark:bg-slate-700" />
    </div>
  )
}

export function EmailLoginForm({ onDone, onSwitch }: { onDone: () => void; onSwitch: () => void }) {
  const { login } = useAuth()
  const [identifier, setIdentifier] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError("")
    if (!identifier.trim() || !password) {
      setError("Enter your username or email and your password.")
      return
    }
    setSubmitting(true)
    try {
      await login(identifier.trim(), password)
      setPassword("")
      onDone()
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : "Could not sign in. Please try again.")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="w-full space-y-3" noValidate>
      <FormError message={error} />
      <div>
        <Label htmlFor="login-identifier">Username or email</Label>
        <Input
          id="login-identifier"
          autoComplete="username"
          value={identifier}
          onChange={(e) => setIdentifier(e.target.value)}
          maxLength={254}
        />
      </div>
      <div>
        <Label htmlFor="login-password">Password</Label>
        <Input
          id="login-password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          maxLength={200}
        />
      </div>
      <Button type="submit" className="w-full rounded-full font-bold text-white" disabled={submitting}>
        {submitting ? "Signing in…" : "Sign in"}
      </Button>
      <p className="text-xs text-center text-slate-500 dark:text-slate-400">
        New to StrongApe?{" "}
        <button type="button" onClick={onSwitch} className="font-bold text-primary hover:underline">
          Create an account
        </button>
      </p>
    </form>
  )
}

export function EmailRegisterForm({ onDone, onSwitch }: { onDone: () => void; onSwitch: () => void }) {
  const { register } = useAuth()
  const [email, setEmail] = useState("")
  const [username, setUsername] = useState("")
  const [fullName, setFullName] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [submitting, setSubmitting] = useState(false)

  const validate = (): string => {
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return "Enter a valid email address."
    const u = username.trim()
    if (u.length < 3 || u.length > 50) return "Username must be 3 to 50 characters."
    if (!USERNAME_PATTERN.test(u)) return "Username can only use letters, numbers, _ . and -"
    if (!fullName.trim()) return "Enter your name."
    if (password.length < 8) return "Password must be at least 8 characters."
    if (new TextEncoder().encode(password).length > 72) return "Password is too long (max 72 bytes)."
    return ""
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const problem = validate()
    setError(problem)
    if (problem) return
    setSubmitting(true)
    try {
      await register(email.trim(), username.trim(), fullName.trim(), password)
      setPassword("")
      onDone()
    } catch (err) {
      setError(
        err instanceof Error && err.message ? err.message : "Could not create your account. Please try again."
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="w-full space-y-3" noValidate>
      <FormError message={error} />
      <div>
        <Label htmlFor="register-email">Email</Label>
        <Input
          id="register-email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          maxLength={254}
        />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <Label htmlFor="register-username">Username</Label>
          <Input
            id="register-username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            maxLength={50}
          />
        </div>
        <div>
          <Label htmlFor="register-name">Name</Label>
          <Input
            id="register-name"
            autoComplete="name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            maxLength={100}
          />
        </div>
      </div>
      <div>
        <Label htmlFor="register-password">Password (8+ characters)</Label>
        <Input
          id="register-password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          maxLength={72}
        />
      </div>
      <Button type="submit" className="w-full rounded-full font-bold text-white" disabled={submitting}>
        {submitting ? "Creating account…" : "Create account"}
      </Button>
      <p className="text-xs text-center text-slate-500 dark:text-slate-400">
        Already have an account?{" "}
        <button type="button" onClick={onSwitch} className="font-bold text-primary hover:underline">
          Sign in
        </button>
      </p>
    </form>
  )
}
