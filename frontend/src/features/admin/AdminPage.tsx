import { History, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';

import type { User } from '../../shared/api/types';
import { formatBytes, formatDate, formatNumber } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { LoadError, Loading } from '../../shared/ui/States';
import Tabs from '../../shared/ui/Tabs';
import { danger, panel, sectionTitle, subtle } from '../../shared/ui/styles';
import SensitiveError from '../auth/SensitiveError';
import { useShell } from '../layout/shellContext';
import UserEvents from './UserEvents';
import { searchFor, useDeleteUser, useUsers } from './useUsers';

const cell = 'px-3 py-3 whitespace-nowrap';
const badge = 'rounded-full bg-lavender px-2 py-0.5 text-xs font-bold text-violet';

const EVENTS = 'security-events';

/** For those who manage the site. The tab is in the URL, to link to it:
 * /admin?tab=security-events. What is searched is not: it names people. */
export default function AdminPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const [name, setName] = useState('');
  const tab = params.get('tab') === EVENTS ? EVENTS : 'users';
  const select = (chosen: typeof tab) =>
    setParams((current) => {
      if (chosen === EVENTS) current.set('tab', EVENTS);
      else current.delete('tab');
      return current;
    });
  return (
    <Tabs
      label={t('users.sections')}
      tabs={{ users: t('users.title'), [EVENTS]: t('userEvents.title') }}
      selected={tab}
      onSelect={select}
    >
      {tab === EVENTS ? (
        <UserEvents name={name} onName={setName} />
      ) : (
        <Users
          onActivity={(user) => {
            setName(searchFor(user));
            select(EVENTS);
          }}
        />
      )}
    </Tabs>
  );
}

/** Every account with the space its data takes. */
function Users({ onActivity }: { onActivity: (user: User) => void }) {
  const { t } = useTranslation();
  const { notify } = useShell();
  const users = useUsers();
  const [leaving, setLeaving] = useState<User | null>(null);
  if (users.isPending) return <Loading />;
  if (users.isError && !users.data)
    return <LoadError error={users.error} onRetry={() => void users.refetch()} />;
  const items = users.data.pages.flatMap((page) => page.items);
  const total = users.data.pages.at(-1)?.total ?? 0;
  const moment = (value: string | null) =>
    value ? formatDate(value, { dateStyle: 'medium', timeStyle: 'short' }) : t('users.unknown');

  return (
    <section className={`${panel} p-5 sm:p-6`} aria-labelledby="users-title">
      <h2 id="users-title" className={sectionTitle}>
        {t('users.title')}
      </h2>
      <p className="mt-1 text-sm text-muted">{t('users.count', { count: total })}</p>
      {/* Scrolls alone on small screens; focusable, to scroll it with the keyboard. */}
      <div
        className="mt-3 overflow-x-auto"
        role="region"
        aria-label={t('users.table')}
        tabIndex={0}
      >
        <table className="w-full text-start text-sm">
          <thead className="border-b border-line text-xs text-muted">
            <tr>
              {(['user', 'storage', 'documents', 'created', 'lastSignIn'] as const).map((name) => (
                <th key={name} scope="col" className="px-3 py-2 text-start font-bold">
                  {t(`users.${name}`)}
                </th>
              ))}
              <th scope="col" className="px-3 py-2">
                <span className="sr-only">{t('users.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.map((user) => (
              <tr key={user.id}>
                <th scope="row" className="px-3 py-3 text-start font-normal">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-bold">{user.name}</span>
                    {user.is_admin && <span className={badge}>{t('users.admin')}</span>}
                    {user.is_self && <span className={badge}>{t('users.you')}</span>}
                  </span>
                  {user.email && <span className="block text-muted">{user.email}</span>}
                </th>
                <td className={`${cell} tabular-nums`}>{formatBytes(user.storage)}</td>
                <td className={`${cell} tabular-nums`}>
                  {formatNumber(user.document_count)}
                  {user.documents > 0 && (
                    <span className="text-muted"> ({formatBytes(user.documents)})</span>
                  )}
                </td>
                <td className={cell}>{moment(user.created_at)}</td>
                <td className={cell}>{moment(user.last_sign_in_at)}</td>
                <td className={`${cell} text-end`}>
                  <button
                    type="button"
                    className={`me-2 ${subtle}`}
                    aria-label={t('users.activityOf', { name: user.name })}
                    onClick={() => onActivity(user)}
                  >
                    <History size={16} aria-hidden="true" />
                    {t('users.activity')}
                  </button>
                  {/* Their own account is deleted in the settings. */}
                  {!user.is_self && (
                    <button
                      type="button"
                      className={danger}
                      aria-haspopup="dialog"
                      aria-label={t('users.deleteUser', { name: user.name })}
                      onClick={() => setLeaving(user)}
                    >
                      <Trash2 size={16} aria-hidden="true" />
                      {t('common.delete')}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {users.isError && <LoadError error={users.error} onRetry={() => void users.refetch()} />}
      {users.hasNextPage && (
        <button
          type="button"
          className={`mt-3 ${subtle}`}
          disabled={users.isFetching}
          onClick={() => void users.fetchNextPage()}
        >
          {t('users.more')}
        </button>
      )}
      <p className="mt-4 text-xs text-muted">{t('users.hint')}</p>
      {leaving && (
        <DeleteUserDialog
          user={leaving}
          onClose={() => setLeaving(null)}
          onDeleted={() => {
            setLeaving(null);
            notify(t('users.deleted', { name: leaving.name }));
          }}
        />
      )}
    </section>
  );
}

function DeleteUserDialog({
  user,
  onClose,
  onDeleted,
}: {
  user: User;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const { t } = useTranslation();
  const erase = useDeleteUser();
  return (
    <Dialog title={t('users.confirm', { name: user.name })} onClose={onClose}>
      <div className="mb-4 space-y-2">
        {/* Two users can have the same name. */}
        {user.email && <p className="font-bold break-words">{user.email}</p>}
        <p className="text-muted">{t('users.confirmText')}</p>
      </div>
      <SensitiveError error={erase.error} />
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <button type="button" className={subtle} onClick={onClose}>
          {t('common.cancel')}
        </button>
        <button
          type="button"
          className={danger}
          disabled={erase.isPending}
          onClick={() => erase.mutate(user.id, { onSuccess: onDeleted })}
        >
          {t('settings.eraseAction')}
        </button>
      </div>
    </Dialog>
  );
}
