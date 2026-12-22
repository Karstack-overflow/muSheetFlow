import type { ReactNode } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { Trans, useTranslation } from "react-i18next";
import { APP_NAME } from "@/lib/constants";

const REPOSITORY = "https://github.com/Karstack-overflow/muSheetFlow";
const STEPS = ["upload", "prepare", "parts", "zip"] as const;

export const Route = createFileRoute("/(footer)/about")({
  component: AboutPage,
  staticData: { title: "nav.about" },
});

function ExternalLink({ href, children }: { href: string; children?: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="text-primary underline-offset-4 hover:underline">{children}</a>
  );
}

function AboutPage() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-3xl space-y-8 py-4">
      <header className="card-highlight space-y-2 rounded-2xl p-6 sm:p-8">
        <h1 className="text-3xl font-semibold tracking-tight">{APP_NAME}</h1>
        <p className="text-lg text-muted-foreground">{t("about.description")}</p>
      </header>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t("about.workflow")}</h2>
        <ol className="divide-y rounded-xl border bg-card">
          {STEPS.map((step, index) => (
            <li key={step} className="flex gap-4 p-4">
              <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-sm font-medium text-primary" aria-hidden="true">
                {index + 1}
              </span>
              <div>
                <h3 className="font-medium">{t(`about.steps.${step}.title`)}</h3>
                <p className="text-sm text-muted-foreground">{t(`about.steps.${step}.text`)}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <footer className="space-y-2 text-sm text-muted-foreground">
        <p>
          {t("about.version")} {import.meta.env.PACKAGE_VERSION} · {t("about.build")}{" "}
          {import.meta.env.BUILD || t("about.development")}
        </p>
        <p className="flex gap-4">
          <ExternalLink href={`${REPOSITORY}/blob/master/docs/notenwart.md`}>{t("about.guide")}</ExternalLink>
          <ExternalLink href={REPOSITORY}>{t("about.source")}</ExternalLink>
        </p>
        <p>
          <Trans i18nKey="about.credit" components={{ original: <ExternalLink href="https://github.com/3engel/muSheetFlow" /> }} />
        </p>
      </footer>
    </div>
  );
}
