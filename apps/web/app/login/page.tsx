import type { Metadata } from "next";
import { Headphones } from "lucide-react";
import { Suspense } from "react";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      <div className="flex flex-col justify-center gap-8 p-6 md:p-10">
        <div className="flex items-center gap-2 font-semibold">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Headphones className="size-4" />
          </div>
          FrontDesk Console
        </div>
        <div className="mx-auto w-full max-w-sm">
          <Suspense>
            <LoginForm />
          </Suspense>
        </div>
      </div>
      <div className="relative hidden overflow-hidden bg-primary lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,oklch(1_0_0/0.18),transparent_55%)]" />
        <div className="relative flex h-full flex-col justify-end p-12 text-primary-foreground">
          <h2 className="text-3xl font-semibold tracking-tight">AI Admissions & Front Desk Counselor</h2>
          <p className="mt-3 max-w-md text-primary-foreground/80">
            Website chats, phone calls, documents and live AI-call monitoring in one operator console.
          </p>
        </div>
      </div>
    </div>
  );
}
