import * as React from "react";
import { Link, Route, useRouter, useLocation } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { FileMusic, Info } from "lucide-react";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar";
import { AppTitle } from "./AppTitle";

import { LinkButton } from "../ui/link-button";
import { Button } from "../ui/button";
import { LanguageSwitcher } from "../LanguageSwitcher";
import { RouteTreeMenu } from "./RouteTreeMenu";

export function AppSidebar({ ...props }: React.ComponentProps<typeof Sidebar>) {
  const { routeTree } = useRouter();
  const { t } = useTranslation();

  const filteredRoutes = (routeTree.children as unknown as Route[])
    .filter((route) => route.path !== "/")
    .sort((a, b) => {
      const aIndex =
        a.options.staticData?.sortIndex ?? Number.POSITIVE_INFINITY;
      const bIndex =
        b.options.staticData?.sortIndex ?? Number.POSITIVE_INFINITY;
      return aIndex - bIndex;
    });

  const { isMobile, setOpenMobile } = useSidebar();
  const location = useLocation();

  React.useEffect(() => {
    if (isMobile) {
      setOpenMobile(false);
    }
  }, [location.pathname, isMobile, setOpenMobile]);

  return (
    <Sidebar {...props}>
      <SidebarHeader className="items-center flex flex-row gap-2 h-16 pl-4 pr-2">
        <Link
          to="/"
          title={import.meta.env.VITE_APP_TITLE}
        >
          <div className="flex aspect-square size-10 items-center justify-center rounded-lg bg-teal-600 text-sidebar-primary-foreground ">
            <FileMusic className="size-6" />
          </div>
        </Link>
        <div className="font-semibold grow truncate">
          <Link
            to="/"
            title={import.meta.env.VITE_APP_TITLE}
          >
            <AppTitle
              isMultiLine
              appTitle={import.meta.env.VITE_APP_TITLE}
              appVersion={`v${import.meta.env.PACKAGE_VERSION}`}
            />
          </Link>
        </div>
      </SidebarHeader>

      <SidebarContent className="gap-0">
        <SidebarGroup>
          <SidebarGroupLabel>{t("nav.navigation")}</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <RouteTreeMenu routes={filteredRoutes} />
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
      <SidebarFooter>
        <LinkButton
          to="/about"
          title={t("nav.about")}
          variant="secondary"
        >
          <Info />
          {t("nav.info")}
        </LinkButton>
        <Button
          render={
            <a
              href="https://github.com/Karstack-overflow/muSheetFlow"
              target="_blank"
            />
          }
          nativeButton={false}
          className="dark:fill-white"
          variant="ghost"
        >
          <svg
            role="img"
            viewBox="0 0 24 24"
            xmlns="http://www.w3.org/2000/svg"
          >
            <title>GitHub</title>
            <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
          </svg>
        </Button>
        <LanguageSwitcher />
      </SidebarFooter>
    </Sidebar>
  );
}
