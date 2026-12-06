"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button, Field, InlineAlert, Input } from "@/components/ui";
import { Logo } from "@/components/layout/logo";
import { useAuth } from "@/lib/auth";
import { describeError } from "@/lib/api";
import { homeFor } from "@/lib/nav";
import { APP_NAME, SLOGAN, t } from "@/lib/i18n/fr";

const schema = z.object({
  email: z.string().trim().min(1, t.common.required).email(t.common.invalidEmail),
  password: z.string().min(1, t.common.required),
});
type Values = z.infer<typeof schema>;

function LoginForm() {
  const { login, status, me } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<{ message: string; lines: string[] } | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });

  useEffect(() => {
    if (status === "authenticated" && me) router.replace(homeFor(me.permissions ?? [], me.is_platform_admin));
  }, [status, me, router]);

  const onSubmit = form.handleSubmit(async (v) => {
    setError(null);
    try {
      const data = await login(v.email, v.password);
      router.replace(homeFor(data.permissions ?? [], data.is_platform_admin));
    } catch (e) {
      setError(describeError(e));
    }
  });

  const errs = form.formState.errors;
  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {params.get("expired") && <InlineAlert tone="warning">{t.auth.sessionExpired}</InlineAlert>}
      <Field id="email" label={t.auth.email} error={errs.email?.message} required>
        <Input id="email" type="email" autoComplete="username" aria-invalid={errs.email ? true : undefined} {...form.register("email")} />
      </Field>
      <Field id="password" label={t.auth.password} error={errs.password?.message} required>
        <Input id="password" type="password" autoComplete="current-password" aria-invalid={errs.password ? true : undefined} {...form.register("password")} />
      </Field>
      {error && (
        <InlineAlert tone="danger" title={error.message}>
          {error.lines.length > 0 && (
            <ul className="list-disc pl-4">
              {error.lines.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          )}
        </InlineAlert>
      )}
      <Button type="submit" className="w-full" size="lg" loading={form.formState.isSubmitting}>
        {t.auth.login}
      </Button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <main className="flex min-h-screen flex-col lg:flex-row">
      <section className="relative flex flex-col justify-between overflow-hidden bg-brand-blue px-6 py-8 text-white lg:w-1/2 lg:px-12 lg:py-12">
        <Logo inverted />
        <div className="my-8 lg:my-0">
          <h1 className="text-2xl font-bold sm:text-3xl lg:text-4xl">{APP_NAME}</h1>
          <p className="mt-3 max-w-md text-base text-slate-200 lg:text-lg">{SLOGAN}</p>
          <ul className="mt-6 hidden space-y-2 text-sm text-slate-300 sm:block">
            <li>• Production, recettes et coûts de revient maîtrisés</li>
            <li>• Qualité, HACCP et traçabilité lot par lot</li>
            <li>• Fonctionne même avec une connexion instable</li>
          </ul>
        </div>
        <div className="flex gap-2" aria-hidden>
          <span className="h-1.5 w-12 rounded bg-brand-green" />
          <span className="h-1.5 w-6 rounded bg-brand-orange" />
        </div>
      </section>
      <section className="flex flex-1 items-center justify-center bg-brand-grey px-4 py-10">
        <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-sm sm:p-8">
          <h2 className="mb-6 text-xl font-semibold text-brand-blue">{t.auth.loginTitle}</h2>
          <Suspense fallback={null}>
            <LoginForm />
          </Suspense>
        </div>
      </section>
    </main>
  );
}
