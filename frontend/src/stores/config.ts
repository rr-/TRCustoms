import type { Config } from "src/services/ConfigService";
import { ConfigService } from "src/services/ConfigService";
import { useSettings } from "src/stores/settings";
import { create } from "zustand";

const defaultConfig: Config = {
  countries: [],
  tags: [],
  genres: [],
  engines: [],
  durations: [],
  difficulties: [],
  rating_questions: [],
  limits: {
    markdown_fields: {
      review_text: null,
      level_description: null,
      user_bio: null,
      news_text: null,
      walkthrough_text: null,
      message_text: null,
    },
    min_tags: 0,
    max_tags: 0,
    min_genres: 0,
    max_genres: 0,
    min_screenshots: 0,
    max_screenshots: 0,
    min_showcase_links: 0,
    max_showcase_links: 0,
    min_authors: 0,
    max_authors: 0,
    max_tag_length: 0,
    max_release_delay_days: 0,
  },
  stats: {
    total_levels: 0,
    total_ratings: 0,
    total_reviews: 0,
    total_downloads: 0,
    total_walkthroughs: 0,
    ratings: [],
    walkthroughs: {
      video_and_text: 0,
      video: 0,
      text: 0,
      none: 0,
    },
  },
  global_message: null,
  global_message_revision: null,
  server_date: new Date().toISOString().slice(0, 10),
  administrator: null,
  features: {
    messages: false,
  },
};

interface ConfigState {
  config: Config;
  isLoaded: boolean;
  refetchConfig: () => Promise<void>;
}

let configRequestId = 0;

const useConfig = create<ConfigState>((set) => ({
  config: defaultConfig,
  isLoaded: false,

  refetchConfig: async (): Promise<void> => {
    const requestId = ++configRequestId;
    const hideCreativeAi = useSettings.getState().hideCreativeAi;
    try {
      const config = await ConfigService.getConfig();
      if (
        requestId !== configRequestId ||
        hideCreativeAi !== useSettings.getState().hideCreativeAi
      )
        return;
      set({ config, isLoaded: true });
    } catch (error) {
      if (requestId !== configRequestId) return;
      // Keep the last-known (or default) config rather than letting an
      // unhandled rejection escape; the app degrades to empty tags/genres.
      console.error("Failed to load site config", error);
      set({ isLoaded: true });
    }
  },
}));

export type { ConfigState };
export { useConfig, defaultConfig };
