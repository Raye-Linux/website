import { Gift } from "lucide-react";

export function HolidayGreeting({ text }: { text: string }) {
  return (
    <p className="holiday-greeting">
      <Gift size={26} aria-hidden="true" />
      <span>{text}</span>
    </p>
  );
}
