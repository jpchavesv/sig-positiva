import { fireEvent, screen } from "@testing-library/react";

export async function chooseOption(input: HTMLElement, query: string, label: string) {
  fireEvent.focus(input);
  fireEvent.change(input, { target: { value: query } });
  const option = await screen.findByRole("option", { name: label });
  fireEvent.mouseDown(option);
  fireEvent.click(option);
}
