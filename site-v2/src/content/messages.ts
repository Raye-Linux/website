import type { Locale, PageKey } from "@/lib/locales";

type LinkItem = { page: PageKey; label: string };
export type Messages = {
  title: string; description: string; skip: string; home: string;
  nav: { label: string; discover: string; apps: string; community: string; team: string; guide: string; menu: string; language: string };
  download: string;
  hero: { title: string; body: string; explore: string; note: string };
  gallery: { label: string; tabs: [string, string, string]; alts: [string, string, string] };
  facts: [string, string, string];
  familiar: { eyebrow: string; title: string; body: string; shortcut: string; link: string; alt: string };
  practical: { eyebrow: string; title: string; intro: string; items: { title: string; body: string; link: string; page: PageKey }[] };
  community: { eyebrow: string; title: string; body: string; discord: string; contribute: string; source: string };
  start: { eyebrow: string; title: string; body: string; guide: string };
  footer: { tagline: string; groups: { title: string; links: LinkItem[] }[]; legal: LinkItem[]; note: string; contact: string };
};

const fr: Messages = {
  title: "Raye Linux — Un bureau Linux avec vos habitudes Windows",
  description: "Un système Linux gratuit pour votre PC. Retrouvez un bureau familier, découvrez les applications de Raye et téléchargez Raye Linux 1.0.",
  skip: "Aller au contenu", home: "Raye Linux, accueil",
  nav: { label: "Navigation principale", discover: "Découvrir", apps: "Applications", community: "Communauté", team: "Équipe", guide: "Installation", menu: "Menu", language: "Choisir la langue" },
  download: "Télécharger Raye",
  hero: { title: "Raye Linux, pour retrouver vos habitudes sur Linux.", body: "Un système gratuit pour votre PC, avec un menu Démarrer, une barre des tâches et les raccourcis que vous connaissez déjà.", explore: "Explorer le bureau", note: "Version 1.0 · PC 64 bits · Gratuit" },
  gallery: { label: "Découvrir Raye en images", tabs: ["Le bureau", "Les fichiers", "Les paramètres"], alts: ["Le bureau de Raye avec le menu Démarrer ouvert et la barre des tâches centrée.", "L’Explorateur de fichiers de Raye, avec ses onglets et ses dossiers.", "Les Paramètres de Raye ouverts sur la page Système."] },
  facts: ["Un système gratuit", "En français et en anglais", "Un projet au code ouvert"],
  familiar: { eyebrow: "Le bureau", title: "Les commandes que vous connaissez déjà.", body: "Raye reprend la disposition de Windows 11 : le menu Démarrer au centre, les fichiers dans l’Explorateur et les réglages dans les Paramètres. Ses applications sont celles de Raye, sur un système Linux.", shortcut: "ouvre l’Explorateur de fichiers.", link: "Faire le tour du bureau", alt: "L’Explorateur de Raye ouvert sur Accueil, avec une barre d’onglets et les dossiers de l’utilisateur." },
  practical: { eyebrow: "Sous le bureau, Linux", title: "Ce qui change, concrètement.", intro: "Vérifiez la compatibilité de vos applications, le fonctionnement des mises à jour et les besoins du système avant d’installer.", items: [
    { title: "Vos applications", body: "Installez vos applications depuis le Raye Store. Certains programmes Windows se lancent aussi d’un double-clic sur leur .exe, mais tous ne sont pas compatibles.", link: "Comprendre la compatibilité", page: "windows" },
    { title: "Les mises à jour", body: "Les mises à jour qui le permettent s’installent pendant que vous travaillez. Pour les autres, vous choisissez « Mettre à jour et redémarrer ».", link: "Le fonctionnement des mises à jour", page: "updates" },
    { title: "Votre matériel", body: "Avant d’installer, consultez les configurations testées et les besoins du système. Les résultats mesurés sont accompagnés de leur machine et de leur date.", link: "Vérifier mon PC", page: "hardware" },
  ] },
  community: { eyebrow: "Participer", title: "Contribuez à Raye Linux.", body: "Discutez, demandez de l'aide sur Raye Community ou rejoignez le projet pour contribuer au développement, aux traductions ou au design.", discord: "Ouvrir Raye Community", contribute: "Rejoindre le projet", source: "Explorer le code sur GitHub" },
  start: { eyebrow: "Installation", title: "Installer Raye Linux", body: "L’image d’installation, les instructions et les informations de compatibilité pour bien commencer.", guide: "Lire le guide d’installation" },
  footer: { tagline: "Un bureau Linux gratuit pour votre PC.", groups: [
    { title: "Raye Linux", links: [{ page: "desktop", label: "Le bureau" }, { page: "windows", label: "Applications Windows" }, { page: "games", label: "Jeux" }, { page: "download", label: "Télécharger" }] },
    { title: "Bien commencer", links: [{ page: "install", label: "Installation" }, { page: "hardware", label: "Matériel compatible" }, { page: "questions", label: "Questions fréquentes" }, { page: "security", label: "Sécurité et vie privée" }] },
    { title: "Le projet", links: [{ page: "about", label: "À propos" }, { page: "community", label: "Communauté" }, { page: "team", label: "Équipe" }, { page: "join", label: "Contribuer" }, { page: "roadmap", label: "Feuille de route" }, { page: "releases", label: "Historique des versions" }] },
  ], legal: [{ page: "privacy", label: "Confidentialité" }, { page: "legal", label: "Mentions légales" }, { page: "licenses", label: "Licences" }], note: "Sans publicité ni suivi externe.", contact: "Nous écrire" },
};

