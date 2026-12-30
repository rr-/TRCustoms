import "./index.css";
import { uniqueId } from "lodash";
import { useState } from "react";
import { useRef } from "react";
import { useEffect } from "react";
import { useCallback } from "react";
import { ProgressBar } from "src/components/common/ProgressBar";
import type { UploadedFile } from "src/services/FileService";
import { FileService } from "src/services/FileService";
import { UploadType } from "src/services/FileService";

interface FileUploaderProps {
  uploadType: UploadType;
  allowMultiple?: boolean | undefined;
  disableProgressbar?: boolean | undefined;
  showCompleted?: boolean | undefined;
  onUploadFinish?: ((uploadedFiles: UploadedFile[]) => void) | undefined;
  onUploadError?: ((error: unknown) => void) | undefined;
  onUploadPercentChange?: ((percent: number | null) => void) | undefined;
  label?: React.ReactNode | undefined;
}

const FileUploader = ({
  uploadType,
  allowMultiple,
  disableProgressbar,
  showCompleted,
  label,
  onUploadFinish,
  onUploadError,
  onUploadPercentChange,
}: FileUploaderProps) => {
  const controller = useRef<AbortController | null>(null);
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [isPaused, setIsPaused] = useState(false);
  useEffect(() => () => controller.current?.abort(), []);
  const [percentCompleted, setPercentCompleted] = useState<number | null>(null);
  const [elementId] = useState(uniqueId("FileUploader-"));
  const [dragCounter, setDragCounter] = useState(0);
  const isUploading = percentCompleted !== null;

  const handleError = useCallback(
    (error: unknown) => {
      onUploadError?.(error);
    },
    [onUploadError],
  );

  const addFiles = useCallback(
    (files: File[]) => {
      onUploadError?.(null);

      controller.current = new AbortController();
      const signal = controller.current.signal;
      setPercentCompleted(0);
      setIsPaused(false);
      setPendingFiles(files);
      const run = async () => {
        const uploadedFiles: UploadedFile[] = [];
        let remaining = files;
        try {
          for (const [index, file] of files.entries()) {
            const handleUploadProgress = (progressEvent: ProgressEvent) => {
              const fileSize = file.size || 0;
              const fraction = fileSize ? progressEvent.loaded / fileSize : 0;
              const clampedFraction = Math.min(1, fraction);
              setPercentCompleted(
                Math.min(
                  99,
                  ((uploadedFiles.length + clampedFraction) * 100) /
                    files.length,
                ),
              );
            };

            const uploadedFile = await FileService.uploadFile(
              file,
              uploadType,
              handleUploadProgress,
              signal,
            );

            uploadedFiles.push(uploadedFile);
            remaining = files.slice(index + 1);
            setPendingFiles(remaining);
          }

          setPercentCompleted(null);
          onUploadFinish?.(uploadedFiles);
        } catch (error) {
          setPercentCompleted(null);
          setPendingFiles(remaining);
          if (uploadedFiles.length) onUploadFinish?.(uploadedFiles);
          if (error instanceof Error && error.name === "AbortError")
            setIsPaused(true);
          else handleError(error);
        }
      };
      run();
    },
    [
      handleError,
      uploadType,
      setPercentCompleted,
      onUploadFinish,
      onUploadError,
    ],
  );

  useEffect(() => {
    onUploadPercentChange?.(percentCompleted);
  }, [percentCompleted, onUploadPercentChange]);

  const UploadEvents = {
    onClick: (event: React.MouseEvent) => {
      if (isUploading) {
        event.preventDefault();
        event.stopPropagation();
      }
    },

    onDragEnter: (event: React.DragEvent) => {
      if (isUploading) {
        return;
      }
      setDragCounter((dragCounter) => dragCounter + 1);
    },

    onDragLeave: (event: React.DragEvent) => {
      if (isUploading) {
        return;
      }
      setDragCounter((dragCounter) => Math.max(0, dragCounter - 1));
    },

    onDragOver: (event: React.DragEvent) => {
      if (isUploading) {
        return;
      }
      event.preventDefault();
    },

    onDrop: (event: React.DragEvent) => {
      event.preventDefault();
      if (isUploading) {
        return;
      }
      setDragCounter(0);
      if (!event.dataTransfer.files.length) {
        window.alert("Only files are supported.");
      }
      if (!allowMultiple && event.dataTransfer.files.length > 1) {
        window.alert("Cannot select multiple files.");
      }
      addFiles([...event.dataTransfer.files]);
    },

    onFileChange: (event: React.ChangeEvent<HTMLInputElement>) => {
      if (isUploading) {
        return;
      }
      const input = event.currentTarget as HTMLInputElement;
      if (!input.files) {
        return;
      }
      addFiles(allowMultiple ? [...input.files] : [input.files[0]]);
    },
  };

  return (
    <div className="FileUploader">
      <input
        multiple={allowMultiple}
        className="FileUploader--input"
        id={elementId}
        type="file"
        onChange={(event) => UploadEvents.onFileChange(event)}
      />
      <label
        htmlFor={elementId}
        className={`FileUploader--dropArea ${dragCounter ? "active" : ""}`}
        onClick={(event) => UploadEvents.onClick(event)}
        onDragEnter={(event) => UploadEvents.onDragEnter(event)}
        onDragLeave={(event) => UploadEvents.onDragLeave(event)}
        onDragOver={(event) => UploadEvents.onDragOver(event)}
        onDrop={(event) => UploadEvents.onDrop(event)}
      >
        {isUploading && !disableProgressbar ? (
          <>
            <ProgressBar
              title="Uploading…"
              percentCompleted={percentCompleted}
            />
          </>
        ) : showCompleted && !disableProgressbar ? (
          <ProgressBar
            title="Upload is completed."
            percentCompleted={100}
            complete={true}
          />
        ) : label ? (
          label
        ) : allowMultiple ? (
          <>Drop files here, or click on this box.</>
        ) : (
          <>Drop a file here, or click on this box.</>
        )}
      </label>
      {isUploading && (
        <button type="button" onClick={() => controller.current?.abort()}>
          Pause upload
        </button>
      )}
      {!isUploading && pendingFiles.length > 0 && (
        <div>
          {isPaused && <p>Upload paused.</p>}
          <button type="button" onClick={() => addFiles(pendingFiles)}>
            Resume upload
          </button>
          <p>
            After refreshing, select the same file to continue its saved upload.
          </p>
        </div>
      )}
    </div>
  );
};

export { FileUploader };
