const FLAKES = 18;

export function Snow() {
  return (
    <div className="snow" aria-hidden="true">
      {Array.from({ length: FLAKES }, (_, i) => (
        <span
          key={i}
          style={{
            left: `${(i * 37 + 5) % 100}%`,
            width: 3 + (i % 4) * 1.5,
            height: 3 + (i % 4) * 1.5,
            animationDuration: `${13 + ((i * 7) % 11)}s`,
            animationDelay: `-${(i * 5) % 23}s`,
          }}
        />
      ))}
    </div>
  );
}
