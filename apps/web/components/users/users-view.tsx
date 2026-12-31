"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, KeyRound, LockOpen, LogOut, MoreHorizontal, Pencil, Plus, Search, Users } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { Pagination } from "@/components/common/pagination";
import { SimpleSelect } from "@/components/common/simple-select";
import { StatusBadge } from "@/components/common/status-badge";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage } from "@/lib/api";
import { formatSmart, titleCase } from "@/lib/format";
import type { Permission, Role, User, UserStatus } from "@/lib/types";
import { usersService } from "@/services/users";

import { ResetPasswordDialog, ROLE_OPTIONS, UserDialog } from "./user-dialog";

export function UsersView() {
  const { can } = useAuth();
  const canWrite = can("users:write");
  const [dialog, setDialog] = useState<{ open: boolean; user: User | null }>({ open: false, user: null });
  const [resetFor, setResetFor] = useState<User | null>(null);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users & Roles"
        description="Manage staff accounts and role-based access."
        actions={
          canWrite && (
            <Button onClick={() => setDialog({ open: true, user: null })}>
              <Plus /> New user
            </Button>
          )
        }
      />
      <Tabs defaultValue="users">
        <TabsList>
          <TabsTrigger value="users">Users</TabsTrigger>
          <TabsTrigger value="roles">Roles & permissions</TabsTrigger>
        </TabsList>
        <TabsContent value="users" className="mt-4">
          <UsersTable
            canWrite={canWrite}
            onEdit={(user) => setDialog({ open: true, user })}
            onResetPassword={setResetFor}
          />
        </TabsContent>
        <TabsContent value="roles" className="mt-4">
          <RolesMatrix />
        </TabsContent>
      </Tabs>
      <UserDialog open={dialog.open} user={dialog.user} onOpenChange={(open) => setDialog((d) => ({ ...d, open }))} />
      <ResetPasswordDialog user={resetFor} onOpenChange={(o) => !o && setResetFor(null)} />
    </div>
  );
}

function UsersTable({
  canWrite,
  onEdit,
  onResetPassword,
}: {
  canWrite: boolean;
  onEdit: (u: User) => void;
  onResetPassword: (u: User) => void;
}) {
  const { user: me } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const deferredSearch = useDeferredValue(search);
  const filters = { search: deferredSearch || undefined, role: role as Role | "", status: status as UserStatus | "", page, page_size: 20 };
  const { data, isPending } = useQuery({
    queryKey: ["users", filters],
    queryFn: () => usersService.list(filters),
    placeholderData: keepPreviousData,
  });

  const action = useMutation({
    mutationFn: async ({ kind, user }: { kind: "unlock" | "revoke" | "toggle"; user: User }) => {
      if (kind === "unlock") return usersService.unlock(user.id);
      if (kind === "revoke") return usersService.revokeSessions(user.id);
      return usersService.update(user.id, { status: user.status === "active" ? "inactive" : "active" });
    },
    onSuccess: (_, { kind }) => {
      toast.success(kind === "unlock" ? "Account unlocked" : kind === "revoke" ? "Sessions revoked" : "Status updated");
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-60 flex-1">
            <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search name or email…"
              className="pl-8"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <SimpleSelect value={role} onChange={(v) => { setRole(v); setPage(1); }} options={ROLE_OPTIONS} allLabel="All roles" />
          <SimpleSelect
            value={status}
            onChange={(v) => { setStatus(v); setPage(1); }}
            allLabel="All statuses"
            options={[{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }]}
          />
        </div>
        {isPending ? (
          <Skeleton className="h-64 w-full" />
        ) : !data?.items.length ? (
          <EmptyState icon={Users} title="No users found" description="Try a different search or filter." />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Last sign-in</TableHead>
                <TableHead className="w-10" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((u) => {
                const locked = !!u.locked_until && new Date(u.locked_until) > new Date();
                return (
                  <TableRow key={u.id}>
                    <TableCell>
                      <div className="font-medium">{u.full_name}{u.id === me?.id && <span className="ml-1.5 text-xs text-muted-foreground">(you)</span>}</div>
                      <div className="text-xs text-muted-foreground">{u.email}</div>
                    </TableCell>
                    <TableCell><Badge variant="outline">{titleCase(u.role)}</Badge></TableCell>
                    <TableCell className="space-x-1">
                      <StatusBadge status={u.status} />
                      {locked && <StatusBadge status="locked" tone="red" />}
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {u.last_login_at ? formatSmart(u.last_login_at) : "Never"}
                    </TableCell>
                    <TableCell>
                      {canWrite && (
                        <DropdownMenu>
                          <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Actions" />}>
                            <MoreHorizontal />
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onClick={() => onEdit(u)}><Pencil /> Edit</DropdownMenuItem>
                            <DropdownMenuItem onClick={() => onResetPassword(u)}><KeyRound /> Reset password</DropdownMenuItem>
                            {locked && (
                              <DropdownMenuItem onClick={() => action.mutate({ kind: "unlock", user: u })}><LockOpen /> Unlock</DropdownMenuItem>
                            )}
                            <DropdownMenuItem onClick={() => action.mutate({ kind: "revoke", user: u })}><LogOut /> Sign out everywhere</DropdownMenuItem>
                            {u.id !== me?.id && (
                              <>
                                <DropdownMenuSeparator />
                                <DropdownMenuItem
                                  variant={u.status === "active" ? "destructive" : "default"}
                                  onClick={() => action.mutate({ kind: "toggle", user: u })}
                                >
                                  {u.status === "active" ? "Deactivate" : "Activate"}
                                </DropdownMenuItem>
                              </>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />}
      </CardContent>
    </Card>
  );
}

function RolesMatrix() {
  const { data, isPending } = useQuery({ queryKey: ["users", "roles"], queryFn: () => usersService.roles() });
  if (isPending || !data) return <Skeleton className="h-96 w-full" />;
  const all = Array.from(new Set(data.flatMap((r) => r.permissions))).sort() as Permission[];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.map((r) => (
          <Card key={r.role} size="sm">
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                {titleCase(r.role)} <Badge variant="secondary">{r.user_count} users</Badge>
              </CardTitle>
              <CardDescription>{r.description}</CardDescription>
            </CardHeader>
          </Card>
        ))}
      </div>
      <Card>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Permission</TableHead>
                {data.map((r) => <TableHead key={r.role} className="text-center">{titleCase(r.role)}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {all.map((perm) => (
                <TableRow key={perm}>
                  <TableCell className="font-mono text-xs">{perm}</TableCell>
                  {data.map((r) => (
                    <TableCell key={r.role} className="text-center">
                      {r.permissions.includes(perm) ? <Check className="mx-auto size-4 text-emerald-600" /> : <span className="text-muted-foreground">·</span>}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="mt-3 text-xs text-muted-foreground">Roles are defined in code (API gateway <code>app/core/permissions.py</code>) so access rules are reviewed like any other change.</p>
        </CardContent>
      </Card>
    </div>
  );
}
