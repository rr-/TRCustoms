import { webcrypto } from "node:crypto";
import { AuthService } from "src/services/AuthService";
import { FileService, UploadType } from "src/services/FileService";
import { StorageService, STORAGE_PREFIX } from "src/services/StorageService";
import * as transport from "src/services/uploadTransport";
import { beforeEach, expect, test, vi } from "vitest";

const file = () =>
  new File(
    [new Uint8Array([0x50, 0x4b, 0x03, 0x04, 5, 6, 7, 8])],
    "level.zip",
    { type: "application/zip", lastModified: 1 },
  );
const uploaded = {
  id: 8,
  size: 8,
  upload_type: "lf",
  url: "/files/8.zip",
  md5sum: null,
};
const state = (offset: number) => ({
  id: 8,
  offset,
  size: 8,
  chunk_size: 4,
  url: offset < 8 ? `/api/uploads/8/chunk/?offset=${offset}` : null,
  headers: {},
  uploaded_file: null,
});
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

beforeEach(() => {
  vi.stubGlobal("crypto", webcrypto);
  vi.spyOn(AuthService, "getAccessToken").mockReturnValue("test-token");
  const keys = Array.from({ length: localStorage.length }, (_, i) =>
    localStorage.key(i),
  );
  for (const key of keys) {
    if (key?.includes("resumable-upload-v1:"))
      StorageService.removeItem(key.replace(STORAGE_PREFIX, ""));
  }
});

test("uploads only remaining chunks and reports progress for the whole file", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(state(0)))
    .mockResolvedValueOnce(json(state(4)))
    .mockResolvedValueOnce(json(state(8)))
    .mockResolvedValueOnce(json(uploaded));
  vi.stubGlobal("fetch", fetcher);
  const chunks: number[][] = [];
  vi.spyOn(transport, "sendXhr").mockImplementation(
    async (_method, _url, body, _headers, progress) => {
      chunks.push(
        Array.from(new Uint8Array(await (body as Blob).arrayBuffer())),
      );
      progress?.(
        new ProgressEvent("progress", {
          loaded: 4,
          total: 4,
          lengthComputable: true,
        }),
      );
      return {};
    },
  );
  const progress = vi.fn();
  const result = await FileService.uploadFile(
    file(),
    UploadType.LevelFile,
    progress,
  );
  expect(result).toEqual(uploaded);
  expect(chunks).toEqual([
    [0x50, 0x4b, 0x03, 0x04],
    [5, 6, 7, 8],
  ]);
  expect(progress.mock.calls.map(([event]) => event.loaded)).toContain(8);
  expect(fetcher.mock.calls.at(-1)?.[0]).toBe("/api/uploads/8/complete/");
});

test("reselecting the same file resumes the saved session after a pause", async () => {
  const fetcher = vi.fn().mockResolvedValueOnce(json(state(0)));
  vi.stubGlobal("fetch", fetcher);
  const send = vi
    .spyOn(transport, "sendXhr")
    .mockRejectedValueOnce(new DOMException("Paused", "AbortError"));
  await expect(
    FileService.uploadFile(file(), UploadType.LevelFile),
  ).rejects.toHaveProperty("name", "AbortError");
  fetcher
    .mockResolvedValueOnce(json(state(4)))
    .mockResolvedValueOnce(json(state(8)))
    .mockResolvedValueOnce(json(uploaded));
  send.mockResolvedValue({});
  expect(await FileService.uploadFile(file(), UploadType.LevelFile)).toEqual(
    uploaded,
  );
  expect(fetcher.mock.calls[1][0]).toBe("/api/uploads/8/resume/");
  expect(send.mock.calls[1][1]).toBe("/api/uploads/8/chunk/?offset=4");
  expect(
    fetcher.mock.calls.filter(([url]) => url === "/api/uploads/resumable/"),
  ).toHaveLength(1);
});

test("a lost chunk response reconciles progress instead of retransmitting it", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(json(state(0)))
      .mockResolvedValueOnce(json(state(4)))
      .mockResolvedValueOnce(json(state(8)))
      .mockResolvedValueOnce(json(uploaded)),
  );
  const send = vi
    .spyOn(transport, "sendXhr")
    .mockRejectedValueOnce(new Error("Connection lost after upload"))
    .mockResolvedValue({});
  expect(await FileService.uploadFile(file(), UploadType.LevelFile)).toEqual(
    uploaded,
  );
  expect(send.mock.calls.map((call) => call[1])).toEqual([
    "/api/uploads/8/chunk/?offset=0",
    "/api/uploads/8/chunk/?offset=4",
  ]);
});

test("expired tokens refresh without starting the upload over", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(state(0)))
    .mockResolvedValueOnce(json(state(4)))
    .mockResolvedValueOnce(json(state(8)))
    .mockResolvedValueOnce(json(uploaded));
  vi.stubGlobal("fetch", fetcher);
  vi.spyOn(transport, "sendXhr")
    .mockRejectedValueOnce({ status: 401, body: { detail: "Expired" } })
    .mockResolvedValue({});
  vi.spyOn(AuthService, "getNewAccessToken").mockResolvedValue("renewed-token");
  expect(await FileService.uploadFile(file(), UploadType.LevelFile)).toEqual(
    uploaded,
  );
  expect(fetcher.mock.calls[1][0]).toBe("/api/uploads/8/resume/");
  expect(fetcher.mock.calls[1][1].headers["X-Access-Token"]).toBe(
    "Bearer renewed-token",
  );
});

test("direct S3 chunks never receive the application access token", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(
        json({
          ...state(0),
          chunk_size: 8,
          url: "https://bucket.example/part?signature=x",
        }),
      )
      .mockResolvedValueOnce(json(state(8)))
      .mockResolvedValueOnce(json(uploaded)),
  );
  const send = vi.spyOn(transport, "sendXhr").mockResolvedValue({});
  await FileService.uploadFile(file(), UploadType.LevelFile);
  expect(send.mock.calls[0][3]).toEqual({});
});
