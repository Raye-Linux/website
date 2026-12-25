import type { PageLocale } from "@/lib/locales";

export const schedule = {
  name: "Schedule",
  discord: "https://discord.gg/sched",
  tiktok: "https://www.tiktok.com/@scheduleteams/",
  logo: "/assets/raye-security-256.webp",
};

export const securityEdition = {
  name: "Raye Shade",
  author: "vivihi",
  github: "https://github.com/Raye-Linux/raye-shade",
  logo: "/assets/raye-security-256.webp",
};

export const partnerContact = "bonjour@rayelinux.com";

type Entry = { name: string; href: string; text: string };

type PartnersMessages = {
  support: { title: string; entries: Entry[] };
  listed: { title: string; entries: Entry[] };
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
    support: {
      title: "Ce qui nous soutient",
      entries: [{ name: "HCB (Hack Club)", href: "https://hcb.hackclub.com/raye-linux", text: "Héberge les dons à Raye Linux et publie chaque dépense." }],
    },
    listed: {
      title: "Où nous trouver",
      entries: [
        { name: "DistroScope", href: "https://www.distroscope.com/fr/distro/raye-linux/", text: "Un catalogue indépendant de distributions Linux, avec la fiche de Raye." },
        { name: "Codeberg", href: "https://codeberg.org/Raye-Linux", text: "Une copie du code source de Raye." },
        { name: "GitLab", href: "https://gitlab.com/raye-linux", text: "Une autre copie du code source de Raye." },
      ],
    },
    title: "Partenaires · Raye Linux",
    description: "Schedule, la communauté partenaire de Raye Linux : technologie, développement, bots et cybersécurité.",
    heading: "Partenaires",
    intro: "Les communautés et les projets qui travaillent avec Raye Linux.",
    newTab: "(nouvel onglet)",
    partner: {
      kind: "Communauté partenaire",
      tagline: "Une communauté autour de la technologie, du développement et de la cybersécurité.",
      logoAlt: "Logo de Raye Shade, l'équipe qui dirige Schedule",
      topicsTitle: "On y parle de",
      topics: [
        "Développement et programmation",
        "Projets et outils tech",
        "Développement de bots",
        "Projets et mises à jour GitHub",
        "Aide et collaboration",
      ],
      runBy: "Dirigée par l'équipe derrière",
      runByLink: "Raye Shade",
      discord: "Rejoindre sur Discord",
      tiktok: "TikTok",
    },
    security: {
      badge: "Bientôt",
      tagline: "L'édition sécurité de Raye Linux.",
      logoAlt: "Logo de Raye Shade",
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
    support: {
      title: "Supporting Raye",
      entries: [{ name: "HCB (Hack Club)", href: "https://hcb.hackclub.com/raye-linux", text: "Hosts donations to Raye Linux and publishes every expense." }],
    },
    listed: {
      title: "Where to find us",
      entries: [
        { name: "DistroScope", href: "https://www.distroscope.com/en/distro/raye-linux/", text: "An independent catalogue of Linux distributions, with a page on Raye." },
        { name: "Codeberg", href: "https://codeberg.org/Raye-Linux", text: "A copy of the Raye source code." },
        { name: "GitLab", href: "https://gitlab.com/raye-linux", text: "Another copy of the Raye source code." },
      ],
    },
    title: "Partners · Raye Linux",
    description: "Schedule, the partner community of Raye Linux: technology, development, bots and cybersecurity.",
    heading: "Partners",
    intro: "The communities and projects that work with Raye Linux.",
    newTab: "(new tab)",
    partner: {
      kind: "Partner community",
      tagline: "A community for technology, development and cybersecurity.",
      logoAlt: "Raye Shade logo, the team that runs Schedule",
      topicsTitle: "What it talks about",
      topics: [
        "Development & programming",
        "Tech projects and tools",
        "Bot development",
        "GitHub projects & updates",
        "Support and collaboration",
      ],
      runBy: "Run by the team behind",
      runByLink: "Raye Shade",
      discord: "Join on Discord",
      tiktok: "TikTok",
    },
    security: {
      badge: "Coming soon",
      tagline: "The security edition of Raye Linux.",
      logoAlt: "Raye Shade logo",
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
} satisfies Record<PageLocale, PartnersMessages>;
