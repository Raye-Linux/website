import type { Locale, PageKey } from "@/lib/locales";

type LinkItem = { page: PageKey; label: string };
export type Messages = {
  /** Only for the languages that link English pages: the words saying so. */
  inEnglish?: string;
  englishLegend?: string;
  title: string;
  description: string;
  skip: string;
  home: string;
  nav: {
    label: string;
    download: string;
    donate: string;
    docs: string;
    whatsNew: string;
    reviews: string;
    signIn: string;
    signUp: string;
    signOut: string;
    team: string;
    community: string;
    search: string;
    searchPlaceholder: string;
    searchEmpty: string;
    searchHint: string;
    close: string;
    lightTheme: string;
    darkTheme: string;
    github: string;
    menu: string;
    language: string;
  };
  download: string;
  hero: {
    title: [string, string];
    body: string;
    docsCta: string;
    whatsNewCta: string;
    note: string;
    shotAlt: string;
    shotCaption: string;
  };
  why: {
    eyebrow: string;
    title: string;
    items: { title: string; body: string; link: string; href: string }[];
  };
  fit: {
    eyebrow: string;
    title: string;
    intro: string;
    goodTitle: string;
    good: string[];
    elsewhereTitle: string;
    elsewhere: string[];
    docsLink: string;
  };
  docsUi: {
    title: string;
    sidebarLabel: string;
    filterPlaceholder: string;
    onThisPage: string;
    previous: string;
    next: string;
    editPage: string;
    menuButton: string;
    closeMenu: string;
    needHelp: string;
    communityLink: string;
  };
  community: {
    eyebrow: string;
    title: string;
    body: string;
    openCommunity: string;
    contribute: string;
    team: string;
    source: string;
  };
  partners: {
    title: string;
    body: string;
    link: string;
    logoAlt: string;
  };
  stats: {
    downloads: string;
    pcs: string;
    note: string;
  };
  discord: {
    name: string;
    title: string;
    body: string;
    join: string;
    members: string;
    online: string;
    newTab: string;
    videos: string;
  };
  start: {
    eyebrow: string;
    title: string;
    body: string;
    guide: string;
  };
  footer: {
    tagline: string;
    groups: { title: string; links: LinkItem[] }[];
    legal: LinkItem[];
    note: string;
    contact: string;
    distroscope: { href: string; label: string };
  };
};

