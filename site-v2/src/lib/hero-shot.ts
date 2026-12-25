import shot from "@/content/hero-shot.json";
import { pageLocale, type Locale } from "./locales";

/** Puts the Raye version of the hero capture into its alt text and caption. */
export const shotText = (text: string, locale: Locale) => text.replace("{version}", shot[pageLocale(locale)]);
