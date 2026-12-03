import type { AppDef } from "../apps/registry";
import { shortcutGroups } from "../lib/keyboard";

/**
 * Keyboard help overlay (`?`, F1, Ctrl+?), as in the ts_gui picture: every shortcut of the CURRENT app first, then
 * the table, window and app-switching keys.
 */
export function ShortcutSheet({ app, onClose }: { app?: AppDef; onClose: () => void }) {
  const groups = shortcutGroups(app);
  return (
    <div className="k-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="keyboard shortcuts">
      <div className="k-dialog w-[720px] max-w-[95vw] max-h-[84vh]" onClick={(e) => e.stopPropagation()}>
        <div className="k-detail-head">
          <h2 className="k-detail-title">Help · {app?.label ?? "keys"}</h2>
          <span className="k-detail-right">
            <button className="k-detail-close" onClick={onClose} autoFocus>
              Esc ✕
            </button>
          </span>
        </div>
        <div className="k-detail-body">
          {app && (
            <p className="k-help-lead" data-help-app={app.id}>
              <b>{app.label}</b>: {app.primary}. One primary view, Enter opens the detail pane, Esc closes it.
            </p>
          )}
          {groups.map((g) => (
            <table key={g.title} className="k-table w-full" aria-label={g.title}>
              <thead>
                <tr>
                  <th colSpan={2}>{g.title}</th>
                </tr>
              </thead>
              <tbody>
                {g.items.map((s) => (
                  <tr key={s.keys.join("+") + s.what}>
                    <td className="whitespace-nowrap w-[1%]">
                      {s.keys.map((k, i) => (
                        <span key={i}>
                          {i > 0 && <span className="text-muted"> {s.join === "then" ? "then" : "/"} </span>}
                          <kbd>{k}</kbd>
                        </span>
                      ))}
                    </td>
                    <td>{s.what}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      </div>
    </div>
  );
}