const fr: Messages = {
  title: "Raye Linux : un bureau Linux avec vos habitudes Windows",
  description:
    "Un système Linux gratuit pour les PC 64 bits, avec menu Démarrer, barre des tâches et Explorateur de fichiers.",
  skip: "Aller au contenu",
  home: "Raye Linux, accueil",
  nav: {
    label: "Navigation principale",
    download: "Télécharger",
    donate: "Faire un don",
    docs: "Documentation",
    whatsNew: "Nouveautés",
    reviews: "Avis",
    signIn: "Se connecter",
    signUp: "Créer un compte",
    signOut: "Se déconnecter",
    team: "Équipe",
    community: "Communauté",
    search: "Rechercher",
    searchPlaceholder: "Rechercher dans la documentation…",
    searchEmpty: "Aucun résultat pour cette recherche.",
    searchHint: "Tapez un mot-clé : installer, NVIDIA, Secure Boot, mises à jour, Windows…",
    close: "Fermer",
    lightTheme: "Passer au thème clair",
    darkTheme: "Passer au thème sombre",
    github: "Code source sur GitHub",
    menu: "Menu",
    language: "Choisir la langue",
  },
  download: "Télécharger Raye",
  hero: {
    title: ["Gardez vos habitudes Windows,", "sous Linux"],
    body: "Un Linux gratuit avec un menu Démarrer, une barre des tâches et un Explorateur de fichiers. Il n'affiche pas de publicité et ne vous suit pas.",
    docsCta: "Documentation",
    whatsNewCta: "Nouveautés",
    note: "Version 3.0.1. Vous pouvez l'essayer depuis une clé USB sans toucher à Windows.",
    shotAlt: "Capture réelle du bureau Raye Linux {version} avec le menu Démarrer ouvert et la barre des tâches centrée.",
    shotCaption: "Capture réelle du bureau Raye Linux {version} : menu Démarrer, barre des tâches centrée et applications Raye.",
  },
  why: {
    eyebrow: "Pourquoi Raye Linux",
    title: "Ce qu'il y a dedans",
    items: [
      {
        title: "Le bureau",
        body: "Menu Démarrer, barre des tâches, Explorateur de fichiers (Win + E) et une seule fenêtre de Paramètres, écrits pour Raye.",
        link: "Premiers pas",
        href: "/fr/docs/premiers-pas/",
      },
      {
        title: "Les mises à jour",
        body: "Elles s'installent pendant que vous travaillez. Le PC ne redémarre que quand vous le choisissez.",
        link: "Comment fonctionnent les mises à jour",
        href: "/fr/docs/mises-a-jour/",
      },
      {
        title: "Programmes Windows et jeux",
        body: "Le Raye Store pour les applications, les programmes .exe compatibles et Steam avec le Mode Jeu. Tous les programmes Windows ne fonctionnent pas.",
        link: "Programmes Windows et jeux",
        href: "/fr/docs/programmes-windows/",
      },
      {
        title: "Code ouvert",
        body: "Les paquets Raye sont publiés avec leur code source. Pas de compte imposé à l'installation. Le menu Démarrer n'affiche pas de publicité et Raye n'envoie aucune télémétrie personnelle.",
        link: "Sécurité et confidentialité",
        href: "/fr/docs/securite/",
      },
    ],
  },
  fit: {
    eyebrow: "En toute honnêteté",
    title: "Raye Linux est-il fait pour vous ?",
    intro: "Avant d'effacer un disque, vérifiez si Raye correspond vraiment à vos programmes et à vos jeux.",
    goodTitle: "Un bon choix si…",
    good: [
      "Vous quittez Windows et voulez garder vos réflexes (menu Démarrer, barre des tâches, raccourcis) sans tout réapprendre.",
      "Vous jouez surtout à des jeux solo, coop ou compatibles Steam et voulez des pilotes prêts dès l'installation.",
      "Vous avez un PC 64 bits, même un portable de 2009 avec un Core 2 Duo et 3 Go de RAM, et cherchez un système plus léger, sans publicité.",
      "Quand vous bloquez, lire la documentation ou demander à la communauté, en français ou en anglais, vous convient.",
    ],
    elsewhereTitle: "Regardez ailleurs si…",
    elsewhere: [
      "Vous jouez chaque jour à des jeux multijoueurs dont l'anti-triche noyau bloque Linux (Valorant, League of Legends). Fortnite n'est pas pris en charge officiellement sous Linux : certains joueurs le font tourner, sans garantie.",
      "Votre travail exige Adobe Creative Cloud ou une suite bureautique Windows native sans alternative acceptable.",
      "Vous gérez un parc d'entreprise qui dépend d'Active Directory ou d'un contrat de support commercial.",
      "Vous préférez assembler vous-même un système minimal ligne par ligne depuis un terminal.",
    ],
    docsLink: "Voir tout ce que Raye ne fait pas (encore)",
  },
  docsUi: {
    title: "Documentation",
    sidebarLabel: "Sections de la documentation",
    filterPlaceholder: "Filtrer les pages…",
    onThisPage: "Sur cette page",
    previous: "Précédent",
    next: "Suivant",
    editPage: "Modifier cette page sur GitHub",
    menuButton: "Sommaire",
    closeMenu: "Fermer le sommaire",
    needHelp: "Une question qui n'est pas ici ?",
    communityLink: "Demander sur Raye Community",
  },
  community: {
    eyebrow: "Participer",
    title: "Participer au projet",
    body: "Posez vos questions sur Raye Community, signalez un problème, parcourez le code source ou aidez à traduire, tester et développer Raye.",
    openCommunity: "Ouvrir Raye Community",
    contribute: "Rejoindre l'équipe",
    team: "Voir l'équipe",
    source: "Code source sur GitHub",
  },
  partners: {
    title: "Partenaires",
    body: "Schedule, une communauté autour de la technologie, du développement et de la cybersécurité. Et bientôt Raye Shade, l'édition sécurité de Raye Linux.",
    link: "Voir nos partenaires",
    logoAlt: "Logo de Raye Shade",
  },
  stats: {
    downloads: "téléchargements",
    pcs: "PC sous Raye",
    note: "Téléchargements : les copies complètes de l'ISO servies par dl.rayelinux.com depuis le 14 novembre 2026. PC : les adresses internet différentes qui ont cherché des mises à jour Raye depuis le 12 novembre 2026. Rien n'est collecté sur votre PC : on compte seulement les demandes que nos serveurs reçoivent déjà.",
  },
  discord: {
    name: "Discord",
    title: "Rejoignez la communauté sur Discord",
    body: "Discutez avec l'équipe et les autres utilisateurs, demandez de l'aide et suivez les nouveautés en direct.",
    join: "Rejoindre le serveur Discord",
    members: "membres",
    online: "en ligne",
    newTab: "(s'ouvre dans un nouvel onglet)",
    videos: "Raye en vidéo :",
  },
  start: {
    eyebrow: "Passer à l'action",
    title: "Essayer Raye Linux",
    body: "Téléchargez l'ISO 64 bits et suivez le guide. Raye peut aussi s'installer à côté de Windows.",
    guide: "Lire le guide d'installation",
  },
  footer: {
    tagline: "Un bureau Linux gratuit pour votre PC.",
    groups: [
      {
        title: "Documentation",
        links: [
          { page: "docs", label: "Vue d'ensemble" },
          { page: "install", label: "Installation" },
          { page: "windows", label: "Applications Windows" },
          { page: "games", label: "Jeux" },
          { page: "hardware", label: "Matériel compatible" },
        ],
      },
      {
        title: "Raye Linux",
        links: [
          { page: "download", label: "Télécharger" },
          { page: "desktop", label: "Le bureau" },
          { page: "updates", label: "Mises à jour" },
          { page: "security", label: "Sécurité et vie privée" },
          { page: "questions", label: "Questions fréquentes" },
        ],
      },
      {
        title: "Le projet",
        links: [
          { page: "about", label: "À propos" },
          { page: "community", label: "Communauté" },
          { page: "partners", label: "Partenaires" },
          { page: "team", label: "Équipe" },
          { page: "reviews", label: "Avis" },
          { page: "join", label: "Contribuer" },
          { page: "donate", label: "Faire un don" },
          { page: "whatsNew", label: "Nouveautés" },
          { page: "releases", label: "Historique des versions" },
        ],
      },
    ],
    legal: [
      { page: "privacy", label: "Confidentialité" },
      { page: "legal", label: "Mentions légales" },
      { page: "licenses", label: "Licences" },
    ],
    distroscope: { href: "https://www.distroscope.com/fr/distro/raye-linux/", label: "Raye Linux sur DistroScope" },
    note: "Ce site n'affiche aucune publicité et n'utilise aucun traceur externe.",
    contact: "Nous écrire",
  },
};

