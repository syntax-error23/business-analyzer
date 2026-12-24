"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("owner@roastandcrumb.in");
  const [password, setPassword] = useState("PilotDemo123!");
  const [fullName, setFullName] = useState("");
  const [cafeName, setCafeName] = useState("");
  const [neighborhood, setNeighborhood] = useState("Kompally");
  const [aiConsent, setAiConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      if (mode === "login") {
        await apiFetch("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
      } else {
        await apiFetch("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            cafe_name: cafeName,
            neighborhood,
            ai_processing_consented: aiConsent,
          }),
        });
      }
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F7F9FA] px-4 py-10">
      <div className="w-full max-w-md rounded-xl border border-[#DCE5EA] bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full bg-[#00685D]" />
          <span className="text-base font-semibold text-[#172C35]">Café Growth Analyser</span>
        </div>
        <p className="mt-1 text-xs text-[#4B606B]">
          Weekly profit, channel and menu decisions for independent cafés.
        </p>

        <div className="mt-5 grid grid-cols-2 rounded-lg bg-[#F7F9FA] p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`rounded-md py-1.5 transition-colors ${
              mode === "login" ? "bg-white text-[#172C35] shadow-xs" : "text-[#4B606B]"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setEmail("");
              setPassword("");
            }}
            className={`rounded-md py-1.5 transition-colors ${
              mode === "register" ? "bg-white text-[#172C35] shadow-xs" : "text-[#4B606B]"
            }`}
          >
            New café workspace
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-3.5 text-sm">
          {mode === "register" && (
            <>
              <div>
                <label className="block text-xs font-medium text-[#4B606B]">Your name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Karthik Reddy"
                  className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#4B606B]">Café name</label>
                  <input
                    type="text"
                    required
                    value={cafeName}
                    onChange={(e) => setCafeName(e.target.value)}
                    placeholder="e.g. Roast & Crumb"
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#4B606B]">Neighbourhood</label>
                  <input
                    type="text"
                    value={neighborhood}
                    onChange={(e) => setNeighborhood(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-3 py-2 text-sm"
                  />
                </div>
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-[#4B606B]">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[#4B606B]">Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-3 py-2 text-sm"
            />
          </div>

          {mode === "register" && (
            <label className="flex items-start gap-2 rounded-lg bg-[#F7F9FA] p-3 text-xs text-[#4B606B]">
              <input
                type="checkbox"
                checked={aiConsent}
                onChange={(e) => setAiConsent(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                Optional: allow de-identified summary phrasing via Gemini API (OFF by default — all
                financial figures are always calculated deterministically).
              </span>
            </label>
          )}

          {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[#00685D] py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#005249] disabled:opacity-60"
          >
            {loading ? "Please wait..." : mode === "login" ? "Sign in" : "Create isolated café workspace"}
          </button>
        </form>

        {mode === "login" && (
          <div className="mt-4 rounded-lg bg-[#EAF3FA] p-3 text-xs text-[#172C35]">
            <p className="font-semibold">Pre-seeded Kompally Demo Café</p>
            <p className="mt-0.5 text-[#4B606B]">
              Email: <code className="font-mono">owner@roastandcrumb.in</code> · Pass:{" "}
              <code className="font-mono">PilotDemo123!</code>
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
