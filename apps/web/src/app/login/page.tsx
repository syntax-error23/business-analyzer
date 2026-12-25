"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Coffee } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Appearance, Brand } from "@/components/AppShell";
import { Storefront } from "@/components/Storefront";

export default function Login() {
  const [register, setRegister] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const router = useRouter();
  async function submit(input: Record<string, unknown>, demo = false) {
    setBusy(true);
    setError("");
    try {
      await apiFetch(register ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify(input),
      });
      router.replace("/");
    } catch (e) {
      setError(
        demo
          ? "The sample café couldn’t open. Check that the demo workspace is available."
          : e instanceof Error
            ? e.message
            : "Couldn’t sign in.",
      );
      setBusy(false);
    }
  }
  return (
    <main className="auth">
      <aside>
        <h2>Your café’s week at a glance.</h2>
        <Storefront />
      </aside>
      <div>
        <div className="row apart auth-tools">
          <Brand />
          <Appearance />
        </div>
        <h1>{register ? "Set up your café" : "Welcome back"}</h1>
        <p>
          {register
            ? "Create a workspace for your first weekly brief."
            : "Sign in to see your weekly brief."}
        </p>
        <form
          key={String(register)}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            submit({
              ...Object.fromEntries(f),
              ...(register ? { ai_processing_consented: f.has("ai_processing_consented") } : {}),
            });
          }}
        >
          {register && (
            <>
              <label>
                Your name
                <input name="full_name" autoComplete="name" required />
              </label>
              <label>
                Café name
                <input name="cafe_name" autoComplete="organization" required />
              </label>
              <label>
                Neighbourhood
                <input name="neighborhood" defaultValue="Kompally" required />
              </label>
            </>
          )}
          <label>
            Email address
            <input name="email" type="email" required autoComplete="email" placeholder="you@cafe.com" />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              required
              autoComplete={register ? "new-password" : "current-password"}
              minLength={8}
              placeholder={register ? "At least 8 characters" : "Enter your password"}
            />
          </label>
          {register && (
            <label className="consent">
              <input type="checkbox" name="ai_processing_consented" />
              Allow Google Gemini to rephrase de-identified findings (optional).
            </label>
          )}
          {error && (
            <div className="mt-4" role="alert">
              {error}
            </div>
          )}
          <button className="button" disabled={busy}>
            {busy ? "Please wait…" : register ? "Create workspace" : "Sign in"}
            <ArrowRight size={18} />
          </button>
          {!register && (
            <button
              className="button light"
              type="button"
              disabled={busy}
              onClick={() =>
                submit({ email: "owner@roastandcrumb.in", password: "PilotDemo123!" }, true)
              }
            >
              <Coffee size={18} />
              Explore demo café
            </button>
          )}
        </form>
        <p>
          {register ? "Already have an account?" : "New to Café Growth?"}{" "}
          <button
            className="link"
            disabled={busy}
            onClick={() => {
              setRegister(!register);
              setError("");
            }}
          >
            {register ? "Sign in" : "Create a workspace"}
          </button>
        </p>
      </div>
    </main>
  );
}
