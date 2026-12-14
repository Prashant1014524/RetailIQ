import { useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Activity, ArrowUpRight, BarChart3, ChartNoAxesCombined, Database, FlaskConical, Gauge, LayoutDashboard,
  Menu, MessageSquareText, Moon, PanelLeftClose, Sun, Users, Wallet, Workflow, X,
} from "lucide-react";
import { Executive, Customers, Segments } from "./pages/analytics";
import { Anomalies, Churn, Reviews, Spending } from "./pages/intelligence";
import { DataManagement, ModelLab } from "./pages/operations";
import "./style.css";

const navigation = [
  { name: "Overview", items: [
    { path: "/", title: "Executive dashboard", icon: LayoutDashboard },
    { path: "/customers", title: "Customer analytics", icon: Users },
    { path: "/segments", title: "Segmentation", icon: Workflow },
  ] },
  { name: "Intelligence", items: [
    { path: "/churn", title: "Churn intelligence", icon: Activity },
    { path: "/spending", title: "Spending prediction", icon: Wallet },
    { path: "/anomalies", title: "Anomaly detection", icon: Gauge },
    { path: "/reviews", title: "Review intelligence", icon: MessageSquareText },
  ] },
  { name: "Workspace", items: [
    { path: "/models", title: "Model laboratory", icon: FlaskConical },
    { path: "/data", title: "Data management", icon: Database },
  ] },
];

function Shell() {
  const [dark, setDark] = useState(() => localStorage.getItem("retailiq-theme") === "dark");
  const [compact, setCompact] = useState(false);
  const [menu, setMenu] = useState(false);
  const location = useLocation();
  const page = navigation.flatMap(group => group.items).find(item => item.path === location.pathname);
  function toggleTheme() {
    const next = !dark;
    localStorage.setItem("retailiq-theme", next ? "dark" : "light");
    setDark(next);
  }
  return <div className="app-shell" data-theme={dark ? "dark" : "light"} data-compact={compact} data-menu={menu}>
    <a className="skip-link" href="#main">Skip to content</a>
    {menu && <button className="overlay" aria-label="Close navigation" onClick={() => setMenu(false)} />}
    <aside className="sidebar">
      <NavLink to="/" className="brand" onClick={() => setMenu(false)}><span className="brand-icon"><ChartNoAxesCombined size={21} /></span>
        <span>Retail<span className="brand-iq">IQ</span><small>Customer intelligence</small></span>
      </NavLink>
      <nav aria-label="Analytics workspace">
        {navigation.map(group => <div className="nav-group" key={group.name}>
          <h2>{group.name}</h2>
          {group.items.map(({ path, title, icon: Icon }) => <NavLink key={path} to={path} end={path === "/"} onClick={() => setMenu(false)} title={title}>
            <Icon size={18} strokeWidth={1.8} /><span>{title}</span>
          </NavLink>)}
        </div>)}
      </nav>
      <a className="api-link" href="/docs" target="_blank" rel="noreferrer"><BarChart3 size={17} /><span>API documentation</span><ArrowUpRight size={14} /></a>
    </aside>
    <div className="workspace">
      <div className="topbar">
        <button className="icon-button desktop-toggle" aria-label={compact ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCompact(!compact)}>
          <PanelLeftClose size={19} />
        </button>
        <button className="icon-button mobile-toggle" aria-label={menu ? "Close navigation" : "Open navigation"} onClick={() => setMenu(!menu)}>
          {menu ? <X size={21} /> : <Menu size={21} />}
        </button>
        <div className="breadcrumb"><span>Workspace</span><span>/</span><strong>{page?.title ?? "Overview"}</strong></div>
        <button className="icon-button theme-toggle" aria-label={dark ? "Use light mode" : "Use dark mode"} onClick={toggleTheme}>
          {dark ? <Sun size={19} /> : <Moon size={18} />}
        </button>
      </div>
      <main id="main"><Outlet /></main>
    </div>
  </div>;
}

const client = new QueryClient();
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Executive />} />
          <Route path="customers" element={<Customers />} />
          <Route path="segments" element={<Segments />} />
          <Route path="churn" element={<Churn />} />
          <Route path="spending" element={<Spending />} />
          <Route path="anomalies" element={<Anomalies />} />
          <Route path="reviews" element={<Reviews />} />
          <Route path="models" element={<ModelLab />} />
          <Route path="data" element={<DataManagement />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </QueryClientProvider>,
);
