import React, { useState, useEffectEvent } from "react"
import { errorMessage } from "@/lib/api"
import { useAuth } from "@/context/AuthContext"
import { Sidebar } from "./Sidebar"
import { MobileNav } from "./MobileNav"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { EmailLoginForm, EmailRegisterForm, OrDivider } from "./AuthForms"
import { loadGoogleScript, whenIdle } from "@/lib/loadGoogleScript"


interface LayoutProps {
  children: React.ReactNode
}

export function Layout({ children }: LayoutProps) {
  const { 
    user, 
    loading, 
    isLoginOpen, 
    setIsLoginOpen, 
    isRegisterOpen, 
    setIsRegisterOpen,
    googleClientId,
    googleStatus,
    loginWithGoogle
  } = useAuth();

  const closeAuthDialogs = () => {
    setIsLoginOpen(false);
    setIsRegisterOpen(false);
    setError("");
  };
  const switchToRegister = () => {
    setError("");
    setIsLoginOpen(false);
    setIsRegisterOpen(true);
  };
  const switchToLogin = () => {
    setError("");
    setIsRegisterOpen(false);
    setIsLoginOpen(true);
  };

  const googleNotice =
    googleStatus === "loading"
      ? "Connecting to the server… Google sign-in will appear in a moment."
      : googleStatus === "unavailable"
        ? "Google sign-in isn't available right now. You can use your email below."
        : "";

  const [error, setError] = useState("");

  const resetForm = () => {
    setError("");
  };

  // An effect event always sees the latest state, so the Google effects below
  // don't need to re-run (and re-initialise Google) on every render.
  const handleGoogleCallback = useEffectEvent(async (response: GoogleCredentialResponse) => {
    setError("");
    try {
      await loginWithGoogle(response.credential);
      setIsLoginOpen(false);
      setIsRegisterOpen(false);
      resetForm();
    } catch (err) {
      setError(errorMessage(err, "Google authentication failed."));
    }
  });

  // Google One Tap Effect
  const isGuest = !!user && user.id === 0;
  React.useEffect(() => {
    if (googleClientId && isGuest) {
      const initOneTap = () => {
        const googleObj = window.google;
        if (googleObj) {
          googleObj.accounts.id.initialize({
            client_id: googleClientId,
            callback: (response) => handleGoogleCallback(response),
            auto_select: false,
          });
          
          googleObj.accounts.id.prompt((notification) => {
            if (notification.isNotDisplayed()) {
              console.log("One Tap prompt not displayed:", notification.getNotDisplayedReason());
            } else if (notification.isSkippedMoment()) {
              console.log("One Tap prompt skipped:", notification.getSkippedReason());
            } else if (notification.isDismissedMoment()) {
              console.log("One Tap prompt dismissed:", notification.getDismissedReason());
            }
          });
        }
      };

      let cancelled = false;
      // Defer One Tap until the page has loaded and the browser is idle,
      // so the Google script doesn't compete with the initial render.
      whenIdle()
        .then(() => (cancelled ? undefined : loadGoogleScript()))
        .then(() => {
          if (!cancelled) initOneTap();
        })
        .catch((err) => console.error("Failed to load Google script:", err));

      return () => {
        cancelled = true;
      };
    }
  }, [googleClientId, isGuest]);

  // Google Modals Button Effect
  React.useEffect(() => {
    if (googleClientId && (isLoginOpen || isRegisterOpen)) {
      const initGoogleBtn = () => {
        const googleObj = window.google;
        if (googleObj) {
          googleObj.accounts.id.initialize({
            client_id: googleClientId,
            callback: (response) => handleGoogleCallback(response),
            auto_select: false,
          });

          const loginBtnEl = document.getElementById("google-login-btn");
          if (loginBtnEl) {
            googleObj.accounts.id.renderButton(loginBtnEl, {
              theme: "outline",
              size: "large",
              width: 320,
              text: "signin_with",
              shape: "circle",
            });
          }

          const registerBtnEl = document.getElementById("google-register-btn");
          if (registerBtnEl) {
            googleObj.accounts.id.renderButton(registerBtnEl, {
              theme: "outline",
              size: "large",
              width: 320,
              text: "signup_with",
              shape: "circle",
            });
          }
        }
      };

      let cancelled = false;
      let retryTimer: ReturnType<typeof setTimeout> | undefined;
      loadGoogleScript()
        .then(() => {
          if (cancelled) return;
          initGoogleBtn();
          // Render again shortly after, in case the dialog content was still mounting.
          retryTimer = setTimeout(() => {
            if (!cancelled) initGoogleBtn();
          }, 300);
        })
        .catch((err) => console.error("Failed to load Google script:", err));

      return () => {
        cancelled = true;
        if (retryTimer) clearTimeout(retryTimer);
      };
    }
  }, [googleClientId, isLoginOpen, isRegisterOpen]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950">
        <div className="w-12 h-12 border-4 border-primary border-t-transparent rounded-full animate-spin"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans relative">
      <Sidebar />
      <div className="flex-1 flex flex-col min-h-screen transition-all duration-300 md:pl-[88px]">
        <main className="flex-1 pt-4 md:pt-8 pb-24 md:pb-12 px-4 lg:px-8 max-w-7xl mx-auto w-full">
          <div className="py-4 md:py-8 w-full">
            {user && user.id !== 0 ? (
              children
            ) : (
              /* Click capturing preview wrapper */
              <div 
                onClickCapture={(e) => {
                  // A page's own "Sign in" buttons open the sign-in form, not "Create account".
                  if ((e.target as Element).closest?.("[data-auth-cta]")) return;
                  e.preventDefault();
                  e.stopPropagation();
                  setIsRegisterOpen(true);
                }}
                className="cursor-pointer select-none opacity-90 filter blur-[0.2px] hover:opacity-95 transition-all duration-300"
              >
                {children}
              </div>
            )}
          </div>
        </main>
      </div>

      <MobileNav />

      {/* Global Login Dialog */}
      <Dialog open={isLoginOpen} onOpenChange={setIsLoginOpen}>
        <DialogContent className="sm:rounded-3xl border-slate-200 dark:border-slate-800 max-w-md max-h-[90dvh] overflow-y-auto p-8 bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
          <DialogHeader className="text-center flex flex-col items-center">
            <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center mb-4">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="text-primary">
                <path d="M6.5 6.5a4.5 4.5 0 1 0 9 0 4.5 4.5 0 0 0-9 0" />
                <path d="M3 19c0-4 9-4 9-4s9 0 9 4" />
              </svg>
            </div>
            <DialogTitle className="text-2xl font-black tracking-tight text-center">Welcome Back</DialogTitle>
            <DialogDescription className="text-slate-500 dark:text-slate-400 font-medium text-center mt-1">
              Join 12,000+ fitness peers, track streaks, and connect.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 mt-4 flex flex-col items-center">
            {error && (
              <div className="p-3 text-sm font-bold text-red-600 bg-red-50 dark:bg-red-950/30 border border-red-100 dark:border-red-900 rounded-xl w-full text-center">
                {error}
              </div>
            )}
            
            <div className="flex justify-center w-full min-h-[40px] py-2" id="google-login-btn">
              {!googleClientId && googleNotice && (
                <span className="text-xs text-slate-500 font-semibold text-center dark:text-slate-400">
                  {googleNotice}
                </span>
              )}
            </div>

            <OrDivider />
            <EmailLoginForm onDone={closeAuthDialogs} onSwitch={switchToRegister} />
            
            <div className="text-xs text-slate-400 dark:text-slate-500 text-center leading-relaxed">
              By continuing, you agree to StrongApe's Terms of Service and Privacy Policy.
            </div>
          </div>
        </DialogContent>
      </Dialog>
 
      {/* Global Register Dialog */}
      <Dialog open={isRegisterOpen} onOpenChange={setIsRegisterOpen}>
        <DialogContent className="sm:rounded-3xl border-slate-200 dark:border-slate-800 max-w-md max-h-[90dvh] overflow-y-auto p-8 bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
          <DialogHeader className="text-center flex flex-col items-center">
            <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center mb-4">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="text-primary">
                <path d="M6.5 6.5a4.5 4.5 0 1 0 9 0 4.5 4.5 0 0 0-9 0" />
                <path d="M3 19c0-4 9-4 9-4s9 0 9 4" />
              </svg>
            </div>
            <DialogTitle className="text-2xl font-black tracking-tight text-center">Welcome to StrongApe</DialogTitle>
            <DialogDescription className="text-slate-500 dark:text-slate-400 font-medium text-center mt-1">
              Sign up with Google or email to unlock all features.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 mt-4 flex flex-col items-center">
            {error && (
              <div className="p-3 text-sm font-bold text-red-600 bg-red-50 dark:bg-red-950/30 border border-red-100 dark:border-red-900 rounded-xl w-full text-center">
                {error}
              </div>
            )}
            
            <div className="flex justify-center w-full min-h-[40px] py-2" id="google-register-btn">
              {!googleClientId && googleNotice && (
                <span className="text-xs text-slate-500 font-semibold text-center dark:text-slate-400">
                  {googleNotice}
                </span>
              )}
            </div>

            <OrDivider />
            <EmailRegisterForm onDone={closeAuthDialogs} onSwitch={switchToLogin} />
            
            <div className="text-xs text-slate-400 dark:text-slate-500 text-center leading-relaxed">
              By continuing, you agree to StrongApe's Terms of Service and Privacy Policy.
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