const en: Messages = {
  title: "Raye Linux: a Linux desktop with familiar Windows controls",
  description:
    "A free Linux system for 64-bit PCs, with a Start menu, a taskbar and File Explorer.",
  skip: "Skip to content",
  home: "Raye Linux, home",
  nav: {
    label: "Main navigation",
    download: "Download",
    donate: "Donate",
    docs: "Docs",
    whatsNew: "What's new",
    reviews: "Reviews",
    signIn: "Sign in",
    signUp: "Create account",
    signOut: "Sign out",
    team: "Team",
    community: "Community",
    search: "Search",
    searchPlaceholder: "Search documentation…",
    searchEmpty: "No matching documentation pages.",
    searchHint: "Try searching: install, NVIDIA, Secure Boot, updates, Windows…",
    close: "Close",
    lightTheme: "Switch to light theme",
    darkTheme: "Switch to dark theme",
    github: "Source code on GitHub",
    menu: "Menu",
    language: "Choose your language",
  },
  download: "Download Raye",
  hero: {
    title: ["Keep your Windows habits,", "on Linux"],
    body: "A free Linux with a Start menu, a taskbar and File Explorer. It has no ads and it does not track you.",
    docsCta: "Documentation",
    whatsNewCta: "What's new",
    note: "Version 3.0.1. You can try it from a USB stick without touching Windows.",
    shotAlt: "Real desktop screenshot of Raye Linux {version} showing the Start menu and centered taskbar.",
    shotCaption: "Real capture of Raye Linux {version}: Start menu, centered taskbar, and native Raye applications.",
  },
  why: {
    eyebrow: "Why Raye Linux",
    title: "What's in it",
    items: [
      {
        title: "The desktop",
        body: "Start menu, centered taskbar, File Explorer (Win + E) and a single Settings window, written for Raye.",
        link: "Read First Steps",
        href: "/en/docs/first-steps/",
      },
      {
        title: "Updates",
        body: "App and security updates install while you work. The PC restarts only when you pick “Update and restart”.",
        link: "How updates work",
        href: "/en/docs/updates/",
      },
      {
        title: "Windows programs and games",
        body: "Raye Store for apps, compatible .exe programs, and Steam with Game Mode. Not every Windows program works.",
        link: "Windows apps & gaming docs",
        href: "/en/docs/windows-programs/",
      },
      {
        title: "Open source",
        body: "Every Raye package is public on GitHub. Setup does not require an online account. The Start menu shows no ads and Raye sends no personal telemetry.",
        link: "Security & privacy",
        href: "/en/docs/security/",
      },
    ],
  },
  fit: {
    eyebrow: "Honest fit check",
    title: "Is Raye Linux for you?",
    intro: "Before wiping a drive, check whether Raye actually fits the programs and games you rely on.",
    goodTitle: "A good fit if…",
    good: [
      "You want to leave Windows without relearning where every menu, folder, and keyboard shortcut lives.",
      "You play single-player, co-op, or Steam-compatible games and want drivers and Game Mode ready out of the box.",
      "You have a 64-bit PC, even a 2009 laptop with a Core 2 Duo and 3 GB of RAM, and want a lighter, ad-free desktop.",
      "When you get stuck, you are fine reading the docs or asking the community, in French or English.",
    ],
    elsewhereTitle: "Look elsewhere if…",
    elsewhere: [
      "You play competitive multiplayer games whose kernel anti-cheat blocks Linux (Valorant, League of Legends). Fortnite has no official Linux support: some players get it running, with no guarantee.",
      "Your daily job depends on Adobe Creative Cloud or native desktop Office apps with no workable alternative.",
      "You manage a corporate fleet that requires Active Directory policies or paid enterprise vendor SLAs.",
      "You prefer assembling a minimal system piece by piece from a bare terminal.",
    ],
    docsLink: "See everything Raye does not do (yet)",
  },
  docsUi: {
    title: "Documentation",
    sidebarLabel: "Documentation sections",
    filterPlaceholder: "Filter pages…",
    onThisPage: "On this page",
    previous: "Previous",
    next: "Next",
    editPage: "Edit this page on GitHub",
    menuButton: "Docs menu",
    closeMenu: "Close docs menu",
    needHelp: "Still stuck on something?",
    communityLink: "Ask in Raye Community",
  },
  community: {
    eyebrow: "Get involved",
    title: "Help build Raye Linux",
    body: "Ask for help in Raye Community, report bugs, inspect the source code, or apply to contribute to development, testing, translations, or design.",
    openCommunity: "Open Raye Community",
    contribute: "Join the team",
    team: "Meet the team",
    source: "Source code on GitHub",
  },
  partners: {
    title: "Partners",
    body: "Schedule, a community for technology, development and cybersecurity. And soon Raye Shade, the security edition of Raye Linux.",
    link: "See our partners",
    logoAlt: "Raye Shade logo",
  },
  stats: {
    downloads: "downloads",
    pcs: "PCs running Raye",
    note: "Downloads: full copies of the ISO served by dl.rayelinux.com since November 14, 2026. PCs: different internet addresses that checked for Raye updates since November 12, 2026. Nothing is collected from your PC: we only count the requests our servers already receive.",
  },
  discord: {
    name: "Discord",
    title: "Join the community on Discord",
    body: "Chat with the team and other users, ask for help and follow what's new as it happens.",
    join: "Join the Discord server",
    members: "members",
    online: "online",
    newTab: "(opens in a new tab)",
    videos: "Raye on video:",
  },
  start: {
    eyebrow: "Ready to try it",
    title: "Download Raye Linux",
    body: "Download the 64-bit ISO and follow the guide. Raye can also be installed next to Windows.",
    guide: "Read the installation guide",
  },
  footer: {
    tagline: "A free Linux desktop for your PC.",
    groups: [
      {
        title: "Documentation",
        links: [
          { page: "docs", label: "Overview" },
          { page: "install", label: "Installation" },
          { page: "windows", label: "Windows applications" },
          { page: "games", label: "Games" },
          { page: "hardware", label: "Compatible hardware" },
        ],
      },
      {
        title: "Raye Linux",
        links: [
          { page: "download", label: "Download" },
          { page: "desktop", label: "The desktop" },
          { page: "updates", label: "Updates" },
          { page: "security", label: "Security and privacy" },
          { page: "questions", label: "Frequently asked questions" },
        ],
      },
      {
        title: "The project",
        links: [
          { page: "about", label: "About Raye" },
          { page: "community", label: "Community" },
          { page: "partners", label: "Partners" },
          { page: "team", label: "Team" },
          { page: "reviews", label: "Reviews" },
          { page: "join", label: "Contribute" },
          { page: "donate", label: "Donate" },
          { page: "whatsNew", label: "What's new" },
          { page: "releases", label: "Release history" },
        ],
      },
    ],
    legal: [
      { page: "privacy", label: "Privacy" },
      { page: "legal", label: "Legal notice" },
      { page: "licenses", label: "Licenses" },
    ],
    distroscope: { href: "https://www.distroscope.com/en/distro/raye-linux/", label: "Raye Linux on DistroScope" },
    note: "This site shows no ads and does not use outside trackers.",
    contact: "Get in touch",
  },
};

