import { uploadsRetrieve } from "src/client";
import type { UploadedFileNested as UploadedFile } from "src/client";
import { API_URL } from "src/constants";
import { AuthService } from "src/services/AuthService";
import { sendResumableUpload } from "src/services/ResumableUploadService";
import {
  authHeaders,
  isUploadFailure,
  parseBody,
  sendXhr,
  sniffContentType,
} from "src/services/uploadTransport";
import type { UploadFailure } from "src/services/uploadTransport";

enum UploadType {
  UserPicture = "up",
  LevelCover = "lb",
  LevelScreenshot = "ls",
  LevelFile = "lf",
  Attachment = "at",
}

const getFileById = async (fileId: number): Promise<UploadedFile> => {
  const { data } = await uploadsRetrieve({
    path: { id: `${fileId}` },
    throwOnError: true,
  });
  return data;
};

interface PresignedUpload {
  id: number;
  url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
}

const sendDirectUpload = (
  file: File,
  type: UploadType,
  token: string | null,
  onUploadProgress?: (progressEvent: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<UploadedFile> => {
  const formData = new FormData();
  formData.append("content", file);
  formData.append("upload_type", type);
  return sendXhr(
    "POST",
    `${API_URL}/uploads/`,
    formData,
    authHeaders(token),
    onUploadProgress,
    signal,
  ) as Promise<UploadedFile>;
};

const reserveUpload = async (
  file: File,
  type: UploadType,
  token: string | null,
  signal?: AbortSignal,
): Promise<PresignedUpload | null> => {
  const contentType =
    (await sniffContentType(file)) || file.type || "application/octet-stream";

  const response = await fetch(`${API_URL}/uploads/presign/`, {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      upload_type: type,
      content_type: contentType,
      size: file.size,
    }),
  });

  if (response.status === 409) {
    return null;
  }
  if (!response.ok) {
    throw {
      status: response.status,
      body: parseBody(await response.text()),
    } satisfies UploadFailure;
  }
  return response.json();
};

const sendPresignedUpload = async (
  file: File,
  reserved: PresignedUpload,
  token: string | null,
  onUploadProgress?: (progressEvent: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<UploadedFile> => {
  await sendXhr(
    reserved.method,
    reserved.url,
    file,
    reserved.headers,
    onUploadProgress,
    signal,
  );

  const response = await fetch(`${API_URL}/uploads/${reserved.id}/confirm/`, {
    method: "POST",
    signal,
    headers: authHeaders(token),
  });
  if (!response.ok) {
    throw {
      status: response.status,
      body: parseBody(await response.text()),
    } satisfies UploadFailure;
  }
  return response.json();
};

const sendUpload = async (
  file: File,
  type: UploadType,
  token: string | null,
  onUploadProgress?: (progressEvent: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<UploadedFile> => {
  if (type === UploadType.LevelFile || file.size >= 5 * 1024 * 1024) {
    const resumed = await sendResumableUpload(
      file,
      type,
      token,
      onUploadProgress,
      signal,
    );
    if (resumed) return resumed;
  }
  const reserved = await reserveUpload(file, type, token, signal);
  if (!reserved) {
    return sendDirectUpload(file, type, token, onUploadProgress, signal);
  }
  return sendPresignedUpload(file, reserved, token, onUploadProgress, signal);
};

const uploadFile = async (
  file: File,
  type: UploadType,
  onUploadProgress?: (progressEvent: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<UploadedFile> => {
  try {
    return await sendUpload(
      file,
      type,
      AuthService.getAccessToken(),
      onUploadProgress,
      signal,
    );
  } catch (failure) {
    // The XHR path bypasses authFetch, so refresh and retry once on a stale
    // access token, mirroring the fetch wrapper's behaviour.
    if (isUploadFailure(failure) && failure.status === 401) {
      const token = await AuthService.getNewAccessToken();
      return sendUpload(file, type, token, onUploadProgress, signal).catch(
        (retryFailure) => {
          throw isUploadFailure(retryFailure)
            ? retryFailure.body
            : retryFailure;
        },
      );
    }
    // Preserve the original rejection shape (parsed body or network Error).
    throw isUploadFailure(failure) ? failure.body : failure;
  }
};

const FileService = {
  getFileById,
  uploadFile,
};

export type { UploadedFile };
export { UploadType, FileService };
