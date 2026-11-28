"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowDown, Clock, GitBranch, Mail, Play, Plus, Square, Trash2, Zap } from "lucide-react";
import { api, AutomationWorkflow, WorkflowEdge, WorkflowNode } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";

const NODE_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  trigger: Zap,
  delay: Clock,
  email: Mail,
  condition: GitBranch,
  end: Square,
};

export default function AutomationsPage() {
  const { notify } = useToast();
  const [workflows, setWorkflows] = useState<AutomationWorkflow[]>([]);
  const [name, setName] = useState("Welcome Onboarding Sequence");
  const [triggerType, setTriggerType] = useState("contact_added");
  const [triggerTag, setTriggerTag] = useState("");
  const [nodes, setNodes] = useState<WorkflowNode[]>([
    { id: "n1", type: "trigger", label: "Contact Added", position: { x: 0, y: 0 }, config: {} },
    {
      id: "n2",
      type: "email",
      label: "Welcome Email",
      position: { x: 0, y: 120 },
      config: { subject: "Welcome {{name}}!", html_body: "<p>Hi {{name}}, welcome to PulseMail!</p>" },
    },
    { id: "n3", type: "delay", label: "Wait 24 Hours", position: { x: 0, y: 240 }, config: { delay_minutes: 1440 } },
    {
      id: "n4",
      type: "condition",
      label: "Has VIP Tag?",
      position: { x: 0, y: 360 },
      config: { field: "tag", value: "vip" },
    },
    { id: "n5", type: "end", label: "End Sequence", position: { x: 0, y: 480 }, config: {} },
  ]);
  const [selectedNodeId, setSelectedNodeId] = useState<string>("n2");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setWorkflows(await api.automations.list());
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load workflows", "error");
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  const addNode = (type: WorkflowNode["type"]) => {
    const id = `n${Date.now()}`;
    const defaults: Record<WorkflowNode["type"], { label: string; config: Record<string, unknown> }> = {
      trigger: { label: "Trigger", config: {} },
      delay: { label: "Wait 60 mins", config: { delay_minutes: 60 } },
      email: {
        label: "Follow-up Email",
        config: { subject: "Checking in, {{name}}", html_body: "<p>Hi {{name}}, any questions?</p>" },
      },
      condition: { label: "Check Tag", config: { field: "tag", value: "vip" } },
      end: { label: "End", config: {} },
    };
    const nextNode: WorkflowNode = {
      id,
      type,
      label: defaults[type].label,
      position: { x: 0, y: nodes.length * 100 },
      config: defaults[type].config,
    };
    setNodes((prev) => [...prev, nextNode]);
    setSelectedNodeId(id);
  };

  const updateSelectedNode = (patch: Partial<WorkflowNode>) => {
    setNodes((prev) => prev.map((n) => (n.id === selectedNodeId ? { ...n, ...patch } : n)));
  };

  const removeNode = (id: string) => {
    if (nodes.length <= 2) return;
    setNodes((prev) => prev.filter((n) => n.id !== id));
  };

  const handleSaveWorkflow = async () => {
    setSaving(true);
    try {
      const edges: WorkflowEdge[] = [];
      for (let i = 0; i < nodes.length - 1; i++) {
        edges.push({
          id: `e-${nodes[i].id}-${nodes[i + 1].id}`,
          source: nodes[i].id,
          target: nodes[i + 1].id,
        });
      }
      await api.automations.create({
        name,
        trigger_type: triggerType,
        trigger_config: triggerType === "tag_added" ? { tag: triggerTag } : {},
        status: "active",
        nodes,
        edges,
      });
      notify("Automation workflow created and activated");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to save workflow", "error");
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (wf: AutomationWorkflow) => {
    const next = wf.status === "active" ? "paused" : "active";
    try {
      await api.automations.update(wf.id, { status: next });
      notify(`Workflow ${next}`);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Update failed", "error");
    }
  };

  const deleteWorkflow = async (id: string) => {
    try {
      await api.automations.delete(id);
      notify("Workflow deleted");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Delete failed", "error");
    }
  };

  const selectedNode = nodes.find((n) => n.id === selectedNodeId);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Automation Workflows</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Visual sequence builder with Trigger, Delay, Email, Condition, and End nodes.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <CardTitle>Visual Workflow Canvas</CardTitle>
              <CardDescription>Click any node to configure its behavior</CardDescription>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(["delay", "email", "condition", "end"] as const).map((t) => (
                <Button key={t} size="sm" variant="outline" onClick={() => addNode(t)}>
                  <Plus className="h-3.5 w-3.5" /> {t}
                </Button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pb-3 border-b border-[var(--border-color)]">
              <div>
                <label className="block text-xs font-medium mb-1">Workflow Name</label>
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Trigger Event</label>
                <Select value={triggerType} onChange={(e) => setTriggerType(e.target.value)}>
                  <option value="contact_added">When Contact is Added</option>
                  <option value="tag_added">When Tag is Added</option>
                  <option value="scheduled_date">On Scheduled Date</option>
                  <option value="manual">Manual Trigger</option>
                </Select>
              </div>
            </div>

            {triggerType === "tag_added" && (
              <div>
                <label className="block text-xs font-medium mb-1">Required Tag</label>
                <Input value={triggerTag} onChange={(e) => setTriggerTag(e.target.value)} placeholder="vip" />
              </div>
            )}

            <div className="py-4 flex flex-col items-center gap-2 bg-[var(--bg-muted)]/50 rounded-2xl p-4">
              {nodes.map((node, idx) => {
                const Icon = NODE_ICONS[node.type] || Zap;
                const active = node.id === selectedNodeId;
                return (
                  <React.Fragment key={node.id}>
                    <div
                      onClick={() => setSelectedNodeId(node.id)}
                      className={`w-full max-w-md rounded-xl border p-3.5 cursor-pointer transition-all bg-[var(--bg-surface)] flex items-center justify-between ${
                        active ? "border-indigo-500 ring-2 ring-indigo-500/20" : "border-[var(--border-color)]"
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <div className="h-8 w-8 rounded-lg bg-indigo-500/10 text-indigo-500 flex items-center justify-center">
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <div className="text-sm font-medium">{node.label}</div>
                          <div className="text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
                            {node.type} node
                          </div>
                        </div>
                      </div>
                      {node.type !== "trigger" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={(e) => {
                            e.stopPropagation();
                            removeNode(node.id);
                          }}
                          aria-label="Remove node"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                        </Button>
                      )}
                    </div>
                    {idx < nodes.length - 1 && <ArrowDown className="h-4 w-4 text-[var(--text-secondary)]" />}
                  </React.Fragment>
                );
              })}
            </div>

            <div className="flex justify-end">
              <Button onClick={handleSaveWorkflow} disabled={saving}>
                <Play className="h-4 w-4" />
                {saving ? "Saving..." : "Save & Activate Workflow"}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Node Inspector</CardTitle>
            <CardDescription>
              {selectedNode ? `Editing ${selectedNode.type} node` : "Select a node on the canvas"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {selectedNode ? (
              <>
                <div>
                  <label className="block text-xs font-medium mb-1">Node Label</label>
                  <Input
                    value={selectedNode.label}
                    onChange={(e) => updateSelectedNode({ label: e.target.value })}
                  />
                </div>
                {selectedNode.type === "delay" && (
                  <div>
                    <label className="block text-xs font-medium mb-1">Delay (minutes)</label>
                    <Input
                      type="number"
                      min={1}
                      value={Number(selectedNode.config.delay_minutes ?? 60)}
                      onChange={(e) =>
                        updateSelectedNode({
                          config: { ...selectedNode.config, delay_minutes: Number(e.target.value) },
                        })
                      }
                    />
                  </div>
                )}
                {selectedNode.type === "email" && (
                  <>
                    <div>
                      <label className="block text-xs font-medium mb-1">Email Subject</label>
                      <Input
                        value={String(selectedNode.config.subject ?? "")}
                        onChange={(e) =>
                          updateSelectedNode({ config: { ...selectedNode.config, subject: e.target.value } })
                        }
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium mb-1">HTML Content</label>
                      <Textarea
                        rows={5}
                        value={String(selectedNode.config.html_body ?? "")}
                        onChange={(e) =>
                          updateSelectedNode({
                            config: { ...selectedNode.config, html_body: e.target.value },
                          })
                        }
                      />
                    </div>
                  </>
                )}
                {selectedNode.type === "condition" && (
                  <>
                    <div>
                      <label className="block text-xs font-medium mb-1">Contact Field</label>
                      <Select
                        value={String(selectedNode.config.field ?? "tag")}
                        onChange={(e) =>
                          updateSelectedNode({ config: { ...selectedNode.config, field: e.target.value } })
                        }
                      >
                        <option value="tag">Has Tag</option>
                        <option value="company">Company Equals</option>
                        <option value="status">Status Equals</option>
                      </Select>
                    </div>
                    <div>
                      <label className="block text-xs font-medium mb-1">Expected Value</label>
                      <Input
                        value={String(selectedNode.config.value ?? "")}
                        onChange={(e) =>
                          updateSelectedNode({ config: { ...selectedNode.config, value: e.target.value } })
                        }
                      />
                    </div>
                  </>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Saved Workflows ({workflows.length})</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {workflows.length === 0 ? (
            <p className="text-sm text-[var(--text-secondary)]">No saved workflows yet.</p>
          ) : (
            workflows.map((wf) => (
              <div
                key={wf.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl border border-[var(--border-color)]"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">{wf.name}</span>
                    <Badge tone={wf.status === "active" ? "success" : "warning"}>{wf.status}</Badge>
                  </div>
                  <p className="text-xs text-[var(--text-secondary)] mt-1">
                    Trigger: {wf.trigger_type} · {wf.nodes.length} nodes · {wf.enrolled_count} enrolled ·{" "}
                    {wf.completed_count} completed
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => toggleStatus(wf)}>
                    {wf.status === "active" ? "Pause" : "Activate"}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => deleteWorkflow(wf.id)} aria-label="Delete workflow">
                    <Trash2 className="h-4 w-4 text-rose-500" />
                  </Button>
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
