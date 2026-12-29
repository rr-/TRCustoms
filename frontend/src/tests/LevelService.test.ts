import * as client from "src/client";
import { LevelService } from "src/services/LevelService";
import { expect, test, vi } from "vitest";

test("updates retain false disclosure and cleared optional collections", async () => {
  const update = vi
    .spyOn(client, "levelsPartialUpdate")
    .mockResolvedValue({ data: {} } as never);
  await LevelService.update(1, {
    has_creative_ai: false,
    external_links: [],
    tag_ids: [],
    file_id: undefined,
  });
  expect(update).toHaveBeenCalledWith({
    path: { id: 1 },
    body: { has_creative_ai: false, external_links: [], tag_ids: [] },
    throwOnError: true,
  });
});
