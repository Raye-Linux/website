"""The V1 pages added for the launch: what is in V1, what comes next, games,
the two desktops and older PCs. Same block format as site_v1_text.py, which
imports this module at its end (so everything it needs is already defined).

What is said here comes from the V1 section of the roadmap
(/root/raye-final/roadmap/roadmap.json) and from the lots' reports; a thing
that was not seen working is said to be so in a "what is still missing" box."""

import site_v1_text as V
from site_v1_text import H, L, P, limits

# the screenshots these pages show (placeholders until taken on the 1.0 image)
V.SHOTS.update({
    "try-raye": L("La session d'essai de Raye, lancée depuis la clé USB : le bureau avec l'icône "
                  "Installer Raye Linux posée dessus.",
                  "Raye's trial session, started from the USB stick: the desktop with the Install "
                  "Raye Linux icon on it."),
    "enroll-key": L("L'écran bleu du démarrage où l'on inscrit la clé de Raye : la liste « Enroll "
                    "MOK » et le champ du code à six chiffres.",
                    "The blue startup screen where Raye's key is enrolled: the “Enroll MOK” list "
                    "and the six-digit code field."),
    "desktop-choice": L("Paramètres, page Environnement de bureau : les deux cartes, le bureau de "
                        "Raye et Hyprland, avec celle qui est utilisée.",
                        "Settings, Desktop environment page: the two cards, Raye's desktop and "
                        "Hyprland, with the one in use marked."),
    "hypr-session": L("La session Hyprland de Raye : des fenêtres rangées côte à côte, et la barre "
                      "de Raye en haut avec l'horloge.",
                      "Raye's Hyprland session: windows tiled side by side, and Raye's bar at the "
                      "top with the clock."),
    "steam-store": L("La page de Steam dans le Raye Store, avec la rangée du format du paquet "
                     "et le bouton Installer.",
                     "Steam's page in the Raye Store, with the package format row and the "
                     "Install button."),
})

# ---------------------------------------------------------------- release notes

