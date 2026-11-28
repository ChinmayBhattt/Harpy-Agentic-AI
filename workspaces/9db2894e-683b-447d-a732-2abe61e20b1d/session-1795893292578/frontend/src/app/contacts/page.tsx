"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Plus, Search, Trash2, Upload, UserX } from "lucide-react";
import { api, Contact, ContactList } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { ModalDialog } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";

export default function ContactsPage() {
  const { notify } = useToast();
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [lists, setLists] = useState<ContactList[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [listFilter, setListFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [company, setCompany] = useState("");
  const [tags, setTags] = useState("");
  const [selectedListId, setSelectedListId] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [cRes, lRes] = await Promise.all([
        api.contacts.list({
          search: search || undefined,
          status: statusFilter || undefined,
          list_id: listFilter || undefined,
        }),
        api.lists.list(),
      ]);
      setContacts(cRes.items);
      setLists(lRes);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load contacts", "error");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, listFilter, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.contacts.create({
        email,
        first_name: firstName || null,
        last_name: lastName || null,
        company: company || null,
        tags: tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        list_ids: selectedListId ? [selectedListId] : [],
      });
      notify("Contact added");
      setAddOpen(false);
      setEmail("");
      setFirstName("");
      setLastName("");
      setCompany("");
      setTags("");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to add contact", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleImportCsv = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.contacts.importCsv(file, listFilter || undefined);
      notify(`Imported ${res.imported} contacts (${res.updated} updated, ${res.invalid_count} invalid)`);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "CSV import failed", "error");
    } finally {
      e.target.value = "";
    }
  };

  const handleToggleUnsub = async (c: Contact) => {
    const nextStatus = c.status === "unsubscribed" ? "subscribed" : "unsubscribed";
    try {
      await api.contacts.update(c.id, { status: nextStatus });
      notify(`Contact marked as ${nextStatus}`);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update status", "error");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.contacts.delete(id);
      notify("Contact deleted");
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to delete contact", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Contacts</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Manage subscribers, tags, CSV imports, and suppression lists.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex items-center gap-2 h-9 px-3 rounded-lg border border-[var(--border-color)] text-sm font-medium cursor-pointer hover:bg-[var(--bg-muted)]">
            <Upload className="h-4 w-4" />
            <span>Import CSV</span>
            <input type="file" accept=".csv" className="sr-only" onChange={handleImportCsv} />
          </label>
          <a href={api.contacts.exportCsvUrl()} target="_blank" rel="noreferrer">
            <Button variant="outline">
              <Download className="h-4 w-4" /> Export CSV
            </Button>
          </a>
          <Button onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" /> Add Contact
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="relative">
          <Search className="h-4 w-4 absolute left-3 top-2.5 text-[var(--text-secondary)]" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search email, name, company..."
            className="pl-9"
          />
        </div>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All statuses</option>
          <option value="subscribed">Subscribed</option>
          <option value="unsubscribed">Unsubscribed</option>
          <option value="bounced">Bounced</option>
          <option value="complained">Complained</option>
        </Select>
        <Select value={listFilter} onChange={(e) => setListFilter(e.target.value)}>
          <option value="">All lists</option>
          {lists.map((l) => (
            <option key={l.id} value={l.id}>
              {l.name}
            </option>
          ))}
        </Select>
      </div>

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="p-8 text-center text-sm text-[var(--text-secondary)]">Loading contacts...</div>
          ) : contacts.length === 0 ? (
            <div className="p-10 text-center text-sm text-[var(--text-secondary)]">
              No contacts found. Add a contact or import a CSV file.
            </div>
          ) : (
            <div tabIndex={0} role="region" aria-label="Contacts table" className="table-wrapper responsive-stack">
              <table className="text-sm">
                <thead className="bg-[var(--bg-muted)] text-xs uppercase text-[var(--text-secondary)]">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">Contact</th>
                    <th className="px-4 py-3 text-left font-medium">Company</th>
                    <th className="px-4 py-3 text-left font-medium">Status</th>
                    <th className="px-4 py-3 text-left font-medium">Tags</th>
                    <th className="px-4 py-3 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-color)]">
                  {contacts.map((c) => (
                    <tr key={c.id}>
                      <td className="px-4 py-3" data-label="Contact">
                        <div className="font-medium">{c.email}</div>
                        <div className="text-xs text-[var(--text-secondary)]">
                          {[c.first_name, c.last_name].filter(Boolean).join(" ") || "—"}
                        </div>
                      </td>
                      <td className="px-4 py-3" data-label="Company">
                        {c.company || "—"}
                      </td>
                      <td className="px-4 py-3" data-label="Status">
                        <Badge
                          tone={
                            c.status === "subscribed"
                              ? "success"
                              : c.status === "bounced" || c.status === "complained"
                              ? "danger"
                              : "warning"
                          }
                        >
                          {c.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3" data-label="Tags">
                        <div className="flex flex-wrap gap-1">
                          {(c.tags || []).map((t) => (
                            <Badge key={t}>{t}</Badge>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right" data-label="Actions">
                        <div className="inline-flex gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleToggleUnsub(c)}
                            aria-label="Toggle unsubscribe"
                            title={c.status === "unsubscribed" ? "Resubscribe" : "Unsubscribe"}
                          >
                            <UserX className="h-4 w-4 text-amber-500" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleDelete(c.id)}
                            aria-label="Delete contact"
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

      <ModalDialog open={addOpen} onClose={() => setAddOpen(false)} title="Add Contact">
        <form onSubmit={handleAdd} className="space-y-3">
          <div>
            <label className="block text-xs font-medium mb-1">Email</label>
            <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">First Name</label>
              <Input value={firstName} onChange={(e) => setFirstName(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Last Name</label>
              <Input value={lastName} onChange={(e) => setLastName(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Company</label>
            <Input value={company} onChange={(e) => setCompany(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Tags (comma-separated)</label>
            <Input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="vip, beta" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Assign to List (Optional)</label>
            <Select value={selectedListId} onChange={(e) => setSelectedListId(e.target.value)}>
              <option value="">None</option>
              {lists.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setAddOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving..." : "Save Contact"}
            </Button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
