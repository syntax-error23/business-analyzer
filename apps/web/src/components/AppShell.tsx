"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, CalendarCheck2, LogOut, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AppShellProps {
  outletName?: string;
  userEmail?: string;
  children: React.ReactNode;
}

const NAV_ITEMS = [
  { href: "/", label: "This week", icon: CalendarCheck2 },
  { href: "/sales-menu", label: "Sales & menu", icon: BarChart3 },
  { href: "/uploads", label: "Uploads", icon: Upload },
];

export function AppShell({ outletName, userEmail, children }: AppShellProps) {
  const pathname = usePathname();
  const router = useRouter();

  async function handleLogout() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } finally {
      router.push("/login");
    }
  }

  return (
    <div className="min-h-screen bg-[#F7F9FA] text-[#172C35] pb-20 md:pb-8">
      {/* Top sticky context header */}
      <header className="sticky top-0 z-30 border-b border-[#DCE5EA] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#00685D]" />
              <span className="text-sm font-semibold tracking-tight text-[#172C35]">
                Café Growth Analyser
              </span>
            </div>
            {outletName && (
              <p className="truncate text-xs text-[#4B606B]">{outletName}</p>
            )}
          </div>

          {/* Desktop 3-destination navigation */}
          <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active = pathname === href;
              return (
                <Link
                  key={href}
                  href={href}
                  className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors duration-150 ${
                    active
                      ? "bg-[#EAF3FA] text-[#172C35]"
                      : "text-[#4B606B] hover:bg-[#F7F9FA] hover:text-[#172C35]"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-3">
            {userEmail && (
              <span className="hidden text-xs text-[#4B606B] lg:inline">{userEmail}</span>
            )}
            <button
              onClick={handleLogout}
              type="button"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE5EA] px-2.5 py-1.5 text-xs font-medium text-[#4B606B] transition-colors hover:bg-[#F7F9FA] hover:text-[#172C35]"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main readable surface */}
      <main className="mx-auto max-w-5xl px-4 py-5">{children}</main>

      {/* Mobile bottom 3-destination thumb bar */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-[#DCE5EA] bg-white md:hidden"
      >
        <div className="grid grid-cols-3">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                className={`flex flex-col items-center justify-center gap-1 py-2.5 text-xs font-medium transition-colors ${
                  active ? "text-[#00685D]" : "text-[#4B606B]"
                }`}
              >
                <Icon className={`h-5 w-5 ${active ? "stroke-[2.2]" : "stroke-[1.75]"}`} />
                <span>{label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