WHATSNEW = {
    "eyebrow": L("19 décembre 2026", "December 19, 2026"),
    "h1": L("Les nouveautés de Raye {v}", "What's new in Raye {v}"),
    "description": L("Raye Linux {v} apporte le code PIN, les tuiles de Démarrer et les résolutions personnalisées.",
                     "Raye Linux {v} adds PIN sign-in, Start tiles and custom resolutions."),
    "lede": L("Vous avez déjà Raye ? Ouvrez Paramètres → Raye Update → Rechercher des mises à jour. Si Raye vous demande de redémarrer, faites-le depuis Raye Update. Vous pouvez garder votre installation.",
              "Already using Raye? Open Settings → Raye Update → Check for updates. If Raye asks you to restart, use the button in Raye Update. You can keep your current installation."),
    "next": "releases",
    "blocks": [
        H("signin", "Connexion et récupération", "Sign-in and recovery"),
        P("Dans l’installateur, choisissez la connexion par code PIN ou par mot de passe et configurez vos questions de sécurité. Vous pourrez modifier vos choix dans Paramètres → Comptes → Options de connexion.",
          "In Raye Setup, choose a PIN or a password for sign-in and set up your security questions. To change your choices later, open Settings → Accounts → Sign-in options."),
        P("Votre code PIN ouvre la session et déverrouille l’écran. Votre mot de passe fonctionne toujours et reste nécessaire pour sudo. En cas d’oubli, utilisez le lien sous le champ de connexion ou de déverrouillage. Répondez aux questions que vous avez configurées pour choisir un nouveau code ou mot de passe.",
          "Use your PIN to sign in or unlock the screen. Your password still works, and sudo still requires it. If you forget your PIN or password, follow the link on the sign-in or lock screen. Answer the questions you set up to choose a new PIN or password."),
        H("desktop", "Le bureau et les raccourcis", "Desktop and shortcuts"),
        P("Dans Paramètres → Personnalisation, choisissez Windows 10 pour retrouver la barre des tâches à gauche, les tuiles de Démarrer et le centre de notifications. Choisissez Windows 11 pour revenir aux icônes centrées.",
          "In Settings → Personalization, choose Windows 10 for a left-aligned taskbar, Start tiles and Action Center. Choose Windows 11 to center the icons again."),
        P("Dans Démarrer, faites un clic droit sur une appli et choisissez « Ajouter au bureau », ou faites-la glisser sur le bureau. Vous pouvez aussi créer automatiquement des raccourcis pour les nouvelles applis.",
          "In Start, right-click an app and choose Add to desktop, or drag it onto the desktop. You can also have Raye create shortcuts for newly installed apps."),
        P("Raye Community est installé et épinglé à la barre des tâches. Ouvrez-le et connectez-vous avec votre compte Raye pour discuter avec les autres utilisateurs.",
          "Raye Community comes installed and pinned to the taskbar. Open it and sign in with your Raye account to chat with other users."),
        P("Chaque jeu Steam a son icône dans la barre des tâches. Vous pouvez aussi choisir KDE Plasma (standard). Chaque bureau lance ses propres composants et le retour à Raye ne rouvre plus l’accueil.",
          "Each Steam game gets its own taskbar icon. You can also choose KDE Plasma (standard). Each desktop starts its own components, and switching back to Raye no longer opens the welcome screen."),
        H("display", "Affichage et jeux", "Display and games"),
        P("Dans Paramètres → Système → Affichage, sélectionnez votre écran, puis Résolution personnalisée. Indiquez la largeur, la hauteur et la fréquence de rafraîchissement. Cette option fonctionne aussi sous Hyprland.",
          "In Settings → System → Display, select your monitor and choose Custom resolution. Enter the width, height and refresh rate. This also works on Hyprland."),
        P("Pour jouer à une résolution plus basse en plein écran, ouvrez Paramètres → Jeux → Résolution étirée. Choisissez la résolution du jeu et un rendu lisse, net ou FSR. Dans Steam, ouvrez les propriétés du jeu et collez la commande affichée dans les options de lancement.",
          "To fill the screen while playing at a lower resolution, open Settings → Gaming → Stretched resolution. Choose the game resolution and smooth, sharp or FSR scaling. In Steam, open the game’s properties and paste the command shown into Launch Options."),
        P("Dans FL Studio, Raye ASIO s’ouvre à 44,1 kHz et les fenêtres agrandies restent à leur place.",
          "In FL Studio, Raye ASIO opens at 44.1 kHz and maximized windows stay in place."),
        H("speed", "Réactivité, son et mises à jour", "Performance, audio and updates"),
        P("Les tâches de fond attendent que le processeur soit disponible. Les à-coups sont moins fréquents et Raye garde les applis ouvertes tant qu’il reste de la mémoire d’échange. Sur secteur, le processeur conserve son réglage de performance.",
          "Background tasks run at idle priority. There are fewer stutters, and Raye keeps apps open while swap space is available. On AC power the processor keeps its performance setting."),
        P("Le casque ne craque plus quand le son reprend. Raye choisit des miroirs plus rapides pour les mises à jour et explique mieux les erreurs de mise à jour. La recherche de l’Explorateur garde votre saisie. Les nouveaux textes sont disponibles en ukrainien et en russe.",
          "Headsets no longer pop when audio resumes. Raye picks faster update mirrors and explains update errors more clearly. File Explorer keeps what you type during a search. New text is available in Ukrainian and Russian."),
        H("v3", "En option sur les processeurs x86-64-v3", "Optional packages for x86-64-v3 processors"),
        P("Les paquets amd64v3 sont désactivés par défaut. Sur un PC qui utilise le noyau Raye, cette option ajoute aussi le noyau Raye v3. Au redémarrage, il démarre en priorité. Le noyau générique reste dans le menu de démarrage.",
          "The amd64v3 packages are off by default. On a PC running the Raye kernel, enabling them also installs the Raye v3 kernel. It starts first on the next boot. The generic kernel stays in the boot menu."),
        P("<strong>Attention ! Après le changement, ce disque exige un processeur x86-64-v3. Il ne démarrera plus sur un PC ou une machine virtuelle incompatible. Désactiver l’option arrête les nouvelles installations amd64v3, mais laisse les paquets déjà installés en place. En cas de doute, laissez l’option désactivée.</strong>",
          "<strong>Warning! After the switch, this disk requires an x86-64-v3 processor. It will no longer boot on a PC or virtual machine without that support. Disabling the option stops new amd64v3 installations and leaves existing packages in place. If in doubt, leave it off.</strong>"),
        P("La prochaine mise à jour téléchargera environ 750 Mo et réinstallera près de 1 500 paquets. Pour vérifier la compatibilité, lancez <code>/usr/libexec/raye-apt-v3 status</code>. Si votre processeur est compatible et que vous acceptez ces contraintes, lancez <code>sudo /usr/libexec/raye-apt-v3 enable --yes</code>.",
          "The next update downloads about 750 MB and reinstalls around 1,500 packages. Check compatibility with <code>/usr/libexec/raye-apt-v3 status</code>. If your processor supports it and you accept these limits, run <code>sudo /usr/libexec/raye-apt-v3 enable --yes</code>."),
        H("known", "Problèmes connus", "Known issues"),
        P("Dans FL Studio, Raye ASIO reste à 44,1 kHz même si vous choisissez 48 kHz.",
          "In FL Studio, Raye ASIO stays at 44.1 kHz even if you select 48 kHz."),
        limits(L("TikTok LIVE Studio reste à tester sur une carte graphique physique. Pour diffuser dès maintenant, utilisez OBS Studio.",
          "TikTok LIVE Studio still needs testing on a physical graphics card. Use OBS Studio to stream for now.")),
        P("Si votre PC ne pouvait pas afficher l’ukrainien, ouvrez une fois Paramètres → Heure et langue → Langue après la mise à jour.",
          "If your PC previously failed to display Ukrainian, open Settings → Time & language → Language once after updating."),
        P("Sous Secure Boot, si vous manquez l’écran bleu d’inscription de la clé, utilisez le nouveau code affiché au démarrage suivant. Le code de l’installateur a expiré.",
          "With Secure Boot, if you miss the blue key enrollment screen, use the new code shown at the next startup. The code from Setup has expired."),
        P("Dans une machine virtuelle avec VirtIO GPU, l’écran peut rester noir après la mise en veille. Enregistrez votre travail et arrêtez la machine au lieu de la mettre en veille.",
          "In a virtual machine with VirtIO GPU, the screen can stay black after sleep. Save your work and shut the machine down before you leave it."),
        P("Pour un nouveau PC, <a href=\"{p:download}\">téléchargez Raye Linux {v}</a>.",
          "For a new PC, <a href=\"{p:download}\">download Raye Linux {v}</a>."),
    ],
}

