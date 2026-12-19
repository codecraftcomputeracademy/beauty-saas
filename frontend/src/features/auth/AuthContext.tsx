import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { apiRequest, ApiRequestError, login as loginRequest, type LoginResponse } from "../../lib/api";

type AuthContextValue = {
  session: LoginResponse | null;
  login: (
    hostname: string,
    username: string,
    password: string,
  ) => Promise<void>;
  logout: () => Promise<void>;
  expireSession: () => void;
  notice: string;
  completePasswordChange: () => void;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<LoginResponse | null>(null);

  const [notice, setNotice] = useState("");
  const login = useCallback(
    async (hostname: string, username: string, password: string) => {
      const result = await loginRequest({ hostname, username, password });
      setNotice("");
      setSession(result);
    },
    [],
  );

  const expireSession = useCallback(() => {
    setSession(null);
    setNotice("Your session ended. Sign in again.");
  }, []);

  const logout = useCallback(async () => {
    if (!session) return;
    try {
      await apiRequest("/auth/logout", { method: "POST", token: session.access_token });
    } catch (error) {
      if (!(error instanceof ApiRequestError && error.status === 401)) {
        setNotice("Sign-out could not be confirmed. Check the connection and try again.");
        return;
      }
    }
    setSession(null);
    setNotice("");
  }, [session]);

  const completePasswordChange = useCallback(() => {
    setSession(null);
    setNotice("Password changed. Sign in with your new password.");
  }, []);

  const value = useMemo(
    () => ({ session, login, logout, expireSession, notice, completePasswordChange }),
    [session, login, logout, expireSession, notice, completePasswordChange],
  );

  return <AuthContext.Provider value={value}>{session && notice && <p role="alert" className="bg-amber-100 p-3 text-center">{notice}</p>}{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}
