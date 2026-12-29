import { levelFormValueSchema } from "src/components/forms/LevelForm/schema";
import { StorageService } from "src/services/StorageService";
import { z } from "zod";

const draftSchema = z
  .object({
    values: levelFormValueSchema.partial(),
    activeStep: z.number().int().min(0).max(3),
    furthestStep: z.number().int().min(0).max(3),
  })
  .refine((draft) => draft.activeStep <= draft.furthestStep);

type LevelDraft = z.infer<typeof draftSchema>;

const readLevelDraft = (key: string): LevelDraft | null => {
  try {
    const stored = StorageService.getItem(key);
    if (!stored) return null;
    const result = draftSchema.safeParse(JSON.parse(stored));
    return result.success ? result.data : null;
  } catch {
    return null;
  }
};

const saveLevelDraft = (key: string, draft: LevelDraft): void => {
  try {
    StorageService.setItem(key, JSON.stringify(draft));
  } catch {
    // A full or disabled browser store must not interrupt editing.
  }
};

const removeLevelDraft = (key: string): void => {
  try {
    StorageService.removeItem(key);
  } catch {
    // Storage can become unavailable after the draft was loaded.
  }
};

export { readLevelDraft, saveLevelDraft, removeLevelDraft };