# ---------------------------------------------------------------- what comes next

SOON = {
    "eyebrow": L("Le projet", "The project"),
    "h1": L("Ce qui vient après la V1", "What comes after V1"),
    "description": L("La version 1.1 de Raye Linux et la suite : ce qui est prévu, dans quel ordre, "
                     "et ce que je ne promets pas encore.",
                     "Version 1.1 of Raye Linux and what follows: what is planned, in what order, and "
                     "what I'm not promising yet."),
    "lede": L("Une version tous les quinze jours environ. Les dates sont des cibles, pas des "
              "promesses : quand quelque chose prend plus de temps que prévu, ça passe à la "
              "version suivante. La liste complète et à jour est sur la page "
              "<a href=\"{p:roadmap}\">Feuille de route</a>.",
              "About one version every two weeks. The dates are targets, not promises: when "
              "something takes longer than planned, it moves to the next version. The full, "
              "up-to-date list is on the <a href=\"{p:roadmap}\">Roadmap</a> page."),
    "next": "roadmap",
    "blocks": [
        H("v11", "La 1.1, début décembre", "1.1, early December"),
        ("list", [
            L("Raye Community complète : images et vidéos, messages privés, outils pour "
              "l'équipe, puis elle remplace le serveur Discord.",
              "Raye Community complete: images and videos, private messages, tools for the team, "
              "then it replaces the Discord server."),
            L("Raye dans toutes les langues.",
              "Raye in every language."),
            L("Raye Insider, dans les Paramètres : la bêta publique (inscription sur le site) et "
              "les canaux Bêta et Dev, sur candidature, liés à votre compte Raye. Vous pouvez "
              "en sortir à tout moment.",
              "Raye Insider, in Settings: the public beta (sign up on the website) and the Beta "
              "and Dev channels, by application, tied to your Raye account. You can leave "
              "anytime."),
            L("Plus de 40 programmes Windows populaires dans le Store, essayés un par un, avec "
              "un badge « Optimisé pour Raye ».",
              "More than 40 popular Windows programs in the Store, each one tried, with an "
              "“Optimized for Raye” badge."),
            L("Des options pour développeurs et une page web distante.",
              "Developer options and a remote web page."),
            L("Les comptes : badges, communauté et panneau d'administration.",
              "Accounts: badges, community and an admin panel."),
            L("Une seconde édition de Raye, tenue au même niveau que celle-ci.",
              "A second edition of Raye, kept in step with this one."),
        ]),
        H("later", "Plus tard", "Later"),
        ("list", [
            L("Le bureau Budgie comme autre choix.",
              "The Budgie desktop as another choice."),
            L("D'autres bureaux au choix, GNOME et niri, avec l'allure de Windows.",
              "More desktops to choose from, GNOME and niri, with a Windows look."),
        ]),
        limits(L("Rien de cette page n'est fait : tout est prévu, certaines lignes sont "
                 "commencées. Je les retire ou je les déplace plutôt que de les laisser "
                 "traîner sans le dire.",
                 "None of this page is done: all of it is planned, some lines are started. I "
                 "remove or move them rather than leave them sitting without saying so.")),
    ],
}

# ---------------------------------------------------------------- games

