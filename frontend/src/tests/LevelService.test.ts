import { levelsPartialUpdate } from "src/client";
import { LevelService } from "src/services/LevelService";
import { expect, test, vi } from "vitest";

vi.mock("src/client", () => ({ levelsPartialUpdate: vi.fn() }));

test("updates retain false disclosure and cleared optional collections", async () => {
  vi.mocked(levelsPartialUpdate).mockResolvedValue({ data: {} } as never);
  await LevelService.update(1, {
    has_creative_ai: false,
    external_links: [],
    tag_ids: [],
    file_id: undefined,
  });
  expect(levelsPartialUpdate).toHaveBeenCalledWith({
    path: { id: 1 },
    body: { has_creative_ai: false, external_links: [], tag_ids: [] },
    throwOnError: true,
  });
});
