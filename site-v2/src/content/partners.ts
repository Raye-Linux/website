import type { Locale } from "@/lib/locales";

export const schedule = {
  name: "Schedule",
  discord: "https://discord.gg/sched",
  tiktok: "https://www.tiktok.com/@scheduleteams/",
  logo: "/assets/raye-security-256.webp",
};

export const securityEdition = {
  name: "Raye Linux Security",
  author: "vivihi",
  github: "https://github.com/Raye-Linux/security",
  logo: "/assets/raye-security-256.webp",
};

export const partnerContact = "bonjour@rayelinux.com";

type PartnersMessages = {
  title: string;
  description: string;
  heading: string;
  intro: string;
  newTab: string;
  partner: {
    kind: string;
    tagline: string;
    logoAlt: string;
    topicsTitle: string;
    topics: string[];
    runBy: string;
    runByLink: string;
    discord: string;
    tiktok: string;
  };
  security: {
    badge: string;
    tagline: string;
    logoAlt: string;
    points: string[];
    madeBy: [string, string];
    status: string;
    github: string;
  };
  become: {
    title: string;
    body: string;
  };
};

export const partnersMessages = {
  fr: {
    title: "Partenaires · Raye Linux",
    description: "Schedule, la communauté partenaire de Raye Linux : technologie, développement, bots et cybersécurité.",
    heading: "Partenaires",
    intro: "Les communautés et les projets qui avancent avec Raye Linux.",
    newTab: "(nouvel onglet)",
    partner: {
      kind: "Communauté partenaire",
      tagline: "Une communauté autour de la technologie, du développement et de la cybersécurité.",
      logoAlt: "Logo de Raye Linux Security, l'équipe qui dirige Schedule",
      topicsTitle: "On y parle de",
      topics: [
        "Développement et programmation",
        "Projets et outils tech",
        "Développement de bots",
        "Projets et mises à jour GitHub",
        "Aide et collaboration",
      ],
      runBy: "Dirigée par l'équipe derrière",
      runByLink: "Raye Linux Security",
      discord: "Rejoindre sur Discord",
      tiktok: "TikTok",
    },
    security: {
      badge: "Bientôt",
      tagline: "L'édition cybersécurité de Raye Linux.",
      logoAlt: "Logo de Raye Linux Security",
      points: [
        "Des outils de sécurité et d'audit prêts à l'emploi",
        "Des réglages plus sûrs, faciles à annuler",
        "Le même bureau Raye et Raye Update",
      ],
      madeBy: ["Faite par", ", développeur de la Raye Team, avec Raye."],
      status: "Pas encore de téléchargement.",
      github: "Suivre sur GitHub",
    },
    become: {
      title: "Devenir partenaire",
      body: "Vous animez une communauté ou un projet proche de Raye ? Écrivez-nous.",
    },
  },
  en: {
    title: "Partners · Raye Linux",
    description: "Schedule, the partner community of Raye Linux: technology, development, bots and cybersecurity.",
    heading: "Partners",
    intro: "The communities and projects that move forward with Raye Linux.",
    newTab: "(new tab)",
    partner: {
      kind: "Partner community",
      tagline: "A community for technology, development and cybersecurity.",
      logoAlt: "Raye Linux Security logo, the team that runs Schedule",
      topicsTitle: "What it talks about",
      topics: [
        "Development & programming",
        "Tech projects and tools",
        "Bot development",
        "GitHub projects & updates",
        "Support and collaboration",
      ],
      runBy: "Run by the team behind",
      runByLink: "Raye Linux Security",
      discord: "Join on Discord",
      tiktok: "TikTok",
    },
    security: {
      badge: "Coming soon",
      tagline: "The cybersecurity edition of Raye Linux.",
      logoAlt: "Raye Linux Security logo",
      points: [
        "Security and audit tools, ready to use",
        "Safer defaults, easy to turn back",
        "The same Raye desktop and Raye Update",
      ],
      madeBy: ["Made by", ", Raye Team developer, with Raye."],
      status: "No download yet.",
      github: "Follow on GitHub",
    },
    become: {
      title: "Become a partner",
      body: "Do you run a community or a project close to Raye? Write to us.",
    },
  },
} satisfies Record<Locale, PartnersMessages>;
