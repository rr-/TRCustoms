import { QueryClient } from "@tanstack/react-query";
import { QueryClientProvider } from "@tanstack/react-query";
import { act } from "@testing-library/react";
import { render } from "@testing-library/react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { LevelForm } from "src/components/forms/LevelForm";
import { UploadType } from "src/services/FileService";
import type { LevelDetails } from "src/services/LevelService";
import { LevelService } from "src/services/LevelService";
import { StorageService } from "src/services/StorageService";
import type { UserDetails } from "src/services/UserService";
import { defaultConfig } from "src/stores/config";
import { useConfig } from "src/stores/config";
import { useUser } from "src/stores/user";
import { afterEach } from "vitest";
import { beforeEach } from "vitest";
import { describe } from "vitest";
import { expect } from "vitest";
import { test } from "vitest";
import { vi } from "vitest";

interface PickerProps {
  uploadType: UploadType;
  onChange: (ids: number[]) => void;
  fileIds?: number[];
}

const MockPicker = ({ uploadType, onChange, fileIds }: PickerProps) => {
  const [uploaded, setUploaded] = useState(!!fileIds?.length);
  return (
    <button
      type="button"
      onClick={() => {
        setUploaded(true);
        onChange([42]);
      }}
    >
      {uploaded ? "Uploaded" : "Upload"} {uploadType}
    </button>
  );
};

vi.mock("src/components/common/PicturePicker", () => ({
  PicturePicker: (props: PickerProps) => <MockPicker {...props} />,
}));
vi.mock("src/components/common/FilePicker", () => ({
  FilePicker: (props: PickerProps) => <MockPicker {...props} />,
}));

const completeBasicInformation = async () => {
  await userEvent.type(screen.getByLabelText(/Name/), "My level");
  await userEvent.type(screen.getByLabelText(/Description/), "My description");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
};

const completeClassification = async () => {
  await userEvent.selectOptions(screen.getByLabelText(/Engine/), "1");
  await userEvent.selectOptions(screen.getByLabelText(/Difficulty/), "1");
  await userEvent.selectOptions(screen.getByLabelText(/Duration/), "1");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
};

