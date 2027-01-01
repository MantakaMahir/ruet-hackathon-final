"use client";

import { Door } from "@/components/app/door";
import { FieldError, SendProblem } from "@/components/app/parts";
import { useSession } from "@/components/app/session";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useApi, useSend } from "@/lib/api";

export function SignupPage() {
  const banks = useApi<string[]>("/api/banks", { live: true }); // tries again by itself if the first try failed
  const { busy, problem, errors, submit } = useSend();
  const { session } = useSession();
  return (
    <Door>
      <div>
        <h1>Sign up for your bank</h1>
        <p className="mt-1.5 text-muted-foreground">The admin checks every request. You see cases only after approval.</p>
      </div>
      <form className="grid gap-5" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const fields = { bank: String(form.get("bank")), email: String(form.get("email")), password: String(form.get("password")) };
        void submit("/api/signup", fields, () => location.assign("/cases"));
      }}>
        <div>
          <Label htmlFor="bank" className="mb-1.5">Bank</Label>
          <NativeSelect id="bank" name="bank" required defaultValue="" aria-invalid={Boolean(errors.bank)} aria-describedby={errors.bank ? "bank-error" : undefined}>
            <NativeSelectOption value="">Choose your bank</NativeSelectOption>
            {banks.data?.map((code) => <NativeSelectOption key={code} value={code}>{code}</NativeSelectOption>)}
          </NativeSelect>
          <FieldError id="bank-error">{errors.bank ?? (banks.problem && `${banks.problem.title}. Trying again every 4 seconds.`)}</FieldError>
        </div>
        <div>
          <Label htmlFor="email" className="mb-1.5">Work email</Label>
          <Input id="email" name="email" type="email" autoComplete="username" required
            aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "email-error" : undefined} />
          <FieldError id="email-error">{errors.email}</FieldError>
        </div>
        <div>
          <Label htmlFor="password" className="mb-1.5">Password</Label>
          <Input id="password" name="password" type="password" autoComplete="new-password" minLength={8} required
            aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "password-error" : "password-hint"} />
          {errors.password
            ? <FieldError id="password-error">{errors.password}</FieldError>
            : <p id="password-hint" className="mt-1.5 text-[0.9375rem] text-muted-foreground">At least 8 characters.</p>}
        </div>
        <SendProblem problem={problem} />
        <Button type="submit" disabled={busy || !session}>Ask for access</Button>
      </form>
      <p className="border-t pt-5 text-muted-foreground">Already have an account? <a className="link" href="/login">Sign in</a></p>
    </Door>
  );
}
