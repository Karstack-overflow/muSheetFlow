import { createFileRoute } from "@tanstack/react-router";
import JobView from "@/components/jobs/JobView";
import { jobDetailsQueryOptions } from "@/lib/queries";

export const Route = createFileRoute("/jobs/$jobid")({
  component: RouteComponent,
  loader: async ({ params: { jobid }, context: { queryClient } }) => {
    const jobDetails = await queryClient.fetchQuery(jobDetailsQueryOptions(jobid));
    return { jobDetails };
  },
  staticData: {
    getDynamicTitle: ({ loaderData }) => loaderData?.jobDetails.project,
  },
});

function RouteComponent() {
  const { jobid } = Route.useParams();
  return <JobView key={jobid} jobId={jobid} />;
}
