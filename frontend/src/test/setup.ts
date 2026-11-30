import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";

// React Query can need more than the one-second library default when the full
// frontend suite runs concurrently with type-checking or bundling.
configure({ asyncUtilTimeout: 3_000 });
