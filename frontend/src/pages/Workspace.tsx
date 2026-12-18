import { lazy, Suspense, useState } from "react";
import { Link, NavLink, Navigate, Outlet } from "react-router-dom";
import { api, leave, useData } from "../lib/api";
import { Brand, Login } from "./App";
const EditorialHub = lazy(() => import("../components/EditorialHub"));
type HR = { full_name: string; email: string; role: string };
export function HRLogin() {
  const [open, setOpen] = useState(false);
  const me = useData<HR>(sessionStorage.access ? "/auth/me" : "");
  if (me.data && ["hr_admin", "sys_admin"].includes(me.data.role)) return <Navigate to="/dashboard" replace />;
  return <div className="hr-entry"><header><Brand /><small>HR WORKSPACE</small></header>{me.error && <p role="alert">{me.error.message}</p>}{me.data && <p role="alert">An HR administrator account is required. <button onClick={leave}>Use another account</button></p>}<Suspense fallback={<p>Loading…</p>}><EditorialHub onEnter={() => setOpen(true)} /></Suspense>{open && <div className="overlay auth-overlay"><section role="dialog" aria-modal="true" aria-label="HR sign in" onKeyDown={e => { if (e.key === "Escape") setOpen(false); }}><button className="light" onClick={() => setOpen(false)}>Close</button><Login /></section></div>}</div>;
}
export function HRWorkspace() {
  const me = useData<HR>(sessionStorage.access ? "/auth/me" : "");
  if (!sessionStorage.access) return <Navigate to="/" replace />;
  if (me.error) return <main><p role="alert">{me.error.message}</p><button onClick={() => me.refetch()}>Retry</button><button onClick={leave}>Sign out</button></main>;
  if (!me.data) return <main role="status">Checking your session…</main>;
  if (!["hr_admin", "sys_admin"].includes(me.data.role)) return <main><p>HR administrator access is required.</p><button onClick={leave}>Sign out</button></main>;
  return <div className="hr-workspace"><aside><Brand /><nav aria-label="HR workspace">{["Dashboard", "Interviews"].map(name => <NavLink key={name} to={"/" + name.toLowerCase()}>{name}</NavLink>)}</nav><footer><strong>{me.data.full_name}</strong><p>{me.data.email}</p><details><summary>Settings</summary><p>Account role: {me.data.role.replaceAll("_", " ")}</p><Link to="/forgot-password">Password help</Link></details><button onClick={async () => { try { await api("/auth/logout", {}); } finally { leave(); } }}>Sign out</button></footer></aside><main><Outlet /></main></div>;
}
export function PasswordRecovery() {
  return <main className="password-help"><Brand /><h1>Password recovery</h1><p>Self-service password recovery is not available for this workspace. Contact your system administrator to restore access to your HR account.</p><Link to="/">Return to HR sign in</Link></main>;
}
