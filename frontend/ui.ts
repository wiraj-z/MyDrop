export function required<T extends Element = HTMLElement>(
  selector: string,
  root: ParentNode = document,
): T {
  const node = root.querySelector<T>(selector);
  if (!node) throw new Error("Missing page element " + selector);
  return node;
}

export const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

export function bytes(value: number): string {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    index++;
    value /= 1000;
  }
  return number.format(value) + " " + units[index];
}

export function button(text: string, action: () => void): HTMLButtonElement {
  const control = document.createElement("button");
  control.textContent = text;
  control.onclick = action;
  return control;
}
