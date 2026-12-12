import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "../auth";

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">ERISA<span>Recovery</span></div>
        <NavLink to="/" end className="nav-link">Work queue</NavLink>
        <NavLink to="/dashboard" className="nav-link">Recovery dashboard</NavLink>
        <NavLink to="/import" className="nav-link">Import claims</NavLink>
        <div className="spacer" />
        <div className="user">
          Signed in as
          <b>{user?.name}</b>
          {user?.email}
        </div>
        <button className="logout-btn" onClick={logout}>Sign out</button>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