const ru: Messages = {
  title: "Raye Linux — Рабочий стол Linux с привычным управлением Windows",
  description:
    "Бесплатная система Linux для 64-разрядных ПК с меню «Пуск», панелью задач и Проводником.",
  inEnglish: "(на английском)",
  englishLegend: "EN: страница на английском языке.",
  skip: "Перейти к содержимому",
  home: "Raye Linux, главная",
  nav: {
    label: "Основная навигация",
    download: "Скачать",
    docs: "Документация",
    donate: "Поддержать",
    whatsNew: "Что нового",
    reviews: "Отзывы",
    signIn: "Войти",
    signUp: "Создать аккаунт",
    signOut: "Выйти",
    team: "Команда",
    community: "Сообщество",
    search: "Поиск",
    searchPlaceholder: "Поиск по документации на английском…",
    searchEmpty: "Подходящих страниц документации не найдено.",
    searchHint: "Документация на английском, ищите английскими словами: install, NVIDIA, Secure Boot, updates, Windows…",
    close: "Закрыть",
    lightTheme: "Переключиться на светлую тему",
    darkTheme: "Переключиться на тёмную тему",
    github: "Исходный код на GitHub",
    menu: "Меню",
    language: "Выберите язык",
  },
  download: "Скачать Raye",
  hero: {
    title: ["Привычки из Windows", "остаются с вами в Linux"],
    body: "Бесплатный Linux с меню «Пуск», панелью задач и Проводником. В нём нет рекламы, и он не следит за вами.",
    docsCta: "Документация",
    whatsNewCta: "Что нового",
    note: "Версия 3.0.1. Её можно попробовать с USB-накопителя, не затрагивая Windows.",
    shotAlt: "Реальный снимок экрана рабочего стола Raye Linux {version} с открытым меню «Пуск» и центрированной панелью задач.",
    shotCaption: "Реальный снимок Raye Linux {version} — меню «Пуск», центрированная панель задач и встроенные приложения Raye.",
  },
  why: {
    eyebrow: "Почему Raye Linux",
    title: "Что внутри",
    items: [
      {
        title: "Рабочий стол",
        body: "Меню «Пуск», центрированная панель задач, Проводник (Win + E) и единое окно Параметров, написанные для Raye.",
        link: "Читать «Первые шаги»",
        href: "/en/docs/first-steps/",
      },
      {
        title: "Обновления",
        body: "Обновления программ и безопасности устанавливаются во время работы. Компьютер перезагружается только тогда, когда вы выбираете «Обновить и перезагрузить».",
        link: "Как работают обновления",
        href: "/en/docs/updates/",
      },
      {
        title: "Программы Windows и игры",
        body: "Raye Store для приложений, совместимые программы .exe и Steam с игровым режимом. Не все программы Windows работают.",
        link: "Документация по программам Windows и играм",
        href: "/en/docs/windows-programs/",
      },
      {
        title: "Открытый код",
        body: "Каждый пакет Raye открыт на GitHub. Никакой обязательной онлайн-учётной записи при установке, никакой рекламы в меню «Пуск» и никакой личной телеметрии.",
        link: "Безопасность и конфиденциальность",
        href: "/en/docs/security/",
      },
    ],
  },
  fit: {
    eyebrow: "Честная проверка",
    title: "Подойдёт ли вам Raye Linux?",
    intro: "Перед тем как очищать диск, проверьте, действительно ли Raye подходит для нужных вам программ и игр.",
    goodTitle: "Отличный выбор, если…",
    good: [
      "Вы хотите уйти с Windows, не переучиваясь заново, где находятся все меню, папки и сочетания клавиш.",
      "Вы играете в одиночные, кооперативные или совместимые со Steam игры и хотите, чтобы драйверы и игровой режим работали сразу после установки.",
      "У вас 64-разрядный ПК, пусть даже ноутбук 2009 года с Core 2 Duo и 3 ГБ ОЗУ, и вы хотите более лёгкий рабочий стол без рекламы.",
      "Если что-то не получается, вам нетрудно почитать документацию или спросить сообщество на французском или английском.",
    ],
    elsewhereTitle: "Поищите другой вариант, если…",
    elsewhere: [
      "Вы играете в соревновательные сетевые игры, чей античит на уровне ядра блокирует Linux (Valorant, League of Legends). Fortnite официально не поддерживается в Linux: некоторым игрокам удаётся его запустить, но без гарантий.",
      "Ваша ежедневная работа зависит от Adobe Creative Cloud или нативных настольных программ Office без подходящей замены.",
      "Вы управляете корпоративным парком ПК, которому требуются политики Active Directory или платная корпоративная поддержка.",
      "Вы предпочитаете собирать минимальную систему по кусочкам из голой консоли.",
    ],
    docsLink: "Посмотреть всё, чего Raye (пока) не умеет",
  },
  docsUi: {
    title: "Документация",
    sidebarLabel: "Разделы документации",
    filterPlaceholder: "Фильтр страниц…",
    onThisPage: "На этой странице",
    previous: "Назад",
    next: "Далее",
    editPage: "Редактировать эту страницу на GitHub",
    menuButton: "Меню документации",
    closeMenu: "Закрыть меню документации",
    needHelp: "Остались вопросы?",
    communityLink: "Спросить в Raye Community",
  },
  community: {
    eyebrow: "Присоединяйтесь",
    title: "Помогите развивать Raye Linux",
    body: "Задавайте вопросы в Raye Community, сообщайте об ошибках, изучайте исходный код или помогайте с разработкой, тестированием, переводами и дизайном.",
    openCommunity: "Открыть Raye Community",
    contribute: "Присоединиться к команде",
    team: "Познакомиться с командой",
    source: "Исходный код на GitHub",
  },
  partners: {
    title: "Партнёры",
    body: "Schedule, сообщество о технологиях, разработке и кибербезопасности. А вскоре и Raye Shade, редакция Raye Linux для безопасности.",
    link: "Наши партнёры",
    logoAlt: "Логотип Raye Shade",
  },
  stats: {
    downloads: "загрузок",
    pcs: "ПК с Raye",
    note: "Загрузки: полные копии ISO-образа, отданные dl.rayelinux.com с 14 ноября 2026 года. ПК: разные интернет-адреса, проверявшие обновления Raye с 12 ноября 2026 года. С вашего ПК ничего не собирается: мы считаем только запросы, которые наши серверы и так получают.",
  },
  discord: {
    name: "Discord",
    title: "Присоединяйтесь к сообществу в Discord",
    body: "Общайтесь с командой и другими пользователями, просите помощи и следите за новостями по мере их появления.",
    join: "Зайти на сервер Discord",
    members: "участников",
    online: "в сети",
    newTab: "(откроется в новой вкладке)",
    videos: "Raye на видео:",
  },
  start: {
    eyebrow: "Готовы попробовать",
    title: "Скачать Raye Linux",
    body: "Скачайте 64-разрядный ISO-образ и следуйте руководству. Raye можно установить и рядом с Windows.",
    guide: "Читать руководство по установке",
  },
  footer: {
    tagline: "Бесплатный рабочий стол Linux для вашего ПК.",
    groups: [
      {
        title: "Документация",
        links: [
          { page: "docs", label: "Обзор" },
          { page: "install", label: "Установка" },
          { page: "windows", label: "Программы Windows" },
          { page: "games", label: "Игры" },
          { page: "hardware", label: "Совместимое оборудование" },
        ],
      },
      {
        title: "Raye Linux",
        links: [
          { page: "download", label: "Скачать" },
          { page: "desktop", label: "Рабочий стол" },
          { page: "updates", label: "Обновления" },
          { page: "security", label: "Безопасность и приватность" },
          { page: "questions", label: "Частые вопросы" },
        ],
      },
      {
        title: "Проект",
        links: [
          { page: "about", label: "О Raye" },
          { page: "community", label: "Сообщество" },
          { page: "partners", label: "Партнёры" },
          { page: "team", label: "Команда" },
          { page: "reviews", label: "Отзывы" },
          { page: "join", label: "Участвовать" },
          { page: "donate", label: "Поддержать" },
          { page: "whatsNew", label: "Что нового" },
          { page: "releases", label: "История версий" },
        ],
      },
    ],
    legal: [
      { page: "privacy", label: "Конфиденциальность" },
      { page: "legal", label: "Правовая информация" },
      { page: "licenses", label: "Лицензии" },
    ],
    distroscope: { href: "https://www.distroscope.com/en/distro/raye-linux/", label: "Raye Linux на DistroScope" },
    note: "На этом сайте нет рекламы и сторонних трекеров.",
    contact: "Связаться с нами",
  },
};

