"use client";

import { Gift } from "lucide-react";

const COLORS = ["#ff4d57", "#ffd166", "#3ddc97", "#8950ff", "#4d8dff", "#ffffff"];

function burst(button: HTMLElement) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const box = button.getBoundingClientRect();
  for (let i = 0; i < 70; i++) {
    const piece = document.createElement("i");
    piece.className = "holiday-piece";
    piece.style.left = `${box.left + 24}px`;
    piece.style.top = `${box.top + 20}px`;
    piece.style.background = COLORS[i % COLORS.length];
    piece.style.borderRadius = i % 3 ? "2px" : "50%";
    document.body.append(piece);
    const angle = -Math.PI * Math.random();
    const speed = 120 + Math.random() * 320;
    const x = Math.cos(angle) * speed + 60;
    const y = Math.sin(angle) * speed;
    piece.animate(
      [
        { transform: "translate(0, 0)", opacity: 1 },
        { transform: `translate(${x}px, ${y}px) rotate(${angle * 200}deg)`, opacity: 1, offset: 0.4, easing: "ease-in" },
        { transform: `translate(${x * 1.4}px, ${y + 520}px) rotate(${angle * 600}deg)`, opacity: 0 },
      ],
      { duration: 1800 + Math.random() * 1200, easing: "cubic-bezier(.2, .8, .4, 1)" },
    ).onfinish = () => piece.remove();
  }
}

export function HolidayGreeting({ text, hint }: { text: string; hint: string }) {
  return (
    <div className="holiday">
      <button type="button" className="holiday-greeting" title={hint} onClick={(event) => burst(event.currentTarget)}>
        <Gift size={26} aria-hidden="true" />
        <span>{text}</span>
      </button>
      <div className="holiday-lights" aria-hidden="true">
        {Array.from({ length: 9 }, (_, i) => <i key={i} style={{ background: COLORS[i % 5], animationDelay: `${(i % 3) * -0.9}s` }} />)}
      </div>
    </div>
  );
}
