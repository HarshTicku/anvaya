import Sidebar from "@/components/Sidebar";
import { UrgentToast } from "@/components/shell/Shared";
import { AppProvider } from "@/lib/store";

// Full-screen app: lime rail fixed on the left (top bar on small screens), the page fills the rest.
// AppProvider keeps patients, alerts and the selected patient shared across pages.
export default function ShellLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppProvider>
      <div className="flex min-h-screen flex-col bg-[#f6f7f4] lg:flex-row">
        <div className="sticky top-0 z-30 lg:h-screen">
          <Sidebar />
        </div>
        <main className="min-w-0 flex-1">{children}</main>
      </div>
      <UrgentToast />
    </AppProvider>
  );
}
