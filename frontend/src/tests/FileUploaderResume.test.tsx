import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FileUploader } from "src/components/common/FileUploader";
import { FileService, UploadType } from "src/services/FileService";
import { expect, test, vi } from "vitest";

test("pause and resume retain the selected file", async () => {
  const finish = vi.fn();
  const upload = vi
    .spyOn(FileService, "uploadFile")
    .mockImplementationOnce(
      (_file, _type, _progress, signal) =>
        new Promise((_resolve, reject) => {
          signal?.addEventListener("abort", () =>
            reject(new DOMException("Paused", "AbortError")),
          );
        }),
    )
    .mockResolvedValue({ id: 1 } as never);
  const { container } = render(
    <FileUploader uploadType={UploadType.LevelFile} onUploadFinish={finish} />,
  );
  const selected = new File(["level"], "level.zip");
  fireEvent.change(container.querySelector("input[type=file]")!, {
    target: { files: [selected] },
  });
  await userEvent.click(
    await screen.findByRole("button", { name: "Pause upload" }),
  );
  expect(await screen.findByText("Upload paused.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Resume upload" }));
  await waitFor(() => expect(finish).toHaveBeenCalledWith([{ id: 1 }]));
  expect(upload.mock.calls.map((call) => call[0])).toEqual([
    selected,
    selected,
  ]);
});
