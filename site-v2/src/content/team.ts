import type { PageLocale } from "@/lib/locales";

type TeamMessages = {
  title: string;
  description: string;
  heading: string;
  intro: string;
  profile: { close: string; roles: string; verified: string; discord: string; newTab: string };
  categories: Record<"raye-team" | "admins" | "moderators" | "developers" | "translators" | "contributors" | "testers", string>;
  states: Record<"not-configured" | "unavailable" | "empty" | "loading", { title: string; body: string }>;
};

export const teamMessages = {
  fr: {
    title: "Équipe · Raye Linux",
    description: "Les personnes qui contribuent au développement, aux traductions et à la communauté de Raye Linux.",
    heading: "L’équipe de Raye Linux",
    intro: "Les personnes qui développent Raye, le traduisent et animent sa communauté.",
    profile: { close: "Fermer", roles: "Rôles dans l’équipe", verified: "Membre vérifié", discord: "Voir sur Discord", newTab: "(nouvel onglet)" },
    categories: {
      "raye-team": "Raye Team", admins: "Administrateurs", moderators: "Modération", developers: "Développement",
      translators: "Traduction", contributors: "Contributions", testers: "Tests",
    },
    states: {
      "not-configured": { title: "L’annuaire de l’équipe arrive bientôt", body: "Les membres de l’équipe et leurs rôles seront présentés ici lorsque l’annuaire sera disponible." },
      unavailable: { title: "L’annuaire est momentanément indisponible", body: "Nous ne pouvons pas charger la liste de l’équipe pour le moment. Réessayez en rechargeant la page un peu plus tard." },
      empty: { title: "Aucun membre à afficher pour le moment", body: "L’annuaire est disponible, mais aucun profil n’a encore été publié." },
      loading: { title: "Chargement de l’équipe…", body: "Récupération de la liste des membres et de leurs rôles." },
    },
  },
  en: {
    title: "Team · Raye Linux",
    description: "The people contributing to Raye Linux development, translations and community.",
    heading: "The Raye Linux team",
    intro: "The people developing Raye, translating it and looking after its community.",
    profile: { close: "Close", roles: "Team roles", verified: "Verified member", discord: "View on Discord", newTab: "(opens in a new tab)" },
    categories: {
      "raye-team": "Raye Team", admins: "Admins", moderators: "Moderators", developers: "Developers",
      translators: "Translators", contributors: "Contributors", testers: "Testers",
    },
    states: {
      "not-configured": { title: "Team directory coming soon", body: "Team members and their roles will be listed here when the directory is available." },
      unavailable: { title: "The directory is temporarily unavailable", body: "We couldn’t load the team list right now. Please reload the page to try again a little later." },
      empty: { title: "No team members to display yet", body: "The directory is available, but no profiles have been published yet." },
      loading: { title: "Loading the team…", body: "Fetching the list of members and their roles." },
    },
  },
} satisfies Record<PageLocale, TeamMessages>;
