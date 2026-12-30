const SIGNATURES: Array<[number[], string]> = [
  [[0x50, 0x4b, 0x03, 0x04], "application/zip"],
  [[0x50, 0x4b, 0x05, 0x06], "application/zip"],
  [[0x50, 0x4b, 0x07, 0x08], "application/zip"],
  [[0x89, 0x50, 0x4e, 0x47], "image/png"],
  [[0xff, 0xd8, 0xff], "image/jpeg"],
];

const sniffContentType = async (file: File): Promise<string | null> => {
  const head = new Uint8Array(await file.slice(0, 4).arrayBuffer());
  for (const [signature, contentType] of SIGNATURES) {
    if (signature.every((byte, index) => head[index] === byte)) {
      return contentType;
    }
  }
  return null;
};

// A failed upload response, carrying the status so the caller can decide to
// refresh-and-retry; body preserves the original parsed error for callers.
interface UploadFailure {
  status: number;
  body: unknown;
}

const isUploadFailure = (value: unknown): value is UploadFailure =>
  typeof value === "object" && value !== null && "status" in value;

const parseBody = (text: string): unknown => {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
};

// Uploads use XMLHttpRequest so they can report upload progress, which the
// fetch-based generated client cannot do.
const sendXhr = (
  method: string,
  url: string,
  body: XMLHttpRequestBodyInit,
  headers: Record<string, string>,
  onUploadProgress?: (progressEvent: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<unknown> => {
  return new Promise<unknown>((resolve, reject) => {
    signal?.throwIfAborted();
    const xhr = new XMLHttpRequest();
    const abort = () => xhr.abort();
    const cleanup = () => signal?.removeEventListener("abort", abort);
    signal?.addEventListener("abort", abort, { once: true });
    xhr.open(method, url);
    for (const [name, value] of Object.entries(headers)) {
      xhr.setRequestHeader(name, value);
    }
    if (onUploadProgress) {
      xhr.upload.onprogress = onUploadProgress;
    }
    xhr.onload = () => {
      cleanup();
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parseBody(xhr.responseText));
      } else {
        reject({
          status: xhr.status,
          body: parseBody(xhr.responseText),
        } satisfies UploadFailure);
      }
    };
    xhr.onerror = () => {
      cleanup();
      reject(new Error("Network error during upload"));
    };
    xhr.onabort = () => {
      cleanup();
      reject(new DOMException("Upload paused", "AbortError"));
    };
    xhr.send(body);
  });
};

const authHeaders = (token: string | null): Record<string, string> =>
  token ? { "X-Access-Token": `Bearer ${token}` } : {};

export type { UploadFailure };
export { isUploadFailure, parseBody, sendXhr, authHeaders, sniffContentType };
