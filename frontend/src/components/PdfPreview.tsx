import { useEffect, useRef, useState } from "react";
import { getDocument, GlobalWorkerOptions, type PDFDocumentLoadingTask, type PDFDocumentProxy, type RenderTask } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = workerUrl;

export default function PdfPreview({ blob, filename }: { blob: Blob; filename: string }) {
  const [document, setDocument] = useState<PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(1); const [zoom, setZoom] = useState(1);
  const [rendered, setRendered] = useState(false); const [error, setError] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null); const viewportRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let cancelled = false; let task: PDFDocumentLoadingTask | undefined;
    void blob.arrayBuffer().then((buffer) => {
      if (cancelled) return;
      task = getDocument({ data: new Uint8Array(buffer) });
      return task.promise;
    }).then((pdf) => { if (pdf && !cancelled) setDocument(pdf); }).catch(() => { if (!cancelled) setError("No fue posible mostrar el PDF. Puede descargar el original para revisarlo."); });
    return () => { cancelled = true; void task?.destroy(); };
  }, [blob]);
  useEffect(() => {
    if (!document || !canvasRef.current) return;
    let cancelled = false; let task: RenderTask | undefined;
    const canvas = canvasRef.current;
    void document.getPage(page).then((pdfPage) => {
      if (cancelled) return;
      const context = canvas.getContext("2d"); if (!context) throw new Error("Canvas no disponible");
      const original = pdfPage.getViewport({ scale: 1 });
      const width = Math.max(200, (viewportRef.current?.clientWidth ?? 900) - 24);
      const viewport = pdfPage.getViewport({ scale: (width / original.width) * zoom });
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.ceil(viewport.width * ratio); canvas.height = Math.ceil(viewport.height * ratio);
      canvas.style.width = `${viewport.width}px`; canvas.style.height = `${viewport.height}px`;
      task = pdfPage.render({ canvas, canvasContext: context, viewport, transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0] });
      return task.promise;
    }).then(() => { if (!cancelled) setRendered(true); }).catch(() => { if (!cancelled) setError("No fue posible mostrar esta página del PDF."); });
    return () => { cancelled = true; task?.cancel(); };
  }, [document, page, zoom]);
  if (error) return <div className="alert alert-error" role="alert">{error}</div>;
  return <div className="pdf-preview">
    <div className="pdf-toolbar"><button type="button" className="secondary-button compact-button" disabled={!document || !rendered || page === 1} onClick={() => { setRendered(false); setPage((value) => value - 1); }}>Página anterior</button><span role="status">{document ? `Página ${page} de ${document.numPages}` : "Cargando PDF…"}</span><button type="button" className="secondary-button compact-button" disabled={!document || !rendered || page === document.numPages} onClick={() => { setRendered(false); setPage((value) => value + 1); }}>Página siguiente</button><button type="button" className="secondary-button compact-button" disabled={!rendered || zoom <= .5} onClick={() => { setRendered(false); setZoom((value) => value - .25); }}>Alejar</button><button type="button" className="secondary-button compact-button" disabled={!rendered || zoom >= 3} onClick={() => { setRendered(false); setZoom((value) => value + .25); }}>Acercar</button></div>
    <div ref={viewportRef} className="pdf-pages"><canvas ref={canvasRef} role="img" aria-label={`Documento PDF: ${filename}, página ${page}`} data-rendered={rendered} /></div>
  </div>;
}
