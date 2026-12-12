import Sidebar from "@/components/Sidebar";

// Full-screen app: lime rail fixed on the left (top bar on small screens), the page fills the rest.
export default function ShellLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-[#f6f7f4] lg:flex-row">
      <div className="sticky top-0 z-30 lg:h-screen">
        <Sidebar />
      </div>
      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
