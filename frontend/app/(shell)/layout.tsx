import Sidebar from "@/components/Sidebar";
import { UrgentToast } from "@/components/shell/Shared";
import { AppProvider } from "@/lib/store";

// Full-screen app: lime rail fixed on the left (top bar and bottom tabs on phones), the page fills the rest.
// AppProvider keeps patients, alerts and the selected patient shared across pages.
export default function ShellLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppProvider>
      <div className="relative flex min-h-screen flex-col bg-paper lg:flex-row">
        <div aria-hidden className="night-sky" />
        <div className="sticky top-0 z-30 lg:h-screen">
          <Sidebar />
        </div>
        {/* bottom padding keeps content clear of the phone tab bar */}
        <main className="relative z-[1] min-w-0 flex-1 pb-[calc(68px+env(safe-area-inset-bottom))] lg:pb-0">{children}</main>
      </div>
      <UrgentToast />
    </AppProvider>
  );
}
