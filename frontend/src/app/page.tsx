import Link from "next/link";
import { BadgeCheck, Ban, Globe, KeyRound, Lock, Mail, Network, ShieldCheck, Timer } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { EmailCheck } from "@/components/marketing/email-check";
import { ContactForm } from "@/components/marketing/contact-form";
import { PricingSection } from "@/components/marketing/pricing-section";
import { ScoringRules } from "@/components/security/score-ledger";
import { fetchPublicPlans } from "@/lib/server-api";

const CHECK_GROUPS = [
  {
    icon: Globe,
    title: "Website",
    items: [
      "HTTPS availability and redirect from HTTP",
      "HSTS, Content-Security-Policy, X-Frame-Options",
      "X-Content-Type-Options, Referrer-Policy, Permissions-Policy",
      "Cookie flags, CORS, server version disclosure",
      "security.txt contact for researchers",
    ],
  },
  {
    icon: Lock,
    title: "Certificate and TLS",
    items: [
      "Certificate validity, expiry date and issuer",
      "Hostname match and trust by major browsers",
      "Key strength and signature algorithm",
      "Outdated protocols (SSL 3, TLS 1.0 and 1.1)",
      "Weak cipher suites",
    ],
  },
  {
    icon: Mail,
    title: "E-mail",
    items: [
      "SPF record, its policy and DNS lookup limit",
      "DKIM keys for common and your own selectors",
      "DMARC record and enforcement policy",
      "MTA-STS and TLS reporting",
      "Overall spoofing protection verdict",
    ],
  },
  {
    icon: Network,
    title: "DNS",
    items: [
      "Public addresses and IPv6 support",
      "Name server redundancy",
      "CAA records limiting who may issue certificates",
      "DNSSEC signing",
      "Zone transfer exposure (verified domains)",
    ],
  },
];

const STEPS = [
  { title: "Add your domain", text: "Enter the domain your business uses and confirm you are authorized to assess it." },
  { title: "Get your score", text: "In about a minute you see a score from 0 to 100, every issue ranked by severity, and how the score was calculated." },
  { title: "Fix what matters first", text: "Each issue has a plain-language explanation and step-by-step instructions you can hand to your web developer or IT provider." },
  { title: "Stay protected", text: "Verify ownership with one DNS record, and CyberGuard re-checks on a schedule and e-mails you when something changes." },
];

const SAFETY = [
  { icon: BadgeCheck, title: "Only domains you may assess", text: "Every domain needs a recorded authorization. Scheduled monitoring and deeper checks need proof of ownership by DNS record or file." },
  { icon: Globe, title: "Only public information", text: "Assessments read public DNS records and your public website, the same information any visitor's browser receives." },
  { icon: Ban, title: "No attacks, ever", text: "No exploits, password guessing or load testing. Nothing is changed on your systems." },
  { icon: Network, title: "Private networks blocked", text: "Internal addresses, cloud metadata services and redirects to them are refused, so CyberGuard cannot be used to reach into a network." },
  { icon: Timer, title: "Gentle by design", text: "Strict time limits, rate limits and a cooldown per website mean no site is assessed repeatedly, whoever asks." },
  { icon: KeyRound, title: "Your data stays yours", text: "Each company's domains and results are separated, every sensitive action is logged, and you can delete your account at any time." },
];

const FAQ = [
  {
    q: "Will an assessment slow down or harm our website?",
    a: "No. An assessment makes a small number of ordinary requests, comparable to a few visitors opening your home page. It never tries to break in or overload anything.",
  },
  {
    q: "Do you need access to our server or e-mail account?",
    a: "No. Everything is checked from the outside using public information. To turn on monitoring you add one DNS record (or upload one small file) to prove the domain is yours.",
  },
  {
    q: "Does a score of 100 mean we are secure?",
    a: "No score can guarantee that. CyberGuard checks the configuration that is visible from the internet: certificates, headers, DNS and e-mail protection. It does not test your website's code, your passwords or your internal systems.",
  },
  {
    q: "Why might DKIM show as not found when we use it?",
    a: "DKIM keys are published under a name called a selector, which cannot be listed from outside. CyberGuard tries the selectors common providers use, and you can add your own. Not finding one is never treated as proof that DKIM is missing.",
  },
  {
    q: "Which languages are supported?",
    a: "Findings, explanations, e-mail alerts and PDF reports are available in English and Azerbaijani. Each person chooses their language in settings.",
  },
  {
    q: "How do we pay?",
    a: "Prices are in AZN. Paid plans are invoiced to your company and paid by bank transfer; your plan is activated once payment is confirmed.",
  },
];

