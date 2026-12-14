import { useEffect, useRef, useState, type ComponentProps } from "react";
import LoginPage from "../LoginPage";
import LandingPage from "./LandingPage";
import { useAppearance } from "../Appearance";
import "./public.css";

type PublicAccessProps = Pick<ComponentProps<typeof LoginPage>, "onAuthenticated" | "onDemo">;

export default function PublicAccess(props: PublicAccessProps) {
  const [login, setLogin] = useState(() => location.hash === "#acceso");
  const { theme } = useAppearance();
  const view = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const syncRoute = () => setLogin(location.hash === "#acceso");
    window.addEventListener("hashchange", syncRoute);
    return () => window.removeEventListener("hashchange", syncRoute);
  }, []);

  useEffect(() => {
    if (login) {
      window.scrollTo(0, 0);
      view.current?.querySelector<HTMLElement>("#fy-login-title")?.focus({ preventScroll: true });
    } else if (location.hash === "" || location.hash === "#principal") {
      window.scrollTo(0, 0);
      if (location.hash === "#principal") {
        view.current?.querySelector<HTMLElement>("#principal")?.focus({ preventScroll: true });
      }
    }
  }, [login]);

  return (
    <div ref={view} className="fy-site" data-theme={theme}>
      {login ? <LoginPage {...props} onBack={() => { location.hash = "#principal"; }} /> : <LandingPage />}
    </div>
  );
}
