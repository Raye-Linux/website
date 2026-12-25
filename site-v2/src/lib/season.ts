const START = Date.UTC(2026, 11, 24);
const END = Date.UTC(2027, 0, 2, 5);

export function isHolidaySeason(now = Date.now()) {
  return now >= START && now < END;
}