GAMES = {
    "eyebrow": L("Découvrir", "Look around"),
    "h1": L("Les jeux : Steam, Proton et les anti-triche",
            "Games: Steam, Proton and anti-cheat"),
    "description": L("Jouer sur Raye Linux : Steam, la couche Windows pour les jeux, Easy "
                     "Anti-Cheat v2 et les jeux qui ne marchent pas, dits franchement.",
                     "Playing on Raye Linux: Steam, the Windows layer for games, Easy Anti-Cheat "
                     "v2 and the games that don't run, said plainly."),
    "lede": L("Beaucoup de jeux Windows marchent sur Raye, certains non, et la raison est "
              "souvent un programme anti-triche. Cette page dit ce que je sais, et ce que je "
              "n'ai pas encore pu essayer : je n'ai mesuré aucun jeu sur un vrai PC.",
              "Many Windows games run on Raye, some don't, and the reason is often an "
              "anti-cheat program. This page says what I know, and what I haven't been able to "
              "try yet: I haven't measured a single game on a real PC."),
    "next": "install",
    "blocks": [
        H("steam", "Steam", "Steam"),
        P("Steam est dans le Raye Store. Raye l'installe comme un paquet de Raye (APT) plutôt "
          "qu'en Flatpak ; si vous l'aviez déjà en Flatpak, Raye le déplace une fois, avec vos "
          "jeux et vos réglages, et vous prévient à la connexion. Steam voit vos autres disques : "
          "ce qui est monté sous <code>/media</code>, <code>/run/media</code> et "
          "<code>/mnt</code> est proposé quand vous ajoutez un dossier de bibliothèque.",
          "Steam is in the Raye Store. Raye installs it as a Raye package (APT) rather than "
          "Flatpak; if you already had it as Flatpak, Raye moves it once, with your games and "
          "settings, and tells you at sign-in. Steam sees your other drives: whatever is "
          "mounted under <code>/media</code>, <code>/run/media</code> and <code>/mnt</code> is "
          "offered when you add a library folder."),
        ("shot", "steam-store"),
        P("Le mode jeu s'allume tout seul pendant une partie. Heroic, pour les boutiques "
          "d'autres éditeurs, est aussi dans le Store.",
          "Game Mode turns on by itself while you play. Heroic, for other publishers' stores, "
          "is also in the Store."),
        limits(L("Sur une carte NVIDIA, Steam qui s'ouvre puis n'affiche rien a été signalé. J'ai "
                 "corrigé ce que j'ai trouvé, sans pouvoir l'essayer sans carte NVIDIA : si ça "
                 "vous arrive, dites-le moi.",
                 "On an NVIDIA card, Steam that opens and then shows nothing was reported. I "
                 "fixed what I found, without being able to try it without an NVIDIA card: if "
                 "it happens to you, tell me.")),
        H("stretch", "Résolution étirée", "Stretched resolution"),
        P("Pour jouer à une résolution plus basse en plein écran, ouvrez Paramètres → Jeux → Résolution étirée. Choisissez la résolution du jeu et un rendu lisse, net ou FSR. Dans Steam, ouvrez les propriétés du jeu et collez la commande affichée dans les options de lancement.",
          "To fill the screen while playing at a lower resolution, open Settings → Gaming → Stretched resolution. Choose the game resolution and smooth, sharp or FSR scaling. In Steam, open the game’s properties and paste the command shown into Launch Options."),
        H("proton", "Proton, la couche Windows des jeux", "Proton, the Windows layer for games"),
        P("Steam lance les jeux Windows avec Proton, sa couche de compatibilité : c'est elle "
          "qui fait tourner la plupart d'entre eux. Raye prévoit sa propre couche, Raye Proton, "
          "que vous choisirez pour un jeu dans Steam. Elle est prévue pour la 1.1, pas pour la "
          "V1.",
          "Steam launches Windows games with Proton, its compatibility layer: that's what runs "
          "most of them. Raye is planning its own layer, Raye Proton, which you'll pick for a "
          "game in Steam. It's planned for 1.1, not for V1."),
        H("anticheat", "Les anti-triche", "Anti-cheat"),
        P("Un anti-triche est un programme qui surveille le jeu et, parfois, le système. Ce qu'il "
          "faut savoir sur Raye tient en trois lignes :",
          "An anti-cheat is a program that watches the game and, sometimes, the system. What "
          "you need to know about Raye fits in three lines:"),
        ("list", [
            L("<strong>Ceux qui vivent dans le noyau de Windows</strong>, comme Vanguard de "
              "Valorant : ils ne marchent pas sur Raye, et je ne vois pas comment cela "
              "changerait.",
              "<strong>The ones that live in the Windows kernel</strong>, such as Valorant's "
              "Vanguard: they don't run on Raye, and I don't see how that would change."),
            L("<strong>Easy Anti-Cheat v2</strong> : il existe pour Linux, mais il vérifie le "
              "noyau et l'état de Secure Boot, et son éditeur, Epic, tient une liste des clés "
              "qu'il accepte. Voir plus bas.",
              "<strong>Easy Anti-Cheat v2</strong>: it exists for Linux, but it checks the "
              "kernel and the state of Secure Boot, and its publisher, Epic, keeps a list of the "
              "keys it accepts. See below."),
            L("<strong>Tous les autres</strong> : cela dépend du jeu et de son studio. "
              "ProtonDB dit, jeu par jeu, ce que les joueurs ont constaté.",
              "<strong>All the others</strong>: it depends on the game and its studio. "
              "ProtonDB says, game by game, what players have found."),
        ]),
        H("eac", "Easy Anti-Cheat v2 et le noyau de Raye", "Easy Anti-Cheat v2 and Raye's kernel"),
        P("Le noyau de Raye est signé avec une clé de Raye, que vous inscrivez une fois dans "
          "votre PC. Avec Secure Boot actif, Raye met en route ce qu'Easy Anti-Cheat v2 "
          "contrôle : le verrouillage du noyau, <code>kexec</code> coupé et l'IOMMU sans "
          "passthrough. Je les ai vérifiés dans la machine de test, avec Secure Boot et une puce "
          "TPM virtuelle, pas encore sur un vrai portable.",
          "Raye's kernel is signed with a Raye key, which you enroll once in your PC. With "
          "Secure Boot on, Raye turns on what Easy Anti-Cheat v2 checks: kernel lockdown, "
          "<code>kexec</code> off and the IOMMU without passthrough. I checked those settings "
          "in the test machine, with Secure Boot and a virtual TPM chip, not yet on a real "
          "laptop."),
        P("Reste la liste d'Epic. J'ai demandé qu'on y ajoute les clés de Raye ; la réponse "
          "n'est pas arrivée. Tant qu'Epic ne les connaît pas, Easy Anti-Cheat v2 refuse le "
          "noyau de Raye. Le jour où elles y sont, ce sera écrit ici, pas avant.",
          "What's left is Epic's list. I asked for Raye's keys to be added; the answer hasn't "
          "come. As long as Epic doesn't know them, Easy Anti-Cheat v2 refuses Raye's kernel. "
          "The day they're on it, it will be written here, not before."),
        limits(L("Même avec la clé acceptée, un jeu n'est jouable que si son studio a activé "
                 "Easy Anti-Cheat pour Linux. Fortnite est le but que je me suis donné ; je ne "
                 "peux pas vous le promettre.",
                 "Even with the key accepted, a game is only playable if its studio turned on "
                 "Easy Anti-Cheat for Linux. Fortnite is the goal I set myself; I can't promise "
                 "it to you."),
               L("Les PC qui ont déjà inscrit l'ancienne clé de Raye doivent la retirer : "
                 "Easy Anti-Cheat veut que toutes les clés inscrites soient connues.",
                 "PCs that already enrolled Raye's old key have to remove it: Easy Anti-Cheat "
                 "wants every enrolled key to be known.")),
        H("graphics", "Les cartes graphiques", "Graphics cards"),
        P("Raye sait revenir à un affichage plus simple quand le bureau ne démarre pas deux fois "
          "de suite, et choisir « Safe graphics » sur la clé aide quand l'écran reste noir. Deux "
          "problèmes signalés par des joueurs sont corrigés dans la V1 : les anciennes cartes "
          "AMD (RX 400 et 500) qui restaient en basse résolution, et le clignotement noir de "
          "cartes NVIDIA sur un écran à 144 Hz. Je n'ai ni l'une ni l'autre de ces cartes : "
          "dites-moi si ça marche chez vous.",
          "Raye can fall back to a simpler display when the desktop doesn't start twice in a row, "
          "and picking “Safe graphics” on the stick helps when the screen stays black. Two "
          "problems reported by players are fixed in V1: older AMD cards (RX 400 and 500) that "
          "stayed in low resolution, and the black flicker of NVIDIA cards on a 144 Hz screen. I "
          "have neither of those cards: tell me if it works for you."),
        limits(L("Des images par seconde faibles dans Counter-Strike 2 ont été signalées sur une "
                 "GTX 1650 ; je ne l'ai pas mesuré.",
                 "Low frames per second in Counter-Strike 2 were reported on a GTX 1650; I "
                 "haven't measured it.")),
    ],
}

