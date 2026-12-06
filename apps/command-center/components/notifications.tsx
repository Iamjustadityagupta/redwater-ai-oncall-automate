"use client";

import { useState } from "react";

export type NotificationItem = {
  id: string;
  time: string;
  title: string;
  detail: string;
  level: "ok" | "warn" | "err";
};

export function NotificationBell({
  items,
  onClear,
}: {
  items: NotificationItem[];
  onClear: () => void;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div className="notif-wrap">
      <button
        type="button"
        className="btn"
        onClick={() => setOpen((v) => !v)}
        aria-label="Toggle incident notifications"
      >
        Notifications
        {items.length > 0 && <span className="notif-count">{items.length}</span>}
      </button>

      {open && (
        <div className="notif-popover" role="region" aria-label="Incident status messages">
          <div className="card-head">
            <strong style={{ fontSize: 13 }}>Incident Status Messages</strong>
            <button type="button" className="btn" style={{ padding: "3px 8px", fontSize: 11 }} onClick={onClear}>
              Clear
            </button>
          </div>
          {items.length === 0 ? (
            <p className="muted" style={{ margin: 0, fontSize: 12 }}>
              No status messages yet.
            </p>
          ) : (
            items.map((n) => (
              <div key={n.id} className="notif-item">
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong style={{ color: n.level === "err" ? "#f87171" : n.level === "warn" ? "#fbbf24" : "#34d399" }}>
                    {n.title}
                  </strong>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {n.time}
                  </span>
                </div>
                <p className="muted" style={{ margin: "3px 0 0", fontSize: 11.5 }}>
                  {n.detail}
                </p>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}

export function ToastStack({
  toasts,
  onDismiss,
}: {
  toasts: NotificationItem[];
  onDismiss: (id: string) => void;
}) {
  if (!toasts.length) return null;
  return (
    <div className="toast-stack" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast-item ${t.level}`}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <strong>{t.title}</strong>
            <button
              type="button"
              onClick={() => onDismiss(t.id)}
              style={{
                background: "transparent",
                border: "none",
                color: "#9b9b9b",
                cursor: "pointer",
                fontSize: 14,
                lineHeight: 1,
              }}
              aria-label="Dismiss notification"
            >
              ×
            </button>
          </div>
          <div className="muted" style={{ fontSize: 12, marginTop: 3 }}>
            {t.detail}
          </div>
        </div>
      ))}
    </div>
  );
}
