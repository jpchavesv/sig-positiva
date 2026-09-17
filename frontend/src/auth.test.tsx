import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./auth";
import type { Session } from "./types";

const apiMock = vi.hoisted(() => vi.fn());

vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return { ...actual, api: apiMock };
});

const staleSession: Session = {
  access_token: "stale-token",
  token_type: "bearer",
  user: { id: "user-1", email: "admin@example.test", full_name: "Administradora" },
  projects: [{
    id: "project-1",
    code: "POSITIVA",
    name: "Contrato Positiva",
    role_code: "ADMIN",
    permission_codes: ["activity.read"],
  }],
};

function PermissionProbe() {
  const { session } = useAuth();
  return <div>{session?.projects[0]?.permission_codes.join(",")}</div>;
}

describe("AuthProvider", () => {
  beforeEach(() => {
    localStorage.clear();
    apiMock.mockReset();
  });

  it("actualiza los permisos almacenados al abrir la aplicación", async () => {
    const refreshed: Session = {
      ...staleSession,
      access_token: "fresh-token",
      projects: [{
        ...staleSession.projects[0],
        permission_codes: ["activity.read", "equipment.read"],
      }],
    };
    localStorage.setItem("sig-positiva-session", JSON.stringify(staleSession));
    localStorage.setItem("sig-positiva-project", "project-1");
    apiMock.mockResolvedValue(refreshed);

    render(<AuthProvider><PermissionProbe /></AuthProvider>);

    expect(await screen.findByText("activity.read,equipment.read")).toBeVisible();
    expect(apiMock).toHaveBeenCalledWith("/auth/me", {}, "stale-token");
    expect(JSON.parse(localStorage.getItem("sig-positiva-session")!).access_token).toBe("fresh-token");
  });
});
