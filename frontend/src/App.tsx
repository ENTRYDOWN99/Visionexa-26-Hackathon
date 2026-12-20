import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import {
  KEYS,
  deleteSavedChat,
  getSavedChats,
  safeGet,
  safeSet,
  upsertSavedChat,
  type SavedChatSummary,
} from "./lib/storage";
import { WorkspaceShell } from "./components/layout/WorkspaceShell";
import { LoadingSkeleton } from "./components/ui/Card";

// Lazy-loaded screens for fast initial paint
const HelpChatScreen = lazy(() =>
  import("./screens/public/HelpChatScreen").then((m) => ({ default: m.HelpChatScreen })),
);
const PublishedDocsScreen = lazy(() =>
  import("./screens/public/PublishedDocsScreen").then((m) => ({ default: m.PublishedDocsScreen })),
);
const ProfileScreen = lazy(() =>
  import("./screens/public/ProfileScreen").then((m) => ({ default: m.ProfileScreen })),
);
const TrackTicketScreen = lazy(() =>
  import("./screens/public/TrackTicketScreen").then((m) => ({ default: m.TrackTicketScreen })),
);
const UnifiedAuthScreen = lazy(() =>
  import("./screens/public/AuthScreen").then((m) => ({ default: m.UnifiedAuthScreen })),
);
const MySpaceOverviewScreen = lazy(() =>
  import("./screens/student/MySpaceOverviewScreen").then((m) => ({ default: m.MySpaceOverviewScreen })),
);
const StudentScholarshipsScreen = lazy(() =>
  import("./screens/student/StudentScholarshipsScreen").then((m) => ({ default: m.StudentScholarshipsScreen })),
);
const StudentChecklistsScreen = lazy(() =>
  import("./screens/student/StudentChecklistsScreen").then((m) => ({ default: m.StudentChecklistsScreen })),
);
const MyRequestsScreen = lazy(() =>
  import("./screens/student/MyRequestsScreen").then((m) => ({ default: m.MyRequestsScreen })),
);
const StaffDashboardScreen = lazy(() =>
  import("./screens/staff/StaffDashboardScreen").then((m) => ({ default: m.StaffDashboardScreen })),
);
const TicketManagementScreen = lazy(() =>
  import("./screens/staff/TicketManagementScreen").then((m) => ({ default: m.TicketManagementScreen })),
);
const ScholarshipsManageScreen = lazy(() =>
  import("./screens/staff/ScholarshipsManageScreen").then((m) => ({ default: m.ScholarshipsManageScreen })),
);
const FaqsManageScreen = lazy(() =>
  import("./screens/staff/FaqsManageScreen").then((m) => ({ default: m.FaqsManageScreen })),
);
const ChecklistTemplatesScreen = lazy(() =>
  import("./screens/staff/ChecklistTemplatesScreen").then((m) => ({ default: m.ChecklistTemplatesScreen })),
);
const DocumentsManageScreen = lazy(() =>
  import("./screens/admin/DocumentsManageScreen").then((m) => ({ default: m.DocumentsManageScreen })),
);

function normalizePath(hash: string): string {
  const cleaned = hash.replace(/^#/, "");
  if (!cleaned || cleaned === "/") return "/";
  return cleaned.startsWith("/") ? cleaned : `/${cleaned}`;
}

function makeChatId(): string {
  return `chat-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
}

function useHashRouter() {
  const [route, setRoute] = useState<string>(() => normalizePath(window.location.hash));

  useEffect(() => {
    const onHash = () => setRoute(normalizePath(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const navigate = useCallback((path: string) => {
    const target = path.startsWith("/") ? path : `/${path}`;
    window.location.hash = `#${target}`;
    setRoute(target);
  }, []);

  return { route, navigate };
}

