import type { Locale } from "@/lib/locales";

export const reviewMessages: Record<Locale, {
  title: string; description: string; heading: string; intro: string;
  average: (avg: string, n: number) => string; none: string; loading: string; failed: string;
  yours: string; write: string; edit: string; stars: string; text: string; textHelp: string;
  send: string; sending: string; delete: string; signInFirst: string;
  states: Record<string, string>; errors: Record<string, string>;
}> = {
  fr: {
    title: "Avis sur Raye Linux",
    description: "Ce que les gens pensent de Raye Linux, avec la note moyenne.",
    heading: "Avis",
    intro: "Des avis écrits par des personnes qui utilisent Raye Linux. Il faut un compte Raye pour en laisser un : un avis par compte, que vous pouvez modifier.",
    average: (avg, n) => `${avg} sur 5, ${n} avis`,
    none: "Pas encore d'avis publié.",
    loading: "Chargement des avis…",
    failed: "Les avis ne se chargent pas pour le moment.",
    yours: "Votre avis :",
    write: "Laisser un avis",
    edit: "Modifier mon avis",
    stars: "Note",
    text: "Votre avis",
    textHelp: "20 à 1000 caractères. Restez poli, sans lien ni coordonnées.",
    send: "Envoyer",
    sending: "Envoi…",
    delete: "Supprimer mon avis",
    signInFirst: "Connectez-vous avec votre compte Raye pour laisser un avis.",
    states: {
      pending: "En attente de vérification.",
      published: "Publié.",
      rejected: "Refusé : il n'apparaît pas sur le site.",
    },
    errors: {
      text: "Le texte doit faire entre 20 et 1000 caractères.",
      stars: "Choisissez une note de 1 à 5.",
      limited: "Trop d'envois pour le moment. Réessayez plus tard.",
      signin: "Votre session a expiré. Reconnectez-vous.",
      other: "L'envoi n'a pas fonctionné. Réessayez.",
    },
  },
  en: {
    title: "Raye Linux reviews",
    description: "What people think of Raye Linux, with the average rating.",
    heading: "Reviews",
    intro: "Reviews written by people who use Raye Linux. You need a Raye account to leave one: one review per account, which you can change.",
    average: (avg, n) => `${avg} out of 5, ${n} reviews`,
    none: "No review published yet.",
    loading: "Loading reviews…",
    failed: "The reviews cannot be loaded right now.",
    yours: "Your review:",
    write: "Leave a review",
    edit: "Edit my review",
    stars: "Rating",
    text: "Your review",
    textHelp: "20 to 1000 characters. Keep it polite, no links or contact details.",
    send: "Send",
    sending: "Sending…",
    delete: "Delete my review",
    signInFirst: "Sign in with your Raye account to leave a review.",
    states: {
      pending: "Waiting to be checked.",
      published: "Published.",
      rejected: "Refused: it does not show on the site.",
    },
    errors: {
      text: "The text must be 20 to 1000 characters long.",
      stars: "Pick a rating from 1 to 5.",
      limited: "Too many sends for now. Try again later.",
      signin: "Your session expired. Sign in again.",
      other: "Sending did not work. Try again.",
    },
  },
};
