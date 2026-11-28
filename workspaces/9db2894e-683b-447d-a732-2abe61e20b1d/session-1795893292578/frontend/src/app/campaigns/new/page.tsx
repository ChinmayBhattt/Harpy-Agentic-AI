"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, Send, Sparkles } from "lucide-react";
import { api, ContactList, EmailTemplate } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";

const SAMPLE_VARS: Record<string, string> = {
  name: "Alex Rivera",
  email: "alex@acme.com",
  company: "Acme Corp",
};

export default function CreateCampaignPage() {
  const router = useRouter();
  const { notify } = useToast();
  const [lists, setLists] = useState<ContactList[]>([]);
  const [templates, setTemplates] = useState<EmailTemplate[]>([]);

  const [name, setName] = useState("");
  const [subject, setSubject] = useState("Welcome to PulseMail, {{name}}!");
  const [fromEmail, setFromEmail] = useState("");
  const [listId, setListId] = useState("");
  const [manualEmails, setManualEmails] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [htmlBody, setHtmlBody] = useState(
    `<div style="font-family:sans-serif;max-width:600px;margin:0 auto;padding:24px;">
  <h2 style="color:#111827;">Hi {{name}},</h2>
  <p style="color:#374151;line-height:1.6;">
    We're excited to share our latest update with <strong>{{company}}</strong>.
  </p>
  <a href="https://resend.com" style="display:inline-block;background:#4f46e5;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600;">
    Explore Now
  </a>
</div>`
  );
  const [textBody, setTextBody] = useState("Hi {{name}}, we are excited to share our latest update with {{company}}.");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    Promise.all([api.lists.list(), api.templates.list()])
      .then(([l, t]) => {
        setLists(l);
        setTemplates(t);
      })
      .catch(() => {});
  }, []);

  const applyTemplate = (templateId: string) => {
    const tpl = templates.find((t) => t.id === templateId);
    if (!tpl) return;
    setSubject(tpl.subject);
    setHtmlBody(tpl.html_body);
    if (tpl.text_body) setTextBody(tpl.text_body);
    notify(`Loaded template "${tpl.name}"`);
  };

  const insertVar = (v: string) => {
    setHtmlBody((prev) => prev + ` {{${v}}}`);
  };

  const renderedPreview = useMemo(() => {
    let out = htmlBody;
    for (const [k, v] of Object.entries(SAMPLE_VARS)) {
      out = out.replaceAll(`{{${k}}}`, v);
    }
    return out;
  }, [htmlBody]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const manual_recipients = manualEmails
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean)
        .map((email) => ({ email, variables: {} }));

      const created = await api.campaigns.create({
        name,
        subject,
        from_email: fromEmail || null,
        list_id: listId || null,
        html_body: htmlBody,
        text_body: textBody || null,
        scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null,
        manual_recipients,
      });
      notify("Campaign created");
      router.push(`/campaigns/${created.id}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create campaign", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Create Campaign</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Compose personalized HTML + plain-text campaigns with dynamic variables and live preview.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Campaign Details</CardTitle>
            <CardDescription>Configure audience, subject, and content</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="block text-xs font-medium mb-1">Campaign Name</label>
              <Input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="November Product Update"
              />
            </div>

            {templates.length > 0 && (
              <div>
                <label className="block text-xs font-medium mb-1">Load from Template (Optional)</label>
                <Select defaultValue="" onChange={(e) => applyTemplate(e.target.value)}>
                  <option value="">Select a template...</option>
                  {templates.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium mb-1">Subject Line</label>
              <Input required value={subject} onChange={(e) => setSubject(e.target.value)} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium mb-1">Contact List</label>
                <Select value={listId} onChange={(e) => setListId(e.target.value)}>
                  <option value="">None (manual recipients only)</option>
                  {lists.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name} ({l.member_count})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Schedule (Optional)</label>
                <Input
                  type="datetime-local"
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">From Email Override (Optional)</label>
              <Input
                value={fromEmail}
                onChange={(e) => setFromEmail(e.target.value)}
                placeholder="Leave blank to use workspace default (onboarding@resend.dev)"
              />
              <p className="text-[11px] text-[var(--text-secondary)] mt-1">
                Must use a verified Resend domain (e.g. not @gmail.com). Leave blank for default sender.
              </p>
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">
                Additional Manual Recipients (comma or newline separated)
              </label>
              <Textarea
                rows={2}
                value={manualEmails}
                onChange={(e) => setManualEmails(e.target.value)}
                placeholder="alice@acme.com, bob@acme.com"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-medium">HTML Body</label>
                <div className="flex items-center gap-1">
                  <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
                  {["name", "email", "company"].map((v) => (
                    <button
                      key={v}
                      type="button"
                      onClick={() => insertVar(v)}
                      className="text-[11px] px-2 py-0.5 rounded bg-[var(--bg-muted)] hover:bg-indigo-500/15"
                    >
                      {`{{${v}}}`}
                    </button>
                  ))}
                </div>
              </div>
              <Textarea
                required
                rows={8}
                className="font-mono text-xs"
                value={htmlBody}
                onChange={(e) => setHtmlBody(e.target.value)}
              />
            </div>

            <div>
              <label className="block text-xs font-medium mb-1">Plain-Text Fallback</label>
              <Textarea rows={3} value={textBody} onChange={(e) => setTextBody(e.target.value)} />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => router.back()}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                <Send className="h-4 w-4" />
                {saving ? "Saving..." : scheduledAt ? "Save & Schedule" : "Save Draft"}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Eye className="h-4 w-4 text-indigo-500" /> Live Preview
              </CardTitle>
              <CardDescription>
                Rendered with sample variables: {SAMPLE_VARS.name} ({SAMPLE_VARS.company})
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <div className="rounded-xl border border-[var(--border-color)] overflow-hidden bg-white text-slate-900">
              <div className="px-4 py-2.5 border-b border-slate-200 bg-slate-50 text-xs">
                <strong>Subject:</strong>{" "}
                {subject
                  .replaceAll("{{name}}", SAMPLE_VARS.name)
                  .replaceAll("{{company}}", SAMPLE_VARS.company)
                  .replaceAll("{{email}}", SAMPLE_VARS.email)}
              </div>
              <iframe
                title="Email Preview"
                sandbox=""
                srcDoc={renderedPreview}
                className="w-full h-[460px] bg-white"
              />
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