function AppContent() {
  const { staff, student } = useAuth();
  const { route, navigate } = useHashRouter();
  const [language, setLanguage] = useState<string>(() => safeGet<string>(KEYS.uiLang) ?? "en");
  const [trackCodeHint, setTrackCodeHint] = useState("");
  const [chatCategoryHint, setChatCategoryHint] = useState("all");

  // ChatGPT-style local chat history
  const [recentChats, setRecentChats] = useState<SavedChatSummary[]>(() => getSavedChats());
  const [activeChatId, setActiveChatId] = useState<string>(() => makeChatId());

  const handleLanguageChange = (lang: string) => {
    setLanguage(lang);
    safeSet(KEYS.uiLang, lang);
  };

  const handleNewChat = useCallback(() => {
    setActiveChatId(makeChatId());
    setChatCategoryHint("all");
  }, []);

  const handleSaveChat = useCallback((chat: SavedChatSummary) => {
    setRecentChats(upsertSavedChat(chat));
  }, []);

  const handleSelectChat = useCallback((chatId: string) => {
    setActiveChatId(chatId);
  }, []);

  const handleDeleteChat = useCallback(
    (chatId: string) => {
      setRecentChats(deleteSavedChat(chatId));
      if (activeChatId === chatId) {
        setActiveChatId(makeChatId());
      }
    },
    [activeChatId],
  );

  const handleTrackNavigate = useCallback(
    (code: string) => {
      setTrackCodeHint(code);
      navigate("/track");
    },
    [navigate],
  );

  const handleAskCategory = useCallback(
    (cat: string) => {
      setChatCategoryHint(cat || "all");
      setActiveChatId(makeChatId());
      navigate("/");
    },
    [navigate],
  );

  const activeSavedChat = recentChats.find((c) => c.id === activeChatId);
  const isAdmin = staff?.user.role === "admin";

  const renderPage = () => {
    if (route === "/docs") {
      return <PublishedDocsScreen onAskCategory={handleAskCategory} />;
    }
    if (route === "/track") {
      return <TrackTicketScreen initialCode={trackCodeHint} />;
    }
    if (route === "/profile") {
      return (
        <ProfileScreen
          language={language}
          onLanguageChange={handleLanguageChange}
          onNavigate={navigate}
        />
      );
    }
    if (route === "/auth") {
      return (
        <UnifiedAuthScreen
          initialMode="student_login"
          defaultLanguage={language}
          onStudentSuccess={() => navigate("/student")}
          onStaffSuccess={() => navigate("/staff")}
          onBack={() => navigate("/")}
        />
      );
    }
    if (route === "/login/staff") {
      return (
        <UnifiedAuthScreen
          initialMode="staff_login"
          defaultLanguage={language}
          onStudentSuccess={() => navigate("/student")}
          onStaffSuccess={() => navigate("/staff")}
          onBack={() => navigate("/")}
        />
      );
    }

    // Protected Student My Space routes
    if (route.startsWith("/student")) {
      if (!student) {
        return (
          <UnifiedAuthScreen
            initialMode="student_login"
            defaultLanguage={language}
            onStudentSuccess={() => navigate("/student")}
            onStaffSuccess={() => navigate("/staff")}
            onBack={() => navigate("/")}
          />
        );
      }
      if (route === "/student/scholarships") return <StudentScholarshipsScreen />;
      if (route === "/student/checklists") return <StudentChecklistsScreen />;
      if (route === "/student/requests") return <MyRequestsScreen />;
      if (route === "/student/chat") {
        return (
          <HelpChatScreen
            key={`stu-${activeChatId}`}
            language={language}
            chatId={activeChatId}
            initialTurns={activeSavedChat?.messages}
            initialCategory={chatCategoryHint}
            onSaveChat={handleSaveChat}
            onNavigateTrack={handleTrackNavigate}
          />
        );
      }
      return <MySpaceOverviewScreen onNavigate={navigate} />;
    }

    // Protected Staff / Admin routes
    if (route.startsWith("/staff")) {
      if (!staff) {
        return (
          <UnifiedAuthScreen
            initialMode="staff_login"
            defaultLanguage={language}
            onStudentSuccess={() => navigate("/student")}
            onStaffSuccess={() => navigate("/staff")}
            onBack={() => navigate("/")}
          />
        );
      }
      if (route === "/staff/tickets") return <TicketManagementScreen />;
      if (route === "/staff/documents") return <DocumentsManageScreen isAdmin={isAdmin} />;
      if (route === "/staff/scholarships") return <ScholarshipsManageScreen isAdmin={isAdmin} />;
      if (route === "/staff/faqs") return <FaqsManageScreen isAdmin={isAdmin} />;
      if (route === "/staff/templates") return <ChecklistTemplatesScreen isAdmin={isAdmin} />;
      return <StaffDashboardScreen onNavigate={navigate} isAdmin={isAdmin} />;
    }

    // Default: Public Help Chat
    return (
      <HelpChatScreen
        key={activeChatId}
        language={language}
        chatId={activeChatId}
        initialTurns={activeSavedChat?.messages}
        initialCategory={chatCategoryHint}
        onSaveChat={handleSaveChat}
        onNavigateTrack={handleTrackNavigate}
      />
    );
  };

  return (
    <WorkspaceShell
      currentPath={route}
      onNavigate={navigate}
      language={language}
      onLanguageChange={handleLanguageChange}
      onNewChat={handleNewChat}
      recentChats={recentChats}
      activeChatId={activeChatId}
      onSelectChat={handleSelectChat}
      onDeleteChat={handleDeleteChat}
    >
      <Suspense fallback={<LoadingSkeleton rows={4} />}>{renderPage()}</Suspense>
    </WorkspaceShell>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </ToastProvider>
  );
}