const uk: Messages = {
  title: "Raye Linux — Стільниця Linux зі звичним керуванням Windows",
  description:
    "Безкоштовна система Linux для 64-розрядних ПК із меню «Пуск», панеллю завдань і Файловим провідником.",
  inEnglish: "(англійською)",
  englishLegend: "EN: сторінка англійською мовою.",
  skip: "Перейти до вмісту",
  home: "Raye Linux, головна",
  nav: {
    label: "Основна навігація",
    download: "Завантажити",
    docs: "Документація",
    donate: "Підтримати",
    whatsNew: "Що нового",
    reviews: "Відгуки",
    signIn: "Увійти",
    signUp: "Створити акаунт",
    signOut: "Вийти",
    team: "Команда",
    community: "Спільнота",
    search: "Пошук",
    searchPlaceholder: "Пошук в англомовній документації…",
    searchEmpty: "Відповідних сторінок документації не знайдено.",
    searchHint: "Документація англійською, шукайте англійськими словами: install, NVIDIA, Secure Boot, updates, Windows…",
    close: "Закрити",
    lightTheme: "Перемкнути на світлу тему",
    darkTheme: "Перемкнути на темну тему",
    github: "Вихідний код на GitHub",
    menu: "Меню",
    language: "Оберіть мову",
  },
  download: "Завантажити Raye",
  hero: {
    title: ["Ваші звички з Windows", "залишаються з вами в Linux"],
    body: "Безкоштовний Linux із меню «Пуск», панеллю завдань і Файловим провідником. У ньому немає реклами, і він не стежить за вами.",
    docsCta: "Документація",
    whatsNewCta: "Що нового",
    note: "Версія 3.0.1. Її можна спробувати з USB-накопичувача, не зачіпаючи Windows.",
    shotAlt: "Справжній знімок екрана стільниці Raye Linux {version} із відкритим меню «Пуск» і центрованою панеллю завдань.",
    shotCaption: "Справжній знімок Raye Linux {version} — меню «Пуск», центрована панель завдань і вбудовані програми Raye.",
  },
  why: {
    eyebrow: "Чому Raye Linux",
    title: "Що всередині",
    items: [
      {
        title: "Стільниця",
        body: "Меню «Пуск», центрована панель завдань, Файловий провідник (Win + E) та єдине вікно Параметрів, написані для Raye.",
        link: "Читати «Перші кроки»",
        href: "/en/docs/first-steps/",
      },
      {
        title: "Оновлення",
        body: "Оновлення програм і безпеки встановлюються під час роботи. Комп'ютер перезавантажується лише тоді, коли ви обираєте «Оновити й перезавантажити».",
        link: "Як працюють оновлення",
        href: "/en/docs/updates/",
      },
      {
        title: "Програми Windows та ігри",
        body: "Raye Store для застосунків, сумісні програми .exe та Steam з ігровим режимом. Не всі програми Windows працюють.",
        link: "Документація про програми Windows та ігри",
        href: "/en/docs/windows-programs/",
      },
      {
        title: "Відкритий код",
        body: "Кожен пакунок Raye відкритий на GitHub. Жодного обов'язкового онлайн-облікового запису під час налаштування, жодної реклами в меню «Пуск» і жодної особистої телеметрії.",
        link: "Безпека та конфіденційність",
        href: "/en/docs/security/",
      },
    ],
  },
  fit: {
    eyebrow: "Чесна перевірка",
    title: "Чи підійде вам Raye Linux?",
    intro: "Перед тим як очищати диск, перевірте, чи справді Raye підходить для потрібних вам програм та ігор.",
    goodTitle: "Добрий вибір, якщо…",
    good: [
      "Ви хочете піти з Windows, не перенавчаючись заново, де розташовані всі меню, теки та клавіатурні скорочення.",
      "Ви граєте в одиночні, кооперативні або сумісні зі Steam ігри й хочете, щоб драйвери та ігровий режим працювали одразу після встановлення.",
      "У вас 64-розрядний ПК, хай навіть ноутбук 2009 року з Core 2 Duo та 3 ГБ ОЗП, і ви хочете легшу стільницю без реклами.",
      "Якщо щось не виходить, вам неважко почитати документацію або запитати спільноту французькою чи англійською.",
    ],
    elsewhereTitle: "Пошукайте інший варіант, якщо…",
    elsewhere: [
      "Ви граєте в змагальні мережеві ігри, чий античит на рівні ядра блокує Linux (Valorant, League of Legends). Fortnite офіційно не підтримується в Linux: деяким гравцям вдається його запустити, але без гарантій.",
      "Ваша щоденна робота залежить від Adobe Creative Cloud або нативних настільних програм Office без прийнятної заміни.",
      "Ви керуєте корпоративним парком ПК, якому потрібні політики Active Directory або платна корпоративна підтримка.",
      "Ви надаєте перевагу збиранню мінімальної системи по частинах із голої консолі.",
    ],
    docsLink: "Переглянути все, чого Raye (поки) не вміє",
  },
  docsUi: {
    title: "Документація",
    sidebarLabel: "Розділи документації",
    filterPlaceholder: "Фільтр сторінок…",
    onThisPage: "На цій сторінці",
    previous: "Назад",
    next: "Далі",
    editPage: "Редагувати цю сторінку на GitHub",
    menuButton: "Меню документації",
    closeMenu: "Закрити меню документації",
    needHelp: "Залишилися питання?",
    communityLink: "Запитати в Raye Community",
  },
  community: {
    eyebrow: "Долучайтеся",
    title: "Допоможіть розвивати Raye Linux",
    body: "Ставте запитання в Raye Community, повідомляйте про помилки, вивчайте вихідний код або допомагайте з розробкою, тестуванням, перекладами та дизайном.",
    openCommunity: "Відкрити Raye Community",
    contribute: "Приєднатися до команди",
    team: "Познайомитися з командою",
    source: "Вихідний код на GitHub",
  },
  partners: {
    title: "Партнери",
    body: "Schedule, спільнота про технології, розробку та кібербезпеку. А незабаром і Raye Shade, редакція Raye Linux для безпеки.",
    link: "Наші партнери",
    logoAlt: "Логотип Raye Shade",
  },
  stats: {
    downloads: "завантажень",
    pcs: "ПК з Raye",
    note: "Завантаження: повні копії ISO-образу, віддані dl.rayelinux.com з 14 листопада 2026 року. ПК: різні інтернет-адреси, що перевіряли оновлення Raye з 12 листопада 2026 року. З вашого ПК нічого не збирається: ми рахуємо лише запити, які наші сервери й так отримують.",
  },
  discord: {
    name: "Discord",
    title: "Приєднуйтесь до спільноти в Discord",
    body: "Спілкуйтеся з командою та іншими користувачами, просіть допомоги й стежте за новинами, щойно вони з'являються.",
    join: "Зайти на сервер Discord",
    members: "учасників",
    online: "у мережі",
    newTab: "(відкриється в новій вкладці)",
    videos: "Raye на відео:",
  },
  start: {
    eyebrow: "Готові спробувати",
    title: "Завантажити Raye Linux",
    body: "Завантажте 64-розрядний ISO-образ і дотримуйтесь посібника. Raye можна встановити й поруч із Windows.",
    guide: "Читати посібник зі встановлення",
  },
  footer: {
    tagline: "Безкоштовна стільниця Linux для вашого ПК.",
    groups: [
      {
        title: "Документація",
        links: [
          { page: "docs", label: "Огляд" },
          { page: "install", label: "Встановлення" },
          { page: "windows", label: "Програми Windows" },
          { page: "games", label: "Ігри" },
          { page: "hardware", label: "Сумісне обладнання" },
        ],
      },
      {
        title: "Raye Linux",
        links: [
          { page: "download", label: "Завантажити" },
          { page: "desktop", label: "Стільниця" },
          { page: "updates", label: "Оновлення" },
          { page: "security", label: "Безпека та приватність" },
          { page: "questions", label: "Часті запитання" },
        ],
      },
      {
        title: "Проєкт",
        links: [
          { page: "about", label: "Про Raye" },
          { page: "community", label: "Спільнота" },
          { page: "partners", label: "Партнери" },
          { page: "team", label: "Команда" },
          { page: "reviews", label: "Відгуки" },
          { page: "join", label: "Долучитися" },
          { page: "donate", label: "Підтримати" },
          { page: "whatsNew", label: "Що нового" },
          { page: "releases", label: "Історія версій" },
        ],
      },
    ],
    legal: [
      { page: "privacy", label: "Конфіденційність" },
      { page: "legal", label: "Правова інформація" },
      { page: "licenses", label: "Ліцензії" },
    ],
    distroscope: { href: "https://www.distroscope.com/en/distro/raye-linux/", label: "Raye Linux на DistroScope" },
    note: "На цьому сайті немає реклами та сторонніх трекерів.",
    contact: "Зв'язатися з нами",
  },
};

export const messages = { fr, en, ru, uk } satisfies Record<Locale, Messages>;
