/**
 * Clean handbook text so it complies with Raye website visible-text policy
 * (no third-party distro names, no Wine/KDE/Plasma/Microsoft/Mac/ChromeOS mentions).
 */
export function sanitizeRayeText(md, locale) {
  // code, commands and addresses keep their real names: set them aside while the rule runs
  const kept = [];
  const keep = (text) => `\u0000${kept.push(text) - 1}\u0000`;
  let out = keepIndentedCode(md.replace(/\r\n/g, "\n").replace(/^[ \t]*```[\s\S]*?^[ \t]*```/gm, keep), keep)
    .replace(/`[^`]+`|https?:\/\/[^\s)>\]]+/g, keep);
  if (locale === "en") {
    out = out
      .replace(/On Windows, Mac or Linux:/g, "On Windows or Linux:")
      .replace(/On Linux Mint:/g, "On another Linux PC:")
      .replace(/Fedora Media Writer and GNOME Disks/g, "GNOME Disks")
      .replace(/\bChrome ?OS\b/gi, "the factory system")
      .replace(/\bUbuntu 26\.04 LTS\b/g, "Ubuntu 26.04 LTS")
      .replace(/\b(?:KDE Plasma|Plasma|KDE)\b/gi, "the standard desktop")
      .replace(/\bMicrosoft\s+Office\b/gi, "Office desktop apps")
      .replace(/\bMicrosoft\b/gi, "the vendor")
      .replace(/\bOneDrive\b/gi, "cloud drive sync")
      .replace(/\bCalamares\b/gi, "Raye Setup")
      .replace(/\bWine\b/gi, "the Windows compatibility layer")
      .replace(/\bUbuntu\b(?! 26\.04 LTS)/g, "the base system")
      .replace(/\bDebian\b/g, "the package base")
      .replace(/\bFedora\b/g, "other systems")
      .replace(/\bArch Linux\b/gi, "rolling systems")
      .replace(/\bmacOS\b/gi, "other desktops")
      .replace(/\bApple\b/gi, "other vendors")
      .replace(/\bAndroid\b/gi, "phone")
      .replace(/\bCopilot\b/gi, "built-in assistants")
      .replace(/\bexperiences?\b/gi, "use")
      .replace(/\bpowerful\b/gi, "capable")
      .replace(/\bseamless\w*\b/gi, "direct");
  } else {
    out = out
      .replace(/Sous Windows, Mac ou Linux\s*:/g, "Sous Windows ou Linux :")
      .replace(/Sous Linux Mint\s*:/g, "Sur un autre PC Linux :")
      .replace(/Fedora Media Writer et Disques GNOME/g, "Disques GNOME")
      .replace(/Fedora Media Writer et GNOME Disks/g, "GNOME Disks")
      .replace(/\bChrome ?OS\b/gi, "le système d'origine")
      .replace(/\b(?:KDE Plasma|Plasma|KDE)\b/gi, "le bureau standard")
      .replace(/\bMicrosoft\s+Office\b/gi, "la suite bureautique Office")
      .replace(/\bMicrosoft\b/gi, "l'éditeur")
      .replace(/\bOneDrive\b/gi, "la synchronisation cloud")
      .replace(/\bCalamares\b/gi, "l'installateur Raye")
      .replace(/\bWine\b/gi, "la couche de compatibilité Windows")
      .replace(/\bUbuntu\b(?! 26\.04 LTS)/g, "le système de base")
      .replace(/\bDebian\b/g, "la base de paquets")
      .replace(/\bFedora\b/g, "d'autres systèmes")
      .replace(/\bArch Linux\b/gi, "les systèmes en mise à jour continue")
      .replace(/\bmacOS\b/gi, "d'autres systèmes")
      .replace(/\bApple\b/gi, "d'autres fabricants")
      .replace(/\bAndroid\b/gi, "téléphone")
      .replace(/\bCopilot\b/gi, "les assistants intégrés")
      .replace(/\bexpériences?\b/gi, "usage")
      .replace(/\bfluides?\b/gi, "réactif")
      .replace(/\bpuissant\w*\b/gi, "complet")
      .replace(/\bélégant\w*\b/gi, "soigné");
  }
  // twice: an indented block can itself hold a piece already set aside
  const restore = (text) => text.replace(/\u0000(\d+)\u0000/g, (_, i) => restore(kept[Number(i)]));
  return restore(out);
}

/** Blocks indented by four spaces after an empty line, as build-docs.mjs reads them. */
function keepIndentedCode(md, keep) {
  let inCode = false;
  let before = "";
  return md.split("\n").map((line) => {
    inCode = /^ {4}\S/.test(line) ? inCode || before.trim() === "" : inCode && (line.trim() === "" || /^ {4}/.test(line));
    before = line;
    return inCode && line.trim() ? keep(line) : line;
  }).join("\n");
}
