"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, useEffect, useRef } from "react";
import {
  ChartNoAxesCombined,
  ChevronDown,
  CloudUpload,
  LayoutDashboard,
  LogOut,
  Store,
  X,
  RefreshCw,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

const nav = [
  { href: "/", label: "This week", icon: LayoutDashboard },
  { href: "/sales-menu", label: "Sales & menu", icon: ChartNoAxesCombined },
  { href: "/uploads", label: "Uploads", icon: CloudUpload },
];

export function Brand() {
  return (
    <span className="brand">
      <svg width="39" height="39" viewBox="0 0 40 40" fill="none" aria-hidden="true">
        <rect width="40" height="40" rx="13" fill="#195844" />
        <path d="M8 18h21v3a10.5 10.5 0 0 1-21 0Z" fill="#fff9e8" />
        <path
          d="M28 19h2c6 0 4 8-3 7M13 14v-3m5 3V8m5 6V5"
          stroke="#fff9e8"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
      </svg>
      Café Growth
    </span>
  );
}

export function Popover({
  trigger,
  children,
  label,
}: {
  trigger: React.ReactNode;
  children: React.ReactNode;
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  return (
    <div
      className="popover"
      ref={box}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          setOpen(false);
          box.current?.querySelector("button")?.focus();
        }
      }}
    >
      <button
        className="pop-trigger"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {trigger}
      </button>
      {open && (
        <div className="drop-menu" onClick={() => setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  );
}

export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      className="sheet"
      aria-label={title}
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div>
        <div className="sheet-bar">
          <strong>{title}</strong>
          <button aria-label="Close" onClick={onClose}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function LoadError({ retry }: { retry: () => void }) {
  return (
    <div className="blank" role="alert">
      <h1>Couldn’t load your café</h1>
      <p>Check the connection to the café server and try again.</p>
      <button className="button" onClick={retry}>
        <RefreshCw size={16} />
        Try again
      </button>
    </div>
  );
}

export function AppShell({
  outletName,
  userEmail,
  children,
}: {
  outletName?: string;
  userEmail?: string;
  children: React.ReactNode;
}) {
  const path = usePathname(),
    router = useRouter();
  const [error, setError] = useState(false);
  async function signOut() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
      router.replace("/login");
    } catch {
      setError(true);
    }
  }
  const [name, place] = outletName?.split(" — ") ?? [];
  return (
    <>
      <header className="topbar">
        <div className="bound">
          <Link href="/" aria-label="Café Growth home">
            <Brand />
          </Link>
          <nav aria-label="Main">
            {nav.map(({ href, label, icon: Icon }) => (
              <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>
                <Icon size={18} />
                {label}
              </Link>
            ))}
          </nav>
          {name ? (
            <Popover
              label="Café account"
              trigger={
                <span className="account">
                  <span className="avatar">
                    {name
                      .split(/\s+/)
                      .filter((w) => /\p{L}/u.test(w))
                      .slice(0, 2)
                      .map((w) => w[0])
                      .join("")
                      .toUpperCase()}
                  </span>
                  <span>
                    {name}
                    {place && <small>{place}</small>}
                  </span>
                  <ChevronDown size={16} />
                </span>
              }
            >
              <strong>
                <Store size={16} />
                {outletName}
              </strong>
              <p>{userEmail}</p>
              <Link href="/uploads#settings">Café settings</Link>
              <button onClick={signOut}>
                <LogOut size={16} />
                Sign out
              </button>
            </Popover>
          ) : (
            <span />
          )}
        </div>
      </header>
      <main className="bound workspace">
        {error && <p role="alert">Sign out failed. Please try again.</p>}
        {children}
      </main>
    </>
  );
}
