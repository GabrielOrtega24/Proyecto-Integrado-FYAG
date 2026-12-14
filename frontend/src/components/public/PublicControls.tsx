import { createElement } from "react";
import { useAppearance } from "../Appearance";
import icons from "./icons.json";

export function PublicIcon({ n, s = 18 }: { n: keyof typeof icons; s?: number }) {
  return (
    <svg aria-hidden="true" focusable="false" width={s} height={s} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {icons[n].map(([tag, attributes], index) => createElement(tag as string, { ...(attributes as object), key: index }))}
    </svg>
  );
}

const brandColors = ["#1352b7", "#0d75d6", "#009ab6", "#00abc1", "#398df4", "#215bcd"];

export function BrandMark() {
  return (
      <span className="fy-brand-lockup">
        <svg aria-hidden="true" width="36" height="39" viewBox="0 0 40 42">
          {brandColors.map((color, index) => (
            <path key={color} fill={color} transform={'rotate(' + index * 60 + ' 20 21)'}
              d="M16 16V4L20 1L24 4V10L19 13V18Z" />
          ))}
        </svg>
        <span><strong>FYAG</strong><small>Frío y Agroindustria</small></span>
      </span>
  );
}

export function BrandButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="fy-brand" onClick={onClick} aria-label="FYAG, ir al inicio">
      <BrandMark />
    </button>
  );
}

export function ThemeToggle() {
  const { theme, setTheme } = useAppearance();
  const dark = theme === "dark";
  const nextLabel = dark ? "Activar modo claro" : "Activar modo oscuro";
  return (
    <button type="button" className="theme-toggle" aria-label={nextLabel} title={nextLabel}
      onClick={() => setTheme(dark ? "light" : "dark")}>
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24"
        stroke="currentColor" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8">
        {dark ? <>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" />
        </> : <path d="M20.7 14.4A9 9 0 0 1 9.6 3.3a8.9 8.9 0 1 0 11.1 11.1Z" />}
      </svg>
    </button>
  );
}
