import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import { AuthProvider } from "./auth";
import "./styles.css";

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: 1 } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode><BrowserRouter><QueryClientProvider client={queryClient}><AuthProvider><App /></AuthProvider></QueryClientProvider></BrowserRouter></StrictMode>,
);

