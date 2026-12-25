import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Check, Link2, Trash2, UserPlus, Users, X } from 'lucide-react';

import {
  createFolderInvite,
  deleteFolderInvite,
  foldersQueryKey,
  listFolderInvites,
  listFolderMembers,
  removeFolderMember,
  updateFolderMemberRole,
} from '../../services/documentLibrary';
import type { FolderItem, FolderRole } from '../../types/documents';

interface ShareFolderDialogProps {
  folder: FolderItem | null;
  isOpen: boolean;
  onClose: () => void;
}

export function ShareFolderDialog({ folder, isOpen, onClose }: ShareFolderDialogProps) {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<FolderRole>('editor');
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);

  const folderId = folder?.id ?? '';
  const isAdmin = (folder?.current_user_role ?? 'admin') === 'admin';

  const membersQuery = useQuery({
    queryKey: ['folder-members', folderId],
    queryFn: () => listFolderMembers(folderId),
    enabled: isOpen && Boolean(folderId),
  });

  const invitesQuery = useQuery({
    queryKey: ['folder-invites', folderId],
    queryFn: () => listFolderInvites(folderId),
    enabled: isOpen && Boolean(folderId) && isAdmin,
  });

  const inviteMutation = useMutation({
    mutationFn: (payload: { invited_email?: string; role: FolderRole }) =>
      createFolderInvite(folderId, payload),
    onSuccess: (res) => {
      setErrorMsg(null);
      setEmail('');
      if (res.status === 'member_added') {
        setFeedback(`Added ${res.member?.email ?? 'teammate'} as ${res.member?.role ?? role}.`);
      } else if (res.invite) {
        setFeedback(`Created invite link (code: ${res.invite.invite_code}).`);
      }
      void queryClient.invalidateQueries({ queryKey: ['folder-members', folderId] });
      void queryClient.invalidateQueries({ queryKey: ['folder-invites', folderId] });
      void queryClient.invalidateQueries({ queryKey: foldersQueryKey });
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Failed to create invite');
    },
  });

  const roleMutation = useMutation({
    mutationFn: ({ memberProfileId, newRole }: { memberProfileId: string; newRole: FolderRole }) =>
      updateFolderMemberRole(folderId, memberProfileId, newRole),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['folder-members', folderId] });
    },
  });

  const removeMutation = useMutation({
    mutationFn: (memberProfileId: string) => removeFolderMember(folderId, memberProfileId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['folder-members', folderId] });
      void queryClient.invalidateQueries({ queryKey: foldersQueryKey });
    },
  });

  const revokeInviteMutation = useMutation({
    mutationFn: (inviteId: string) => deleteFolderInvite(folderId, inviteId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['folder-invites', folderId] });
    },
  });

  if (!isOpen || !folder) return null;

  const copyJoinLink = async (code: string) => {
    const url = `${window.location.origin}/join/${code}`;
    await navigator.clipboard.writeText(url);
    setCopiedCode(code);
    setTimeout(() => setCopiedCode(null), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div className="relative w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-emerald-400" />
            <h2 className="text-lg font-semibold text-white">Share &ldquo;{folder.name}&rdquo;</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
            aria-label="Close share dialog"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {isAdmin ? (
          <div className="mt-4 space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Invite teammate or create join link
            </div>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                type="email"
                placeholder="Teammate email (optional for link)"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="flex-1 rounded-xl border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-emerald-500"
              />
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as FolderRole)}
                className="rounded-xl border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none"
                aria-label="Select teammate role"
              >
                <option value="editor">Editor</option>
                <option value="viewer">Viewer</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={inviteMutation.isPending}
                onClick={() =>
                  inviteMutation.mutate({
                    invited_email: email.trim() || undefined,
                    role,
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {email.trim() ? <UserPlus className="h-3.5 w-3.5" /> : <Link2 className="h-3.5 w-3.5" />}
                {email.trim() ? 'Invite by Email' : 'Create Join Link'}
              </button>
            </div>
            {feedback ? <p className="text-xs text-emerald-300">{feedback}</p> : null}
            {errorMsg ? <p className="text-xs text-rose-300">{errorMsg}</p> : null}
          </div>
        ) : null}

        <div className="mt-5 space-y-2">
          <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
            Team Members
          </div>
          <div className="max-h-48 space-y-2 overflow-y-auto">
            {membersQuery.isLoading ? (
              <p className="text-xs text-zinc-500">Loading members...</p>
            ) : (
              (membersQuery.data ?? []).map((member) => (
                <div
                  key={member.profile_id}
                  className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-900/40 px-3 py-2"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-zinc-100">
                      {member.name || member.email}
                    </div>
                    <div className="truncate text-xs text-zinc-400">{member.email}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {member.is_owner ? (
                      <span className="rounded-full border border-emerald-700/60 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                        Owner
                      </span>
                    ) : isAdmin ? (
                      <>
                        <select
                          value={member.role}
                          onChange={(e) =>
                            roleMutation.mutate({
                              memberProfileId: member.profile_id,
                              newRole: e.target.value as FolderRole,
                            })
                          }
                          className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-200"
                        >
                          <option value="viewer">Viewer</option>
                          <option value="editor">Editor</option>
                          <option value="admin">Admin</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => removeMutation.mutate(member.profile_id)}
                          className="rounded-lg p-1 text-rose-400 hover:bg-rose-500/10"
                          title="Remove member"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    ) : (
                      <span className="rounded-full border border-zinc-700 px-2.5 py-0.5 text-[11px] capitalize text-zinc-300">
                        {member.role}
                      </span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {isAdmin && (invitesQuery.data?.length ?? 0) > 0 ? (
          <div className="mt-5 space-y-2">
            <div className="text-xs font-medium uppercase tracking-wider text-zinc-400">
              Active Invite Links
            </div>
            <div className="max-h-36 space-y-2 overflow-y-auto">
              {invitesQuery.data!.map((inv) => (
                <div
                  key={inv.id}
                  className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-900/30 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <span className="font-mono text-emerald-300">/join/{inv.invite_code}</span>
                    <span className="ml-2 capitalize text-zinc-400">({inv.role})</span>
                    {inv.invited_email ? (
                      <span className="ml-2 text-zinc-500">for {inv.invited_email}</span>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => void copyJoinLink(inv.invite_code)}
                      className="inline-flex items-center gap-1 rounded-lg border border-zinc-700 px-2 py-1 text-zinc-300 hover:bg-zinc-800"
                    >
                      {copiedCode === inv.invite_code ? (
                        <>
                          <Check className="h-3 w-3 text-emerald-400" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" />
                          Copy
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => revokeInviteMutation.mutate(inv.id)}
                      className="rounded-lg p-1 text-rose-400 hover:bg-rose-500/10"
                      title="Revoke invite"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