# ---------------------------------------------------------------- the two desktops

DESKTOPS = {
    "eyebrow": L("Découvrir", "Look around"),
    "h1": L("Raye, KDE Plasma (standard) ou Hyprland", "Raye, KDE Plasma (standard) or Hyprland"),
    "description": L("Comment changer de bureau dans Raye Linux depuis les Paramètres ou à la connexion.", "How to switch desktops in Raye Linux from Settings or at sign-in."),
    "lede": L("Raye est le bureau par défaut. Vous pouvez aussi installer KDE Plasma (standard) ou Hyprland sans réinstaller le système.",
              "Raye is the default desktop. You can also install KDE Plasma (standard) or Hyprland without reinstalling the system."),
    "next": "install",
    "blocks": [
        P("Dans Paramètres → Personnalisation, choisissez Windows 10 pour retrouver la barre des tâches à gauche, les tuiles de Démarrer et le centre de notifications. Choisissez Windows 11 pour revenir aux icônes centrées.",
          "In Settings → Personalization, choose Windows 10 for a left-aligned taskbar, Start tiles and Action Center. Choose Windows 11 to center the icons again."),
        H("choose", "Choisir", "Choosing"),
        P("Le bureau de Raye reprend la disposition de Windows 11 : barre centrée, Démarrer, "
          "fenêtres qu'on glisse et qu'on accroche. C'est celui qu'on a après l'installation.",
          "Raye's desktop keeps the Windows 11 layout: centered taskbar, Start, windows you "
          "drag and snap. It's the one you get after installing."),
        P("Hyprland est un bureau où les fenêtres se rangent côte à côte sans qu'on les "
          "place, et où l'on fait presque tout au clavier. Il est pour qui le connaît déjà, ou "
          "veut l'apprendre. Raye lui met sa barre, son thème et ses applis, et l'installation "
          "propose Hyprland si vous le voulez.",
          "Hyprland is a desktop where windows line up side by side without you placing them, "
          "and where you do almost everything with the keyboard. It's for people who already "
          "know it, or want to learn it. Raye gives it its bar, its theme and its apps, and the "
          "installer offers Hyprland if you want it."),
        ("shot", "desktop-choice"),
        P("Le choix se fait dans Paramètres > Personnalisation > Environnement de bureau, ou "
          "sur l'écran de connexion, avec le bouton Bureau en bas à droite. Passer de l'un à "
          "l'autre rouvre l'Explorateur et les Paramètres sur le nouveau bureau.",
          "You choose in Settings > Personalization > Desktop environment, or on the sign-in "
          "screen, with the Desktop button at the bottom right. Switching reopens File Explorer "
          "and Settings on the new desktop."),
        ("shot", "hypr-session"),
        H("yours", "Le régler à votre façon", "Setting it up your way"),
        P("Raye garde sa configuration d'Hyprland pour elle et vous laisse un fichier à vous : "
          "<code>user.conf</code>. Raye ne l'écrase jamais, même à une mise à jour. Sur la page "
          "Environnement de bureau, « Ouvrir mes réglages Hyprland » l'ouvre dans l'éditeur, et "
          "<code>raye-hyprland-config</code> recharge, ouvre ou revient aux réglages de Raye "
          "depuis le terminal. Pour y revenir d'un coup, il suffit de retirer vos lignes.",
          "Raye keeps its Hyprland configuration for itself and leaves you a file of your own: "
          "<code>user.conf</code>. Raye never overwrites it, even on an update. On the Desktop "
          "environment page, “Open my Hyprland settings” opens it in the editor, and "
          "<code>raye-hyprland-config</code> reloads, opens or goes back to Raye's settings from "
          "the terminal. To go back in one go, just remove your lines."),
        H("guide", "Le guide", "The guide"),
        P("Le manuel de Raye a un chapitre sur Hyprland, « Hyprland sur Raye », ouvert par le "
          "bouton « Guide Hyprland » de la même page. Il dit où sont les fichiers, ce qu'on "
          "peut changer et comment : écarts, bordures, coins, flou, animations, raccourcis, "
          "règles de fenêtres, écrans et échelle, clavier, démarrage, fond d'écran, barre, "
          "verrouillage et veille. Chaque exemple est à copier, et tous passent la vérification "
          "de configuration d'Hyprland. Il dit aussi comment régler les applis de Raye "
          "(thème, icônes, curseur, polices) et que faire quand l'une s'affiche mal.",
          "Raye's handbook has a chapter on Hyprland, “Hyprland on Raye”, opened by the "
          "“Hyprland guide” button on that same page. It says where the files are, what you can "
          "change and how: gaps, borders, corners, blur, animations, shortcuts, window rules, "
          "screens and scale, keyboard, startup, wallpaper, bar, lock and sleep. Every example "
          "is ready to copy, and all of them pass Hyprland's configuration check. It also says "
          "how to set Raye's apps (theme, icons, cursor, fonts) and what to do when one "
          "displays badly."),
        H("others", "Les réglages des autres", "Other people's setups"),
        P("Beaucoup de gens publient leur configuration d'Hyprland. Raye peut en installer une "
          "d'une commande, <code>raye-hyprland-config dots install</code> suivie de l'adresse du "
          "dépôt. Avant de lancer quoi que ce soit, la commande sauvegarde vos réglages, vous "
          "montre le script et ce qu'il touche (<code>sudo</code>, installation de paquets, "
          "suppressions) et vous demande de taper <code>yes</code>. Sans réponse, rien n'est "
          "modifié. <code>dots restore</code> remet l'état d'avant, et le bureau de Raye "
          "revient tout seul à la connexion suivante si la configuration installée plante "
          "au démarrage.",
          "Many people publish their Hyprland setup. Raye can install one with a single "
          "command, <code>raye-hyprland-config dots install</code> followed by the repository "
          "address. Before running anything, the command saves your settings, shows you the "
          "script and what it touches (<code>sudo</code>, package installs, deletions) and "
          "asks you to type <code>yes</code>. With no answer, nothing is changed. "
          "<code>dots restore</code> puts the previous state back, and Raye's desktop comes "
          "back by itself at the next sign-in if the installed setup crashes at start."),
        limits(L("Beaucoup de ces configurations sont écrites pour d'autres systèmes : leur "
                 "script peut ne pas marcher sur Raye. Dans ce cas la sauvegarde vous protège, "
                 "mais l'installation n'aboutit pas. Je n'ai pas encore essayé un dépôt public "
                 "de bout en bout.",
                 "Many of these setups are written for other systems: their script may not run "
                 "on Raye. In that case the backup protects you, but the install doesn't go "
                 "through. I haven't yet tried a public repository from end to end."),
               L("Sous Hyprland, les Paramètres chargent leurs 90 pages sans erreur, mais je ne "
                 "les ai pas toutes regardées à l'écran. Éclairage nocturne et Multitâche sont "
                 "marqués « Disponible sous le bureau de Raye », car ils ne commandent que ce "
                 "bureau. La souris, l'écran de verrouillage et les effets de transparence se "
                 "règlent dans le fichier d'Hyprland plutôt que dans les Paramètres.",
                 "Under Hyprland, Settings loads its 90 pages without error, but I haven't "
                 "looked at all of them on screen. Night light and Multitasking say “Available "
                 "on Raye's desktop”, because they only control that desktop. The mouse, the "
                 "lock screen and the transparency effects are set in Hyprland's file rather "
                 "than in Settings.")),
    ],
}