const en: Messages = {
  title: "Raye Linux — A Linux desktop with familiar Windows controls",
  description: "A free Linux system for your PC. Find a familiar desktop, explore Raye’s applications and download Raye Linux 1.0.",
  skip: "Skip to content", home: "Raye Linux, home",
  nav: { label: "Main navigation", discover: "Discover", apps: "Applications", community: "Community", team: "Team", guide: "Installation", menu: "Menu", language: "Choose your language" },
  download: "Download Raye",
  hero: { title: "Raye Linux brings your Windows habits to Linux.", body: "A free operating system for your PC, with a Start menu, taskbar and keyboard shortcuts you already know.", explore: "Explore the desktop", note: "Version 1.0 · 64-bit PC · Free" },
  gallery: { label: "Explore Raye in pictures", tabs: ["Desktop", "Files", "Settings"], alts: ["The Raye desktop with the Start menu open and the centered taskbar.", "Raye File Explorer with tabs and folders.", "Raye Settings open on the System page."] },
  facts: ["Free to use", "In English and French", "A project with open code"],
  familiar: { eyebrow: "The desktop", title: "The controls you already know.", body: "Raye follows the Windows 11 layout: Start in the center, files in File Explorer and controls in Settings. It runs its own applications on a Linux system.", shortcut: "opens File Explorer.", link: "Take a tour of the desktop", alt: "Raye File Explorer open on Home, with a tab bar and the user’s folders." },
  practical: { eyebrow: "Linux underneath", title: "What actually changes.", intro: "Check application compatibility, how updates work and the system requirements before installing.", items: [
    { title: "Your applications", body: "Install applications from the Raye Store. Some Windows programs also launch with a double-click on their .exe, but not every program is compatible.", link: "Understand compatibility", page: "windows" },
    { title: "Updates", body: "Updates that can install while you work do just that. For the others, you choose when to select “Update and restart”.", link: "How updates work", page: "updates" },
    { title: "Your hardware", body: "Before installing, check the tested configurations and system requirements. Published measurements include the machine and date they came from.", link: "Check my PC", page: "hardware" },
  ] },
  community: { eyebrow: "Get involved", title: "Contribute to Raye Linux.", body: "Chat, ask for help on Raye Community, or join the project to help with development, translation or design.", discord: "Open Raye Community", contribute: "Join the project", source: "Explore the code on GitHub" },
  start: { eyebrow: "Installation", title: "Install Raye Linux", body: "The installation image, instructions and compatibility details you need to get started.", guide: "Read the installation guide" },
  footer: { tagline: "A free Linux desktop for your PC.", groups: [
    { title: "Raye Linux", links: [{ page: "desktop", label: "The desktop" }, { page: "windows", label: "Windows applications" }, { page: "games", label: "Games" }, { page: "download", label: "Download" }] },
    { title: "Getting started", links: [{ page: "install", label: "Installation" }, { page: "hardware", label: "Compatible hardware" }, { page: "questions", label: "Frequently asked questions" }, { page: "security", label: "Security and privacy" }] },
    { title: "The project", links: [{ page: "about", label: "About Raye" }, { page: "community", label: "Community" }, { page: "team", label: "Team" }, { page: "join", label: "Contribute" }, { page: "roadmap", label: "Roadmap" }, { page: "releases", label: "Release history" }] },
  ], legal: [{ page: "privacy", label: "Privacy" }, { page: "legal", label: "Legal notice" }, { page: "licenses", label: "Licenses" }], note: "No ads or external tracking.", contact: "Get in touch" },
};

export const messages = { fr, en } satisfies Record<Locale, Messages>;
