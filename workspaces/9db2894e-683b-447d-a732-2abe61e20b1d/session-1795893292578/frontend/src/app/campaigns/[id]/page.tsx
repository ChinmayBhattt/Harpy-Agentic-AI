"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { RefreshCw, Send, TestTube2 } from "lucide-react";
import { api, Campaign, CampaignRecipient } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ModalDialog } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";
import { formatDate } from "@/lib/utils";

export default function CampaignDetailPage() {
  const params = useParams<{ id: string }>();
  const { notify } = useToast();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [recipients, setRecipients] = useState<CampaignRecipient[]>([]);
  const [testEmail, setTestEmail] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!params.id) return;
    try {
      const [c, r] = await Promise.all([
        api.campaigns.get(params.id),
        api.campaigns.recipients(params.id),
      ]);
      setCampaign(c);
      setRecipients(r);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load campaign", "error");
    }
  }, [params.id, notify]);

  useEffect(() => {
    load();
  }, [load]);

  // Real-time progress polling while sending
  useEffect(() => {
    if (campaign?.status !== "sending") return;
    const timer = setInterval(load, 2500);
    return () => clearInterval(timer);
  }, [campaign?.status, load]);

  const handleTest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!campaign || !testEmail) return;
    setBusy(true);
    try {
      await api.campaigns.test(campaign.id, { to_email: testEmail });
      notify(`Test email sent to ${testEmail}`);
      setTestEmail("");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Test email failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleSend = async () => {
    if (!campaign) return;
    setBusy(true);
    try {
      const updated = await api.campaigns.send(campaign.id, { confirm: true });
      setCampaign(updated);
      setConfirmOpen(false);
      notify("Campaign dispatch started");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Dispatch failed", "error");
    } finally {
      setBusy(false);
    }
  };

  if (!campaign) {
    return <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading campaign...</div>;
  }

  const progress =
    campaign.total_recipients > 0
      ? Math.round(((campaign.sent_count + campaign.failed_count) / campaign.total_recipients) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">{campaign.name}</h1>
            <Badge tone={campaign.status === "sent" ? "success" : "info"}>{campaign.status}</Badge>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">{campaign.subject}</p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
          {(campaign.status === "draft" || campaign.status === "scheduled") && (
            <Button onClick={() => setConfirmOpen(true)}>
              <Send className="h-4 w-4" /> Send Campaign
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Delivery Progress</CardTitle>
          <CardDescription>
            {campaign.sent_count} sent · {campaign.delivered_count} delivered · {campaign.opened_count} opened ·{" "}
            {campaign.clicked_count} clicked · {campaign.bounced_count} bounced · {campaign.failed_count} failed
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="w-full h-3 rounded-full bg-[var(--bg-muted)] overflow-hidden">
            <div
              className="h-full bg-indigo-600 transition-all duration-500"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-xs text-[var(--text-secondary)] mt-2">
            {progress}% processed ({campaign.total_recipients} eligible recipients)
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <TestTube2 className="h-4 w-4 text-indigo-500" /> Send Test Email
          </CardTitle>
          <CardDescription>Verify rendering in your inbox before bulk dispatch.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleTest} className="flex flex-col sm:flex-row gap-2 max-w-lg">
            <Input
              type="email"
              required
              value={testEmail}
              onChange={(e) => setTestEmail(e.target.value)}
              placeholder="qa@yourdomain.com"
            />
            <Button type="submit" variant="secondary" disabled={busy}>
              Send Test
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Recipients ({recipients.length})</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <div tabIndex={0} role="region" aria-label="Recipients table" className="table-wrapper responsive-stack">
            <table className="text-sm">
              <thead className="bg-[var(--bg-muted)] text-xs uppercase text-[var(--text-secondary)]">
                <tr>
                  <th className="px-4 py-2.5 text-left">Email</th>
                  <th className="px-4 py-2.5 text-left">Status</th>
                  <th className="px-4 py-2.5 text-left">Resend ID</th>
                  <th className="px-4 py-2.5 text-left">Sent At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-color)]">
                {recipients.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2.5 font-medium" data-label="Email">
                      {r.email}
                    </td>
                    <td className="px-4 py-2.5" data-label="Status">
                      <Badge
                        tone={
                          r.status === "delivered" || r.status === "sent"
                            ? "success"
                            : r.status === "bounced" || r.status === "failed"
                            ? "danger"
                            : "default"
                        }
                      >
                        {r.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-[var(--text-secondary)]" data-label="Resend ID">
                      {r.resend_email_id || r.error_message || "—"}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-[var(--text-secondary)]" data-label="Sent At">
                      {formatDate(r.sent_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <ModalDialog open={confirmOpen} onClose={() => setConfirmOpen(false)} title="Confirm Bulk Send">
        <p className="text-sm text-[var(--text-secondary)] mb-4">
          Send <strong>{campaign.name}</strong> to <strong>{campaign.total_recipients}</strong> subscribed
          recipients?
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setConfirmOpen(false)}>
            Cancel
          </Button>
          <Button onClick={handleSend} disabled={busy}>
            {busy ? "Sending..." : "Confirm & Send"}
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