# ---------------------------------------------------------------- older PCs

OLDPCS = {
    "eyebrow": L("Avant d'installer", "Before you install"),
    "h1": L("Un vieux PC : ce qui a été essayé et ce qui ne l'a pas été",
            "An older PC: what was tried and what wasn't"),
    "description": L("Raye Linux sur un PC ancien : démarrage en mode BIOS, vieux processeur, 2 à "
                     "4 Go de mémoire, carte graphique sans 3D. Ce qui est vu, et ce qui ne "
                     "l'est pas.",
                     "Raye Linux on an older PC: BIOS-mode start, old processor, 2 to 4 GB of "
                     "memory, graphics card without 3D. What was seen, and what wasn't."),
    "lede": L("Raye Linux a été essayé dans une machine virtuelle imitant un PC d'avant 2012 et par "
              "des utilisateurs sur de vrais PC modestes, comme des Intel Celeron avec 4 Go de "
              "mémoire. Voici ce qui a été observé et ce qui manque encore de mesures formelles.",
              "Raye Linux has been tried in a virtual machine imitating a pre-2012 PC and by "
              "community users on real low-end hardware such as Intel Celeron PCs with 4 GB of "
              "memory. Here is what has been seen and what still lacks formal measurements."),
    "next": "hardware",
    "blocks": [
        H("seen", "Ce que j'ai vu", "What I saw"),
        ("list", [
            L("Des utilisateurs ont fait tourner Raye Linux sur de vrais PC Intel Celeron 64 bits "
              "avec 4 Go de mémoire.",
              "Community users have run Raye Linux on real 64-bit Intel Celeron PCs with 4 GB of "
              "memory."),
            L("Dans une machine virtuelle en mode BIOS d'autrefois, avec 2 Go de mémoire, un "
              "processeur générique et une carte graphique simple, la clé démarre, et "
              "l'installateur s'ouvre en une vingtaine de secondes.",
              "In a virtual machine in the old BIOS mode, with 2 GB of memory, a generic "
              "processor and a plain graphics card, the stick starts, and the installer opens "
              "in about twenty seconds."),
            L("L'installateur dit alors, dès sa première page, que le processeur est ancien : "
              "certains programmes et certains jeux en demandent un plus récent. Il ne bloque "
              "pas l'installation.",
              "The installer then says, on its first page, that the processor is on the older "
              "side: some programs and some games need a newer one. It doesn't stop the "
              "install."),
        ]),
        H("tried", "Ce que j'essaie pour la V1", "What I'm trying for V1"),
        ("list", [
            L("Le démarrage en mode BIOS, jusqu'à l'installation complète.",
              "Starting in BIOS mode, all the way through a full install."),
            L("Les processeurs 64 bits anciens, comme le Core 2 Duo.",
              "Older 64-bit processors, such as the Core 2 Duo."),
            L("2 à 4 Go de mémoire.",
              "2 to 4 GB of memory."),
            L("Une carte graphique sans accélération 3D.",
              "A graphics card without 3D acceleration."),
        ]),
        limits(L("L'installation complète en mode BIOS n'a pas été refaite avec la version "
                 "actuelle : seul le démarrage jusqu'à l'installateur a été vu.",
                 "A full install in BIOS mode wasn't redone with the current version: only the "
                 "start up to the installer was seen."),
               L("Si des utilisateurs ont fait tourner Raye sur de vrais PC Intel Celeron de 4 Go, "
                 "il n'y a pas encore de mesure formelle sur un vrai PC de 2 Go. 2 Go suffisent "
                 "pour le web et la bureautique avec peu d'onglets, pas pour les jeux : 8 Go "
                 "restent conseillés.",
                 "While users have run Raye on real 4 GB Intel Celeron PCs, there are still no "
                 "formal measurements on a real 2 GB PC. 2 GB is enough for the web and office "
                 "work with few tabs, not for games: 8 GB is still recommended."),
               L("Raye est 64 bits : un PC 32 bits, ou un processeur de 64 bits trop ancien pour "
                 "le système de base, ne peut pas le démarrer.",
                 "Raye is 64-bit: a 32-bit PC, or a 64-bit processor too old for the base "
                 "system, can't start it.")),
        H("yours", "Si vous essayez", "If you try it"),
        P("Si vous avez un PC ancien, essayez la session d'essai depuis la clé : elle ne touche "
          "pas au disque. Puis dites-moi, sur Discord ou à "
          "<a href=\"mailto:bonjour@rayelinux.com\">bonjour@rayelinux.com</a>, le modèle du PC, "
          "ce qui s'est passé, et le fichier <code>raye-gpu.txt</code> si l'écran est resté "
          "noir ou en basse résolution. C'est comme ça que cette page s'allongera.",
          "If you have an older PC, try the trial session from the stick: it doesn't touch the "
          "disk. Then tell me, on Discord or at "
          "<a href=\"mailto:bonjour@rayelinux.com\">bonjour@rayelinux.com</a>, the PC's model, "
          "what happened, and the <code>raye-gpu.txt</code> file if the screen stayed black or "
          "in low resolution. That's how this page will grow."),
    ],
}


