import type { MouseEventHandler } from "react";
import { Link } from "react-router";
import { Icon } from "./Icon";

export function BackToList({ to, label, onClick }: { to: string; label: string; onClick?: MouseEventHandler<HTMLAnchorElement> }) {
  return <Link className="secondary-button back-to-list" to={to} onClick={onClick}><Icon name="chevron-left" />{label}</Link>;
}
