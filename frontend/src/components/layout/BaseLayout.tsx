import type { ReactNode } from "react";
import { SidebarInset, SidebarProvider } from "../ui/sidebar";
import { Toaster } from "../ui/sonner";
import { AppSidebar } from "./AppSidebar";
import { Header } from "./Header";

export const BaseLayout = ({ children }: { children: ReactNode }) => (
  <>
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-w-0">
        <Header />
        <div className="flex flex-col p-3 sm:p-4">
          <div className="mx-auto w-full max-w-[100rem]">{children}</div>
        </div>
      </SidebarInset>
    </SidebarProvider>
    {/* The corners hold the theme button and the close buttons of the dialogs. */}
    <Toaster position="top-center" toastOptions={{
      classNames: { success: "[&_svg]:!text-green-500", error: "[&_svg]:!text-red-500" },
    }} />
  </>
);
