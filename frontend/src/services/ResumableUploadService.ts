import { API_URL } from "src/constants";
import type { UploadedFile, UploadType } from "src/services/FileService";
import { StorageService } from "src/services/StorageService";
import {
  authHeaders,
  isUploadFailure,
  parseBody,
  sendXhr,
  sniffContentType,
} from "src/services/uploadTransport";
import { useUser } from "src/stores/user";

interface UploadSession {
  id: number;
  offset: number;
  size: number;
  chunk_size: number;
  url: string | null;
  headers: Record<string, string>;
  uploaded_file: UploadedFile | null;
}

const request = async <T>(
  url: string,
  token: string | null,
  signal?: AbortSignal,
  body?: unknown,
): Promise<T> => {
  const response = await fetch(url, {
    method: body === undefined ? "GET" : "POST",
    signal,
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok)
    throw { status: response.status, body: parseBody(await response.text()) };
  return response.json();
};

const storageKey = async (file: File, type: UploadType): Promise<string> => {
  const sample = new Blob([
    file.slice(0, 65536),
    file.slice(Math.max(0, file.size - 65536)),
  ]);
  const digest = await crypto.subtle.digest(
    "SHA-256",
    await sample.arrayBuffer(),
  );
  const fingerprint = Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  return `resumable-upload-v1:${useUser.getState().user?.id ?? "anonymous"}:${type}:${file.name}:${file.size}:${file.lastModified}:${fingerprint}`;
};

const readId = (key: string): number | null => {
  try {
    const raw = StorageService.getItem(key);
    const id = raw ? Number(raw) : NaN;
    return Number.isSafeInteger(id) && id > 0 ? id : null;
  } catch {
    return null;
  }
};
const saveId = (key: string, id: number | null) => {
  try {
    if (id === null) StorageService.removeItem(key);
    else StorageService.setItem(key, String(id));
  } catch {
    /* Continue without cross-page persistence when storage is disabled. */
  }
};

const backoff = (attempt: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const abort = () => {
      clearTimeout(timer);
      reject(new DOMException("Upload paused", "AbortError"));
    };
    const timer = setTimeout(
      () => {
        signal?.removeEventListener("abort", abort);
        resolve();
      },
      500 * 2 ** attempt,
    );
    if (signal?.aborted) abort();
    else signal?.addEventListener("abort", abort, { once: true });
  });

const sendResumableUpload = async (
  file: File,
  type: UploadType,
  token: string | null,
  onProgress?: (event: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<UploadedFile | null> => {
  const key = await storageKey(file, type);
  signal?.throwIfAborted();
  let id = readId(key);
  let session: UploadSession | null = null;
  if (id !== null) {
    try {
      session = await request<UploadSession>(
        `${API_URL}/uploads/${id}/resume/`,
        token,
        signal,
      );
    } catch (error) {
      if (!isUploadFailure(error) || ![404, 410].includes(error.status))
        throw error;
      saveId(key, null);
      id = null;
    }
  }
  if (id === null) {
    try {
      session = await request<UploadSession>(
        `${API_URL}/uploads/resumable/`,
        token,
        signal,
        {
          filename: file.name,
          upload_type: type,
          size: file.size,
          content_type:
            (await sniffContentType(file)) ||
            file.type ||
            "application/octet-stream",
        },
      );
    } catch (error) {
      // Preserve the single-request workflow during rolling deployments and
      // where direct bucket uploads have explicitly been disabled.
      if (isUploadFailure(error) && [404, 405, 409].includes(error.status))
        return null;
      throw error;
    }
    id = session.id;
    saveId(key, id);
  }
  const report = (loaded: number) =>
    onProgress?.(
      new ProgressEvent("progress", {
        loaded,
        total: file.size,
        lengthComputable: true,
      }),
    );
  let failures = 0;
  while (true) {
    signal?.throwIfAborted();
    try {
      if (!session)
        session = await request<UploadSession>(
          `${API_URL}/uploads/${id}/resume/`,
          token,
          signal,
        );
      if (session.uploaded_file) {
        saveId(key, null);
        return session.uploaded_file;
      }
      if (
        session.size !== file.size ||
        session.chunk_size <= 0 ||
        session.offset > file.size
      )
        throw new Error("This upload does not match the selected file.");
      report(session.offset);
      if (session.offset === file.size) {
        const uploaded = await request<UploadedFile>(
          `${API_URL}/uploads/${id}/complete/`,
          token,
          signal,
          {},
        );
        saveId(key, null);
        return uploaded;
      }
      if (!session.url) throw new Error("Upload session has no chunk URL.");
      const offset = session.offset;
      await sendXhr(
        "PUT",
        session.url,
        file.slice(offset, offset + session.chunk_size),
        {
          ...session.headers,
          ...(session.url.startsWith("/") ? authHeaders(token) : {}),
        },
        (event) => report(Math.min(file.size, offset + event.loaded)),
        signal,
      );
      failures = 0;
      session = null; // Reconcile against server progress before every part.
    } catch (error) {
      if (
        (error instanceof Error && error.name === "AbortError") ||
        (isUploadFailure(error) &&
          ![0, 403, 408, 409, 429, 500, 502, 503, 504].includes(
            error.status,
          )) ||
        failures >= 3
      )
        throw error;
      session = null;
      await backoff(failures++, signal);
    }
  }
};

export { sendResumableUpload };