const goToRelease = async () => {
  await completeBasicInformation();
  await completeClassification();
  await userEvent.click(screen.getByRole("button", { name: "Upload lb" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
};

const wrapper = ({ children }: { children: ReactNode }) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
};

const makeLevel = (releaseDate: string) =>
  ({
    id: 1,
    name: "Test level",
    genres: [],
    tags: [],
    authors: [],
    screenshots: [],
    external_links: [],
    release_date: releaseDate,
  }) as unknown as LevelDetails;

describe("LevelForm", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useUser.setState({ user: null });
    for (const id of ["anonymous", "1", "2"]) {
      StorageService.removeItem(`level-upload-draft-v1:${id}`);
    }
    useConfig.setState({
      config: {
        ...defaultConfig,
        server_date: "2026-10-12",
        engines: [
          {
            id: 1,
            name: "TR4",
            level_count: 0,
            created: null,
            last_updated: null,
          },
        ],
        difficulties: [
          {
            id: 1,
            name: "Easy",
            position: 0,
            created: null,
            last_updated: null,
          },
        ],
        durations: [
          {
            id: 1,
            name: "Short",
            position: 0,
            created: null,
            last_updated: null,
          },
        ],
        limits: {
          ...defaultConfig.limits,
          max_release_delay_days: 7,
          max_screenshots: 3,
        },
      },
      refetchConfig: vi.fn(),
    });
  });

  afterEach(() => {
    useUser.setState({ user: null });
  });

  test("renders the create form", () => {
    render(<LevelForm />, { wrapper });
    expect(screen.getByLabelText(/Name/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeInTheDocument();
  });

  test("blocks submit and shows required errors when empty", async () => {
    const create = vi.spyOn(LevelService, "create");
    render(<LevelForm />, { wrapper });

    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      (await screen.findAllByText(/This field is required/)).length,
    ).toBeGreaterThan(0);
    expect(create).not.toHaveBeenCalled();
  });

  test("entering release details does not submit or show untouched field errors", async () => {
    const create = vi.spyOn(LevelService, "create");
    render(<LevelForm />, { wrapper });
    await completeBasicInformation();
    await completeClassification();
    await userEvent.click(screen.getByRole("button", { name: "Upload lb" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload ls" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      screen.getByRole("button", { name: "Submit for approval" }),
    ).toBeVisible();
    expect(
      screen.queryByText("This field is required."),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Please select Yes or No."),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Please review the errors above."),
    ).not.toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();

    await userEvent.click(
      screen.getByRole("button", { name: "Submit for approval" }),
    );
    expect(await screen.findByText("This field is required.")).toBeVisible();
    expect(screen.getByText("Please select Yes or No.")).toBeVisible();
    expect(create).not.toHaveBeenCalled();
  });

  test("offers release dates up to the delay limit", async () => {
    render(<LevelForm />, { wrapper });

    await goToRelease();

    const select = screen.getByLabelText(/Release date/) as HTMLSelectElement;
    const values = Array.from(select.options, (option) => option.value);
    expect(values.filter(Boolean)).toEqual([
      "2026-10-12",
      "2026-10-13",
      "2026-10-14",
      "2026-10-15",
      "2026-10-16",
      "2026-10-17",
      "2026-10-18",
      "2026-10-19",
    ]);
    expect(select.options[1].textContent).toBe("Today, once approved");
    expect(select.value).toBe("2026-10-12");
  });

  test("keeps a scheduled level's release date editable", () => {
    const level = makeLevel("2026-10-15");
    render(<LevelForm level={level} />, { wrapper });

    const select = screen.getByLabelText(/Release date/) as HTMLSelectElement;
    expect(select.value).toBe("2026-10-15");
  });

  test("hides the release date once the level is out", () => {
    const level = makeLevel("2026-10-01");
    render(<LevelForm level={level} />, { wrapper });

    expect(screen.queryByLabelText(/Release date/)).not.toBeInTheDocument();
  });
  test("preserves fields and uploads when revisiting completed steps", async () => {
    render(<LevelForm />, { wrapper });
    expect(
      screen.getByRole("button", { name: "Release Details" }),
    ).toBeDisabled();
    await goToRelease();
    await userEvent.click(screen.getByRole("button", { name: "Showcase" }));
    expect(screen.getByRole("button", { name: "Uploaded lb" })).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", { name: "Basic Information" }),
    );
    expect(screen.getByLabelText(/Name/)).toHaveValue("My level");
    expect(screen.getByLabelText(/Description/)).toHaveValue("My description");
  });

  test.each(["Yes", "No"])(
    "requires AI disclosure and submits %s as a boolean",
    async (answer) => {
      const create = vi
        .spyOn(LevelService, "create")
        .mockResolvedValue(makeLevel("2026-10-12"));
      render(<LevelForm />, { wrapper });
      await goToRelease();
      await userEvent.click(screen.getByRole("button", { name: "Upload lf" }));
      await userEvent.click(
        screen.getByRole("button", { name: "Submit for approval" }),
      );
      expect(create).not.toHaveBeenCalled();
      expect(await screen.findByText("Please select Yes or No.")).toBeVisible();
      await userEvent.click(screen.getByRole("radio", { name: answer }));
      expect(screen.getByRole("radio", { name: answer })).toBeChecked();
      if (answer === "Yes")
        expect(screen.getByText(/label will appear/)).toBeVisible();
      else
        expect(screen.queryByText(/label will appear/)).not.toBeInTheDocument();
      await userEvent.click(
        screen.getByRole("button", { name: "Submit for approval" }),
      );
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          has_creative_ai: answer === "Yes",
          cover_id: 42,
          file_id: 42,
        }),
      );
    },
  );

  test("shows server errors on their corresponding step", async () => {
    vi.spyOn(LevelService, "create").mockRejectedValue({
      name: ["That name is taken"],
    });
    render(<LevelForm />, { wrapper });
    await goToRelease();
    await userEvent.click(screen.getByRole("button", { name: "Upload lf" }));
    await userEvent.click(screen.getByRole("radio", { name: "No" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Submit for approval" }),
    );
    expect(await screen.findByText("That name is taken.")).toBeVisible();
    expect(screen.getByLabelText(/Name/)).toBeVisible();
  });
  test("restores incomplete values after remounting", async () => {
    const view = render(<LevelForm />, { wrapper });
    await userEvent.type(screen.getByLabelText(/Name/), "Unfinished level");
    view.unmount();
    render(<LevelForm />, { wrapper });
    expect(screen.getByLabelText(/Name/)).toHaveValue("Unfinished level");
  });

  test("restores the current step, disclosure, and completed uploads", async () => {
    const view = render(<LevelForm />, { wrapper });
    await completeBasicInformation();
    await completeClassification();
    await userEvent.click(screen.getByRole("button", { name: "Upload lb" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload ls" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload lf" }));
    await userEvent.click(screen.getByRole("radio", { name: "Yes" }));
    view.unmount();

    render(<LevelForm />, { wrapper });
    expect(
      screen.getByRole("button", { name: "Submit for approval" }),
    ).toBeVisible();
    expect(screen.getByRole("radio", { name: "Yes" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Uploaded lf" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Showcase" }));
    expect(screen.getByRole("button", { name: "Uploaded lb" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Uploaded ls" })).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", { name: "Classification" }),
    );
    expect(screen.getByLabelText(/Engine/)).toHaveValue("1");
    await userEvent.click(
      screen.getByRole("button", { name: "Basic Information" }),
    );
    expect(screen.getByLabelText(/Name/)).toHaveValue("My level");
    expect(screen.getByLabelText(/Description/)).toHaveValue("My description");
  });

  test("clears the draft only after a successful submission", async () => {
    const create = vi
      .spyOn(LevelService, "create")
      .mockRejectedValueOnce({ name: ["That name is taken"] })
      .mockResolvedValue(makeLevel("2026-10-12"));
    render(<LevelForm />, { wrapper });
    await goToRelease();
    await userEvent.click(screen.getByRole("button", { name: "Upload lf" }));
    await userEvent.click(screen.getByRole("radio", { name: "No" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Submit for approval" }),
    );
    expect(
      StorageService.getItem("level-upload-draft-v1:anonymous"),
    ).not.toBeNull();
    await userEvent.click(
      screen.getByRole("button", { name: "Release Details" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Submit for approval" }),
    );
    expect(create).toHaveBeenCalledTimes(2);
    expect(
      StorageService.getItem("level-upload-draft-v1:anonymous"),
    ).toBeNull();
  });

  test.each([
    "{",
    JSON.stringify({ values: { name: 123 }, activeStep: 3, furthestStep: 3 }),
    JSON.stringify({ values: {}, activeStep: 99, furthestStep: 99 }),
  ])("ignores malformed drafts: %s", (draft) => {
    StorageService.setItem("level-upload-draft-v1:anonymous", draft);
    render(<LevelForm />, { wrapper });
    expect(screen.getByLabelText(/Name/)).toHaveValue("");
    expect(screen.getByRole("button", { name: "Next" })).toBeVisible();
  });

  test("keeps drafts separate for each account", async () => {
    useUser.setState({
      user: { id: 1, username: "First user" } as UserDetails,
    });
    render(<LevelForm />, { wrapper });
    await userEvent.type(screen.getByLabelText(/Name/), "First user's level");
    act(() =>
      useUser.setState({
        user: { id: 2, username: "Second user" } as UserDetails,
      }),
    );
    expect(screen.getByLabelText(/Name/)).toHaveValue("");
    act(() =>
      useUser.setState({
        user: { id: 1, username: "First user" } as UserDetails,
      }),
    );
    expect(screen.getByLabelText(/Name/)).toHaveValue("First user's level");
  });
});