# ---------------------------------------------------------------- Raye Insider

INSIDER = {
    "eyebrow": L("Mises à jour en avance", "Early updates"),
    "h1": L("Raye Insider", "Raye Insider"),
    "description": L("Raye Insider : les nouveautés de Raye en avance. Bêta publique est "
                     "ouverte à tous ; Bêta et Dev se demandent avec votre compte Raye.",
                     "Raye Insider: Raye's new features early. Public Beta is open to everyone; "
                     "Beta and Dev are asked for with your Raye account."),
    "lede": L("Raye Insider vous donne les nouveautés avant tout le monde, en échange de vos "
              "retours. Le choix se fait dans Paramètres, et vous pouvez revenir à Stable quand "
              "vous voulez.",
              "Raye Insider gives you new features before everyone else, in exchange for your "
              "feedback. You pick it in Settings, and you can go back to Stable whenever you "
              "want."),
    "next": "join",
    "blocks": [
        H("channels", "Les quatre canaux", "The four channels"),
        ("keys", [
            (L("Stable", "Stable"),
             L("Le canal de tout le monde, choisi d'office : des mises à jour testées.",
               "Everyone's channel, picked by default: tested updates.")),
            (L("Bêta publique", "Public Beta"),
             L("Les nouveautés quelques semaines en avance, une fois qu'elles marchent bien. "
               "Ouvert à tous, sans compte.",
               "New features a few weeks early, once they work well. Open to everyone, no "
               "account needed.")),
            (L("Bêta", "Beta"),
             L("Les nouveautés pendant qu'on les termine : attendez-vous à de petits problèmes. "
               "Réservé aux comptes Raye acceptés comme testeurs.",
               "Features while we finish them: expect small problems. For Raye accounts "
               "accepted as testers.")),
            (L("Dev", "Dev"),
             L("Chaque changement dès qu'il est fait, pour ceux qui construisent Raye. Des "
               "choses peuvent casser. Réservé aux comptes Raye acceptés pour Dev.",
               "Every change as soon as it's made, for people who build Raye. Things can "
               "break. For Raye accounts accepted for Dev.")),
        ]),
        H("join", "Comment entrer", "How to join"),
        ("steps", [
            (L("Bêta publique", "Public Beta"),
             L("Inscrivez-vous sur la page <a href=\"{p:jpublic}\">Testeur de la bêta "
               "publique</a> si vous voulez le salon Discord, puis ouvrez Paramètres › Raye "
               "Update › Raye Insider et choisissez Bêta publique. Le choix seul suffit pour "
               "recevoir les mises à jour.",
               "Sign up on the <a href=\"{p:jpublic}\">Public beta tester</a> page if you want "
               "the Discord channel, then open Settings › Raye Update › Raye Insider and pick "
               "Public Beta. Picking it is enough to get the updates.")),
            (L("Bêta ou Dev", "Beta or Dev"),
             L("Posez votre candidature sur la page <a "
               "href=\"{p:jbeta}\">Testeur de la bêta privée</a> ou <a href=\"{p:jdev}\">Testeur "
               "Dev</a>. Une personne de l'équipe la lit. Une fois acceptée, connectez ce PC à "
               "votre compte dans Paramètres › Comptes : le canal se débloque dans Raye "
               "Insider.",
               "Apply on the <a href=\"{p:jbeta}\">Beta tester</a> or <a "
               "href=\"{p:jdev}\">Beta tester Dev</a> page. A person of the team reads it. "
               "Once you're accepted, sign this PC in to your account in Settings › Accounts: "
               "the channel unlocks in Raye Insider.")),
        ]),
        H("leave", "Quitter", "Leaving"),
        P("Choisissez Stable dans Raye Insider. Rien n'est retiré de votre PC : les versions "
          "plus récentes que vous avez reçues restent jusqu'à ce que Stable les rattrape, puis "
          "elles se mettent à jour depuis Stable comme d'habitude. Revenir en arrière de force "
          "pourrait casser le système, alors Raye ne le fait pas.",
          "Pick Stable in Raye Insider. Nothing is taken off your PC: the newer versions you "
          "got stay until Stable catches up, then they update from Stable as usual. Going "
          "back by force could break the system, so Raye doesn't do it."),
        limits(L("Les canaux Bêta et Dev se débloquent d'après les badges de votre compte Raye : "
                 "sans compte connecté sur ce PC, ou sans le badge, ils restent fermés dans "
                 "Paramètres.",
                 "The Beta and Dev channels unlock from your Raye account's badges: without an "
                 "account signed in on this PC, or without the badge, they stay closed in "
                 "Settings."),
               L("Les mises à jour des canaux sont publiées au même endroit que celles de "
                 "Stable : le canal est un choix, pas un secret.",
                 "The channels' updates are published in the same place as Stable's: the "
                 "channel is a choice, not a secret.")),
    ],
}

CONTENT = {"v1": WHATSNEW, "games": GAMES, "desktops": DESKTOPS,
           "oldpcs": OLDPCS, "insider": INSIDER}
