import styles from "./index.module.css";
import { Logo } from "src/components/common/Logo";
import type { UploadedFile } from "src/services/FileService";
import type { UserNested } from "src/services/UserService";
import { useConfig } from "src/stores/config";

enum UserPictureMode {
  Full = "full",
  Medium = "medium",
  Small = "small",
}

interface UserPictureProps {
  mode?: UserPictureMode | undefined;
  user: UserNested & { picture: UploadedFile | null };
}

const UserPicture = ({ user, mode }: UserPictureProps) => {
  mode ??= UserPictureMode.Small;
  const administrator = useConfig((state) => state.config.administrator);
  if (user.id === administrator?.id) {
    return (
      <span
        className={`${styles.picture} ${styles[mode]} ${styles.logo}`}
        role="img"
        aria-label={`Avatar for ${user.username}`}
      >
        <Logo />
      </span>
    );
  }
  return (
    <img
      className={`${styles.picture} ${styles[mode]}`}
      alt={`Avatar for ${user.username}`}
      src={user.picture?.url ?? "/anonymous.svg"}
    />
  );
};

export { UserPictureMode, UserPicture };
