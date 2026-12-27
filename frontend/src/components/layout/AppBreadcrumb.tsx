import { Fragment } from "react";
import { Link, useMatches } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import {
  Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator,
} from "../ui/breadcrumb";

/** Where the page is, for example "Projects / Radetzky March". */
export function AppBreadcrumb() {
  const { t } = useTranslation();
  const matches = useMatches();
  if (matches.some((match) => match.status === "pending")) return null;

  const crumbs = matches.flatMap((match) => {
    const { title, getDynamicTitle } = match.staticData ?? {};
    const text = getDynamicTitle?.(match) ?? (title && t(title));
    return text ? [{ id: match.id, to: match.pathname, text }] : [];
  });
  return (
    <Breadcrumb className="min-w-0">
      <BreadcrumbList className="flex-nowrap">
        {crumbs.map(({ id, to, text }, index) => index < crumbs.length - 1 ? (
          <Fragment key={id}>
            <BreadcrumbItem><BreadcrumbLink render={<Link to={to} />}>{text}</BreadcrumbLink></BreadcrumbItem>
            <BreadcrumbSeparator>/</BreadcrumbSeparator>
          </Fragment>
        ) : (
          <BreadcrumbItem className="min-w-0" key={id}><BreadcrumbPage className="truncate">{text}</BreadcrumbPage></BreadcrumbItem>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  );
}
