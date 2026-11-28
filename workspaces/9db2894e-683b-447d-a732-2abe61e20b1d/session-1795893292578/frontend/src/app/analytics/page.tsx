"use client";

import React, { useEffect, useState } from "react";
import { BarChart3, CheckCircle2, MailOpen, MousePointerClick, ShieldAlert } from "lucide-react";
import { api, AnalyticsResponse } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatNumber } from "@/lib/utils";

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.analytics
      .get()
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="py-12 text-center text-sm text-[var(--text-secondary)]">Loading analytics...</div>;
  }

  const s = data?.summary;
  const maxCampSent = Math.max(1, ...(data?.campaigns.map((c) => c.sent) || [1]));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Delivery, engagement, bounce, and unsubscribe metrics updated automatically from Resend webhooks.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardDescription>Delivered</CardDescription>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{formatNumber(s?.total_delivered ?? 0)}</div>
            <p className="text-xs text-[var(--text-secondary)]">of {formatNumber(s?.total_sent ?? 0)} sent</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardDescription>Open Rate</CardDescription>
            <MailOpen className="h-4 w-4 text-indigo-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{s?.open_rate ?? 0}%</div>
            <p className="text-xs text-[var(--text-secondary)]">{formatNumber(s?.total_opened ?? 0)} opens</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardDescription>Click Rate</CardDescription>
            <MousePointerClick className="h-4 w-4 text-sky-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{s?.click_rate ?? 0}%</div>
            <p className="text-xs text-[var(--text-secondary)]">{formatNumber(s?.total_clicked ?? 0)} clicks</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardDescription>Bounces & Failures</CardDescription>
            <ShieldAlert className="h-4 w-4 text-rose-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {formatNumber((s?.total_bounced ?? 0) + (s?.total_failed ?? 0))}
            </div>
            <p className="text-xs text-[var(--text-secondary)]">{s?.bounce_rate ?? 0}% bounce rate</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-indigo-500" /> Campaign Performance Comparison
          </CardTitle>
          <CardDescription>Sent vs Delivered vs Opened across recent campaigns</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {!data?.campaigns.length ? (
            <p className="text-sm text-[var(--text-secondary)]">No campaign metrics recorded yet.</p>
          ) : (
            data.campaigns.map((c) => (
              <div key={c.id} className="space-y-1.5">
                <div className="flex items-center justify-between text-sm">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{c.name}</span>
                    <Badge>{c.status}</Badge>
                  </div>
                  <span className="text-xs text-[var(--text-secondary)]">
                    {c.sent} sent · {c.delivered} delivered · {c.opened} opened · {c.clicked} clicked
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-[var(--bg-muted)] overflow-hidden flex">
                  <div
                    className="bg-indigo-500 h-full"
                    style={{ width: `${Math.round((c.sent / maxCampSent) * 100)}%` }}
                  />
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
