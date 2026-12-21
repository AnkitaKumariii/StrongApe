import { api } from "@/lib/api"
import { localDateISO } from "@/lib/utils"

/** Talking to the AI coach. The Coach page and the homepage coach share this. */

export type ActionType = "plan_change" | "join_challenge" | "log_workout"

export interface CoachAction {
  type: ActionType
  summary: string
  status: "pending" | "applying" | "done" | "dismissed" | "failed"
  result?: string | null
}

export interface CoachMessage {
  id: number
  role: "user" | "coach"
  content: string
  actions?: CoachAction[] | null
  created_at: string
}

export interface ChatResponse {
  user_message: CoachMessage
  reply: CoachMessage
}

/** Moods the server picks from the user's data. */
export type StatusMood = "welcome" | "celebrate" | "happy" | "sleepy" | "nudge" | "worried" | "sad" | "excited"
/** Every face the coach can make: the server's moods plus short reactions in the page. */
export type CoachMood = StatusMood | "thinking" | "proud" | "confused" | "boop"

export interface CoachStatus {
  mood: StatusMood
  line: string
  quick_replies: string[]
  streak: number
  logged_today: boolean
  days_since_last_workout: number | null
  week: { date: string; worked_out: boolean }[]
  meals_today: number
  protein_today_g: number
  pending_message: CoachMessage | null
}

export function getCoachStatus(): Promise<CoachStatus> {
  const params = new URLSearchParams({ local_date: localDateISO(), local_hour: String(new Date().getHours()) })
  return api.get<CoachStatus>(`/api/coach/status?${params}`)
}

export function sendCoachMessage(message: string): Promise<ChatResponse> {
  return api.post<ChatResponse>("/api/coach/chat", { message, local_date: localDateISO() })
}

/** Confirm or skip one change the coach suggested. Nothing changes without this. */
export function decideCoachAction(messageId: number, index: number, decision: "confirm" | "dismiss"): Promise<CoachMessage> {
  return api.post<CoachMessage>(`/api/coach/messages/${messageId}/actions/${index}`, {
    decision,
    local_date: localDateISO(),
  })
}
