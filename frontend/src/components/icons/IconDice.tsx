import { BaseIcon } from "./BaseIcon";

const IconDice = () => (
  <BaseIcon>
    <rect x="3" y="3" width="18" height="18" rx="3" />
    {[
      [8, 8],
      [16, 8],
      [12, 12],
      [8, 16],
      [16, 16],
    ].map(([x, y]) => (
      <circle
        key={`${x}-${y}`}
        cx={x}
        cy={y}
        r="1"
        fill="currentColor"
        stroke="none"
      />
    ))}
  </BaseIcon>
);

export { IconDice };
