import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import {
  apiRequest,
  type AuthUser,
  type LoginResponse,
  type RefreshResponse,
  type StudentAccessLoginResponse,
  type StudentProfileCreateResponse,
} from "../lib/api";
import { KEYS, safeGet, safeSet } from "../lib/storage";

interface StaffSession {
  accessToken: string;
  refreshToken: string;
  user: AuthUser;
}

interface StudentSession {
  accessToken: string;
  studentId: string;
}

interface AuthContextValue {
  staff: StaffSession | null;
  student: StudentSession | null;
  staffNotice: string | null;
  studentNotice: string | null;
  clearNotices: () => void;
  loginStaff: (email: string, password: string) => Promise<AuthUser>;
  logoutStaff: (reason?: string) => void;
  staffRequest: <T>(path: string, options?: RequestInit) => Promise<T>;
  createStudentProfile: (payload: {
    language: string;
    degree_level?: string;
    category?: string;
    state?: string;
    income_bracket?: number | null;
    interests?: string[];
  }) => Promise<StudentProfileCreateResponse>;
  loginStudentWithCode: (accessCode: string) => Promise<StudentSession>;
  logoutStudent: (reason?: string) => void;
  studentRequest: <T>(path: string, options?: RequestInit) => Promise<T>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [staff, setStaff] = useState<StaffSession | null>(() =>
    safeGet<StaffSession>(KEYS.staffSession),
  );
  const [student, setStudent] = useState<StudentSession | null>(() =>
    safeGet<StudentSession>(KEYS.studentSession),
  );
  const [staffNotice, setStaffNotice] = useState<string | null>(null);
  const [studentNotice, setStudentNotice] = useState<string | null>(null);
  const refreshInFlight = useRef<Promise<string | null> | null>(null);

  const persistStaff = useCallback((next: StaffSession | null) => {
    setStaff(next);
    safeSet(KEYS.staffSession, next);
  }, []);

  const persistStudent = useCallback((next: StudentSession | null) => {
    setStudent(next);
    safeSet(KEYS.studentSession, next);
  }, []);

  const logoutStaff = useCallback(
    (reason?: string) => {
      persistStaff(null);
      setStaffNotice(reason ?? null);
    },
    [persistStaff],
  );

  const logoutStudent = useCallback(
    (reason?: string) => {
      persistStudent(null);
      setStudentNotice(reason ?? null);
    },
    [persistStudent],
  );

  const clearNotices = useCallback(() => {
    setStaffNotice(null);
    setStudentNotice(null);
  }, []);

  const loginStaff = useCallback(
    async (email: string, password: string): Promise<AuthUser> => {
      const res = await apiRequest<LoginResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const session: StaffSession = {
        accessToken: res.access_token,
        refreshToken: res.refresh_token,
        user: res.user,
      };
      setStaffNotice(null);
      persistStaff(session);
      return res.user;
    },
    [persistStaff],
  );

  const refreshStaffToken = useCallback(async (): Promise<string | null> => {
    if (!staff?.refreshToken) {
      logoutStaff("Your session expired. Please sign in again.");
      return null;
    }
    if (refreshInFlight.current) {
      return refreshInFlight.current;
    }
    const promise = (async () => {
      try {
        const refreshed = await apiRequest<RefreshResponse>("/api/auth/refresh", {
          method: "POST",
          body: JSON.stringify({ refresh_token: staff.refreshToken }),
        });
        const next: StaffSession = { ...staff, accessToken: refreshed.access_token };
        persistStaff(next);
        return refreshed.access_token;
      } catch {
        logoutStaff("Your session expired. Please sign in again.");
        return null;
      } finally {
        refreshInFlight.current = null;
      }
    })();
    refreshInFlight.current = promise;
    return promise;
  }, [staff, logoutStaff, persistStaff]);

  const staffRequest = useCallback(
    <T,>(path: string, options: RequestInit = {}) =>
      apiRequest<T>(path, {
        ...options,
        token: staff?.accessToken,
        onUnauthorized: refreshStaffToken,
      }),
    [staff?.accessToken, refreshStaffToken],
  );

  const createStudentProfile = useCallback(
    async (payload: {
      language: string;
      degree_level?: string;
      category?: string;
      state?: string;
      income_bracket?: number | null;
      interests?: string[];
    }) => {
      const res = await apiRequest<StudentProfileCreateResponse>("/api/student/profile", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setStudentNotice(null);
      persistStudent({ accessToken: res.access_token, studentId: res.student_id });
      return res;
    },
    [persistStudent],
  );

  const loginStudentWithCode = useCallback(
    async (accessCode: string): Promise<StudentSession> => {
      const res = await apiRequest<StudentAccessLoginResponse>("/api/student/access-login", {
        method: "POST",
        body: JSON.stringify({ access_code: accessCode.trim() }),
      });
      const next: StudentSession = {
        accessToken: res.access_token,
        studentId: res.student_id,
      };
      setStudentNotice(null);
      persistStudent(next);
      return next;
    },
    [persistStudent],
  );

  const studentRequest = useCallback(
    <T,>(path: string, options: RequestInit = {}) =>
      apiRequest<T>(path, {
        ...options,
        token: student?.accessToken,
        onUnauthorized: async () => {
          logoutStudent("Your My Space session expired. Please sign in with your access code.");
          return null;
        },
      }),
    [student?.accessToken, logoutStudent],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      staff,
      student,
      staffNotice,
      studentNotice,
      clearNotices,
      loginStaff,
      logoutStaff,
      staffRequest,
      createStudentProfile,
      loginStudentWithCode,
      logoutStudent,
      studentRequest,
    }),
    [
      staff,
      student,
      staffNotice,
      studentNotice,
      clearNotices,
      loginStaff,
      logoutStaff,
      staffRequest,
      createStudentProfile,
      loginStudentWithCode,
      logoutStudent,
      studentRequest,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
