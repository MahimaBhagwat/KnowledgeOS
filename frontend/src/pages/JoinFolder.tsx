import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';

import { foldersQueryKey, joinFolderByCode } from '../services/documentLibrary';

export function JoinFolder() {
  const { code } = useParams<{ code: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<'joining' | 'error'>('joining');
  const [errorMsg, setErrorMsg] = useState<string>('');
  const attemptedRef = useRef(false);

  useEffect(() => {
    if (!code || attemptedRef.current) return;
    attemptedRef.current = true;

    joinFolderByCode(code)
      .then(async () => {
        await queryClient.invalidateQueries({ queryKey: foldersQueryKey });
        navigate('/documents', { replace: true });
      })
      .catch((err: any) => {
        setStatus('error');
        setErrorMsg(
          err?.response?.data?.detail || err?.message || 'Unable to join this shared folder.'
        );
      });
  }, [code, navigate, queryClient]);

  return (
    <div className="mx-auto mt-16 max-w-md rounded-2xl border border-zinc-800 bg-zinc-950/70 p-6 text-center">
      {status === 'joining' ? (
        <div className="space-y-2">
          <p className="text-sm font-medium text-emerald-300">Joining shared folder...</p>
          <p className="text-xs text-zinc-400">Verifying your invite code.</p>
        </div>
      ) : (
        <div className="space-y-4">
          <p className="text-sm font-medium text-rose-300">Could not join folder</p>
          <p className="text-xs text-zinc-400">{errorMsg}</p>
          <button
            type="button"
            onClick={() => navigate('/documents', { replace: true })}
            className="rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-emerald-400"
          >
            Go to Documents
          </button>
        </div>
      )}
    </div>
  );
}
