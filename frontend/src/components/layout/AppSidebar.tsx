import { useEffect } from "react";
import { Link, useLocation } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Drum, FileMusic, Info, Library, Package } from "lucide-react";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarHeader, SidebarMenu, SidebarMenuButton,
  SidebarMenuItem, SidebarRail, useSidebar,
} from "@/components/ui/sidebar";
import { APP_NAME } from "@/lib/constants";
import { LanguageSwitcher } from "../LanguageSwitcher";

const PAGES = [
  { to: "/projects", label: "nav.projects", icon: Library },
  { to: "/jobs", label: "nav.jobs", icon: Package },
  { to: "/mapping", label: "nav.mapping", icon: Drum },
] as const;
const ABOUT = { to: "/about", label: "nav.about", icon: Info } as const;

function PageLink({ to, label, icon: Icon }: (typeof PAGES)[number] | typeof ABOUT) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  return (
    <SidebarMenuItem>
      <SidebarMenuButton className="h-10 gap-3 px-3 font-medium data-active:bg-primary/10 data-active:text-primary" isActive={pathname === to || pathname.startsWith(`${to}/`)} render={<Link to={to} />}>
        <Icon />
        <span>{t(label)}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  );
}

export function AppSidebar() {
  const { isMobile, setOpenMobile } = useSidebar();
  const { pathname } = useLocation();
  useEffect(() => {
    if (isMobile) setOpenMobile(false);
  }, [pathname, isMobile, setOpenMobile]);

  return (
    <Sidebar>
      <SidebarHeader className="h-14 justify-center px-4">
        <Link to="/projects" className="flex items-center gap-3 text-lg font-semibold">
          <span className="flex size-9 items-center justify-center rounded-lg bg-teal-600 text-white">
            <FileMusic className="size-5" aria-hidden="true" />
          </span>
          {APP_NAME}
        </Link>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu>{PAGES.map((page) => <PageLink key={page.to} {...page} />)}</SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
      <SidebarFooter>
        <SidebarMenu><PageLink {...ABOUT} /></SidebarMenu>
        <LanguageSwitcher />
      </SidebarFooter>
    </Sidebar>
  );
}
