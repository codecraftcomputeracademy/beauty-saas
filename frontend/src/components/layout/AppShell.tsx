import { useEffect, useMemo, useState, useRef, type ReactNode } from "react";
import { navigationGroups } from "./navigation";

type AppShellProps = {
  activePage: string;
  pageDescription: string;
  apiStatus: string;
  apiError: string;
  onNavigate: (page: string) => void;
  onLogout: () => void;
  onChangePassword: () => void;
  permissionCodes: string[] | null;
  organizationPermissionCodes: string[] | null;
  organizationGrants: string[];
  children: ReactNode;
};

export default function AppShell({
  activePage,
  pageDescription,
  apiStatus,
  apiError,
  onNavigate,
  onLogout,
  onChangePassword,
  permissionCodes,
  organizationPermissionCodes,
  organizationGrants,
  children,
}: AppShellProps) {
  const activeGroup = useMemo(
    () =>
      navigationGroups.find((group) =>
        group.items.some((item) => item.label === activePage),
      )?.label ?? "Workspace",
    [activePage],
  );
  const [expandedGroups, setExpandedGroups] = useState<string[]>([activeGroup]);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [isMobile, setIsMobile] = useState(() => window.matchMedia("(max-width: 760px)").matches);
  const menuButton = useRef<HTMLButtonElement>(null);
  const menuPanel = useRef<HTMLElement>(null);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 760px)");
    const resize = () => { setIsMobile(media.matches); setMobileNavOpen(false); if (media.matches) setSidebarCollapsed(false); };
    media.addEventListener("change", resize);
    return () => media.removeEventListener("change", resize);
  }, []);
  useEffect(() => {
    if (!isMobile || !mobileNavOpen) return;
    const panel = menuPanel.current;
    const first = panel?.querySelector<HTMLButtonElement>("button");
    first?.focus();
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); setMobileNavOpen(false); }
      if (event.key === "Tab") {
        const controls = Array.from(panel?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], [tabindex="0"]') || []);
        const firstControl = controls[0], lastControl = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === firstControl) { event.preventDefault(); lastControl?.focus(); }
        else if (!event.shiftKey && document.activeElement === lastControl) { event.preventDefault(); firstControl?.focus(); }
      }
    };
    window.addEventListener("keydown", keydown);
    return () => { window.removeEventListener("keydown", keydown); menuButton.current?.focus(); };
  }, [isMobile, mobileNavOpen]);


  const visibleGroups = useMemo(() => {
    const codes = new Set(permissionCodes ?? []);
    const organizationCodes = new Set(organizationGrants);
    return navigationGroups
      .map((group) => ({
        ...group,
        items: group.items.filter((item) => {
          if (!item.implemented) return false;
          if (item.label === "Dashboard") return true;
          if (!item.permission || permissionCodes === null) return false;
          const required = Array.isArray(item.permission)
            ? item.permission
            : [item.permission];
          const effectiveCodes = item.permissionScope === "organization"
            ? new Set(organizationGrants)
            : item.permissionScope === "shared_customer"
              ? new Set(organizationPermissionCodes ?? [])
              : codes;
          return required.some((code) => (item.organizationOnlyPermissions?.includes(code) ? organizationCodes : effectiveCodes).has(code));
        }),
      }))
      .filter((group) => group.items.length > 0);
  }, [permissionCodes, organizationPermissionCodes, organizationGrants]);

  const activeAllowed = visibleGroups.some((group) =>
    group.items.some((item) => item.label === activePage),
  );

  useEffect(() => {
    setExpandedGroups((current) =>
      current.includes(activeGroup) ? current : [...current, activeGroup],
    );
  }, [activeGroup]);

  useEffect(() => {
    if (permissionCodes !== null && !activeAllowed) onNavigate("Dashboard");
  }, [activeAllowed, permissionCodes, onNavigate]);

  function navigate(label: string) {
    onNavigate(label);
    setMobileNavOpen(false);
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      {mobileNavOpen && (
        <button
          className="mobile-nav-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
        />
      )}
      <aside
        ref={menuPanel} id="main-navigation" inert={isMobile && !mobileNavOpen}
        className={`app-sidebar ${mobileNavOpen ? "app-sidebar--mobile-open" : ""} ${sidebarCollapsed ? "app-sidebar--collapsed" : ""}`}
        aria-label="Main navigation"
      >
        <div className="sidebar-brand">
          <div className="brand-mark" aria-hidden="true">
            b<span>+</span>
          </div>
          {!sidebarCollapsed && (
            <div className="brand-copy">
              <strong>
                Beauty<span>+</span>
              </strong>
              <small>Salon Management</small>
            </div>
          )}
          <button
            className="sidebar-collapse-button"
            type="button"
            onClick={() => isMobile ? setMobileNavOpen(false) : setSidebarCollapsed((value) => !value)}
            aria-label={
              isMobile ? "Close navigation" : sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"
            }
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? "»" : "«"}
          </button>
        </div>

        {!sidebarCollapsed && (
          <div className="sidebar-section-label">WORKSPACE</div>
        )}
        <nav className="sidebar-navigation">
          {visibleGroups.map((group) => {
            const expanded = expandedGroups.includes(group.label);
            const groupHasActive = group.items.some(
              (item) => item.label === activePage,
            );
            return (
              <section
                className={`nav-group ${groupHasActive ? "nav-group--active" : ""}`}
                key={group.label}
              >
                <button
                  className={`nav-group-toggle ${groupHasActive ? "nav-group-toggle--active" : ""}`}
                  type="button"
                  aria-expanded={sidebarCollapsed ? false : expanded}
                  aria-label={sidebarCollapsed ? group.label : undefined}
                  title={sidebarCollapsed ? group.label : undefined}
                  onClick={() => {
                    if (sidebarCollapsed) setSidebarCollapsed(false);
                    setExpandedGroups((current) =>
                      current.includes(group.label)
                        ? current.filter((name) => name !== group.label)
                        : [...current, group.label],
                    );
                  }}
                >
                  <span className="nav-icon" aria-hidden="true">
                    {group.icon}
                  </span>
                  {!sidebarCollapsed && (
                    <>
                      <span className="nav-group-name">{group.label}</span>
                      <span className="nav-chevron" aria-hidden="true">
                        {expanded ? "⌄" : "›"}
                      </span>
                    </>
                  )}
                </button>
                {!sidebarCollapsed && expanded && (
                  <div className="nav-group-items">
                    {group.items.map((item) => {
                      const isActive = activePage === item.label;
                      const isImplemented = item.implemented === true;
                      return (
                        <button
                          key={item.label}
                          type="button"
                          className={`nav-item ${isActive ? "nav-item--active" : ""} ${!isImplemented ? "nav-item--planned" : ""}`}
                          aria-current={isActive ? "page" : undefined}
                          aria-disabled={!isImplemented}
                          title={
                            !isImplemented
                              ? `${item.label} — planned for a later phase`
                              : item.label
                          }
                          onClick={() => {
                            if (isImplemented) navigate(item.label);
                          }}
                        >
                          <span className="nav-item-dot" aria-hidden="true">
                            {item.icon ?? "·"}
                          </span>
                          <span className="nav-item-label">{item.label}</span>
                          {!isImplemented && (
                            <span className="nav-planned-label">Later</span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </section>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          {!sidebarCollapsed && (
            <div className="sidebar-footer-note">
              <span className="status-dot" /> Salon workspace
            </div>
          )}
          <button
            type="button"
            className="sign-out-button"
            onClick={onLogout}
            title="Sign out"
          >
            <span aria-hidden="true">↪</span>
            {!sidebarCollapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <div className="app-main-column" inert={isMobile && mobileNavOpen}>
        <header className="app-topbar">
          <div className="topbar-heading">
            <button
              className="mobile-menu-button"
              type="button"
              ref={menuButton} aria-expanded={mobileNavOpen} aria-controls="main-navigation"
              aria-label="Open navigation"
              onClick={() => setMobileNavOpen(true)}
            >
              ☰
            </button>
            <div className="breadcrumbs">
              <span>Beauty+</span>
              <span aria-hidden="true">/</span>
              <span>{activeGroup}</span>
            </div>
            <h1 className="sr-only">{activePage}</h1>
            <p className="sr-only">{pageDescription}</p>
          </div>
          <div className="topbar-actions">
            <div
              className={`api-health api-health--${apiStatus === "Connected" ? "good" : apiStatus === "Connection failed" ? "bad" : "pending"}`}
              title={apiError || "Backend API status"}
            >
              <span className="status-dot" />
              <span className="api-health-label">
                API{" "}
                {apiStatus === "Connected"
                  ? "connected"
                  : apiStatus === "Connection failed"
                    ? "offline"
                    : "checking"}
              </span>
              {apiError && <span className="api-error-text">{apiError}</span>}
            </div>
            <button
              className="topbar-avatar"
              type="button"
              aria-label="Change your password"
              title="Change your password"
              onClick={onChangePassword}
            >
              U
            </button>
          </div>
        </header>
        <main id="main-content" className="app-content" tabIndex={-1}>
          {children}
        </main>
        <footer className="app-footer">
          <span>Beauty+ Salon Management</span>
          <span>Daily salon operations</span>
        </footer>
      </div>
    </div>
  );
}
