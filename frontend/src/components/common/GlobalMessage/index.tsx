import styles from "./index.module.css";
import { useState } from "react";
import { Link } from "src/components/common/Link";
import { StorageService } from "src/services/StorageService";
import { useConfig } from "src/stores/config";

const DISMISSED_MESSAGE_KEY = "dismissedGlobalMessage";

const readDismissedMessage = (): string | null => {
  try {
    return StorageService.getItem(DISMISSED_MESSAGE_KEY);
  } catch {
    return null;
  }
};

const GlobalMessage = () => {
  const { config } = useConfig();
  const [dismissed, setDismissed] = useState(readDismissedMessage);
  const message = config.global_message;
  // The text also detects changes while talking to an older API during a
  // rolling deployment. Revisions distinguish replacements with identical text.
  const version = JSON.stringify([
    config.global_message_revision ?? null,
    message,
  ]);
  if (!message || dismissed === version) return null;

  const dismiss = () => {
    setDismissed(version);
    try {
      StorageService.setItem(DISMISSED_MESSAGE_KEY, version);
    } catch {
      // Dismiss for this page even when browser storage is unavailable.
    }
  };

  return (
    <div
      className={styles.wrapper}
      role="region"
      aria-label="Site announcement"
    >
      {message}{" "}
      <Link onClick={dismiss} ariaLabel="Dismiss global message">
        Dismiss
      </Link>
    </div>
  );
};

export { GlobalMessage };
