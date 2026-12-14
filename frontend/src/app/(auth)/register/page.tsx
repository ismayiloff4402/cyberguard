import type { Metadata } from "next";
import Link from "next/link";
import { AuthLayout } from "@/components/app/auth-layout";
import { RegisterForm } from "./register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <AuthLayout
      title="Create your free account"
      description="One domain and ten assessments a month on the Free plan. No card needed."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="text-link hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <RegisterForm />
    </AuthLayout>
  );
}
