export type EmailDraft = { to: string; subject: string; body: string; mailtoUrl?: string };

export function openMailDraft(emailDraft: EmailDraft | null, provider: "gmail" | "outlook" | "yahoo" | "default") {
  if (!emailDraft) return;
  const to = encodeURIComponent(emailDraft.to);
  const subject = encodeURIComponent(emailDraft.subject);
  const body = encodeURIComponent(emailDraft.body);
  const target = provider === "gmail"
    ? `https://mail.google.com/mail/?view=cm&fs=1&to=${to}&su=${subject}&body=${body}`
    : provider === "outlook"
      ? `https://outlook.live.com/mail/0/deeplink/compose?to=${to}&subject=${subject}&body=${body}`
      : provider === "yahoo"
        ? `https://compose.mail.yahoo.com/?to=${to}&subject=${subject}&body=${body}`
        : emailDraft.mailtoUrl ?? `mailto:${to}?subject=${subject}&body=${body}`;
  if (provider === "default") window.location.href = target;
  else window.open(target, "_blank", "noopener,noreferrer");
}