export default async function LandingPage() {
  const plans = await fetchPublicPlans();
  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-transparent bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/75">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center gap-6 px-5">
          <Logo />
          <nav aria-label="Sections" className="hidden items-center gap-5 text-sm text-muted-foreground md:flex">
            <a href="#checks" className="hover:text-foreground">What we check</a>
            <a href="#scoring" className="hover:text-foreground">Scoring</a>
            <a href="#safety" className="hover:text-foreground">Safety</a>
            <a href="#pricing" className="hover:text-foreground">Pricing</a>
            <a href="#contact" className="hover:text-foreground">Contact</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Button asChild variant="ghost" size="sm">
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/register">Create free account</Link>
            </Button>
          </div>
        </div>
      </header>

      <main id="main">
        <section className="border-b">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-5 pb-20 pt-14 md:pt-20 lg:grid-cols-[1.05fr_1fr] lg:items-start">
            <div className="lg:pt-6">
              <p className="mb-5 inline-flex items-center gap-2 text-sm text-[#a9c6ff]">
                <ShieldCheck className="size-4" />
                Security monitoring for small and medium businesses in Azerbaijan
              </p>
              <h1 className="max-w-[17ch] text-[2.5rem] font-semibold leading-[1.08] tracking-[-0.025em] sm:text-5xl lg:text-[3.4rem]">
                Website and e-mail security your whole team can understand.
              </h1>
              <p className="mt-6 max-w-[56ch] text-lg leading-relaxed text-muted-foreground">
                CyberGuard checks your domain from the outside, the way any visitor or attacker could, scores it from 0 to 100 and explains every
                issue in plain English or Azerbaijani, with the exact steps to fix it.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button asChild size="lg">
                  <Link href="/register">Create free account</Link>
                </Button>
                <Button asChild size="lg" variant="secondary">
                  <a href="#scoring">How the score works</a>
                </Button>
              </div>
              <dl className="mt-12 grid max-w-lg grid-cols-3 gap-6 border-t pt-6 text-sm">
                <div>
                  <dt className="text-muted-foreground">Checks per assessment</dt>
                  <dd className="tabular mt-1 text-xl font-semibold">40+</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Typical duration</dt>
                  <dd className="mt-1 text-xl font-semibold">Under 2 min</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Report languages</dt>
                  <dd className="mt-1 text-xl font-semibold">EN, AZ</dd>
                </div>
              </dl>
            </div>
            <EmailCheck />
          </div>
        </section>

        <section id="checks" className="scroll-mt-20 border-b">
          <div className="mx-auto max-w-[1200px] px-5 py-20">
            <div className="max-w-2xl">
              <h2 className="text-3xl font-semibold tracking-tight">What an assessment covers</h2>
              <p className="mt-3 text-muted-foreground">
                The configuration that decides whether customers can trust your website and your e-mail, checked against current best practice.
              </p>
            </div>
            <div className="mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
              {CHECK_GROUPS.map(({ icon: Icon, title, items }) => (
                <div key={title}>
                  <h3 className="flex items-center gap-2 border-b pb-3 font-semibold">
                    <Icon className="size-4 text-[#8db4ff]" /> {title}
                  </h3>
                  <ul className="mt-4 space-y-2.5 text-sm text-muted-foreground">
                    {items.map((i) => (
                      <li key={i}>{i}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="scoring" className="scroll-mt-20 border-b bg-[#0d1527]">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-5 py-20 lg:grid-cols-[1fr_1.1fr]">
            <div>
              <h2 className="text-3xl font-semibold tracking-tight">A score you can check by hand</h2>
              <p className="mt-4 max-w-[56ch] leading-relaxed text-muted-foreground">
                Every assessment starts at 100. Each issue found deducts a fixed number of points for its severity, and the score never goes below 0.
                Your results page lists every deduction, so you can see exactly where the number comes from and which fix recovers the most
                points.
              </p>
              <p className="mt-6 inline-block rounded-md border border-border-strong bg-card px-4 py-3 font-mono text-sm">
                score = 100 − sum of deductions
              </p>
              <p className="mt-6 max-w-[56ch] text-sm leading-relaxed text-subtle">
                Checks that cannot be run (for example when a site is offline) and informational notes never lower the score. A high score
                means the publicly visible configuration follows good practice. It is not a guarantee that a website or business is secure.
              </p>
            </div>
            <div className="rounded-xl border bg-card p-6">
              <ScoringRules />
            </div>
          </div>
        </section>

        <section className="border-b">
          <div className="mx-auto max-w-[1200px] px-5 py-20">
            <h2 className="text-3xl font-semibold tracking-tight">From sign-up to monitored in four steps</h2>
            <ol className="mt-12 grid gap-10 md:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s, i) => (
                <li key={s.title}>
                  <span className="tabular flex size-8 items-center justify-center rounded-full border border-border-strong text-sm font-medium text-[#a9c6ff]">
                    {i + 1}
                  </span>
                  <h3 className="mt-4 font-semibold">{s.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="safety" className="scroll-mt-20 border-b">
          <div className="mx-auto max-w-[1200px] px-5 py-20">
            <div className="max-w-2xl">
              <h2 className="text-3xl font-semibold tracking-tight">Safe to point at any business</h2>
              <p className="mt-3 text-muted-foreground">CyberGuard is built so it cannot be misused against someone else&apos;s website or network.</p>
            </div>
            <div className="mt-12 grid gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-2 lg:grid-cols-3">
              {SAFETY.map(({ icon: Icon, title, text }) => (
                <div key={title} className="bg-background p-6">
                  <Icon className="size-5 text-[#8db4ff]" />
                  <h3 className="mt-4 font-semibold">{title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="pricing" className="scroll-mt-20 border-b">
          <div className="mx-auto max-w-[1200px] px-5 py-20">
            <div className="max-w-2xl">
              <h2 className="text-3xl font-semibold tracking-tight">Pricing</h2>
              <p className="mt-3 text-muted-foreground">Start free with one domain. Upgrade when you want monitoring, alerts and detailed reports.</p>
            </div>
            <div className="mt-10">
              {plans && plans.length > 0 ? (
                <PricingSection plans={plans} />
              ) : (
                <p className="rounded-lg border border-dashed border-border-strong p-6 text-sm text-muted-foreground">
                  Current prices could not be loaded. Please{" "}
                  <a href="#contact" className="text-link hover:underline">
                    contact us
                  </a>{" "}
                  for a quote.
                </p>
              )}
            </div>
          </div>
        </section>

        <section className="border-b">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-5 py-20 lg:grid-cols-[1fr_1.6fr]">
            <h2 className="text-3xl font-semibold tracking-tight">Questions</h2>
            <div className="divide-y border-y">
              {FAQ.map((f) => (
                <details key={f.q} className="group py-4">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium">
                    {f.q}
                    <span className="text-muted-foreground transition-transform group-open:rotate-45" aria-hidden>
                      +
                    </span>
                  </summary>
                  <p className="mt-3 max-w-[68ch] text-sm leading-relaxed text-muted-foreground">{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section id="contact" className="scroll-mt-20">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-5 py-20 lg:grid-cols-[1fr_1.6fr]">
            <div>
              <h2 className="text-3xl font-semibold tracking-tight">Talk to us</h2>
              <p className="mt-3 max-w-[44ch] text-muted-foreground">
                Questions about a result, a plan for several companies, or an invoice. We reply by e-mail, usually within one working day.
              </p>
            </div>
            <ContactForm />
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-4 px-5 py-8 text-sm text-muted-foreground">
          <div className="flex items-center gap-3">
            <Logo />
          </div>
          <div className="flex items-center gap-5">
            <a href="#safety" className="hover:text-foreground">Responsible scanning</a>
            <Link href="/login" className="hover:text-foreground">Sign in</Link>
            <span className="text-subtle">© {new Date().getFullYear()} CyberGuard</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
