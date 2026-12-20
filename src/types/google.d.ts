// The parts of Google Identity Services (accounts.google.com/gsi/client) that the app uses.
interface GoogleCredentialResponse {
  credential: string
}

interface GooglePromptNotification {
  isNotDisplayed(): boolean
  getNotDisplayedReason(): string
  isSkippedMoment(): boolean
  getSkippedReason(): string
  isDismissedMoment(): boolean
  getDismissedReason(): string
}

interface GoogleAccountsId {
  initialize(options: {
    client_id: string
    callback: (response: GoogleCredentialResponse) => void
    auto_select?: boolean
  }): void
  prompt(listener?: (notification: GooglePromptNotification) => void): void
  renderButton(parent: HTMLElement, options: Record<string, string | number>): void
}

interface Window {
  google?: { accounts: { id: GoogleAccountsId } }
}
