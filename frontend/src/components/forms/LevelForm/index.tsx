import styles from "./index.module.css";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useRef } from "react";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { FilePicker } from "src/components/common/FilePicker";
import { FormGrid } from "src/components/common/FormGrid";
import { FormGridFieldSet } from "src/components/common/FormGrid";
import { InfoMessage } from "src/components/common/InfoMessage";
import { InfoMessageType } from "src/components/common/InfoMessage";
import { PicturePicker } from "src/components/common/PicturePicker";
import { SectionHeader } from "src/components/common/Section";
import { Form } from "src/components/forms/Form";
import { FormButtons } from "src/components/forms/FormButtons";
import {
  readLevelDraft,
  saveLevelDraft,
  removeLevelDraft,
} from "src/components/forms/LevelForm/draft";
import { buildLevelPayload } from "src/components/forms/LevelForm/schema";
import { buildSchema } from "src/components/forms/LevelForm/schema";
import type { LevelFormValues } from "src/components/forms/LevelForm/schema";
import { applyLevelServerErrors } from "src/components/forms/LevelForm/serverErrors";
import { BaseField } from "src/components/forms/fields/BaseField";
import { DifficultyField } from "src/components/forms/fields/DifficultyField";
import { DurationField } from "src/components/forms/fields/DurationField";
import { EngineField } from "src/components/forms/fields/EngineField";
import { ExternalLinksField } from "src/components/forms/fields/ExternalLinksField";
import { GenresField } from "src/components/forms/fields/GenresField";
import { RadioField } from "src/components/forms/fields/RadioField";
import { ReleaseDateField } from "src/components/forms/fields/ReleaseDateField";
import { TagsField } from "src/components/forms/fields/TagsField";
import { TextAreaField } from "src/components/forms/fields/TextAreaField";
import { TextField } from "src/components/forms/fields/TextField";
import { UsersField } from "src/components/forms/fields/UsersField";
import { useFormSubmit } from "src/components/forms/useFormSubmit";
import { LevelLink } from "src/components/links/LevelLink";
import type { UploadedFile } from "src/services/FileService";
import { UploadType } from "src/services/FileService";
import type { LevelDetails } from "src/services/LevelService";
import { LevelService } from "src/services/LevelService";
import { queryKeys } from "src/services/queryKeys";
import { useConfig } from "src/stores/config";
import { useUser } from "src/stores/user";
import { DisplayMode } from "src/types";
import { resetQueries } from "src/utils/misc";

interface LevelFormProps {
  level?: LevelDetails | undefined;
  onGoBack?: (() => void) | undefined;
  onSubmit?: ((level: LevelDetails) => void) | undefined;
}

const steps: { title: string; fields: (keyof LevelFormValues)[] }[] = [
  { title: "Basic Information", fields: ["name", "authors", "description"] },
  {
    title: "Classification",
    fields: ["engine_id", "genres", "tags", "difficulty_id", "duration_id"],
  },
  {
    title: "Showcase",
    fields: ["cover_id", "screenshot_ids", "external_links"],
  },
  {
    title: "Release Details",
    fields: ["file_id", "release_date", "has_creative_ai"],
  },
];

const UploadDisclaimer = () => {
  return (
    <InfoMessage type={InfoMessageType.Info}>
      Before uploading, ensure that your level has been tested properly.
      <br />
      Don't use uncompressed formats like AVI or WAV files unless you have to.
    </InfoMessage>
  );
};

