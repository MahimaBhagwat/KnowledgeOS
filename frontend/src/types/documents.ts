export type FolderType = 'uploaded' | 'quick_notes' | 'archive' | 'custom';
export type FolderRole = 'admin' | 'editor' | 'viewer';

export interface FolderItem {
  id: string;
  profile_id: string;
  name: string;
  folder_type: FolderType;
  is_system_folder: boolean;
  document_count: number;
  current_user_role?: FolderRole;
  is_shared?: boolean;
  created_at: string;
  updated_at: string;
}

export interface FolderMember {
  id: string;
  folder_id: string;
  profile_id: string;
  email: string;
  name?: string | null;
  role: FolderRole;
  is_owner: boolean;
  created_at: string;
}

export interface FolderInvite {
  id: string;
  folder_id: string;
  invite_code: string;
  invited_email?: string | null;
  role: FolderRole;
  expires_at?: string | null;
  created_at: string;
}

export interface FolderInviteResult {
  status: 'member_added' | 'invite_created';
  invite?: FolderInvite | null;
  member?: FolderMember | null;
}

export interface DocumentItem {
  id: string;
  profile_id: string;
  folder_id: string;
  name: string;
  file_path: string;
  file_type: string;
  file_size: number;
  is_favorite: boolean;
  is_deleted: boolean;
  version: number;
  created_at: string;
  updated_at: string;
}
