import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { documentBlob, downloadDocument } from "../api";
import { Icon } from "./Icon";
const PdfPreview = lazy(() => import("./PdfPreview"));

export function DocumentActions({ path, filename, token }: { path: string; filename: string; token: string }) {
  const [preview, setPreview] = useState(false); const [downloading, setDownloading] = useState(false); const [error, setError] = useState("");
  async function download() { setDownloading(true); setError(""); try { await downloadDocument(path, filename, token); } catch (reason) { setError(reason instanceof Error ? reason.message : "No fue posible descargar el archivo"); } finally { setDownloading(false); } }
  return <div className="document-actions"><div className="button-row"><button type="button" className="secondary-button compact-button" onClick={() => setPreview(true)}><Icon name="eye" />Vista previa</button><button type="button" className="secondary-button compact-button" disabled={downloading} onClick={() => void download()}><Icon name="download" />{downloading ? "Descargando…" : "Descargar"}</button></div>{error && <small className="field-error-message" role="alert">{error}</small>}{preview && <DocumentPreview path={path} filename={filename} token={token} onClose={() => setPreview(false)} />}</div>;
}

function DocumentPreview({ path, filename, token, onClose }: { path: string; filename: string; token: string; onClose: () => void }) {
  const [content, setContent] = useState<{ blob: Blob; url: string; kind: "pdf" | "image" | "text" | "other"; text: string } | null>(null);
  const [error, setError] = useState(""); const [retry, setRetry] = useState(0); const closeRef = useRef<HTMLButtonElement>(null); const panelRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();
    const overflow = document.body.style.overflow; document.body.style.overflow = "hidden";
    function keyboard(event: KeyboardEvent) {
      if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); onClose(); }
      if (event.key === "Tab") {
        const controls = panelRef.current?.querySelectorAll<HTMLElement>("button:not([disabled]), iframe, a[href]");
        const first = controls?.[0], last = controls?.[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    }
    document.addEventListener("keydown", keyboard, true);
    return () => { document.body.style.overflow = overflow; document.removeEventListener("keydown", keyboard, true); previous?.focus(); };
  }, [onClose]);
  useEffect(() => {
    const controller = new AbortController(); let url = "";
    void documentBlob(`${path}${path.includes("?") ? "&" : "?"}preview=true`, token, controller.signal).then(async (blob) => {
      const header = new Uint8Array(await blob.slice(0, 16).arrayBuffer());
      const starts = (...values: number[]) => values.every((value, index) => header[index] === value);
      const pdf = starts(37, 80, 68, 70, 45);
      const imageType = starts(137, 80, 78, 71) ? "image/png" : starts(255, 216, 255) ? "image/jpeg" : starts(71, 73, 70, 56) ? "image/gif" : starts(82, 73, 70, 70) && header[8] === 87 && header[9] === 69 ? "image/webp" : "";
      const text = /\.(txt|csv|json|log)$/i.test(filename) || blob.type.startsWith("text/plain");
      const kind = pdf ? "pdf" : imageType ? "image" : text ? "text" : "other";
      const safeBlob = pdf || imageType ? new Blob([blob], { type: pdf ? "application/pdf" : imageType }) : blob;
      const excerpt = text ? await blob.slice(0, 1024 * 1024).text() : "";
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(safeBlob); setContent({ blob, url, kind, text: excerpt });
    }).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [path, token, filename, retry]);
  return createPortal(<div className="document-preview-layer" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><div ref={panelRef} className="document-preview-dialog" role="dialog" aria-modal="true" aria-label={`Vista previa: ${filename}`}>
    <header><div><span className="eyebrow">Vista previa del soporte</span><h2>{filename}</h2></div><div className="button-row">{content && <button type="button" className="secondary-button compact-button" onClick={() => void downloadDocument(path, filename, token).catch((reason: Error) => setError(reason.message))}><Icon name="download" />Descargar original</button>}<button ref={closeRef} type="button" className="icon-button" aria-label="Cerrar vista previa" onClick={onClose}><Icon name="close" /></button></div></header>
    <div className="document-preview-content">{error ? <div className="alert alert-error" role="alert">{error} <button type="button" onClick={() => { setError(""); setRetry((value) => value + 1); }}>Reintentar</button></div> : !content ? <p role="status">Cargando vista previa…</p> : content.kind === "pdf" ? <Suspense fallback={<p role="status">Cargando visor PDF…</p>}><PdfPreview blob={content.blob} filename={filename} /></Suspense> : content.kind === "image" ? <img src={content.url} alt={`Soporte: ${filename}`} /> : content.kind === "text" ? <pre>{content.text}{content.blob.size > 1024 * 1024 ? "\n… Vista parcial. Descargue el archivo para leerlo completo." : ""}</pre> : <p>Este formato se revisa en su aplicación original. Use Descargar para abrir el archivo.</p>}</div>
  </div></div>, document.body);
}