const LevelFormView = ({ level, onGoBack, onSubmit }: LevelFormProps) => {
  const { user } = useUser();
  const draftKey = `level-upload-draft-v1:${user?.id ?? "anonymous"}`;
  const [draft] = useState(() => (level ? null : readLevelDraft(draftKey)));
  const [activeStep, setActiveStep] = useState(draft?.activeStep ?? 0);
  const [furthestStep, setFurthestStep] = useState(draft?.furthestStep ?? 0);
  const submitted = useRef(false);
  const queryClient = useQueryClient();
  const { config } = useConfig();

  const isReleased =
    !!level &&
    (!level.release_date || level.release_date <= config.server_date);

  const initialValues: LevelFormValues = {
    name: level?.name || "",
    description: level?.description || "",
    genres: level ? [...level.genres] : [],
    external_links: level ? [...(level.external_links ?? [])] : [],
    authors: level ? [...level.authors] : user ? [user] : [],
    tags: level ? [...level.tags] : [],
    engine_id: level?.engine?.id,
    difficulty_id: level?.difficulty?.id,
    duration_id: level?.duration?.id,
    cover_id: level?.cover?.id,
    screenshot_ids: level
      ? level.screenshots
          .filter((screenshot) => screenshot.file)
          .map((screenshot) => (screenshot.file as UploadedFile).id)
      : [],
    file_id: undefined,
    has_creative_ai: level ? (level.has_creative_ai ? 1 : 0) : undefined,
    release_date: isReleased
      ? undefined
      : (level?.release_date ?? config.server_date),
  };

  const form = useForm<LevelFormValues>({
    resolver: zodResolver(buildSchema(config.limits, !!level)),
    defaultValues: {
      ...initialValues,
      ...draft?.values,
      release_date: draft?.values.release_date
        ? draft.values.release_date < config.server_date
          ? config.server_date
          : draft.values.release_date
        : initialValues.release_date,
    },
  });

  // Refill the form when a level loads.
  const { reset } = form;
  useEffect(() => {
    if (level) {
      reset(initialValues);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [level?.id]);

  // On the create form the current user is the default author, but the user
  // context may resolve after mount — fill it in when it arrives, without
  // clobbering an author the uploader has already picked.
  const { setValue, getValues } = form;
  useEffect(() => {
    if (!level && user && getValues("authors").length === 0) {
      setValue("authors", [user]);
    }
  }, [level, user, setValue, getValues]);

  const { watch } = form;
  useEffect(() => {
    if (level) return;
    const save = () => {
      if (!submitted.current) {
        saveLevelDraft(draftKey, {
          values: getValues(),
          activeStep,
          furthestStep,
        });
      }
    };
    save();
    const subscription = watch(save);
    return () => subscription.unsubscribe();
  }, [level, draftKey, getValues, watch, activeStep, furthestStep]);

  const { submit, result } = useFormSubmit(
    form,
    async (values) => {
      const payload = buildLevelPayload(values);

      if (level?.id) {
        const outLevel = await LevelService.update(level.id, payload);
        resetQueries(
          queryClient,
          [queryKeys.levels.all, queryKeys.auditLogs.all],
          true,
        );
        onSubmit?.(outLevel);
        return {
          success: (
            <>
              Level information updated.{" "}
              <LevelLink level={outLevel}>Click here</LevelLink> to see the
              changes.
            </>
          ),
        };
      }
      const outLevel = await LevelService.create(payload);
      submitted.current = true;
      removeLevelDraft(draftKey);
      resetQueries(queryClient, [
        queryKeys.levels.all,
        queryKeys.auditLogs.all,
      ]);
      onSubmit?.(outLevel);
    },
    (form, data) => {
      const applied = applyLevelServerErrors(form, data);
      if (!level && applied) {
        showFirstError();
      }
      return applied;
    },
  );

  const showFirstError = () => {
    const index = steps.findIndex((step) =>
      step.fields.some((field) => form.getFieldState(field).error),
    );
    if (index >= 0) setActiveStep(index);
  };

  const goNext = async () => {
    if (await form.trigger(steps[activeStep].fields, { shouldFocus: true })) {
      const next = Math.min(activeStep + 1, steps.length - 1);
      setActiveStep(next);
      setFurthestStep((previous) => Math.max(previous, next));
    }
  };

  return (
    <Form
      form={form}
      onSubmit={async (event) => {
        event.preventDefault();
        if (!level && activeStep < steps.length - 1) {
          await goNext();
          return;
        }
        await submit(event);
        if (!level) showFirstError();
      }}
    >
      <p>Fields marked with an asterisk (*) are required.</p>
      {!level && (
        <nav className={styles.header} aria-label="Upload steps">
          <ol className={styles.nav}>
            {steps.map((step, index) => (
              <li
                key={step.title}
                className={`${styles.navItem} ${index === activeStep ? styles.active : ""} ${index < furthestStep ? styles.complete : ""}`}
              >
                <span className={styles.step} aria-hidden="true">
                  <span className={styles.line} />
                  <span className={styles.circle} />
                </span>
                <button
                  className={styles.navItemLink}
                  type="button"
                  disabled={index > furthestStep || form.formState.isSubmitting}
                  aria-current={index === activeStep ? "step" : undefined}
                  onClick={() => setActiveStep(index)}
                >
                  {step.title}
                </button>
              </li>
            ))}
          </ol>
        </nav>
      )}
      {/* Keep pickers mounted so uploads and previews survive navigation. */}
      <div className={styles.content} hidden={!level && activeStep !== 0}>
        <FormGrid>
          <FormGridFieldSet title={level ? "Basic Information" : undefined}>
            <TextField
              readonly={!!level}
              required={true}
              label="Name"
              name="name"
            />
            <UsersField
              required={config.limits.min_authors > 0}
              label="Authors"
              name="authors"
            />
            <TextAreaField
              rich={true}
              required={true}
              allowColors={false}
              label="Description"
              markdownLimitKey="level_description"
              name="description"
            />
          </FormGridFieldSet>
        </FormGrid>
      </div>
      <div className={styles.content} hidden={!level && activeStep !== 1}>
        <FormGrid>
          <FormGridFieldSet title={level ? "Classification" : undefined}>
            <EngineField required={true} label="Engine" name="engine_id" />
            <GenresField
              required={config.limits.min_genres > 0}
              label="Genres"
              name="genres"
            />
            <TagsField
              required={config.limits.min_tags > 0}
              label="Tags"
              name="tags"
            />
            <DifficultyField
              required={true}
              label="Difficulty"
              name="difficulty_id"
            />
            <DurationField
              required={true}
              label="Duration"
              name="duration_id"
            />
          </FormGridFieldSet>
        </FormGrid>
      </div>
      <div className={styles.content} hidden={!level && activeStep !== 2}>
        <FormGrid>
          <FormGridFieldSet title={level ? "Showcase" : undefined}>
            <BaseField required={true} label="Cover image" name="cover_id">
              <PicturePicker
                displayMode={DisplayMode.Cover}
                label={
                  <>
                    Drop an image here, or click on this box.
                    <br />
                    The image will be cropped to 4:3 aspect ratio.
                  </>
                }
                allowMultiple={false}
                allowClear={true}
                uploadType={UploadType.LevelCover}
                fileIds={
                  form.watch("cover_id") ? [form.watch("cover_id")!] : []
                }
                onChange={([fileId]) =>
                  form.setValue("cover_id", fileId || undefined, {
                    shouldValidate: true,
                  })
                }
              />
            </BaseField>

            <BaseField
              required={config.limits.min_screenshots > 0}
              label="Screenshots"
              name="screenshot_ids"
            >
              <PicturePicker
                displayMode={DisplayMode.Contain}
                allowMultiple={true}
                allowClear={true}
                uploadType={UploadType.LevelScreenshot}
                fileIds={form.watch("screenshot_ids")}
                onChange={(fileIds) =>
                  form.setValue("screenshot_ids", fileIds, {
                    shouldValidate: true,
                  })
                }
              />
            </BaseField>

            <ExternalLinksField
              required={false}
              label="External links"
              name="external_links"
            />
          </FormGridFieldSet>
        </FormGrid>
      </div>
      <div className={styles.content} hidden={!level && activeStep !== 3}>
        <FormGrid>
          <FormGridFieldSet
            title={level ? "Release Details" : undefined}
            header={<UploadDisclaimer />}
          >
            <BaseField
              required={!level?.id}
              label="Level file"
              name="file_id"
              extraInformation={
                level
                  ? "Leave empty to keep the current file version."
                  : undefined
              }
            >
              <FilePicker
                allowMultiple={false}
                allowClear={true}
                uploadType={UploadType.LevelFile}
                fileIds={form.watch("file_id") ? [form.watch("file_id")!] : []}
                onChange={([fileId]) =>
                  form.setValue("file_id", fileId || undefined, {
                    shouldValidate: true,
                  })
                }
              />
            </BaseField>
            {!isReleased && (
              <ReleaseDateField
                required={true}
                label="Release date"
                name="release_date"
                extraInformation="The level stays hidden from the public until both this date comes and a moderator approves it."
              />
            )}
          </FormGridFieldSet>
        </FormGrid>
        <section className={styles.aiDisclosure} aria-label="Creative AI Use">
          <SectionHeader>Creative AI Use</SectionHeader>
          <RadioField
            required={true}
            label="Does this release contain noticeably AI-generated creative content, including visuals, audio, writing or level design?"
            name="has_creative_ai"
            extraInformation={
              <>
                <p className={styles.aiDisclosureHint}>
                  AI used solely for programming, technical assistance,
                  troubleshooting or brainstorming does not require disclosure.
                </p>
                {form.watch("has_creative_ai") === 1 && (
                  <InfoMessage type={InfoMessageType.Info}>
                    The Creative AI Use label will appear on your level listing.
                  </InfoMessage>
                )}
              </>
            }
            options={[
              { label: "Yes", value: 1 },
              { label: "No", value: 0 },
            ]}
          />
        </section>
      </div>
      <div className={styles.footer}>
        <FormButtons result={result}>
          <div className={styles.footerActions}>
            {!level && activeStep > 0 && (
              <button
                type="button"
                disabled={form.formState.isSubmitting}
                onClick={() => setActiveStep(activeStep - 1)}
              >
                Back
              </button>
            )}
            {!level && activeStep < steps.length - 1 ? (
              <button
                key="next"
                type="button"
                onClick={(event) => {
                  // Chrome can run the click's default action after React has
                  // advanced the step. Never let navigation submit the form.
                  event.preventDefault();
                  void goNext();
                }}
              >
                Next
              </button>
            ) : (
              <button
                key="submit"
                type="submit"
                disabled={form.formState.isSubmitting}
              >
                {level ? "Update level" : "Submit for approval"}
              </button>
            )}
            {onGoBack && (
              <button type="button" onClick={onGoBack}>
                Go back
              </button>
            )}
          </div>
        </FormButtons>
      </div>
    </Form>
  );
};

// Remount when the account or edited level changes, keeping drafts isolated.
const LevelForm = (props: LevelFormProps) => {
  const { user } = useUser();
  return (
    <LevelFormView
      key={`${user?.id ?? "anonymous"}:${props.level?.id ?? "new"}`}
      {...props}
    />
  );
};

export { LevelForm };
