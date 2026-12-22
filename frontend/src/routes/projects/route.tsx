import { createFileRoute, Outlet } from "@tanstack/react-router";

export const Route = createFileRoute("/projects")({
  component: Outlet,
  staticData: { title: "nav.projects" },
});
