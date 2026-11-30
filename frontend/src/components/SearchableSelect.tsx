import { Children, isValidElement, useCallback, useEffect, useId, useRef, useState, type CSSProperties, type ReactNode, type SelectHTMLAttributes } from "react";
import { createPortal } from "react-dom";

type Props = Omit<SelectHTMLAttributes<HTMLSelectElement>, "onChange" | "value" | "multiple"> & {
  value: string;
  onChange: (event: { target: { value: string } }) => void;
};
type Option = { value: string; label: string; disabled: boolean };
const normalize = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase();
function labelText(node: ReactNode): string {
  return Children.toArray(node).map((child) => isValidElement<{ children?: ReactNode }>(child) ? labelText(child.props.children) : String(child)).join("");
}

export function SearchableSelect({ value, onChange, children, required, disabled, name, id, className, ...attributes }: Props) {
  const listId = useId(); const inputRef = useRef<HTMLInputElement>(null);
  const rootRef = useRef<HTMLDivElement>(null); const popupRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false); const [query, setQuery] = useState("");
  const [active, setActive] = useState(0); const [position, setPosition] = useState<CSSProperties>({});
  const options: Option[] = Children.toArray(children).flatMap((child) => {
    if (!isValidElement<{ value?: string; children?: ReactNode; disabled?: boolean }>(child)) return [];
    const label = labelText(child.props.children);
    return [{ value: String(child.props.value ?? label), label, disabled: Boolean(child.props.disabled) }];
  });
  const selected = options.find((option) => option.value === value)?.label ?? value;
  const emptyLabel = options.find((option) => option.value === "")?.label ?? "Seleccione…";
  const filtered = options.filter((option) => !(required && option.value === "") && normalize(option.label).includes(normalize(query)));
  const measure = useCallback(() => {
    const rect = inputRef.current?.getBoundingClientRect(); if (!rect) return;
    const below = window.innerHeight - rect.bottom;
    const above = below < 180 && rect.top > below;
    const width = Math.min(Math.max(rect.width, 240), window.innerWidth - 16);
    setPosition({ position: "fixed", left: Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)), width, maxHeight: Math.max(100, Math.min(300, (above ? rect.top : below) - 12)), ...(above ? { bottom: window.innerHeight - rect.top + 4 } : { top: rect.bottom + 4 }) });
  }, []);
  function show() { if (!disabled && !open) { measure(); setQuery(""); setActive(0); setOpen(true); } }
  function choose(option: Option) {
    if (option.disabled) return;
    onChange({ target: { value: option.value } }); setOpen(false);
    inputRef.current?.setCustomValidity(""); inputRef.current?.focus();
  }
  useEffect(() => {
    const option = document.getElementById(`${listId}-${active}`); const popup = popupRef.current;
    if (!open || !option || !popup) return;
    if (option.offsetTop < popup.scrollTop) popup.scrollTop = option.offsetTop;
    else if (option.offsetTop + option.offsetHeight > popup.scrollTop + popup.clientHeight) popup.scrollTop = option.offsetTop + option.offsetHeight - popup.clientHeight;
  }, [open, active, listId, query]);
  useEffect(() => {
    if (!open) return;
    function outside(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node) && !popupRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function scroll(event: Event) { if (!popupRef.current?.contains(event.target as Node)) measure(); }
    document.addEventListener("pointerdown", outside); window.addEventListener("scroll", scroll, true); window.addEventListener("resize", scroll);
    return () => { document.removeEventListener("pointerdown", outside); window.removeEventListener("scroll", scroll, true); window.removeEventListener("resize", scroll); };
  }, [open, measure]);
  return <div ref={rootRef} className={`searchable-select ${className ?? ""}`}>
    <input {...attributes as React.InputHTMLAttributes<HTMLInputElement>} ref={inputRef} id={id} data-field-name={name} role="combobox" type="text" autoComplete="off" required={required} disabled={disabled} value={open ? query : value ? selected : ""} placeholder={emptyLabel} aria-expanded={open} aria-autocomplete="list" aria-controls={open ? listId : undefined} aria-activedescendant={open && filtered[active] ? `${listId}-${active}` : undefined}
      onFocus={show} onClick={show} onBlur={() => { setOpen(false); inputRef.current?.setCustomValidity(""); }}
      onChange={(event) => { setQuery(event.target.value); setActive(0); setOpen(true); if (required) event.target.setCustomValidity("Seleccione una opción de la lista."); }}
      onKeyDown={(event) => {
        if (event.key === "Escape") { event.preventDefault(); setOpen(false); inputRef.current?.setCustomValidity(""); }
        else if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); if (!open) show(); else setActive((index) => (index + (event.key === "ArrowDown" ? 1 : -1) + filtered.length) % Math.max(1, filtered.length)); }
        else if (event.key === "Enter" && open) { event.preventDefault(); if (filtered[active]) choose(filtered[active]); }
      }} />
    <span className="searchable-select-chevron" aria-hidden="true" />
    {name && <input type="hidden" name={name} value={value} disabled={disabled} />}
    {open && createPortal(<div ref={popupRef} id={listId} className="searchable-select-options" role="listbox" style={position}>
      {filtered.length ? filtered.map((option, index) => <div key={option.value} id={`${listId}-${index}`} role="option" aria-selected={option.value === value} aria-disabled={option.disabled} className={`${index === active ? "is-active" : ""} ${option.disabled ? "is-disabled" : ""}`} onMouseDown={(event) => event.preventDefault()} onMouseEnter={() => setActive(index)} onClick={(event) => { event.preventDefault(); event.stopPropagation(); choose(option); }}>{option.label}</div>) : <p role="status">Sin coincidencias</p>}
    </div>, document.body)}
  </div>;
}
