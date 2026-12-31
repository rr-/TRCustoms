import styles from "./index.module.css";
import { useId } from "react";
import type { CSSProperties } from "react";
import type { LevelListing } from "src/services/LevelService";

const labels = {
  debut: {
    title: "Debut",
    description:
      "The first publicly released custom level for one or more of its authors.",
  },
  event: {
    title: "Event",
    description:
      "Created as part of an organized community event or competition.",
  },
  holiday: {
    title: "Holiday",
    description: "Themed around a holiday or seasonal celebration.",
  },
  "creative-ai-use": {
    title: "Creative AI Use",
    description:
      "Contains noticeably AI-generated creative content, including visuals, audio, writing or level design.",
  },
  "best-work": {
    title: "Best Work",
    description: "The author's most positively rated solo custom level.",
  },
};

interface LevelLabelsProps {
  level: Pick<LevelListing, "labels">;
}

const LevelLabels = ({ level }: LevelLabelsProps) => {
  const id = useId();
  if (!level.labels?.length) return null;

  return (
    <ul className={styles.labels} aria-label="Level labels">
      {level.labels.map((key, index) => {
        const label = labels[key];
        const tooltipId = `${id}-${key}`;
        return (
          <li key={key}>
            <button
              type="button"
              className={styles.label}
              style={
                {
                  "--label-offset": `${(level.labels.length - index - 1) * 2}rem`,
                } as CSSProperties
              }
              aria-label={label.title}
              aria-describedby={tooltipId}
              onClick={(event) => event.currentTarget.focus()}
              onKeyDown={(event) => {
                if (event.key === "Escape") event.currentTarget.blur();
              }}
            >
              <span
                className={styles.icon}
                style={{ maskImage: `url(/level-labels/${key}.svg)` }}
                aria-hidden="true"
              />
              <span className={styles.tooltip} role="tooltip" id={tooltipId}>
                <strong>{label.title}</strong>
                <span>{label.description}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
};

export { LevelLabels };
