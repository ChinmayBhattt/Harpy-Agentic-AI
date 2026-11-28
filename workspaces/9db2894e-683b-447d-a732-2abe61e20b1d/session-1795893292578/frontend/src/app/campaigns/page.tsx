"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Copy, Eye, PlusCircle, Send, Trash2 } from "lucide-react";
import { api, Campaign } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { ModalDialog } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";
import { formatDate } from "@/lib/utils";

export default function CampaignsPage() {
  const { notify } = useToast();
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [confirmSend, setConfirmSend] = useState<Campaign | null>(null);
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.campaigns.list(filter || undefined);
      setCampaigns(data);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load campaigns", "error");
    } finally {
      setLoading(false);
    }
  }, [filter, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDuplicate = async (id: string) => {
    try {
      await api.campaigns.duplicate(id);
      notify("Campaign duplicated");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to duplicate", "error");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.campaigns.delete(id);
      notify("Campaign deleted");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to delete", "error");
    }
  };

  const handleSendNow = async () => {
    if (!confirmSend) return;
    setSending(true);
    try {
      await api.campaigns.send(confirmSend.id, { confirm: true });
      notify("Campaign dispatch started");
      setConfirmSend(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to send campaign", "error");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Campaigns</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Manage, duplicate, schedule, and dispatch email campaigns.
          </p>
        </div>
        <Link href="/campaigns/new">
          <Button>
            <PlusCircle className="h-4 w-4" />
            New Campaign
          </Button>
        </Link>
      </div>

      <div className="flex flex-wrap gap-2">
        {["", "draft", "scheduled", "sending", "sent", "failed"].map((st) => (
          <Button
            key={st || "all"}
            size="sm"
            variant={filter === st ? "primary" : "outline"}
            onClick={() => setFilter(st)}
          >
            {st ? st.charAt(0).toUpperCase() + st.slice(1) : "All"}
          </Button>
        ))}
      </div>

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Loading campaigns...</div>
          ) : campaigns.length === 0 ? (
            <div className="p-10 text-center text-sm text-[var(--text-secondary)]">
              No campaigns match this filter.
            </div>
          ) : (
            <div tabIndex={0} role="region" aria-label="Campaigns table" className="table-wrapper responsive-stack">
              <table className="text-sm">
                <thead className="bg-[var(--bg-muted)] text-xs uppercase text-[var(--text-secondary)]">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">Campaign</th>
                    <th className="px-4 py-3 text-left font-medium">Status</th>
                    <th className="px-4 py-3 text-left font-medium">Recipients</th>
                    <th className="px-4 py-3 text-left font-medium">Delivered / Opened</th>
                    <th className="px-4 py-3 text-left font-medium">Created</th>
                    <th className="px-4 py-3 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-color)]">
                  {campaigns.map((c) => (
                    <tr key={c.id} className="hover:bg-[var(--bg-muted)]/40">
                      <td className="px-4 py-3" data-label="Campaign">
                        <Link href={`/campaigns/${c.id}`} className="font-medium hover:text-indigo-500">
                          {c.name}
                        </Link>
                        <div className="text-xs text-[var(--text-secondary)] truncate max-w-xs">{c.subject}</div>
                      </td>
                      <td className="px-4 py-3" data-label="Status">
                        <Badge
                          tone={
                            c.status === "sent"
                              ? "success"
                              : c.status === "failed"
                              ? "danger"
                              : c.status === "sending" || c.status === "scheduled"
                              ? "info"
                              : "default"
                          }
                        >
                          {c.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3" data-label="Recipients">
                        {c.sent_count} / {c.total_recipients}
                      </td>
                      <td className="px-4 py-3" data-label="Delivered / Opened">
                        {c.delivered_count} deliv · {c.opened_count} open
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--text-secondary)]" data-label="Created">
                        {formatDate(c.created_at)}
                      </td>
                      <td className="px-4 py-3 text-right" data-label="Actions">
                        <div className="inline-flex items-center gap-1">
                          <Link href={`/campaigns/${c.id}`}>
                            <Button size="sm" variant="ghost" aria-label="View campaign">
                              <Eye className="h-4 w-4" />
                            </Button>
                          </Link>
                          {(c.status === "draft" || c.status === "scheduled") && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setConfirmSend(c)}
                              aria-label="Send campaign"
                            >
                              <Send className="h-4 w-4 text-indigo-500" />
                            </Button>
                          )}
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleDuplicate(c.id)}
                            aria-label="Duplicate campaign"
                          >
                            <Copy className="h-4 w-4" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleDelete(c.id)}
                            aria-label="Delete campaign"
                          >
                            <Trash2 className="h-4 w-4 text-rose-500" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <ModalDialog
        open={Boolean(confirmSend)}
        onClose={() => setConfirmSend(null)}
        title="Confirm Campaign Dispatch"
      >
        <p className="text-sm text-[var(--text-secondary)] mb-4">
          You are about to send <strong>{confirmSend?.name}</strong> to{" "}
          <strong>{confirmSend?.total_recipients}</strong> subscribed recipients via Resend. Unsubscribed and
          bounced contacts are automatically excluded.
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setConfirmSend(null)}>
            Cancel
          </Button>
          <Button onClick={handleSendNow} disabled={sending}>
            {sending ? "Dispatching..." : "Confirm & Send"}
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
