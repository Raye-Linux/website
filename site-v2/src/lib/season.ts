import type { Locale } from "./locales";

const EASTERN = 5 * 3600e3;
const START = Date.UTC(2026, 11, 24);
const END = Date.UTC(2027, 0, 2) + EASTERN;
const AFTER_CHRISTMAS = Date.UTC(2026, 11, 27) + EASTERN;
const NEW_YEAR = Date.UTC(2026, 11, 31) + EASTERN;

const greetings = {
  fr: { christmas: "Joyeux Noël !", holidays: "Joyeuses fêtes !", newYear: "Bonne année 2027 !", hint: "Cliquez pour ouvrir le cadeau" },
  en: { christmas: "Merry Christmas!", holidays: "Happy holidays!", newYear: "Happy New Year 2027!", hint: "Click to open the gift" },
  ru: { christmas: "С Рождеством!", holidays: "С праздниками!", newYear: "С Новым 2027 годом!", hint: "Нажмите, чтобы открыть подарок" },
  uk: { christmas: "Веселого Різдва!", holidays: "Зі святами!", newYear: "З Новим 2027 роком!", hint: "Натисніть, щоб відкрити подарунок" },
};

export function isHolidaySeason(now = Date.now()) {
  return now >= START && now < END;
}

export function holidayGreeting(locale: Locale, now = Date.now()) {
  const t = greetings[locale];
  const text = now < AFTER_CHRISTMAS ? t.christmas : now < NEW_YEAR ? t.holidays : t.newYear;
  return { text, hint: t.hint };
}
