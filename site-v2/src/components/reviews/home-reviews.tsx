"use client";

import { useCallback, useEffect, useState, type CSSProperties } from "react";
import { PenLine, X } from "lucide-react";
import { reviewMessages } from "@/content/reviews";
import { reviewsAnchor, reviewsReturn, type Locale } from "@/lib/locales";
import { Eyebrow } from "../ui";
import { AverageStars, Stars } from "./stars";
import { ReviewForm } from "./review-form";
import { SIGN_UP, signInHref, useAccount } from "./use-account";

type Review = { name: string; stars: number; text: string; date: string };
type Board = { count: number; average: number | null; reviews: Review[] };

const FIRST_SHOWN = 6;
const SKELETONS = 3;
/** Set before leaving for the account site, so the form opens on the way back. */
const INTENT_KEY = "raye-review-intent";
const FORM_ID = "review-form";

function readIntent() {
  try { return typeof window !== "undefined" && sessionStorage.getItem(INTENT_KEY) === "1"; } catch { return false; }
}
function rememberIntent() {
  try { sessionStorage.setItem(INTENT_KEY, "1"); } catch { /* storage blocked: the person clicks the button again */ }
}
function clearIntent() {
  try { sessionStorage.removeItem(INTENT_KEY); } catch { /* storage blocked */ }
}

const intlLocale = (locale: Locale) => (locale === "fr" ? "fr-CA" : "en-GB");

function formatDate(date: string, locale: Locale) {
  const d = new Date(`${date}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return date;
  return new Intl.DateTimeFormat(intlLocale(locale), { dateStyle: "long", timeZone: "UTC" }).format(d);
}

function hueOf(name: string) {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.codePointAt(0)!) % 360;
  return h;
}

function initialOf(name: string) {
  const letter = name.match(/\p{L}|\p{N}/u)?.[0] ?? "?";
  return letter.toLocaleUpperCase();
}

function ReviewCard({ review, locale }: { review: Review; locale: Locale }) {
  const t = reviewMessages[locale];
  const avatarStyle = { "--avatar-hue": hueOf(review.name) } as CSSProperties;
  return (
    <li className="review-card">
      <Stars n={review.stars} label={t.outOf(review.stars)} />
      <p className="review-text">{review.text}</p>
      <div className="review-author">
        <span className="review-avatar" style={avatarStyle} aria-hidden="true">{initialOf(review.name)}</span>
        <span className="review-author-text">
          <strong>{review.name}</strong>
          <time dateTime={review.date}>{formatDate(review.date, locale)}</time>
        </span>
      </div>
    </li>
  );
}

function Score({ board, locale }: { board: Board | null | "failed"; locale: Locale }) {
  const t = reviewMessages[locale];
  if (board === null) return <p className="reviews-score is-loading">{t.loading}</p>;
  if (board === "failed") return <p className="reviews-score is-muted">{t.failed}</p>;
  if (!board.count || board.average === null) {
    return (
      <div className="reviews-score is-empty">
        <p><strong>{t.none}</strong></p>
        <p>{t.noneHint}</p>
      </div>
    );
  }
  const avg = new Intl.NumberFormat(intlLocale(locale), { minimumFractionDigits: 1, maximumFractionDigits: 1 })
    .format(board.average);
  return (
    <div className="reviews-score">
      <span className="reviews-score-value" aria-hidden="true">{avg}</span>
      <span className="reviews-score-detail">
        <AverageStars value={board.average} label={t.outOf(board.average)} />
        <span>{t.count(board.count)}</span>
      </span>
    </div>
  );
}

export function HomeReviews({ locale }: { locale: Locale }) {
  const t = reviewMessages[locale];
  const [board, setBoard] = useState<Board | null | "failed">(null);
  const [account, setAccount] = useAccount();
  /** null until the person clicks: then the form opens by itself after a sign-in started here. */
  const [formOpen, setFormOpen] = useState<boolean | null>(null);
  const [intent] = useState(readIntent);
  const [showAll, setShowAll] = useState(false);

  const load = useCallback(() => {
    fetch("/api/reviews", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d) => setBoard({ count: d.count ?? 0, average: d.average ?? null, reviews: d.reviews ?? [] }))
      .catch(() => setBoard("failed"));
  }, []);
  useEffect(() => { load(); }, [load]);

  const signedIn = account?.signedIn === true;
  const showForm = signedIn && (formOpen ?? intent);
  useEffect(() => { if (showForm) clearIntent(); }, [showForm]);

  const ctaLabel = account?.review ? t.editCta : t.writeCta;
  const reviews = board && board !== "failed" ? board.reviews : [];
  const shown = showAll ? reviews : reviews.slice(0, FIRST_SHOWN);

  return (
    <section id={reviewsAnchor[locale]} className="reviews-section" aria-labelledby="reviews-title">
      <div className="container reviews-layout">
        <div className={showForm ? "reviews-aside" : "reviews-aside is-sticky"}>
          <Eyebrow>{t.eyebrow}</Eyebrow>
          <h2 id="reviews-title">{t.heading}</h2>
          <p className="section-sub">{t.intro}</p>

          <div aria-live="polite"><Score board={board} locale={locale} /></div>

          <div className="reviews-cta">
            {signedIn ? (
              <button
                type="button"
                className="button button-primary"
                aria-expanded={showForm}
                aria-controls={FORM_ID}
                onClick={() => setFormOpen(!showForm)}
              >
                {showForm ? <X size={17} aria-hidden="true" /> : <PenLine size={17} aria-hidden="true" />}
                {showForm ? t.close : ctaLabel}
              </button>
            ) : (
              <>
                <a className="button button-primary" href={signInHref(reviewsReturn[locale])} onClick={rememberIntent}>
                  <PenLine size={17} aria-hidden="true" />
                  {t.writeCta}
                </a>
                <a className="text-link" href={SIGN_UP}>{t.createAccount}</a>
              </>
            )}
          </div>
          <p className="reviews-note">{t.accountNote}</p>

          {showForm && account && (
            <div id={FORM_ID} className="reviews-form-box">
              <h3>{account.review ? t.edit : t.write}</h3>
              <ReviewForm locale={locale} account={account} onAccount={setAccount} onSaved={load} />
            </div>
          )}
        </div>

        <div className="reviews-feed">
          {board === null && (
            <ul className="review-columns" aria-hidden="true">
              {Array.from({ length: SKELETONS }, (_, i) => <li key={i} className="review-card is-skeleton" />)}
            </ul>
          )}
          {shown.length > 0 && (
            <ul className="review-columns">
              {shown.map((r, i) => <ReviewCard key={`${r.name}-${r.date}-${i}`} review={r} locale={locale} />)}
            </ul>
          )}
          {reviews.length > FIRST_SHOWN && (
            <button type="button" className="reviews-more" aria-expanded={showAll} onClick={() => setShowAll((v) => !v)}>
              {showAll ? t.showLess : t.showAll(reviews.length)}
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
