"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { PageSkeleton } from "@/components/ui";
import { MobileDrawer, Sidebar } from "./sidebar";
import { Topbar } from "./topbar";

export function AppShell({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();
  const [drawer, setDrawer] = useState(false);
  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <MobileDrawer open={drawer} onClose={() => setDrawer(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setDrawer(true)} />
        <main id="main" className="mx-auto w-full max-w-[1600px] flex-1 p-3 sm:p-5 lg:p-6">
          {status === "authenticated" ? children : <PageSkeleton />}
        </main>
      </div>
    </div>
  );
}
