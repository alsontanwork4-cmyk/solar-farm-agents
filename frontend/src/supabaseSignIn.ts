/**
 * Sign in with Supabase runs in a separate window, like any app sign-in. The backend's
 * callback lands that window back on this app with ?supabase=signed_in|failed#source=<id>.
 * Supabase's pages may cut the window's link to its opener, so the result travels over a
 * same-origin BroadcastChannel and the waiting tab acknowledges it.
 */
const CHANNEL = 'solar-supabase-sign-in';
export const SIGN_IN_WINDOW = 'solar-supabase-sign-in';

export type SignInResult = { outcome: 'signed_in' | 'failed'; source?: string };

export function signInReturn(): SignInResult | undefined {
  const outcome = new URLSearchParams(window.location.search).get('supabase');
  if (outcome !== 'signed_in' && outcome !== 'failed') return undefined;
  const source = /^#source=(supabase-[a-f0-9]{32})$/.exec(window.location.hash)?.[1];
  return { outcome, source };
}

/** Open the sign-in window from the click itself, before any await, so it is not blocked. */
export function openSignInWindow() {
  return window.open('', SIGN_IN_WINDOW, 'popup,width=520,height=760');
}

/** Send the sign-in window to Supabase, or the whole page when the browser blocked the window. */
export function goToSignIn(url: string, popup: Window | null) {
  if (!popup) window.location.assign(url);
  else if (!popup.closed) popup.location.href = url;
  // A window the operator already closed stays closed; the dialog offers to open it again.
}

/** Run in the returning window. True when a waiting tab took the result, so this window can close. */
export function handOff(result: SignInResult, wait = 700): Promise<boolean> {
  if (typeof BroadcastChannel === 'undefined') return Promise.resolve(false);
  const channel = new BroadcastChannel(CHANNEL);
  const nonce = crypto.randomUUID();
  return new Promise((resolve) => {
    const timer = window.setTimeout(() => { channel.close(); resolve(false); }, wait);
    channel.onmessage = (event: MessageEvent) => {
      if (event.data?.type !== 'ack' || event.data.nonce !== nonce) return;
      window.clearTimeout(timer); channel.close(); resolve(true);
    };
    channel.postMessage({ type: 'result', nonce, ...result });
  });
}

/** Run in the waiting tab. `take` returns true for a result it handled; only those are acknowledged. */
export function listenForSignIn(take: (result: SignInResult) => boolean) {
  if (typeof BroadcastChannel === 'undefined') return () => undefined;
  const channel = new BroadcastChannel(CHANNEL);
  channel.onmessage = (event: MessageEvent) => {
    const data = event.data;
    if (data?.type !== 'result' || (data.outcome !== 'signed_in' && data.outcome !== 'failed')) return;
    if (take({ outcome: data.outcome, source: typeof data.source === 'string' ? data.source : undefined })) {
      channel.postMessage({ type: 'ack', nonce: data.nonce });
    }
  };
  return () => channel.close();
}
