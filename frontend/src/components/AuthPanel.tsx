/**
 * Authentication configuration panel supporting Inherit, No Auth, Bearer, Basic, API Key, OAuth 2.0, and AWS SigV4.
 */
import { useState } from 'react';
import { KeyRound, RefreshCw } from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import type { AuthConfig, AuthType } from '../types/contracts';

interface AuthPanelProps {
  auth: AuthConfig;
  onChange: (next: AuthConfig) => void;
  allowInherit?: boolean;
}

const AUTH_OPTIONS: { value: AuthType; label: string }[] = [
  { value: 'inherit', label: 'Inherit auth from parent' },
  { value: 'noauth', label: 'No Auth' },
  { value: 'bearer', label: 'Bearer Token' },
  { value: 'basic', label: 'Basic Auth' },
  { value: 'apikey', label: 'API Key' },
  { value: 'oauth2', label: 'OAuth 2.0' },
  { value: 'awsv4', label: 'AWS Signature v4' },
];

export function AuthPanel({ auth, onChange, allowInherit = true }: AuthPanelProps) {
  const [fetchingToken, setFetchingToken] = useState(false);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const patch = (p: Partial<AuthConfig>) => onChange({ ...auth, ...p });

  const handleFetchOAuth2 = async () => {
    setFetchingToken(true);
    try {
      const res = await bridgeApi.fetchOAuth2Token({
        grant_type: auth.oauth2_grant_type,
        token_url: auth.oauth2_token_url,
        client_id: auth.oauth2_client_id,
        client_secret: auth.oauth2_client_secret,
        scope: auth.oauth2_scope,
        redirect_uri: auth.oauth2_redirect_uri,
        code: auth.oauth2_auth_code,
        verify_ssl: true,
      });
      patch({ oauth2_access_token: res.access_token, oauth2_header_prefix: res.token_type || 'Bearer' });
      addToast('success', 'Fetched OAuth 2.0 access token');
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    } finally {
      setFetchingToken(false);
    }
  };

  const options = allowInherit ? AUTH_OPTIONS : AUTH_OPTIONS.filter((o) => o.value !== 'inherit');
  const inputCls =
    'w-full rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5 text-xs font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:border-orange-500';

  return (
    <div className="flex flex-col md:flex-row gap-4 h-full overflow-auto p-1 text-xs">
      <div className="w-full md:w-56 shrink-0 space-y-2">
        <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400">Auth Type</label>
        <select
          value={auth.type}
          onChange={(e) => patch({ type: e.target.value as AuthType })}
          className={inputCls}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">
          All auth fields support <code className="font-mono text-orange-400">{'{{variable}}'}</code> interpolation at send time.
        </p>
      </div>

      <div className="flex-1 max-w-xl space-y-3 border-t md:border-t-0 md:border-l border-slate-200 dark:border-slate-800 pt-3 md:pt-0 md:pl-4">
        {auth.type === 'inherit' && (
          <div className="text-slate-500 dark:text-slate-400 flex items-center gap-2 py-4">
            <KeyRound className="w-4 h-4" />
            <span>This item inherits authentication from its parent folder or collection.</span>
          </div>
        )}

        {auth.type === 'noauth' && (
          <div className="text-slate-500 dark:text-slate-400 py-4">No authorization headers or parameters will be attached.</div>
        )}

        {auth.type === 'bearer' && (
          <div>
            <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Bearer Token</label>
            <input
              type="text"
              value={auth.bearer_token}
              onChange={(e) => patch({ bearer_token: e.target.value })}
              placeholder="{{token}}"
              className={inputCls}
            />
          </div>
        )}

        {auth.type === 'basic' && (
          <>
            <div>
              <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Username</label>
              <input
                type="text"
                value={auth.basic_username}
                onChange={(e) => patch({ basic_username: e.target.value })}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Password</label>
              <input
                type="password"
                value={auth.basic_password}
                onChange={(e) => patch({ basic_password: e.target.value })}
                className={inputCls}
              />
            </div>
          </>
        )}

        {auth.type === 'apikey' && (
          <>
            <div>
              <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Key</label>
              <input
                type="text"
                value={auth.apikey_key}
                onChange={(e) => patch({ apikey_key: e.target.value })}
                placeholder="X-API-Key"
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Value</label>
              <input
                type="text"
                value={auth.apikey_value}
                onChange={(e) => patch({ apikey_value: e.target.value })}
                placeholder="{{apiKey}}"
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Add to</label>
              <select
                value={auth.apikey_in}
                onChange={(e) => patch({ apikey_in: e.target.value as 'header' | 'query' })}
                className={inputCls}
              >
                <option value="header">Header</option>
                <option value="query">Query Params</option>
              </select>
            </div>
          </>
        )}

        {auth.type === 'oauth2' && (
          <div className="space-y-2.5">
            <div className="grid grid-cols-3 gap-2">
              <div className="col-span-2">
                <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Access Token</label>
                <input
                  type="text"
                  value={auth.oauth2_access_token}
                  onChange={(e) => patch({ oauth2_access_token: e.target.value })}
                  placeholder="Manual or fetched token..."
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Header Prefix</label>
                <input
                  type="text"
                  value={auth.oauth2_header_prefix}
                  onChange={(e) => patch({ oauth2_header_prefix: e.target.value })}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="border-t border-slate-200 dark:border-slate-800 pt-2.5 space-y-2">
              <div className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">Fetch New Access Token</div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Grant Type</label>
                  <select
                    value={auth.oauth2_grant_type}
                    onChange={(e) =>
                      patch({ oauth2_grant_type: e.target.value as 'client_credentials' | 'authorization_code' })
                    }
                    className={inputCls}
                  >
                    <option value="client_credentials">Client Credentials</option>
                    <option value="authorization_code">Authorization Code</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Scope</label>
                  <input
                    type="text"
                    value={auth.oauth2_scope}
                    onChange={(e) => patch({ oauth2_scope: e.target.value })}
                    className={inputCls}
                  />
                </div>
              </div>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">Access Token URL</label>
                <input
                  type="text"
                  value={auth.oauth2_token_url}
                  onChange={(e) => patch({ oauth2_token_url: e.target.value })}
                  placeholder="https://auth.example.com/oauth/token"
                  className={inputCls}
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Client ID</label>
                  <input
                    type="text"
                    value={auth.oauth2_client_id}
                    onChange={(e) => patch({ oauth2_client_id: e.target.value })}
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Client Secret</label>
                  <input
                    type="password"
                    value={auth.oauth2_client_secret}
                    onChange={(e) => patch({ oauth2_client_secret: e.target.value })}
                    className={inputCls}
                  />
                </div>
              </div>
              {auth.oauth2_grant_type === 'authorization_code' && (
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] text-slate-500 mb-1">Authorization Code</label>
                    <input
                      type="text"
                      value={auth.oauth2_auth_code}
                      onChange={(e) => patch({ oauth2_auth_code: e.target.value })}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] text-slate-500 mb-1">Redirect URI</label>
                    <input
                      type="text"
                      value={auth.oauth2_redirect_uri}
                      onChange={(e) => patch({ oauth2_redirect_uri: e.target.value })}
                      className={inputCls}
                    />
                  </div>
                </div>
              )}
              <button
                type="button"
                disabled={fetchingToken}
                onClick={() => void handleFetchOAuth2()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium disabled:opacity-50 transition"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${fetchingToken ? 'animate-spin' : ''}`} />
                {fetchingToken ? 'Fetching...' : 'Fetch Token'}
              </button>
            </div>
          </div>
        )}

        {auth.type === 'awsv4' && (
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Access Key ID</label>
              <input
                type="text"
                value={auth.aws_access_key}
                onChange={(e) => patch({ aws_access_key: e.target.value })}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Secret Access Key</label>
              <input
                type="password"
                value={auth.aws_secret_key}
                onChange={(e) => patch({ aws_secret_key: e.target.value })}
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">AWS Region</label>
              <input
                type="text"
                value={auth.aws_region}
                onChange={(e) => patch({ aws_region: e.target.value })}
                placeholder="us-east-1"
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">Service Name</label>
              <input
                type="text"
                value={auth.aws_service}
                onChange={(e) => patch({ aws_service: e.target.value })}
                placeholder="execute-api"
                className={inputCls}
              />
            </div>
            <div className="col-span-2">
              <label className="block text-[11px] text-slate-500 mb-1">Session Token (optional)</label>
              <input
                type="text"
                value={auth.aws_session_token}
                onChange={(e) => patch({ aws_session_token: e.target.value })}
                className={inputCls}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
