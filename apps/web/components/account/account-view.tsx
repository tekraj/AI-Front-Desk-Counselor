"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { PageHeader } from "@/components/common/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { passwordSchema } from "@/components/users/user-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/lib/api";
import { formatDateTime, titleCase } from "@/lib/format";
import { authService } from "@/services/auth";

const schema = z
  .object({ current: z.string().min(1, "Required"), next: passwordSchema, confirm: z.string() })
  .refine((v) => v.next === v.confirm, { path: ["confirm"], message: "Passwords do not match" });
type FormValues = z.infer<typeof schema>;

export function AccountView() {
  const { user, logout } = useAuth();
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { current: "", next: "", confirm: "" } });
  const change = useMutation({
    mutationFn: (v: FormValues) => authService.changePassword(v.current, v.next),
    onSuccess: async () => {
      toast.success("Password changed. Please sign in again.");
      await logout();
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const { errors } = form.formState;

  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="My Account" description="Your profile and sign-in security." />
      <Card>
        <CardHeader>
          <CardTitle>Profile</CardTitle>
          <CardDescription>Ask an administrator to change your name, email or role.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-4 text-sm sm:grid-cols-2">
            <div><dt className="text-muted-foreground">Name</dt><dd className="font-medium">{user?.full_name}</dd></div>
            <div><dt className="text-muted-foreground">Email</dt><dd className="font-medium">{user?.email}</dd></div>
            <div><dt className="text-muted-foreground">Role</dt><dd><Badge variant="outline">{user && titleCase(user.role)}</Badge></dd></div>
            <div><dt className="text-muted-foreground">Last sign-in</dt><dd>{formatDateTime(user?.last_login_at)}{user?.last_login_ip && ` from ${user.last_login_ip}`}</dd></div>
            <div className="sm:col-span-2">
              <dt className="mb-1 text-muted-foreground">Permissions</dt>
              <dd className="flex flex-wrap gap-1">
                {user?.permissions.map((p) => <Badge key={p} variant="secondary" className="font-mono text-[11px]">{p}</Badge>)}
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Change password</CardTitle>
          <CardDescription>Changing your password signs you out of every device.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="grid max-w-sm gap-4" onSubmit={form.handleSubmit((v) => change.mutate(v))} noValidate>
            {(["current", "next", "confirm"] as const).map((field) => (
              <div key={field} className="grid gap-1.5">
                <Label htmlFor={field}>{field === "current" ? "Current password" : field === "next" ? "New password" : "Confirm new password"}</Label>
                <Input id={field} type="password" autoComplete={field === "current" ? "current-password" : "new-password"} {...form.register(field)} aria-invalid={!!errors[field]} />
                {errors[field] && <p className="text-xs text-destructive">{errors[field]?.message}</p>}
              </div>
            ))}
            <Button type="submit" className="w-fit" disabled={change.isPending}>
              {change.isPending && <Loader2 className="animate-spin" />} Update password
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
