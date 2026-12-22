import { SidebarTrigger } from "../ui/sidebar";
import { ModeToggle } from "../ModeToggle";
import { AppBreadcrumb } from "./AppBreadcrumb";

export const Header = () => (
  <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-3 border-b bg-background px-4">
    <SidebarTrigger />
    <AppBreadcrumb />
    <div className="ml-auto"><ModeToggle /></div>
  </header>
);
