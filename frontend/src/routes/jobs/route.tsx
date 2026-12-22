import { createFileRoute, Outlet } from "@tanstack/react-router";

export const Route = createFileRoute("/jobs")({
  component: Outlet,
  staticData: { title: "nav.jobs" },
});
