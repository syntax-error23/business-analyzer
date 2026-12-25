"use client";

import { useTheme } from "next-themes";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion, AnimatePresence, MotionConfig, useReducedMotion } from "motion/react";
import { useState, useEffect, useRef, createContext, useContext } from "react";
import {
  Sun,
  Moon,
  Monitor,
  Check,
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
      <AnimatePresence>
        {open && (
          <motion.div
            className="drop-menu"
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -5, transition: { duration: 0.14 } }}
            transition={{ duration: 0.23, ease: "easeOut" }}
            onClick={() => setOpen(false)}
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

const appearances = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

export function Appearance() {
  const { theme, setTheme } = useTheme();
  return (
    <div className="appearance">
      <Popover
        label="Appearance"
        trigger={
          <span className="theme-icon" title="Change theme">
            <Sun size={20} />
            <Moon size={20} />
          </span>
        }
      >
        <div role="group" aria-label="Color theme">
          {appearances.map(({ value, label, icon: Icon }) => (
            <button
              key={value}
              type="button"
              aria-pressed={theme === value}
              onClick={(e) => {
                e.currentTarget
                  .closest(".popover")
                  ?.querySelector<HTMLButtonElement>(".pop-trigger")
                  ?.focus();
                setTheme(value);
              }}
            >
              <Icon size={17} />
              {label}
              {theme === value && <Check size={16} className="ml-auto" />}
            </button>
          ))}
        </div>
      </Popover>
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
  const reduced = useReducedMotion();
  function dismiss() {
    const el = ref.current;
    if (!el || reduced) return onClose();
    if (el.hasAttribute("data-closing")) return;
    el.setAttribute("data-closing", "");
    el.animate([{ transform: "translateX(0)" }, { transform: "translateX(100%)" }], {
      duration: 255,
      easing: "cubic-bezier(.5,0,.45,1)",
      fill: "forwards",
    }).onfinish = () => {
      if (el.open) onClose();
    };
  }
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
      onCancel={(e) => {
        e.preventDefault();
        dismiss();
      }}
      onClick={(e) => {
        if (e.target === ref.current) dismiss();
      }}
    >
      <div>
        <div className="sheet-bar">
          <strong>{title}</strong>
          <button aria-label="Close" onClick={dismiss}>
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

type Account = { outletName?: string; userEmail?: string };
const AccountContext = createContext<(a: Account) => void>(() => {});
export function Frame({ children }: { children: React.ReactNode }) {
  const [{ outletName, userEmail }, setAccount] = useState<Account>({});
  const [hover, setHover] = useState<string | null>(null);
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
  useEffect(() => {
    setHover(null);
    setError(false);
    if (path === "/login") setAccount({});
  }, [path]);
  const [name, place] = outletName?.split(" — ") ?? [];
  return (
    <MotionConfig reducedMotion="user">
      <AccountContext.Provider value={setAccount}>
        {path !== "/login" && (
          <header className="topbar">
            <div className="bound">
              <Link href="/" aria-label="Café Growth home">
                <Brand />
              </Link>
              <nav aria-label="Main" onMouseLeave={() => setHover(null)} onBlur={() => setHover(null)}>
                {nav.map(({ href, label, icon: Icon }) => (
                  <Link
                    key={href}
                    href={href}
                    onMouseEnter={() => setHover(href)}
                    onFocus={() => setHover(href)}
                    onClick={() => setHover(null)}
                    aria-current={path === href ? "page" : undefined}
                  >
                    <Icon size={18} />
                    {label}
                    {(hover ?? path) === href && (
                      <motion.span
                        className="underline-track"
                        layoutId="navigation"
                        transition={{ type: "spring", stiffness: 420, damping: 36 }}
                      />
                    )}
                  </Link>
                ))}
              </nav>
              <div className="row account-tools">
                <Appearance />
                {name && (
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
                )}
              </div>
            </div>
          </header>
        )}
        {error && <p role="alert">Sign out failed. Please try again.</p>}
        {children}
      </AccountContext.Provider>
    </MotionConfig>
  );
}

export function AppShell({ outletName, userEmail, children }: Account & { children: React.ReactNode }) {
  const setAccount = useContext(AccountContext);
  useEffect(() => {
    if (outletName) setAccount({ outletName, userEmail });
  }, [outletName, userEmail, setAccount]);
  return <main className="bound workspace">{children}</main>;
}
