"use client";

import { useEffect, useState, type FormEvent } from "react";
import { reviewMessages } from "@/content/reviews";
import { messages } from "@/content/messages";
import type { Locale } from "@/lib/locales";
import { SIGN_UP, signInHref, signOut, useAccount } from "./use-account";

type Review = { name: string; stars: number; text: string; date: string };
type Board = { count: number; average: number | null; reviews: Review[] };

function Stars({ n, label }: { n: number; label: string }) {
  return (
    <span className="review-stars" role="img" aria-label={label}>
      {"★★★★★".slice(0, n)}<span className="review-stars-off">{"★★★★★".slice(0, 5 - n)}</span>
    </span>
  );
}

export function ReviewsBoard({ locale, path }: { locale: Locale; path: string }) {
  const t = reviewMessages[locale];
  const nav = messages[locale].nav;
  const [board, setBoard] = useState<Board | null | "failed">(null);
  const [account, setAccount] = useAccount();
  const [stars, setStars] = useState(5);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    fetch("/api/reviews", { cache: "no-store" })
      .then((r) => r.json())
      .then((d) => setBoard({ count: d.count, average: d.average, reviews: d.reviews }))
      .catch(() => setBoard("failed"));
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (account?.review) { setStars(account.review.stars); setText(account.review.text); }
  }, [account?.review]);

  const outOf = (n: number) => (locale === "fr" ? `${n} sur 5` : `${n} out of 5`);

  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const r = await fetch("/api/reviews", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stars, text }),
      });
      const d = await r.json();
      if (!d.ok) { setError(t.errors[d.error] ?? t.errors.other); return; }
      if (account) setAccount({ ...account, review: d.review });
      load();
    } catch { setError(t.errors.other); } finally { setBusy(false); }
  }

  async function remove() {
    await fetch("/api/reviews/delete", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" }, body: "{}",
    }).catch(() => undefined);
    if (account) setAccount({ ...account, review: null });
    setText(""); setStars(5); load();
  }

  return (
    <div className="reviews">
      <section className="reviews-summary" aria-live="polite">
        {board === null && <p>{t.loading}</p>}
        {board === "failed" && <p>{t.failed}</p>}
        {board && board !== "failed" && (board.count
          ? <p className="reviews-average"><Stars n={Math.round(board.average ?? 0)} label={outOf(board.average ?? 0)} /> {t.average(String(board.average), board.count)}</p>
          : <p>{t.none}</p>)}
      </section>

      <section className="reviews-form-box">
        <h2>{account?.review ? t.edit : t.write}</h2>
        {account === null ? null : !account.signedIn ? (
          <div className="reviews-signin">
            <p>{t.signInFirst}</p>
            <div className="reviews-actions">
              <a className="account-cta" href={signInHref(path)}>{nav.signIn}</a>
              <a className="account-link" href={SIGN_UP}>{nav.signUp}</a>
            </div>
          </div>
        ) : (
          <form onSubmit={send} className="reviews-form">
            {account.review && <p className="reviews-state">{t.yours} {t.states[account.review.state] ?? ""}</p>}
            <fieldset>
              <legend>{t.stars}</legend>
              <div className="reviews-star-pick">
                {[1, 2, 3, 4, 5].map((n) => (
                  <label key={n} className={n <= stars ? "on" : ""}>
                    <input type="radio" name="stars" value={n} checked={stars === n} onChange={() => setStars(n)} />
                    <span aria-hidden="true">★</span><span className="sr-only">{outOf(n)}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="reviews-text">
              <span>{t.text}</span>
              <textarea value={text} onChange={(e) => setText(e.target.value)} minLength={20} maxLength={1000} rows={5} required />
              <small>{t.textHelp} ({text.trim().length}/1000)</small>
            </label>
            {error && <p className="reviews-error" role="alert">{error}</p>}
            <div className="reviews-actions">
              <button type="submit" className="account-cta" disabled={busy}>{busy ? t.sending : t.send}</button>
              {account.review && <button type="button" className="account-link" onClick={remove}>{t.delete}</button>}
              <button type="button" className="account-link" onClick={signOut}>{nav.signOut} ({account.name})</button>
            </div>
          </form>
        )}
      </section>

      {board && board !== "failed" && board.reviews.length > 0 && (
        <ul className="reviews-list">
          {board.reviews.map((r, i) => (
            <li key={i} className="review-card">
              <div className="review-head">
                <strong>{r.name}</strong>
                <Stars n={r.stars} label={outOf(r.stars)} />
                <time dateTime={r.date}>{r.date}</time>
              </div>
              <p>{r.text}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
