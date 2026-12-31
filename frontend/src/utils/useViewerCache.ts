import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useConfig } from "src/stores/config";
import { useUser } from "src/stores/user";

// Authorship exceptions and staff visibility make cached catalogue results
// depend on the viewer, even when the browser preference stays unchanged.
const useViewerCache = () => {
  const queryClient = useQueryClient();
  const viewer = useUser(
    (state) =>
      `${state.user?.id ?? "anonymous"}:${!!state.user?.is_staff}:${!!state.user?.is_superuser}`,
  );
  const previousViewer = useRef(viewer);
  useEffect(() => {
    if (previousViewer.current !== viewer) {
      previousViewer.current = viewer;
      void queryClient.resetQueries();
    }
    void useConfig.getState().refetchConfig();
  }, [viewer, queryClient]);
};

export { useViewerCache };
