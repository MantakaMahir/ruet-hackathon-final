"use client";

import { Door } from "@/components/app/door";
import { FieldError, SendProblem } from "@/components/app/parts";
import { useSession } from "@/components/app/session";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSend } from "@/lib/api";

export function LoginPage() {
  const { busy, problem, errors, submit } = useSend();
  const { session } = useSession();
  return (
    <Door>
      <div>
        <h1>Sign in</h1>
        <p className="mt-1.5 text-muted-foreground">For bank fraud officers and the admin. Customers do not sign in here.</p>
      </div>
      <form className="grid gap-5" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        // A full page load: the server sends each user to their start page.
        void submit("/api/login", { email: String(form.get("email")), password: String(form.get("password")) }, () => location.assign("/"));
      }}>
        <div>
          <Label htmlFor="email" className="mb-1.5">Email</Label>
          <Input id="email" name="email" type="email" autoComplete="username" required autoFocus />
        </div>
        <div>
          <Label htmlFor="password" className="mb-1.5">Password</Label>
          <Input id="password" name="password" type="password" autoComplete="current-password" required
            aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "password-error" : undefined} />
          <FieldError id="password-error">{errors.password}</FieldError>
        </div>
        <SendProblem problem={problem} />
        {/* Ready only with the session: before that, the browser would send the form without its token, or put the password in the address. */}
        <Button type="submit" disabled={busy || !session}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
      <p className="border-t pt-5 text-muted-foreground">New here? <a className="link" href="/signup">Sign up for your bank</a></p>
    </Door>
  );
}
